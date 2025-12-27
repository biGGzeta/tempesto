"""
Signal Evaluator - Evalúa si existe edge real para entrar
Basado en estructura, momentum, absorción y contexto (operativa SUI)

NO busca señales frecuentes
Filtra momentum decay + absorción
Detecta setups tipo SUI
"""
from dataclasses import dataclass
from enum import Enum
from typing import List


class MarketRegime(Enum):
    TREND = "trend"
    RANGE = "range"
    TRANSITION = "transition"


class SignalStrength(Enum):
    NONE = 0
    WEAK = 1
    VALID = 2
    STRONG = 3


@dataclass
class Candle:
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass
class SignalContext:
    regime: MarketRegime
    volatility_low: bool
    recent_drop_pct: float
    momentum_decay: bool
    absorption_detected: bool
    indecision_candle: bool


class SignalEvaluator:
    """
    Evalúa si el mercado habilita entradas discretas tipo SUI:
    - Caída rápida
    - Decaimiento de momentum
    - Absorción
    - Indecisión previa a reversión
    """

    def __init__(
        self,
        max_drop_pct: float = 3.5,
        min_drop_pct: float = 1.5,
        max_indecision_body_ratio: float = 0.25,
    ):
        self.max_drop_pct = max_drop_pct
        self.min_drop_pct = min_drop_pct
        self.max_indecision_body_ratio = max_indecision_body_ratio

    def evaluate(self, candles_15m: List[Candle], context: SignalContext) -> SignalStrength:
        if not self._basic_filters(context):
            return SignalStrength.NONE

        if not self._drop_is_valid(context.recent_drop_pct):
            return SignalStrength.NONE

        if context.absorption_detected and context.momentum_decay:
            if context.indecision_candle:
                return SignalStrength.STRONG
            return SignalStrength.VALID

        return SignalStrength.WEAK

    # ----------------- helpers -----------------

    def _basic_filters(self, context: SignalContext) -> bool:
        if context.regime not in [MarketRegime.RANGE, MarketRegime.TRANSITION]:
            return False

        if not context.volatility_low:
            return False

        return True

    def _drop_is_valid(self, drop_pct: float) -> bool:
        return self.min_drop_pct <= abs(drop_pct) <= self.max_drop_pct
