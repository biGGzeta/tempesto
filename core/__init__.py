"""
Core Trading Logic
Arquitectura determinística separada por responsabilidad
"""
from .market_context import MarketContext
from .signal_engine import SignalEngine
from .position import Position, PositionState
from .risk_manager import CoreRiskManager
from .scale_logic import ScaleLogic
from .trade_cycle import TradeCycle

# Advanced Risk Management
from .risk_limits import RiskLimits
from .position_state import Position as AdvancedPosition, PositionState as AdvancedPositionState
from .advanced_risk_manager import AdvancedRiskManager

# Signal Evaluation & Entry Planning
from .signal_evaluator import SignalEvaluator, SignalContext
from .entry_planner import EntryPlanner, EntryPlan
from .absorption_detector import AbsorptionDetector, AbsorptionSignals

# Market Evaluation & Entry Building (SUI-style)
from .market_evaluator import (
    SignalEvaluator as MarketSignalEvaluator,
    SignalContext as MarketSignalContext,
    SignalStrength,
    MarketRegime,
    Candle
)
from .entry_builder import EntryPlanner as EntryBuilder, EntryOrder

# Trade State Machine
from .trade_state import TradeState, TradeContext, TradeStateMachine

# Harvest Manager
from .harvest_manager import HarvestManager, HarvestContext, HarvestDecision

# Scalp Entry Planner
from .scalp_entry_planner import ScalpEntryPlanner, EntryContext, EntryLevel

# Multi-Symbol Allocator
from .multi_symbol_allocator import MultiSymbolAllocator, SymbolContext, AllocationResult

# Session Manager
from .session_manager import SessionManager, SessionState

# Trading Orchestrator
from .trading_orchestrator import TradingOrchestrator, OrchestrationResult

# Trading State Machine (system-level)
from .trading_state_machine import TradingStateMachine, TradingState, TradingContext

# Momentum & Absorption Evaluator
from .momentum_absorption_evaluator import (
    MomentumAbsorptionEvaluator,
    MomentumState,
    CandleMetrics,
    MomentumEvaluation
)

# Execution Engine
from .execution_engine import (
    ExecutionEngine,
    OrderManager,
    ExecutionMode,
    OrderType,
    OrderSide,
    OrderStatus,
    Order,
    Fill,
    ExecutionResult
)

# Binance Client (REST + WebSocket)
from .binance_client import (
    BinanceClient,
    BinanceConfig,
    BinanceEnvironment,
    BinanceError,
    RateLimiter
)
from .websocket_client import (
    BinanceWebSocketClient,
    StreamSubscription,
    StreamType,
    MarketDataAggregator,
    MarketSnapshot
)

__all__ = [
    'MarketContext',
    'SignalEngine',
    'Position',
    'PositionState',
    'CoreRiskManager',
    'ScaleLogic',
    'TradeCycle',
    # Advanced
    'RiskLimits',
    'AdvancedPosition',
    'AdvancedPositionState',
    'AdvancedRiskManager',
    # Signal & Entry
    'SignalEvaluator',
    'SignalContext',
    'EntryPlanner',
    'EntryPlan',
    'AbsorptionDetector',
    'AbsorptionSignals',
    # Market Evaluation & Entry Building
    'MarketSignalEvaluator',
    'MarketSignalContext',
    'SignalStrength',
    'MarketRegime',
    'Candle',
    'EntryBuilder',
    'EntryOrder',
    # Trade State Machine
    'TradeState',
    'TradeContext',
    'TradeStateMachine',
    # Harvest Manager
    'HarvestManager',
    'HarvestContext',
    'HarvestDecision',
    # Scalp Entry Planner
    'ScalpEntryPlanner',
    'EntryContext',
    'EntryLevel',
    # Multi-Symbol Allocator
    'MultiSymbolAllocator',
    'SymbolContext',
    'AllocationResult',
    # Session Manager
    'SessionManager',
    'SessionState',
    # Trading Orchestrator
    'TradingOrchestrator',
    'OrchestrationResult',
    # Trading State Machine (system-level)
    'TradingStateMachine',
    'TradingState',
    'TradingContext',
    # Momentum & Absorption Evaluator
    'MomentumAbsorptionEvaluator',
    'MomentumState',
    'CandleMetrics',
    'MomentumEvaluation',
    # Execution Engine
    'ExecutionEngine',
    'OrderManager',
    'ExecutionMode',
    'OrderType',
    'OrderSide',
    'OrderStatus',
    'Order',
    'Fill',
    'ExecutionResult',
    # Binance Client
    'BinanceClient',
    'BinanceConfig',
    'BinanceEnvironment',
    'BinanceError',
    'RateLimiter',
    'BinanceWebSocketClient',
    'StreamSubscription',
    'StreamType',
    'MarketDataAggregator',
    'MarketSnapshot'
]
