"""
Trade Cycle - Cerebro orquestador
Conecta todos los componentes en un ciclo completo
"""
from typing import Optional
from .market_context import MarketContext
from .signal_engine import SignalEngine
from .position import Position, PositionState
from .risk_manager import CoreRiskManager
from .scale_logic import ScaleLogic


class TradeCycle:
    """
    Orquestador del ciclo completo de trading
    
    Flujo:
    1. Lee mercado (MarketContext)
    2. Decide si probe (SignalEngine)
    3. Gestiona posición (Position)
    4. Escala si aplica (ScaleLogic)
    5. Gestiona TP/SL (RiskManager)
    """
    
    def __init__(self, symbol: str, balance: float):
        self.symbol = symbol
        self.position: Optional[Position] = None
        
        # Componentes
        self.signal_engine = SignalEngine()
        self.risk_manager = CoreRiskManager(balance)
        self.scale_logic = ScaleLogic()
        
        # Estado interno
        self.last_context: Optional[MarketContext] = None
        self.cycle_active = False
    
    def try_start(self, ctx: MarketContext) -> bool:
        """
        Intenta iniciar un nuevo ciclo
        
        Args:
            ctx: Contexto actual del mercado
            
        Returns:
            True si se inició el ciclo
        """
        # No iniciar si ya hay posición activa
        if self.position is not None:
            return False
        
        # Validar condiciones
        if not self.signal_engine.allow_probe(ctx):
            return False
        
        # Determinar dirección
        side = self.signal_engine.evaluate_side(ctx)
        
        # Crear posición nueva
        self.position = Position(self.symbol, side)
        self.cycle_active = True
        self.last_context = ctx
        
        print(f"🎯 Ciclo iniciado: {side} {self.symbol}")
        print(f"   Setup Quality: {self.signal_engine.get_setup_quality(ctx)}")
        print(f"   Confidence: {ctx.confidence:.2%}")
        
        return True
    
    def on_new_candle(
        self,
        ctx: MarketContext,
        momentum_decay: bool,
        last_candle_weaker: bool,
        acceleration_against: bool
    ):
        """
        Procesa nueva vela
        
        Args:
            ctx: Contexto actual
            momentum_decay: Momentum decayendo
            last_candle_weaker: Última vela más débil
            acceleration_against: Aceleración en contra
        """
        if not self.cycle_active or self.position is None:
            return
        
        # Calcular riesgo actual
        current_risk = self._calculate_current_risk(ctx.current_price)
        
        # Estado PROBE: buscar confirmación para escalar
        if self.position.state == PositionState.PROBE:
            self._handle_probe_state(
                ctx, momentum_decay, last_candle_weaker,
                acceleration_against, current_risk
            )
        
        # Estado CONFIRMING: gestionar TP parcial
        elif self.position.state == PositionState.CONFIRMING:
            self._handle_confirming_state(ctx, current_risk)
        
        # Estado DERISKED: trailing o salida
        elif self.position.state == PositionState.DERISKED:
            self._handle_derisked_state(ctx)
        
        self.last_context = ctx
    
    def _handle_probe_state(
        self,
        ctx: MarketContext,
        momentum_decay: bool,
        last_candle_weaker: bool,
        acceleration_against: bool,
        current_risk: float
    ):
        """Maneja el estado PROBE"""
        # ¿Se puede escalar?
        can_scale = self.scale_logic.allow_add(
            momentum_decay=momentum_decay,
            last_candle_weaker=last_candle_weaker,
            acceleration_against=acceleration_against,
            num_entries=len(self.position.entries)
        )
        
        if not can_scale:
            return
        
        # ¿El riesgo lo permite?
        if not self.risk_manager.allow_scale(current_risk):
            print("⚠️ Riesgo máximo alcanzado, no se escala")
            return
        
        # Calcular size y precio
        probe_size = self.position.entries[0].size if self.position.entries else 1
        size = self.risk_manager.calculate_scale_size(ctx.confidence, probe_size)
        
        # Agregar entrada
        self.position.add_entry(ctx.current_price, size)
        self.position.state = PositionState.CONFIRMING
        
        print(f"📈 Escalado a {self.position.total_size:.2f} contratos")
        print(f"   Precio promedio: ${self.position.avg_price:.2f}")
    
    def _handle_confirming_state(self, ctx: MarketContext, current_risk: float):
        """Maneja el estado CONFIRMING"""
        # Calcular PnL
        self.position.calculate_unrealized_pnl(ctx.current_price)
        
        # ¿Debe tomar parcial?
        should_tp = self.risk_manager.should_take_partial(
            self.position.realized_pnl,
            self.position.unrealized_pnl
        )
        
        if should_tp:
            self._take_partial(ctx.current_price)
    
    def _handle_derisked_state(self, ctx: MarketContext):
        """Maneja el estado DERISKED"""
        # Aquí se implementaría trailing stop o salida
        # Por ahora solo monitoreamos
        self.position.calculate_unrealized_pnl(ctx.current_price)
        
        # Si vuelve a negativo, cerrar
        if self.position.unrealized_pnl < 0:
            print("⚠️ Posición derisked volvió a negativo, cerrando")
            self.close_position(ctx.current_price, "Trailing protegido")
    
    def _take_partial(self, current_price: float):
        """Ejecuta un parcial"""
        partial_size = self.risk_manager.suggest_partial_size(self.position.total_size)
        pnl = self.position.partial_exit(partial_size, current_price)
        self.position.mark_derisked()
        
        print(f"💰 Parcial cerrado: {partial_size:.2f} contratos")
        print(f"   PnL realizado: ${pnl:.2f}")
        print(f"   Posición ahora DERISKED")
    
    def _calculate_current_risk(self, current_price: float) -> float:
        """Calcula el riesgo actual en USD"""
        if not self.position or not self.position.stop_loss:
            return 0.0
        
        stop_distance = abs(self.position.avg_price - self.position.stop_loss)
        risk = self.position.total_size * stop_distance
        
        return risk
    
    def manage_tp(self):
        """Gestión manual de TP"""
        if not self.position:
            return
        
        should_tp = self.risk_manager.should_take_partial(
            self.position.realized_pnl,
            self.position.unrealized_pnl
        )
        
        if should_tp and self.last_context:
            self._take_partial(self.last_context.current_price)
    
    def close_position(self, exit_price: float, reason: str = "Manual"):
        """Cierra la posición completamente"""
        if not self.position:
            return
        
        self.position.close(exit_price)
        total_pnl = self.position.realized_pnl
        
        print(f"🔴 Posición cerrada: {reason}")
        print(f"   PnL total: ${total_pnl:.2f}")
        
        self.cycle_active = False
        self.position = None
    
    def get_status(self) -> dict:
        """Retorna estado actual del ciclo"""
        if not self.position:
            return {
                'active': False,
                'position': None
            }
        
        return {
            'active': self.cycle_active,
            'position': {
                'symbol': self.position.symbol,
                'side': self.position.side,
                'state': self.position.state.value,
                'size': self.position.total_size,
                'avg_price': self.position.avg_price,
                'num_entries': len(self.position.entries),
                'realized_pnl': self.position.realized_pnl,
                'unrealized_pnl': self.position.unrealized_pnl
            }
        }
