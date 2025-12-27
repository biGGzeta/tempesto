"""
Position State Management - Estados de lifecycle de posición
"""
from enum import Enum, auto
from typing import List, Tuple, Optional
from dataclasses import dataclass


class PositionState(Enum):
    """Estados del lifecycle de una posición"""
    PROBE = auto()       # Primera entrada, daño mínimo
    BUILDING = auto()    # Agregando size con criterio
    DERISKING = auto()   # TP parciales, alivio de presión
    RUNNING = auto()     # Deja correr lo que queda
    EXITED = auto()      # Cerrada (por evento o invalidación)


@dataclass
class PositionEntry:
    """Representa una entrada individual"""
    price: float
    size: float
    risk_usd: float
    timestamp: Optional[str] = None


class Position:
    """
    Position con lifecycle completo
    
    NO gestiona SL/TP fijos
    TODO gira en torno a riesgo máximo aceptable
    El tamaño se CONSTRUYE con el mercado, no antes
    """
    
    def __init__(
        self,
        symbol: str,
        side: str,  # "LONG" o "SHORT"
        risk_manager,
    ):
        self.symbol = symbol
        self.side = side
        self.rm = risk_manager
        
        # Estado
        self.state = PositionState.PROBE
        
        # Entradas
        self.entries: List[PositionEntry] = []
        self.total_size = 0.0
        self.avg_price: Optional[float] = None
        
        # Riesgo
        self.current_risk_usd = 0.0
        self.additions_done = 0
        
        # PnL tracking
        self.realized_pnl_usd = 0.0
        self.peak_unrealized_pnl_usd = 0.0
    
    # ============================================
    # MÉTRICAS
    # ============================================
    
    def update_avg_price(self):
        """Recalcula precio promedio ponderado"""
        if not self.entries:
            self.avg_price = None
            return
        
        total_cost = sum(e.price * e.size for e in self.entries)
        self.avg_price = total_cost / self.total_size
    
    def unrealized_pnl(self, current_price: float) -> float:
        """Calcula PnL flotante en USD"""
        if not self.avg_price or self.total_size == 0:
            return 0.0
        
        if self.side == "LONG":
            return (current_price - self.avg_price) * self.total_size
        else:  # SHORT
            return (self.avg_price - current_price) * self.total_size
    
    def total_pnl(self, current_price: float) -> float:
        """PnL total (realizado + flotante)"""
        return self.realized_pnl_usd + self.unrealized_pnl(current_price)
    
    def notional_usd(self, current_price: float) -> float:
        """Valor nocional de la posición"""
        return self.total_size * current_price
    
    def is_in_profit(self, current_price: float) -> bool:
        """¿Está en ganancia?"""
        return self.unrealized_pnl(current_price) > 0
    
    # ============================================
    # ACCIONES - CONSTRUCCIÓN
    # ============================================
    
    def open_probe(self, price: float, size: float, risk_usd: float, timestamp: Optional[str] = None) -> bool:
        """
        Abre el probe inicial
        Primera entrada - daño mínimo
        """
        if not self.rm.can_open_probe(self.current_risk_usd):
            return False
        
        entry = PositionEntry(
            price=price,
            size=size,
            risk_usd=risk_usd,
            timestamp=timestamp
        )
        
        self.entries.append(entry)
        self.total_size += size
        self.current_risk_usd += risk_usd
        
        self.update_avg_price()
        self.state = PositionState.PROBE
        
        return True
    
    def add_entry(self, price: float, size: float, risk_usd: float, timestamp: Optional[str] = None) -> bool:
        """
        Agrega una entrada adicional
        Solo si el mercado lo justifica
        """
        # Límite de adiciones
        if self.additions_done >= self.rm.limits.max_additions:
            return False
        
        # Verificar riesgo
        if not self.rm.can_add_position(self.current_risk_usd + risk_usd):
            return False
        
        entry = PositionEntry(
            price=price,
            size=size,
            risk_usd=risk_usd,
            timestamp=timestamp
        )
        
        self.entries.append(entry)
        self.total_size += size
        self.current_risk_usd += risk_usd
        self.additions_done += 1
        
        self.update_avg_price()
        self.state = PositionState.BUILDING
        
        return True
    
    # ============================================
    # ACCIONES - REDUCCIÓN
    # ============================================
    
    def take_partial(self, fraction: float, exit_price: float) -> float:
        """
        Reduce size sin cerrar todo
        Alivia presión
        
        Returns:
            PnL realizado del parcial
        """
        if fraction <= 0 or fraction >= 1:
            fraction = 0.5  # Default 50%
        
        reduce_size = self.total_size * fraction
        
        # Calcular PnL del parcial
        if self.side == "LONG":
            partial_pnl = (exit_price - self.avg_price) * reduce_size
        else:
            partial_pnl = (self.avg_price - exit_price) * reduce_size
        
        self.realized_pnl_usd += partial_pnl
        self.total_size -= reduce_size
        
        # Si queda muy poco, cerrar todo
        if self.total_size < 0.01:  # threshold mínimo
            self.close_position(exit_price)
            return partial_pnl
        
        # Consolidar entradas en una sola al precio promedio
        self.entries = [PositionEntry(
            price=self.avg_price,
            size=self.total_size,
            risk_usd=self.current_risk_usd * (1 - fraction)
        )]
        
        self.current_risk_usd *= (1 - fraction)
        self.state = PositionState.DERISKING
        
        return partial_pnl
    
    def close_position(self, exit_price: float) -> float:
        """
        Cierra completamente la posición
        
        Returns:
            PnL final realizado
        """
        if self.total_size > 0:
            if self.side == "LONG":
                final_pnl = (exit_price - self.avg_price) * self.total_size
            else:
                final_pnl = (self.avg_price - exit_price) * self.total_size
            
            self.realized_pnl_usd += final_pnl
        
        self.entries.clear()
        self.total_size = 0.0
        self.avg_price = None
        self.current_risk_usd = 0.0
        self.state = PositionState.EXITED
        
        return self.realized_pnl_usd
    
    # ============================================
    # EVALUACIÓN DE EVENTOS
    # ============================================
    
    def evaluate(
        self,
        current_price: float,
        momentum_loss: bool = False,
        structure_invalidated: bool = False
    ):
        """
        Evalúa eventos y ajusta posición
        
        Args:
            current_price: Precio actual
            momentum_loss: Perdió momentum
            structure_invalidated: Setup invalidado
        """
        pnl = self.unrealized_pnl(current_price)
        notional = self.notional_usd(current_price)
        
        # Track peak PnL
        if pnl > self.peak_unrealized_pnl_usd:
            self.peak_unrealized_pnl_usd = pnl
        
        # 🚨 INVALIDACIÓN TOTAL
        if structure_invalidated or self.rm.should_force_exit(self.current_risk_usd):
            self.close_position(current_price)
            return
        
        # 💰 TP PARCIAL
        if self.rm.should_take_partial(pnl, notional):
            self.take_partial(0.5, current_price)
            return
        
        # 🧠 CAMBIO DE ESTADO NATURAL
        if pnl > 0 and self.state == PositionState.BUILDING:
            self.state = PositionState.RUNNING
        
        # 📉 MOMENTUM LOSS con ganancia
        if momentum_loss and pnl > 0:
            # Tomar parcial pequeño
            self.take_partial(0.25, current_price)
    
    # ============================================
    # INFORMACIÓN
    # ============================================
    
    def get_status(self, current_price: float) -> dict:
        """Retorna estado completo de la posición"""
        return {
            'symbol': self.symbol,
            'side': self.side,
            'state': self.state.name,
            'total_size': self.total_size,
            'avg_price': self.avg_price,
            'num_entries': len(self.entries),
            'additions_done': self.additions_done,
            'current_risk_usd': self.current_risk_usd,
            'unrealized_pnl_usd': self.unrealized_pnl(current_price),
            'realized_pnl_usd': self.realized_pnl_usd,
            'total_pnl_usd': self.total_pnl(current_price),
            'notional_usd': self.notional_usd(current_price),
            'peak_pnl_usd': self.peak_unrealized_pnl_usd
        }
    
    def __str__(self) -> str:
        avg_str = f"${self.avg_price:.2f}" if self.avg_price else "$0.00"
        return (
            f"Position({self.symbol} {self.side} {self.state.name})\n"
            f"  Size: {self.total_size:.4f}\n"
            f"  Avg: {avg_str}\n"
            f"  Risk: ${self.current_risk_usd:.2f}\n"
            f"  Entries: {len(self.entries)}\n"
            f"  Realized PnL: ${self.realized_pnl_usd:.2f}"
        )
