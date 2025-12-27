"""
Trade State Machine - Columna vertebral de la operativa profesional

Estados: INIT → SCALE → DEFEND → HARVEST → EXIT → INVALIDATED

Replica exactamente la operativa discrecional:
- Entrás con riesgo mínimo
- Escalás si el contexto lo permite
- Defendés si el momentum se agota
- Cosechás parciales
- Salís cuando pierde sentido, no cuando "toca algo"
"""
from enum import Enum, auto
from dataclasses import dataclass
from typing import Optional


class TradeState(Enum):
    """
    Estados del ciclo de vida del trade
    
    INIT        → Primera entrada, riesgo mínimo
    SCALE       → Agregar size con confirmación
    DEFEND      → Proteger, reducir, esperar
    HARVEST     → Parciales repetidos
    EXIT        → Cierre limpio
    INVALIDATED → Salida forzada (edge muerto)
    """
    INIT = auto()
    SCALE = auto()
    DEFEND = auto()
    HARVEST = auto()
    EXIT = auto()
    INVALIDATED = auto()


@dataclass
class TradeContext:
    """
    Contexto dinámico del trade (se actualiza vela a vela)
    """
    pnl_pct: float
    pnl_usd: float
    position_size: float
    avg_price: float
    momentum_fading: bool
    absorption: bool
    volatility_spike: bool
    invalidation_hit: bool


class TradeStateMachine:
    """
    Controla el ciclo de vida completo del trade.
    No decide entradas ni size: SOLO estados.
    
    Transiciones basadas en:
    - PnL (USD y porcentaje)
    - Momentum
    - Absorción
    - Invalidación
    - Volatilidad
    """

    def __init__(
        self,
        max_loss_usd: float,
        harvest_trigger_pct: float = 1.0,
    ):
        """
        Args:
            max_loss_usd: Pérdida máxima antes de invalidar
            harvest_trigger_pct: PnL % para empezar a cosechar
        """
        self.state = TradeState.INIT
        self.max_loss_usd = max_loss_usd
        self.harvest_trigger_pct = harvest_trigger_pct

    def update(self, ctx: TradeContext) -> TradeState:
        """
        Actualiza el estado según el contexto actual
        
        Returns:
            Nuevo estado (puede ser el mismo)
        """
        if self.state == TradeState.INIT:
            return self._handle_init(ctx)

        if self.state == TradeState.SCALE:
            return self._handle_scale(ctx)

        if self.state == TradeState.DEFEND:
            return self._handle_defend(ctx)

        if self.state == TradeState.HARVEST:
            return self._handle_harvest(ctx)

        return self.state

    # ---------------- STATE HANDLERS ----------------

    def _handle_init(self, ctx: TradeContext) -> TradeState:
        """
        INIT: Primera entrada, riesgo mínimo
        
        Transiciones:
        - INVALIDATED: Si pérdida excede límite o setup invalidado
        - SCALE: Si hay absorción y momentum no está decayendo
        - INIT: Mantener estado
        """
        if ctx.invalidation_hit or ctx.pnl_usd <= -self.max_loss_usd:
            return TradeState.INVALIDATED

        if ctx.absorption and not ctx.momentum_fading:
            return TradeState.SCALE

        return TradeState.INIT

    def _handle_scale(self, ctx: TradeContext) -> TradeState:
        """
        SCALE: Agregar size con confirmación
        
        Transiciones:
        - INVALIDATED: Si pérdida excede límite o setup invalidado
        - DEFEND: Si momentum empieza a decaer
        - HARVEST: Si PnL alcanza trigger
        - SCALE: Mantener estado
        """
        if ctx.invalidation_hit or ctx.pnl_usd <= -self.max_loss_usd:
            return TradeState.INVALIDATED

        if ctx.momentum_fading:
            return TradeState.DEFEND

        if ctx.pnl_pct >= self.harvest_trigger_pct:
            return TradeState.HARVEST

        return TradeState.SCALE

    def _handle_defend(self, ctx: TradeContext) -> TradeState:
        """
        DEFEND: Proteger, reducir, esperar
        
        Transiciones:
        - EXIT: Si setup invalidado o volatilidad spike
        - HARVEST: Si PnL recupera y alcanza trigger
        - DEFEND: Mantener estado
        """
        if ctx.invalidation_hit:
            return TradeState.EXIT

        if ctx.pnl_pct >= self.harvest_trigger_pct:
            return TradeState.HARVEST

        if ctx.volatility_spike:
            return TradeState.EXIT

        return TradeState.DEFEND

    def _handle_harvest(self, ctx: TradeContext) -> TradeState:
        """
        HARVEST: Parciales repetidos
        
        Transiciones:
        - DEFEND: Si momentum empieza a decaer
        - EXIT: Si setup invalidado
        - HARVEST: Mantener estado
        """
        if ctx.momentum_fading:
            return TradeState.DEFEND

        if ctx.invalidation_hit:
            return TradeState.EXIT

        return TradeState.HARVEST

    def get_state_description(self) -> str:
        """
        Retorna descripción legible del estado actual
        """
        descriptions = {
            TradeState.INIT: "INIT: Primera entrada, evaluando reacción",
            TradeState.SCALE: "SCALE: Agregando size, setup confirmando",
            TradeState.DEFEND: "DEFEND: Protegiendo posición, momentum débil",
            TradeState.HARVEST: "HARVEST: Cosechando parciales, trade exitoso",
            TradeState.EXIT: "EXIT: Cerrando posición de forma ordenada",
            TradeState.INVALIDATED: "INVALIDATED: Setup muerto, salida forzada"
        }
        return descriptions.get(self.state, "UNKNOWN")

    def should_add_size(self) -> bool:
        """
        ¿El estado actual permite agregar size?
        """
        return self.state == TradeState.SCALE

    def should_take_partial(self) -> bool:
        """
        ¿El estado actual sugiere tomar parcial?
        """
        return self.state == TradeState.HARVEST

    def should_exit(self) -> bool:
        """
        ¿El estado actual requiere salida?
        """
        return self.state in [TradeState.EXIT, TradeState.INVALIDATED]

    def is_invalidated(self) -> bool:
        """
        ¿El trade fue invalidado?
        """
        return self.state == TradeState.INVALIDATED
