"""
Position - Estado y lifecycle de la posición
La posición TIENE estados, no es solo size y precio
"""
from enum import Enum
from typing import List, Tuple, Optional
from dataclasses import dataclass


class PositionState(Enum):
    """Estados del ciclo de vida de una posición"""
    PROBE = "probe"              # Entrada inicial (probe)
    CONFIRMING = "confirming"    # Agregando size tras confirmación
    DERISKED = "derisked"        # Ya tomó parcial, sin presión
    CLOSED = "closed"            # Cerrada completamente


@dataclass
class Entry:
    """Representa una entrada individual"""
    price: float
    size: float
    timestamp: Optional[str] = None


class Position:
    """
    Representa una posición completa con su lifecycle
    """
    
    def __init__(self, symbol: str, side: str):
        self.symbol = symbol
        self.side = side            # "LONG" o "SHORT"
        self.state = PositionState.PROBE
        
        # Entradas
        self.entries: List[Entry] = []
        self.total_size = 0.0
        self.avg_price: Optional[float] = None
        
        # PnL
        self.realized_pnl = 0.0
        self.unrealized_pnl = 0.0
        
        # Stops y targets
        self.stop_loss: Optional[float] = None
        self.take_profit: Optional[float] = None
        
        # Metadata
        self.max_size_reached = 0.0
        self.num_scales = 0
    
    def add_entry(self, price: float, size: float, timestamp: Optional[str] = None):
        """Agrega una entrada a la posición"""
        entry = Entry(price=price, size=size, timestamp=timestamp)
        self.entries.append(entry)
        self.total_size += size
        self.num_scales += 1
        self._recalculate_avg()
        
        if self.total_size > self.max_size_reached:
            self.max_size_reached = self.total_size
    
    def _recalculate_avg(self):
        """Recalcula precio promedio ponderado"""
        if self.total_size == 0:
            self.avg_price = None
            return
        
        cost = sum(e.price * e.size for e in self.entries)
        self.avg_price = cost / self.total_size
    
    def partial_exit(self, size: float, exit_price: float) -> float:
        """
        Cierra parcial de la posición
        
        Returns:
            PnL realizado del parcial
        """
        if size > self.total_size:
            size = self.total_size
        
        # Calcular PnL
        if self.side == "LONG":
            pnl = (exit_price - self.avg_price) * size
        else:  # SHORT
            pnl = (self.avg_price - exit_price) * size
        
        self.realized_pnl += pnl
        self.total_size -= size
        self._recalculate_avg()
        
        return pnl
    
    def mark_derisked(self):
        """Marca la posición como derisked (ya tomó beneficio)"""
        self.state = PositionState.DERISKED
    
    def close(self, exit_price: float):
        """Cierra completamente la posición"""
        if self.total_size > 0:
            pnl = self.partial_exit(self.total_size, exit_price)
            self.realized_pnl += pnl
        
        self.state = PositionState.CLOSED
    
    def calculate_unrealized_pnl(self, current_price: float) -> float:
        """Calcula PnL no realizado"""
        if self.total_size == 0 or not self.avg_price:
            return 0.0
        
        if self.side == "LONG":
            self.unrealized_pnl = (current_price - self.avg_price) * self.total_size
        else:  # SHORT
            self.unrealized_pnl = (self.avg_price - current_price) * self.total_size
        
        return self.unrealized_pnl
    
    def total_pnl(self, current_price: float) -> float:
        """PnL total (realizado + no realizado)"""
        self.calculate_unrealized_pnl(current_price)
        return self.realized_pnl + self.unrealized_pnl
    
    def is_in_profit(self, current_price: float) -> bool:
        """¿Está en ganancia?"""
        return self.total_pnl(current_price) > 0
    
    def is_probe_only(self) -> bool:
        """¿Solo tiene el probe inicial?"""
        return self.state == PositionState.PROBE and len(self.entries) == 1
    
    def get_worst_entry(self) -> float:
        """Retorna el peor precio de entrada"""
        if not self.entries:
            return 0.0
        
        if self.side == "LONG":
            return max(e.price for e in self.entries)
        else:  # SHORT
            return min(e.price for e in self.entries)
    
    def __str__(self) -> str:
        return (
            f"Position({self.symbol} {self.side})\n"
            f"  State: {self.state.value}\n"
            f"  Size: {self.total_size}\n"
            f"  Avg Price: ${self.avg_price:.2f if self.avg_price else 0}\n"
            f"  Entries: {len(self.entries)}\n"
            f"  Realized PnL: ${self.realized_pnl:.2f}\n"
            f"  Unrealized PnL: ${self.unrealized_pnl:.2f}"
        )
