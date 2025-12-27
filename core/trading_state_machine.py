"""
Trading State Machine - El sistema piensa en estados, no en ifs sueltos

Estados reales de operativa (no inventados):
IDLE → SCANNING → SIGNAL_DETECTED → POSITION_BUILDING → 
POSITION_MANAGING → EXITING → PAUSED

Salto de "script inteligente" → "sistema profesional"
"""
from enum import Enum, auto
from dataclasses import dataclass
from typing import Optional, Dict, Any, List


class TradingState(Enum):
    """
    Estados del ciclo de trading
    
    Replica exactamente cómo operás:
    - Observar sin compromiso (SCANNING)
    - Decidir conscientemente (SIGNAL_DETECTED)
    - Construir gradual (POSITION_BUILDING)
    - Gestionar activo (POSITION_MANAGING)
    - Salir ordenado (EXITING)
    - Parar cuando corresponde (PAUSED)
    """
    IDLE = auto()
    SCANNING = auto()
    SIGNAL_DETECTED = auto()
    POSITION_BUILDING = auto()
    POSITION_MANAGING = auto()
    EXITING = auto()
    PAUSED = auto()


@dataclass
class TradingContext:
    """
    Memoria del sistema - El bot recuerda POR QUÉ está haciendo algo
    
    Esto es CLAVE: no es stateless, mantiene contexto entre ticks
    """
    state: TradingState = TradingState.IDLE
    active_symbol: Optional[str] = None
    signal: Optional[Any] = None
    entry_plan: Optional[Any] = None
    position: Optional[Any] = None
    session_locked: bool = False
    
    def reset_trade(self):
        """
        Reset después de cerrar trade
        Mantiene estado de sesión
        """
        self.active_symbol = None
        self.signal = None
        self.entry_plan = None
        self.position = None


