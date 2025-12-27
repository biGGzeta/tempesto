"""
Multi-Symbol Allocator - Decide DÓNDE poner atención, capital y riesgo

NO decide entradas
Decide QUÉ pares operar y CUÁNTO capital asignar

Principios extraídos de operativa real:
1. No todos los pares se operan
2. Preferencia: movió primero, absorción clara, fills previos
3. Capital NO se divide parejo
4. Objetivo: 1-2 buenos trades, luego pausa
5. Si un par está trabajando bien, no forzar otro
"""
from dataclasses import dataclass
from typing import List


@dataclass
class SymbolContext:
    """
    Contexto de un símbolo para decisión de allocación
    """
    symbol: str

    confidence_score: float         # 0.0 - 1.0
    regime: str                     # NEUTRAL / TRENDING
    volatility: float               # ATR %
    absorption: bool
    momentum_fading: bool

    active_position: bool
    unrealized_pnl_pct: float

    fills_count: int                # Entradas previas


@dataclass
class AllocationResult:
    """
    Resultado de allocación por símbolo
    """
    symbol: str
    capital_pct: float
    priority: int


class MultiSymbolAllocator:
    """
    Decide QUÉ pares operar y CUÁNTO capital asignar.
    
    Replica criterio humano:
    - Ranking por calidad real (no indicadores)
    - Selección limitada (max 2-3 activos)
    - Distribución desigual de capital (45/35/20)
    - Control de sesión (pausa cuando objetivo cumplido)
    """

    def __init__(
        self,
        max_active_symbols: int = 3,
        min_confidence: float = 0.45,
        session_profit_target_pct: float = 1.0,
    ):
        """
        Args:
            max_active_symbols: Máximo de símbolos operados simultáneamente
            min_confidence: Confianza mínima para considerar símbolo
            session_profit_target_pct: % de profit para pausar sesión
        """
        self.max_active_symbols = max_active_symbols
        self.min_confidence = min_confidence
        self.session_profit_target_pct = session_profit_target_pct

    # ---------------- RANKING ----------------

    def rank_symbols(self, symbols: List[SymbolContext]) -> List[SymbolContext]:
        """
        Ranking por calidad real, no por indicadores
        
        Factores:
        - Confidence score (base)
        - Absorption (+15)
        - Momentum fading (+10)
        - Posición activa (+20, ya está trabajando)
        - Fills previos (+3 por fill, max +10)
        
        Replica sesgo real:
        "En SUI tomo mejores decisiones"
        """
        def score(s: SymbolContext) -> float:
            base = s.confidence_score * 100

            if s.absorption:
                base += 15

            if s.momentum_fading:
                base += 10

            if s.active_position:
                base += 20  # Ya está trabajando bien

            if s.fills_count > 0:
                base += min(10, s.fills_count * 3)

            return base

        return sorted(symbols, key=score, reverse=True)

    # ---------------- SELECCIÓN ----------------

    def select_symbols(self, symbols: List[SymbolContext]) -> List[SymbolContext]:
        """
        Selecciona símbolos a operar
        
        Lógica:
        - Rankea todos
        - Toma hasta max_active_symbols
        - Filtra por min_confidence
        
        Si todos están neutrales:
        - NO abrís los 6
        - Abrís 2-3 como máximo
        - El resto espera
        """
        ranked = self.rank_symbols(symbols)

        selected = []
        for s in ranked:
            if len(selected) >= self.max_active_symbols:
                break

            if s.confidence_score < self.min_confidence:
                continue

            selected.append(s)

        return selected

    # ---------------- ALLOCACIÓN DE CAPITAL ----------------

    def compute_capital_allocation(
        self,
        selected: List[SymbolContext]
    ) -> List[AllocationResult]:
        """
        Asignación de capital NO PAREJA
        
        Distribución típica:
        - 1er par: 45%
        - 2do par: 35%
        - 3er par: 20%
        
        Explica por qué:
        - SUI se lleva más
        - Otros pares solo "fills chicos"
        """
        if not selected:
            return []

        allocations = []

        # Distribución desigual (replica operativa real)
        base_weights = [0.45, 0.35, 0.20]

        for i, s in enumerate(selected):
            weight = base_weights[i] if i < len(base_weights) else 0.10

            allocations.append(
                AllocationResult(
                    symbol=s.symbol,
                    capital_pct=weight,
                    priority=i + 1
                )
            )

        return allocations

    # ---------------- CONTROL DE SESIÓN ----------------

    def should_pause_session(
        self,
        session_pnl_pct: float,
        active_positions: int
    ) -> bool:
        """
        ¿Pausar sesión de trading?
        
        Refleja exactamente:
        "Tomo algunos TPs y me retiro en profits"
        
        Pausa si:
        - Objetivo de sesión alcanzado (ej: +1% balance)
        """
        if session_pnl_pct >= self.session_profit_target_pct:
            return True

        # No pausa si todavía hay espacio para más posiciones
        if active_positions >= self.max_active_symbols:
            return False

        return False

    # ---------------- HELPERS ----------------

    def get_allocation_summary(
        self,
        allocations: List[AllocationResult]
    ) -> str:
        """
        Resumen legible de allocación
        """
        if not allocations:
            return "No allocations"

        output = []
        output.append("=" * 80)
        output.append("💰 CAPITAL ALLOCATION")
        output.append("=" * 80)

        for alloc in allocations:
            priority_emoji = ["🥇", "🥈", "🥉"][alloc.priority - 1] if alloc.priority <= 3 else "📍"
            output.append(f"{priority_emoji} {alloc.symbol:6s} → {alloc.capital_pct*100:5.1f}% (Priority {alloc.priority})")

        total_allocated = sum(a.capital_pct for a in allocations)
        output.append("")
        output.append(f"Total allocated: {total_allocated*100:.1f}%")
        output.append("=" * 80)

        return "\n".join(output)

    def explain_ranking(
        self,
        symbols: List[SymbolContext]
    ) -> str:
        """
        Explica el ranking de símbolos
        """
        ranked = self.rank_symbols(symbols)

        output = []
        output.append("=" * 80)
        output.append("📊 SYMBOL RANKING")
        output.append("=" * 80)

        for i, s in enumerate(ranked, 1):
            # Calcular score components
            base = s.confidence_score * 100
            score = base

            components = [f"conf {s.confidence_score:.2f}"]

            if s.absorption:
                score += 15
                components.append("+15 absorption")
            if s.momentum_fading:
                score += 10
                components.append("+10 momentum")
            if s.active_position:
                score += 20
                components.append("+20 active")
            if s.fills_count > 0:
                fills_bonus = min(10, s.fills_count * 3)
                score += fills_bonus
                components.append(f"+{fills_bonus} fills")

            status = "✓" if s.confidence_score >= self.min_confidence else "✗"

            output.append(f"{i}. {status} {s.symbol:6s} | Score: {score:5.1f}")
            output.append(f"   {' | '.join(components)}")
            output.append("")

        output.append("=" * 80)

        return "\n".join(output)
