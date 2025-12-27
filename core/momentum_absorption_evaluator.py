"""
Momentum & Absorption Evaluator
Decide: continuar / pausar / reducir / salir (NO entrar)

Principio: La señal entra. El momentum decide cuánto vale esa señal.

Métricas:
    - Impulse Strength (BodyRatio)
    - Momentum Decay (RangeRatio)
    - Absorción por mechas (WickRatio)
    - Volumen relativo

Scores:
    - MomentumScore (0-100)
    - AbsorptionScore (0-100)

Estados:
    - STRONG: momentum > 70, absorption < 40
    - WEAKENING: momentum 40-70 o absorption 40-60
    - ABSORBED: momentum < 40 o absorption > 60
"""

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional


class MomentumState(Enum):
    """Estado del momentum (sin tocar señales ni risk)"""
    STRONG = "STRONG"          # Permitir scale-in / dejar correr
    WEAKENING = "WEAKENING"    # Bloquear fills / TP parcial
    ABSORBED = "ABSORBED"      # Cerrar parcial fuerte o exit


@dataclass
class Candle:
    """Vela básica (compatible con MarketEvaluator.Candle)"""
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    timestamp: int = 0


@dataclass
class CandleMetrics:
    """Métricas cuantificables de una vela"""
    # Impulse Strength
    body_size: float        # |close - open|
    range_size: float       # high - low
    body_ratio: float       # body / range
    
    # Absorción (mechas)
    upper_wick: float       # high - max(open, close)
    lower_wick: float       # min(open, close) - low
    wick_ratio: float       # (upper + lower) / range
    
    # Dirección
    is_bullish: bool
    close_position: float   # 0.0 (en low) a 1.0 (en high)
    
    # Volumen (opcional)
    volume_ratio: float = 1.0  # Vol / SMA(Vol, 20)
    
    @staticmethod
    def from_candle(candle: Candle, avg_volume: Optional[float] = None) -> 'CandleMetrics':
        """Calcula métricas de una vela"""
        body_size = abs(candle.close - candle.open)
        range_size = candle.high - candle.low
        
        # Evitar división por cero
        if range_size < 1e-8:
            range_size = 1e-8
        
        body_ratio = body_size / range_size
        
        # Mechas
        upper_wick = candle.high - max(candle.open, candle.close)
        lower_wick = min(candle.open, candle.close) - candle.low
        wick_ratio = (upper_wick + lower_wick) / range_size
        
        # Dirección
        is_bullish = candle.close > candle.open
        close_position = (candle.close - candle.low) / range_size
        
        # Volumen relativo
        volume_ratio = 1.0
        if avg_volume and avg_volume > 0:
            volume_ratio = candle.volume / avg_volume
        
        return CandleMetrics(
            body_size=body_size,
            range_size=range_size,
            body_ratio=body_ratio,
            upper_wick=upper_wick,
            lower_wick=lower_wick,
            wick_ratio=wick_ratio,
            is_bullish=is_bullish,
            close_position=close_position,
            volume_ratio=volume_ratio
        )


@dataclass
class MomentumEvaluation:
    """Resultado de evaluación de momentum"""
    momentum_score: float       # 0-100
    absorption_score: float     # 0-100
    state: MomentumState
    
    # Detalle para debugging
    impulse_strength: float     # Contribución de body_ratio
    expansion_score: float      # Contribución de range expansion
    wick_absorption: float      # Contribución de mechas
    volume_signal: float        # Contribución de volumen
    
    # Contexto
    trend_aligned: bool         # Si el cierre está alineado con tendencia
    against_wick: bool          # Si hay mecha contra tendencia
    
    def __str__(self):
        return (
            f"MomentumState: {self.state.value}\n"
            f"MomentumScore: {self.momentum_score:.1f}/100\n"
            f"AbsorptionScore: {self.absorption_score:.1f}/100\n"
            f"  → Impulse: {self.impulse_strength:.1f}\n"
            f"  → Expansion: {self.expansion_score:.1f}\n"
            f"  → WickAbsorption: {self.wick_absorption:.1f}\n"
            f"  → Volume: {self.volume_signal:.1f}"
        )