class TradingStateMachine:
    """
    Orquestador basado en estados
    
    NO calcula indicadores
    NO decide TP/SL
    → SOLO coordina módulos según estado actual
    
    Cada estado tiene responsabilidad única
    Cada transición tiene criterio claro
    """

    def __init__(
        self,
        signal_evaluator,
        entry_planner,
        risk_manager,
        position_manager,
        allocator,
        execution_engine,
        session_manager,
    ):
        """
        Args:
            signal_evaluator: Evalúa setups válidos
            entry_planner: Planifica entradas escalonadas
            risk_manager: Valida riesgo
            position_manager: Gestiona posiciones abiertas
            allocator: Selecciona símbolos y asigna capital
            execution_engine: Ejecuta órdenes
            session_manager: Controla sesión (pausa/resume)
        """
        self.ctx = TradingContext()

        self.signal_evaluator = signal_evaluator
        self.entry_planner = entry_planner
        self.risk_manager = risk_manager
        self.position_manager = position_manager
        self.allocator = allocator
        self.execution_engine = execution_engine
        self.session_manager = session_manager

        # Logging de transiciones
        self._state_history = []

    # ---------------- TICK PRINCIPAL ----------------

    def on_market_update(self, snapshot: Dict[str, Any]) -> None:
        """
        Se llama en cada cierre de vela relevante
        
        Args:
            snapshot: {
                symbol: {
                    "indicators": {...},
                    "price": float,
                    "context": {...},
                    "position_state": {...}
                }
            }
        """
        old_state = self.ctx.state

        # Dispatcher basado en estado actual
        if self.ctx.state == TradingState.IDLE:
            self._idle(snapshot)

        elif self.ctx.state == TradingState.SCANNING:
            self._scanning(snapshot)

        elif self.ctx.state == TradingState.SIGNAL_DETECTED:
            self._signal_detected(snapshot)

        elif self.ctx.state == TradingState.POSITION_BUILDING:
            self._position_building(snapshot)

        elif self.ctx.state == TradingState.POSITION_MANAGING:
            self._position_managing(snapshot)

        elif self.ctx.state == TradingState.EXITING:
            self._exiting(snapshot)

        elif self.ctx.state == TradingState.PAUSED:
            self._paused(snapshot)

        # Log transición si hubo cambio
        if old_state != self.ctx.state:
            self._log_transition(old_state, self.ctx.state)

    # ---------------- HANDLERS DE ESTADO ----------------

    def _idle(self, snapshot: Dict) -> None:
        """
        IDLE: Estado inicial, verificar si puede operar
        
        Transiciones:
        - PAUSED: Si sesión debe pausar
        - SCANNING: Si puede continuar
        """
        if self.session_manager.should_pause():
            self.ctx.state = TradingState.PAUSED
            return

        self.ctx.state = TradingState.SCANNING

    def _scanning(self, snapshot: Dict) -> None:
        """
        SCANNING: Leer mercado sin compromiso
        
        NO entra automáticamente
        Evalúa TODOS los símbolos
        Selecciona mejores según allocator
        
        Transiciones:
        - SIGNAL_DETECTED: Si encuentra setup válido
        - SCANNING: Si no hay nada (mantiene)
        """
        signals = []

        for symbol, data in snapshot.items():
            signal = self.signal_evaluator.evaluate(
                symbol=symbol,
                indicators=data.get("indicators", {}),
                context=data.get("context", {})
            )
            if signal:
                signals.append(signal)

        if not signals:
            return  # Seguir escaneando

        selected = self.allocator.select_symbols(signals)

        if not selected:
            return  # Ninguno pasó el filtro

        # Tomar el primer símbolo seleccionado
        self.ctx.signal = selected[0]
        self.ctx.active_symbol = selected[0].symbol
        self.ctx.state = TradingState.SIGNAL_DETECTED

    def _signal_detected(self, snapshot: Dict) -> None:
        """
        SIGNAL_DETECTED: Decisión consciente de entrar
        
        Planifica entradas
        Valida riesgo
        NO ejecuta todavía
        
        Transiciones:
        - POSITION_BUILDING: Si plan válido
        - SCANNING: Si plan rechazado (reset trade)
        """
        data = snapshot.get(self.ctx.active_symbol, {})

        # Planificar entradas
        entry_plan = self.entry_planner.plan(
            signal=self.ctx.signal,
            price=data.get("price"),
            balance=self.session_manager.balance,
            market_context=data.get("context", {})
        )

        if not entry_plan:
            self.ctx.reset_trade()
            self.ctx.state = TradingState.SCANNING
            return

        # Validar riesgo
        risk_plan = self.risk_manager.validate(
            entry_plan=entry_plan,
            balance=self.session_manager.balance
        )

        if not risk_plan.is_valid:
            self.ctx.reset_trade()
            self.ctx.state = TradingState.SCANNING
            return

        self.ctx.entry_plan = risk_plan
        self.ctx.state = TradingState.POSITION_BUILDING

    def _position_building(self, snapshot: Dict) -> None:
        """
        POSITION_BUILDING: Fills + promedio controlado
        
        Ejecuta plan de entradas
        Monitorea fills
        
        Refleja regla:
        "El primer fill no debería doler"
        
        Transiciones:
        - POSITION_MANAGING: Si posición abierta
        - SCANNING: Si cancelado (reset)
        """
        symbol = self.ctx.active_symbol

        # Ejecutar entradas según plan
        self.execution_engine.execute_entries(
            symbol=symbol,
            entry_plan=self.ctx.entry_plan
        )

        # Obtener estado de posición
        position = self.position_manager.get(symbol)

        if position and position.is_open:
            self.ctx.position = position
            self.ctx.state = TradingState.POSITION_MANAGING

    def _position_managing(self, snapshot: Dict) -> None:
        """
        POSITION_MANAGING: TU EDGE REAL
        
        Aquí viven:
        - TP parciales
        - Reducción por pérdida de momentum
        - Trailing
        - Re-entries pequeños
        
        Transiciones:
        - EXITING: Si posición cerrada
        - POSITION_MANAGING: Si mantiene (loop)
        """
        position = self.ctx.position
        data = snapshot.get(position.symbol, {})

        # Evaluar acciones de gestión
        actions = self.position_manager.evaluate(
            position=position,
            price=data.get("price"),
            context=data.get("context", {})
        )

        # Ejecutar acciones
        for action in actions:
            self.execution_engine.execute_action(action)

        # Verificar si posición cerró
        if position.is_closed:
            self.ctx.state = TradingState.EXITING

    def _exiting(self, snapshot: Dict) -> None:
        """
        EXITING: Salida ordenada, reset
        
        Transiciones:
        - PAUSED: Si sesión cumplida
        - SCANNING: Si puede continuar
        """
        self.ctx.reset_trade()

        if self.session_manager.should_pause():
            self.ctx.state = TradingState.PAUSED
        else:
            self.ctx.state = TradingState.SCANNING

    def _paused(self, snapshot: Dict) -> None:
        """
        PAUSED: Disciplina automática
        
        No operar, solo observar
        
        Transiciones:
        - IDLE: Si puede resumir
        - PAUSED: Si mantiene pausa
        """
        if self.session_manager.can_resume():
            self.ctx.state = TradingState.IDLE

    # ---------------- HELPERS ----------------

    def _log_transition(self, old_state: TradingState, new_state: TradingState) -> None:
        """
        Log de transiciones para trazabilidad
        """
        self._state_history.append({
            "from": old_state,
            "to": new_state,
            "symbol": self.ctx.active_symbol
        })

    def get_state_summary(self) -> str:
        """
        Resumen legible del estado actual
        """
        lines = []
        lines.append("=" * 80)
        lines.append("🎛️  TRADING STATE MACHINE")
        lines.append("=" * 80)
        lines.append(f"Current state:   {self.ctx.state.name}")
        lines.append(f"Active symbol:   {self.ctx.active_symbol or 'None'}")
        lines.append(f"Has signal:      {self.ctx.signal is not None}")
        lines.append(f"Has entry plan:  {self.ctx.entry_plan is not None}")
        lines.append(f"Has position:    {self.ctx.position is not None}")
        lines.append(f"Session locked:  {self.ctx.session_locked}")
        lines.append("=" * 80)
        return "\n".join(lines)

    def get_state_history(self) -> List[Dict]:
        """
        Historial de transiciones
        """
        return self._state_history.copy()
