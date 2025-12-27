"""
Trading Orchestrator - La pieza que convierte todo en un sistema que piensa

Responsabilidad única:
- Decidir CUÁNDO, DÓNDE y CÓMO se ejecuta cada parte del sistema
- NO mezclar lógica de señal, riesgo ni ejecución

Arquitectura:
Market Tick/Candle
    ↓
[SignalEvaluator]
    ↓
[MultiSymbolAllocator]
    ↓
[EntryPlanner]
    ↓
[RiskManager]
    ↓
[PositionManager]
    ↓
[Execution Layer]

El orquestador NO calcula indicadores
El orquestador NO decide TP/SL
→ SOLO coordina
"""
from typing import Dict, List, Optional
from dataclasses import dataclass


@dataclass
class MarketSnapshot:
    """
    Snapshot de mercado para un símbolo
    """
    symbol: str
    price: float
    indicators: Dict
    context: Dict
    position_state: Dict


@dataclass
class OrchestrationResult:
    """
    Resultado de una iteración de orquestación
    """
    symbols_evaluated: int
    symbols_selected: int
    entries_planned: int
    entries_executed: int
    management_actions: int
    session_paused: bool
    pause_reason: Optional[str] = None


class TradingOrchestrator:
    """
    Orquesta TODA la lógica del sistema.
    No tradea, no calcula, no ejecuta.
    Decide QUÉ módulo corre y CUÁNDO.
    
    Replica exactamente el flujo mental del trader:
    observar → elegir → entrar chico → confirmar → escalar → cobrar → rotar
    """

    def __init__(
        self,
        signal_evaluator,
        multi_symbol_allocator,
        entry_planner,
        harvest_manager,
        session_manager,
        position_manager=None,
        risk_manager=None,
        execution_engine=None,
    ):
        """
        Args:
            signal_evaluator: MarketSignalEvaluator para detectar setups
            multi_symbol_allocator: MultiSymbolAllocator para selección de pares
            entry_planner: ScalpEntryPlanner para planificar entradas
            harvest_manager: HarvestManager para gestión de parciales
            session_manager: SessionManager para control de sesión
            position_manager: Gestor de posiciones (opcional)
            risk_manager: Gestor de riesgo (opcional)
            execution_engine: Motor de ejecución (opcional)
        """
        self.signal_evaluator = signal_evaluator
        self.allocator = multi_symbol_allocator
        self.entry_planner = entry_planner
        self.harvest_manager = harvest_manager
        self.session_manager = session_manager
        self.position_manager = position_manager
        self.risk_manager = risk_manager
        self.execution_engine = execution_engine

    # ---------------- CORE ORCHESTRATION ----------------

    def on_market_update(self, market_snapshot: Dict[str, Dict]) -> OrchestrationResult:
        """
        Loop principal - Se llama en cada cierre de vela relevante
        
        Args:
            market_snapshot: Dict con datos de todos los símbolos
                {
                    symbol: {
                        price: float,
                        indicators: {...},
                        context: {...},
                        position_state: {...}
                    }
                }
        
        Returns:
            OrchestrationResult con estadísticas de la iteración
        """
        result = OrchestrationResult(
            symbols_evaluated=0,
            symbols_selected=0,
            entries_planned=0,
            entries_executed=0,
            management_actions=0,
            session_paused=False
        )

        # 1️⃣ Actualizar estado de sesión
        self.session_manager.update(market_snapshot)

        if self.session_manager.should_pause():
            result.session_paused = True
            result.pause_reason = self.session_manager.get_pause_reason()
            return result

        # 2️⃣ Evaluar señales en todos los símbolos
        symbol_contexts = []

        for symbol, data in market_snapshot.items():
            result.symbols_evaluated += 1

            # Evaluar setup
            signal_strength = self._evaluate_signal(symbol, data)

            if signal_strength is None:
                continue

            # Construir contexto para allocator
            symbol_context = self._build_symbol_context(symbol, data, signal_strength)
            symbol_contexts.append(symbol_context)

        # 3️⃣ Seleccionar pares a operar
        selected_symbols = self.allocator.select_symbols(symbol_contexts)

        if not selected_symbols:
            return result

        result.symbols_selected = len(selected_symbols)

        # 4️⃣ Asignar capital
        allocations = self.allocator.compute_capital_allocation(selected_symbols)

        # 5️⃣ Planificar entradas
        for allocation in allocations:
            symbol = allocation.symbol
            data = market_snapshot[symbol]

            # Si ya hay posición activa, evaluar gestión en lugar de entrada
            if self._has_active_position(symbol, data):
                actions = self._evaluate_position_management(symbol, data)
                result.management_actions += len(actions)
                continue

            # Planificar entrada
            entry_plan = self._plan_entry(symbol, data, allocation)

            if entry_plan is None:
                continue

            result.entries_planned += 1

            # 6️⃣ Validar riesgo (si hay risk manager)
            if self.risk_manager:
                if not self._validate_risk(entry_plan):
                    continue

            # 7️⃣ Ejecutar (si hay execution engine)
            if self.execution_engine:
                executed = self._execute_entry(symbol, entry_plan)
                if executed:
                    result.entries_executed += 1
                    self.session_manager.register_trade_opened()

        return result

    # ---------------- PASO 2: EVALUACIÓN DE SEÑALES ----------------

    def _evaluate_signal(self, symbol: str, data: Dict):
        """
        Evalúa si hay señal válida para el símbolo
        
        Returns:
            SignalStrength o None
        """
        # Aquí se llamaría al signal_evaluator.evaluate()
        # Por ahora devolvemos un mock basado en el contexto
        
        if "signal_strength" in data:
            return data["signal_strength"]
        
        return None

    # ---------------- PASO 3: CONSTRUCCIÓN DE CONTEXTO ----------------

    def _build_symbol_context(self, symbol: str, data: Dict, signal_strength):
        """
        Construye SymbolContext para el allocator
        """
        from core import SymbolContext
        
        pos_state = data.get("position_state", {})
        context = data.get("context", {})
        
        return SymbolContext(
            symbol=symbol,
            confidence_score=context.get("confidence_score", 0.5),
            regime=context.get("regime", "NEUTRAL"),
            volatility=context.get("volatility", 1.5),
            absorption=context.get("absorption", False),
            momentum_fading=context.get("momentum_fading", False),
            active_position=pos_state.get("is_open", False),
            unrealized_pnl_pct=pos_state.get("unrealized_pnl_pct", 0.0),
            fills_count=pos_state.get("fills_count", 0)
        )

    # ---------------- PASO 5: PLANIFICACIÓN DE ENTRADAS ----------------

    def _plan_entry(self, symbol: str, data: Dict, allocation):
        """
        Planifica entrada para el símbolo
        
        Returns:
            EntryPlan o None
        """
        # Aquí se llamaría al entry_planner.plan_entries()
        # Devolvemos mock por ahora
        return {
            "symbol": symbol,
            "allocation": allocation,
            "levels": []
        }

    # ---------------- PASO 6: VALIDACIÓN DE RIESGO ----------------

    def _validate_risk(self, entry_plan) -> bool:
        """
        Valida que el plan de entrada cumple con límites de riesgo
        """
        if self.risk_manager:
            return self.risk_manager.can_open_probe(
                risk_usd=entry_plan.get("risk_usd", 0.0)
            )
        return True

    # ---------------- PASO 7: EJECUCIÓN ----------------

    def _execute_entry(self, symbol: str, entry_plan) -> bool:
        """
        Ejecuta el plan de entrada
        """
        if self.execution_engine:
            return self.execution_engine.execute(symbol, entry_plan)
        return False

    # ---------------- GESTIÓN DE POSICIONES ACTIVAS ----------------

    def _has_active_position(self, symbol: str, data: Dict) -> bool:
        """
        Verifica si hay posición activa en el símbolo
        """
        pos_state = data.get("position_state", {})
        return pos_state.get("is_open", False)

    def _evaluate_position_management(self, symbol: str, data: Dict) -> List:
        """
        Evalúa acciones de gestión para posición activa
        
        Returns:
            Lista de acciones (partial, exit, etc)
        """
        actions = []
        
        if not self.harvest_manager:
            return actions
        
        # Construir contexto para harvest manager
        pos_state = data.get("position_state", {})
        context_data = data.get("context", {})
        
        from core import HarvestContext
        
        harvest_ctx = HarvestContext(
            pnl_pct=pos_state.get("unrealized_pnl_pct", 0.0),
            pnl_usd=pos_state.get("unrealized_pnl_usd", 0.0),
            balance_usd=self.session_manager.state.balance,
            position_size=pos_state.get("size", 0.0),
            max_position_size=pos_state.get("max_size", 100.0),
            momentum_fading=context_data.get("momentum_fading", False),
            absorption=context_data.get("absorption", False),
            confidence_score=context_data.get("confidence_score", 0.5),
            risk_paid=pos_state.get("risk_paid", False),
            trend_valid=context_data.get("trend_valid", True)
        )
        
        # Evaluar decisión de harvest
        decision = self.harvest_manager.evaluate(harvest_ctx)
        
        if decision.take_partial:
            actions.append({
                "type": "partial",
                "symbol": symbol,
                "pct": decision.partial_pct,
                "reason": decision.reason
            })
        
        if decision.exit_all:
            actions.append({
                "type": "exit",
                "symbol": symbol,
                "reason": decision.reason
            })
        
        return actions

    # ---------------- HELPERS ----------------

    def get_orchestration_summary(self, result: OrchestrationResult) -> str:
        """
        Resumen legible de la iteración de orquestación
        """
        output = []
        output.append("=" * 80)
        output.append("🎼 ORCHESTRATION CYCLE")
        output.append("=" * 80)
        output.append(f"Symbols evaluated:    {result.symbols_evaluated}")
        output.append(f"Symbols selected:     {result.symbols_selected}")
        output.append(f"Entries planned:      {result.entries_planned}")
        output.append(f"Entries executed:     {result.entries_executed}")
        output.append(f"Management actions:   {result.management_actions}")
        output.append("")
        
        if result.session_paused:
            output.append(f"⏸️  SESSION PAUSED: {result.pause_reason}")
        else:
            output.append("✅ SESSION ACTIVE")
        
        output.append("=" * 80)
        
        return "\n".join(output)