class MomentumAbsorptionEvaluator:
    """
    Evalúa intención del movimiento (no señales)
    
    Uso:
        evaluator = MomentumAbsorptionEvaluator()
        eval_result = evaluator.evaluate(candles, direction="long")
        
        if eval_result.state == MomentumState.STRONG:
            # Permitir scale-in / dejar correr
        elif eval_result.state == MomentumState.WEAKENING:
            # Bloquear fills / TP parcial
        elif eval_result.state == MomentumState.ABSORBED:
            # Cerrar parcial fuerte o exit
    """
    
    def __init__(self, lookback: int = 20):
        """
        Args:
            lookback: ventana para avg volume
        """
        self.lookback = lookback
    
    def evaluate(
        self,
        candles: List[Candle],
        direction: str = "long"  # "long" o "short"
    ) -> MomentumEvaluation:
        """
        Evalúa momentum y absorción
        
        Args:
            candles: lista de velas (última = más reciente)
            direction: dirección de la posición ("long" o "short")
        
        Returns:
            MomentumEvaluation con scores y estado
        """
        if len(candles) < 2:
            # Sin contexto, retornar neutral
            return MomentumEvaluation(
                momentum_score=50.0,
                absorption_score=50.0,
                state=MomentumState.WEAKENING,
                impulse_strength=0,
                expansion_score=0,
                wick_absorption=0,
                volume_signal=0,
                trend_aligned=False,
                against_wick=False
            )
        
        # Calcular avg volume
        avg_volume = None
        if len(candles) >= self.lookback:
            volumes = [c.volume for c in candles[-self.lookback:] if c.volume > 0]
            if volumes:
                avg_volume = sum(volumes) / len(volumes)
        
        # Métricas de última vela
        current = candles[-1]
        current_metrics = CandleMetrics.from_candle(current, avg_volume)
        
        # Métricas de vela previa
        previous = candles[-2]
        previous_metrics = CandleMetrics.from_candle(previous, avg_volume)
        
        # 🟢 A. IMPULSE STRENGTH (body ratio)
        impulse_strength = self._score_impulse_strength(current_metrics)
        
        # 🟢 B. EXPANSION vs CONTRACTION (range ratio)
        expansion_score = self._score_expansion(current_metrics, previous_metrics)
        
        # 🟢 C. MECHAS (absorción)
        wick_absorption = self._score_wick_absorption(current_metrics, direction)
        
        # 🟢 D. VOLUMEN
        volume_signal = self._score_volume(current_metrics)
        
        # 🔥 MOMENTUM SCORE (0-100)
        momentum_score = impulse_strength + expansion_score
        momentum_score = max(0, min(100, momentum_score))  # Clamp 0-100
        
        # 🧲 ABSORPTION SCORE (0-100)
        absorption_score = wick_absorption + volume_signal
        absorption_score = max(0, min(100, absorption_score))
        
        # Trend alignment (cierre cerca del extremo favorable)
        trend_aligned = self._is_trend_aligned(current_metrics, direction)
        
        # Mecha contra tendencia
        against_wick = self._has_against_wick(current_metrics, direction)
        
        # 📌 ESTADO FINAL
        state = self._determine_state(momentum_score, absorption_score)
        
        return MomentumEvaluation(
            momentum_score=momentum_score,
            absorption_score=absorption_score,
            state=state,
            impulse_strength=impulse_strength,
            expansion_score=expansion_score,
            wick_absorption=wick_absorption,
            volume_signal=volume_signal,
            trend_aligned=trend_aligned,
            against_wick=against_wick
        )
    
    def _score_impulse_strength(self, metrics: CandleMetrics) -> float:
        """
        Score: 0-50
        +40 si BodyRatio > 0.7 (vela muy impulsiva)
        +30 si BodyRatio > 0.6 (vela impulsiva)
        +15 si BodyRatio 0.4-0.6 (neutra)
        +0 si BodyRatio < 0.4 (indecisión)
        """
        if metrics.body_ratio > 0.7:
            return 40.0
        elif metrics.body_ratio > 0.6:
            # 0.6-0.7 → 30-40
            return 30.0 + (metrics.body_ratio - 0.6) * 100
        elif metrics.body_ratio > 0.4:
            # Interpolación lineal 0.4-0.6 → 5-30
            return 5.0 + (metrics.body_ratio - 0.4) * 125
        else:
            # Interpolación lineal 0.0-0.4 → 0-5
            return metrics.body_ratio * 12.5
    
    def _score_expansion(self, current: CandleMetrics, previous: CandleMetrics) -> float:
        """
        Score: -20 a +30
        +30 si RangeRatio > 1.2 (expansión fuerte)
        +20 si RangeRatio > 1.1 (expansión)
        +0 si RangeRatio ≈ 1.0 (neutral)
        -20 si RangeRatio < 0.8 (contracción)
        """
        if previous.range_size < 1e-8:
            return 0.0
        
        range_ratio = current.range_size / previous.range_size
        
        if range_ratio > 1.2:
            # Expansión fuerte
            return 30.0
        elif range_ratio > 1.1:
            # Expansión moderada (1.1-1.2 → 20-30)
            return 20.0 + (range_ratio - 1.1) * 100
        elif range_ratio > 0.8:
            # Neutral (0.8-1.1 → -10 a +20)
            return (range_ratio - 0.8) * 100 - 10
        else:
            # Contracción fuerte
            return -20.0
    
    def _score_wick_absorption(self, metrics: CandleMetrics, direction: str) -> float:
        """
        Score: 0-55
        +30 si WickRatio > 0.5
        +25 si mecha contra tendencia es dominante
        """
        score = 0.0
        
        # Base: wick ratio alto
        if metrics.wick_ratio > 0.5:
            score += 30.0
        elif metrics.wick_ratio > 0.3:
            # Interpolación 0.3-0.5 → 10-30
            score += 10.0 + (metrics.wick_ratio - 0.3) * 100
        
        # Penalización: mecha contra tendencia
        if direction == "long":
            # En long, upper wick es contra-tendencia
            if metrics.upper_wick > metrics.lower_wick * 1.5:
                score += 25.0
        else:
            # En short, lower wick es contra-tendencia
            if metrics.lower_wick > metrics.upper_wick * 1.5:
                score += 25.0
        
        return score
    
    def _score_volume(self, metrics: CandleMetrics) -> float:
        """
        Score: 0-20
        +20 si volumen alto + cuerpo chico (absorción institucional)
        +0 si volumen bajo
        """
        # Volumen alto + cuerpo chico = absorción
        if metrics.volume_ratio > 1.5 and metrics.body_ratio < 0.4:
            return 20.0
        elif metrics.volume_ratio > 1.2 and metrics.body_ratio < 0.5:
            return 10.0
        else:
            return 0.0
    
    def _is_trend_aligned(self, metrics: CandleMetrics, direction: str) -> bool:
        """Cierre cerca del extremo favorable"""
        if direction == "long":
            return metrics.close_position > 0.7
        else:
            return metrics.close_position < 0.3
    
    def _has_against_wick(self, metrics: CandleMetrics, direction: str) -> bool:
        """Mecha significativa contra tendencia"""
        if direction == "long":
            return metrics.upper_wick > metrics.lower_wick * 1.5
        else:
            return metrics.lower_wick > metrics.upper_wick * 1.5
    
    def _determine_state(self, momentum_score: float, absorption_score: float) -> MomentumState:
        """
        Lógica final:
        - STRONG: momentum >= 70 AND absorption < 40
        - ABSORBED: momentum < 40 OR absorption > 60
        - WEAKENING: todo lo demás
        """
        if momentum_score >= 70 and absorption_score < 40:
            return MomentumState.STRONG
        elif momentum_score < 40 or absorption_score > 60:
            return MomentumState.ABSORBED
        else:
            return MomentumState.WEAKENING
