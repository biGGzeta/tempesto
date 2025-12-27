"""
Harvest Manager - Gestión inteligente de parciales y salidas

NO cierra "por precio"
Cosecha cuando el trade ya pagó el riesgo o el momentum se agota

Filosofía:
- Asegurar ganancias sin matar trades buenos
- Reducir exposición cuando el mercado "ya pagó"
- Re-abrir el loop si el movimiento continúa
- Nunca cerrar todo salvo invalidación
"""
from dataclasses import dataclass


@dataclass
class HarvestContext:
    """
    Contexto necesario para decisiones de cosecha
    (se actualiza vela a vela)
    """
    pnl_pct: float              # PnL % de la posición
    pnl_usd: float              # PnL en USD
    balance_usd: float
    position_size: float
    max_position_size: float

    momentum_fading: bool
    absorption: bool
    confidence_score: float

    risk_paid: bool             # Ya cubrió el riesgo inicial
    trend_valid: bool


@dataclass
class HarvestDecision:
    """
    Decisión de cosecha
    """
    take_partial: bool = False
    partial_pct: float = 0.0
    exit_all: bool = False
    reason: str = ""


class HarvestManager:
    """
    Gestiona parciales y salidas según:
    - Riesgo ya pagado
    - Tamaño de la posición
    - Momentum
    
    Traducción directa de operativa manual:
    - Si ya pagó el riesgo + posición grande + momentum débil → TP parcial
    - TP progresivo si sigue a favor
    - Exit total solo si trend invalidado
    """

    def __init__(
        self,
        min_paid_risk_pct: float = 1.0,
        defensive_confidence: float = 0.45,
        max_partial_pct: float = 0.6,
    ):
        """
        Args:
            min_paid_risk_pct: PnL mínimo % para considerar "riesgo pagado"
            defensive_confidence: Umbral de confianza para TP defensivo
            max_partial_pct: Máximo % de posición a cerrar en un parcial
        """
        self.min_paid_risk_pct = min_paid_risk_pct
        self.defensive_confidence = defensive_confidence
        self.max_partial_pct = max_partial_pct

    # ---------------- CORE ----------------

    def evaluate(self, ctx: HarvestContext) -> HarvestDecision:
        """
        Evalúa si debe tomar parcial, exit total, o mantener
        
        Returns:
            HarvestDecision con la acción recomendada
        """
        # 1️⃣ Exit total solo si perdió sentido
        if not ctx.trend_valid:
            return HarvestDecision(
                exit_all=True,
                reason="Trend invalidated"
            )

        # 2️⃣ TP defensivo: riesgo ya pagado + momentum decay
        if self.should_take_partial(ctx):
            return HarvestDecision(
                take_partial=True,
                partial_pct=self.partial_size(ctx),
                reason=self._get_partial_reason(ctx)
            )

        return HarvestDecision(reason="Hold")

    # ---------------- CONDITIONS ----------------

    def should_take_partial(self, ctx: HarvestContext) -> bool:
        """
        ¿Debe tomar parcial?
        
        Condiciones:
        - Riesgo ya pagado (PnL >= threshold o flag risk_paid)
        - Y alguna de:
          - Posición muy grande (>70% max)
          - Momentum débil
          - Absorción
          - Confianza baja
        """
        paid_enough = (
            ctx.pnl_pct >= self.min_paid_risk_pct
            or ctx.risk_paid
        )

        oversized = ctx.position_size >= ctx.max_position_size * 0.7

        momentum_weak = (
            ctx.momentum_fading
            or ctx.absorption
            or ctx.confidence_score < self.defensive_confidence
        )

        return paid_enough and (oversized or momentum_weak)

    # ---------------- SIZING ----------------

    def partial_size(self, ctx: HarvestContext) -> float:
        """
        Devuelve % de la posición a cerrar
        
        Lógica:
        - Posición muy grande (>90% max) → cosecha más (max_partial_pct)
        - Confianza muy baja → cosecha menos (30%)
        - Default → 25%
        """
        # Posición muy grande → cosecha más
        if ctx.position_size >= ctx.max_position_size * 0.9:
            return self.max_partial_pct

        # Momentum flojo pero no muerto
        if ctx.confidence_score < self.defensive_confidence:
            return 0.3

        return 0.25

    def _get_partial_reason(self, ctx: HarvestContext) -> str:
        """
        Explica por qué se toma el parcial
        """
        reasons = []
        
        if ctx.risk_paid:
            reasons.append("risk paid")
        elif ctx.pnl_pct >= self.min_paid_risk_pct:
            reasons.append(f"pnl {ctx.pnl_pct:.1f}%")
        
        if ctx.position_size >= ctx.max_position_size * 0.9:
            reasons.append("oversized")
        elif ctx.position_size >= ctx.max_position_size * 0.7:
            reasons.append("large position")
        
        if ctx.momentum_fading:
            reasons.append("momentum fading")
        if ctx.absorption:
            reasons.append("absorption")
        if ctx.confidence_score < self.defensive_confidence:
            reasons.append(f"low confidence ({ctx.confidence_score:.2f})")
        
        return " + ".join(reasons)

    # ---------------- HELPERS ----------------

    def calculate_risk_paid_flag(self, pnl_usd: float, balance_usd: float, threshold_pct: float = 1.0) -> bool:
        """
        Helper: ¿El PnL representa >= threshold% del balance?
        
        Ejemplo:
            pnl_usd=6.2, balance=500, threshold=1.0
            → 6.2/500 = 1.24% >= 1.0% → True
        """
        return (pnl_usd / balance_usd * 100) >= threshold_pct

    def explain_decision(self, decision: HarvestDecision) -> str:
        """
        Explica la decisión de forma legible
        """
        if decision.exit_all:
            return f"EXIT TOTAL: {decision.reason}"
        
        if decision.take_partial:
            return f"PARCIAL {decision.partial_pct*100:.0f}%: {decision.reason}"
        
        return f"HOLD: {decision.reason}"
