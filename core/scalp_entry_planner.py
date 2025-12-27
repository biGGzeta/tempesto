"""
Scalp Entry Planner - El corazón del edge real

NO grid, NO martingala
Promediado inteligente con intención

Filosofía:
- Entrar liviano primero
- Mejorar promedio solo si el precio lo permite
- Spacing y notional según calidad de entrada
- Nunca comprometer riesgo total temprano
"""
from dataclasses import dataclass
from typing import List


@dataclass
class EntryContext:
    """
    Contexto para planificación de entradas
    """
    price: float
    atr: float

    direction: str              # "LONG" | "SHORT"
    confidence_score: float     # 0.0 - 1.0

    momentum_fading: bool
    absorption: bool

    balance_usd: float
    max_exposure_usd: float

    initial_risk_usd: float
    risk_used_usd: float

    nearby_level_distance_pct: float  # Soporte/resistencia relevante


@dataclass
class EntryLevel:
    """
    Nivel de entrada individual
    """
    price: float
    notional_usd: float
    reason: str


class ScalpEntryPlanner:
    """
    Planner de entradas escalonadas SIN grids.
    Cada entrada tiene intención.
    
    Traduce directamente la operativa manual:
    - Primera entrada liviana (15-30% exposición)
    - Spacing dinámico (según calidad + nivel cercano)
    - Distribución anti-martingala
    - Stop de agregado si momentum muere
    """

    def __init__(
        self,
        min_first_entry_pct: float = 0.15,
        max_first_entry_pct: float = 0.30,
        max_levels: int = 4,
    ):
        """
        Args:
            min_first_entry_pct: Mínimo % de exposición en primera entrada
            max_first_entry_pct: Máximo % de exposición en primera entrada
            max_levels: Máximo número de niveles de entrada
        """
        self.min_first_entry_pct = min_first_entry_pct
        self.max_first_entry_pct = max_first_entry_pct
        self.max_levels = max_levels

    # ---------------- CORE ----------------

    def plan_entries(self, ctx: EntryContext) -> List[EntryLevel]:
        """
        Planifica todas las entradas potenciales
        
        Returns:
            Lista de EntryLevel con precios y notionals
        """
        levels = []

        spacing = self.compute_spacing(ctx)
        notionals = self.compute_notional_distribution(ctx)

        for i in range(len(notionals)):
            if not self.should_add(ctx, i):
                break

            price = self.compute_price(ctx, i, spacing)

            levels.append(
                EntryLevel(
                    price=price,
                    notional_usd=notionals[i],
                    reason=self._get_reason(ctx, i, spacing)
                )
            )

        return levels

    # ---------------- SPACING DINÁMICO ----------------

    def compute_spacing(self, ctx: EntryContext) -> float:
        """
        Spacing dinámico basado en:
        - Calidad de la entrada (confidence + absorption)
        - Cercanía de nivel relevante
        
        Replica decisión manual:
        "Si creo que es buena, ajusto el spacing;
         si hay nivel cercano, lo estiro"
        """
        base = ctx.atr * 0.6

        # Entrada MUY buena → spacing ajustado (más órdenes cerca)
        if ctx.confidence_score > 0.7 and ctx.absorption:
            return base * 0.6

        # Nivel cercano importante → estirar spacing (no quedar arriba del nivel)
        if ctx.nearby_level_distance_pct < 0.4:
            return base * 1.3

        # Default
        return base

    # ---------------- DISTRIBUCIÓN DE NOTIONALS ----------------

    def compute_notional_distribution(self, ctx: EntryContext) -> List[float]:
        """
        Distribución ANTI-MARTINGALA
        
        Primera entrada siempre liviana (promediable)
        Nunca quedás atrapado
        """
        max_total = ctx.max_exposure_usd

        # Primera entrada variable según confianza
        first_pct = self.max_first_entry_pct
        if ctx.confidence_score < 0.5:
            first_pct = self.min_first_entry_pct

        notionals = [
            max_total * first_pct,      # 15-30%
            max_total * 0.25,            # 25%
            max_total * 0.20,            # 20%
            max_total * 0.10,            # 10%
        ]

        return notionals[: self.max_levels]

    # ---------------- CUÁNDO NO AGREGAR ----------------

    def should_add(self, ctx: EntryContext, level_index: int) -> bool:
        """
        Decide si debe agregar este nivel
        
        NO agregar si:
        - Riesgo ya consumido
        - Momentum muerto después del primer nivel
        """
        # Riesgo consumido
        if ctx.risk_used_usd >= ctx.initial_risk_usd:
            return False

        # Momentum muerto → no insistir después del primer nivel
        if ctx.momentum_fading and level_index >= 1:
            return False

        return True

    # ---------------- PRECIO POR NIVEL ----------------

    def compute_price(self, ctx: EntryContext, level: int, spacing: float) -> float:
        """
        Calcula precio para el nivel dado
        
        LONG: precio - spacing * level (comprar más abajo)
        SHORT: precio + spacing * level (vender más arriba)
        """
        direction = -1 if ctx.direction == "LONG" else 1
        return ctx.price + direction * spacing * level

    # ---------------- HELPERS ----------------

    def _get_reason(self, ctx: EntryContext, level: int, spacing: float) -> str:
        """
        Explica la razón de esta entrada
        """
        if level == 0:
            return f"Initial entry (conf {ctx.confidence_score:.2f})"
        
        reasons = [f"Level {level + 1}"]
        
        if ctx.absorption:
            reasons.append("absorption")
        if ctx.confidence_score > 0.7:
            reasons.append("high conf")
        if ctx.nearby_level_distance_pct < 0.4:
            reasons.append("near level")
        
        reasons.append(f"spacing ${spacing:.2f}")
        
        return " | ".join(reasons)

    def format_plan(self, levels: List[EntryLevel], ctx: EntryContext) -> str:
        """
        Formatea el plan de entradas de forma legible
        """
        if not levels:
            return "No entries planned"
        
        output = []
        output.append("=" * 80)
        output.append(f"📋 ENTRY PLAN ({ctx.direction})")
        output.append("=" * 80)
        output.append(f"Current price:   ${ctx.price:,.4f}")
        output.append(f"Confidence:      {ctx.confidence_score:.2f}")
        output.append(f"Max exposure:    ${ctx.max_exposure_usd:.2f}")
        output.append(f"Risk budget:     ${ctx.initial_risk_usd:.2f}")
        output.append(f"Risk used:       ${ctx.risk_used_usd:.2f}")
        output.append("")
        output.append(f"Planned levels:  {len(levels)}")
        output.append("")
        
        total_notional = 0
        for i, level in enumerate(levels, 1):
            total_notional += level.notional_usd
            distance = abs(level.price - ctx.price) / ctx.price * 100
            direction_sign = "-" if ctx.direction == "LONG" else "+"
            
            output.append(f"Level {i}:")
            output.append(f"  Price:     ${level.price:,.4f} ({direction_sign}{distance:.2f}%)")
            output.append(f"  Notional:  ${level.notional_usd:.2f} ({level.notional_usd/ctx.max_exposure_usd*100:.0f}%)")
            output.append(f"  Reason:    {level.reason}")
            output.append("")
        
        output.append(f"Total notional:  ${total_notional:.2f} ({total_notional/ctx.max_exposure_usd*100:.0f}%)")
        output.append("=" * 80)
        
        return "\n".join(output)
