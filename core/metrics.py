"""
Sistema de métricas para trading system
Tracking de performance, órdenes, fills, PnL, win rate, etc.
"""

import time
from dataclasses import dataclass, field, asdict
from typing import Dict, List, Optional
from datetime import datetime, timedelta
from collections import defaultdict
from enum import Enum


class MetricType(Enum):
    """Tipos de métricas"""
    COUNTER = "counter"      # Valor acumulativo (ej: total_orders)
    GAUGE = "gauge"          # Valor instantáneo (ej: open_positions)
    HISTOGRAM = "histogram"  # Distribución (ej: fill_times)
    TIMER = "timer"          # Duración (ej: order_latency)


@dataclass
class OrderMetrics:
    """Métricas de órdenes"""
    total_orders: int = 0
    submitted_orders: int = 0
    filled_orders: int = 0
    cancelled_orders: int = 0
    rejected_orders: int = 0
    
    limit_orders: int = 0
    market_orders: int = 0
    
    buy_orders: int = 0
    sell_orders: int = 0
    
    # Timing
    avg_fill_time_ms: float = 0.0
    min_fill_time_ms: float = float('inf')
    max_fill_time_ms: float = 0.0
    
    # Tracking para cálculos
    _fill_times: List[float] = field(default_factory=list, repr=False)
    
    def record_order_placed(self, order_type: str, side: str):
        """Registrar orden colocada"""
        self.total_orders += 1
        self.submitted_orders += 1
        
        if order_type.upper() == "LIMIT":
            self.limit_orders += 1
        elif order_type.upper() == "MARKET":
            self.market_orders += 1
        
        if side.upper() == "BUY":
            self.buy_orders += 1
        elif side.upper() == "SELL":
            self.sell_orders += 1
    
    def record_order_filled(self, fill_time_ms: float):
        """Registrar orden ejecutada"""
        self.filled_orders += 1
        self._fill_times.append(fill_time_ms)
        
        # Update timing stats
        if fill_time_ms < self.min_fill_time_ms:
            self.min_fill_time_ms = fill_time_ms
        if fill_time_ms > self.max_fill_time_ms:
            self.max_fill_time_ms = fill_time_ms
        
        # Recalcular promedio
        self.avg_fill_time_ms = sum(self._fill_times) / len(self._fill_times)
    
    def record_order_cancelled(self):
        """Registrar orden cancelada"""
        self.cancelled_orders += 1
    
    def record_order_rejected(self):
        """Registrar orden rechazada"""
        self.rejected_orders += 1
    
    @property
    def fill_rate(self) -> float:
        """Tasa de ejecución (filled / total)"""
        if self.total_orders == 0:
            return 0.0
        return self.filled_orders / self.total_orders
    
    @property
    def cancel_rate(self) -> float:
        """Tasa de cancelación"""
        if self.total_orders == 0:
            return 0.0
        return self.cancelled_orders / self.total_orders


@dataclass
class TradeMetrics:
    """Métricas de trades (positions cerradas)"""
    total_trades: int = 0
    winning_trades: int = 0
    losing_trades: int = 0
    breakeven_trades: int = 0
    
    total_pnl: float = 0.0
    total_fees: float = 0.0
    net_pnl: float = 0.0
    
    avg_win: float = 0.0
    avg_loss: float = 0.0
    largest_win: float = 0.0
    largest_loss: float = 0.0
    
    avg_trade_duration_sec: float = 0.0
    
    # Tracking para cálculos
    _wins: List[float] = field(default_factory=list, repr=False)
    _losses: List[float] = field(default_factory=list, repr=False)
    _durations: List[float] = field(default_factory=list, repr=False)
    
    def record_trade(
        self,
        pnl: float,
        fees: float,
        duration_sec: float
    ):
        """Registrar trade cerrado"""
        self.total_trades += 1
        self.total_pnl += pnl
        self.total_fees += fees
        self.net_pnl = self.total_pnl - self.total_fees
        
        # Clasificar trade
        if pnl > 0:
            self.winning_trades += 1
            self._wins.append(pnl)
            if pnl > self.largest_win:
                self.largest_win = pnl
        elif pnl < 0:
            self.losing_trades += 1
            self._losses.append(abs(pnl))
            if abs(pnl) > abs(self.largest_loss):
                self.largest_loss = pnl
        else:
            self.breakeven_trades += 1
        
        # Duration
        self._durations.append(duration_sec)
        
        # Recalcular promedios
        if self._wins:
            self.avg_win = sum(self._wins) / len(self._wins)
        if self._losses:
            self.avg_loss = sum(self._losses) / len(self._losses)
        if self._durations:
            self.avg_trade_duration_sec = sum(self._durations) / len(self._durations)
    
    @property
    def win_rate(self) -> float:
        """Win rate (%)"""
        if self.total_trades == 0:
            return 0.0
        return (self.winning_trades / self.total_trades) * 100
    
    @property
    def profit_factor(self) -> float:
        """Profit factor (gross profit / gross loss)"""
        total_wins = sum(self._wins) if self._wins else 0
        total_losses = sum(self._losses) if self._losses else 0
        
        if total_losses == 0:
            return float('inf') if total_wins > 0 else 0.0
        
        return total_wins / total_losses
    
    @property
    def avg_rrr(self) -> float:
        """Average Risk/Reward Ratio"""
        if self.avg_loss == 0:
            return 0.0
        return self.avg_win / self.avg_loss
    
    @property
    def expectancy(self) -> float:
        """Expectancy por trade"""
        if self.total_trades == 0:
            return 0.0
        
        win_prob = self.winning_trades / self.total_trades
        loss_prob = self.losing_trades / self.total_trades
        
        return (win_prob * self.avg_win) - (loss_prob * self.avg_loss)


@dataclass
class PositionMetrics:
    """Métricas de posiciones activas"""
    open_positions: int = 0
    max_concurrent_positions: int = 0
    
    total_position_value: float = 0.0
    total_unrealized_pnl: float = 0.0
    
    # Por símbolo
    positions_by_symbol: Dict[str, int] = field(default_factory=dict)
    
    def update_position(
        self,
        symbol: str,
        position_value: float,
        unrealized_pnl: float,
        is_open: bool
    ):
        """Actualizar métricas de posición"""
        if is_open:
            if symbol not in self.positions_by_symbol:
                self.positions_by_symbol[symbol] = 1
                self.open_positions += 1
            
            # Update max concurrent
            if self.open_positions > self.max_concurrent_positions:
                self.max_concurrent_positions = self.open_positions
        else:
            if symbol in self.positions_by_symbol:
                del self.positions_by_symbol[symbol]
                self.open_positions -= 1
        
        # Update totals
        self.total_position_value = sum(
            # Simplified: asumir valor promedio
            1000 for _ in self.positions_by_symbol
        )
        
        # Update unrealized
        if is_open:
            self.total_unrealized_pnl += unrealized_pnl


@dataclass
class SystemMetrics:
    """Métricas del sistema"""
    uptime_seconds: float = 0.0
    start_time: datetime = field(default_factory=datetime.utcnow)
    
    api_calls: int = 0
    api_errors: int = 0
    websocket_reconnects: int = 0
    
    state_transitions: int = 0
    errors_count: int = 0
    
    # Performance
    avg_tick_time_ms: float = 0.0
    max_tick_time_ms: float = 0.0
    
    _tick_times: List[float] = field(default_factory=list, repr=False)
    
    def record_api_call(self, success: bool = True):
        """Registrar llamada a API"""
        self.api_calls += 1
        if not success:
            self.api_errors += 1
    
    def record_websocket_reconnect(self):
        """Registrar reconnect de websocket"""
        self.websocket_reconnects += 1
    
    def record_state_transition(self):
        """Registrar transición de estado"""
        self.state_transitions += 1
    
    def record_error(self):
        """Registrar error"""
        self.errors_count += 1
    
    def record_tick_time(self, tick_time_ms: float):
        """Registrar tiempo de tick"""
        self._tick_times.append(tick_time_ms)
        
        if tick_time_ms > self.max_tick_time_ms:
            self.max_tick_time_ms = tick_time_ms
        
        # Mantener últimos 1000 ticks
        if len(self._tick_times) > 1000:
            self._tick_times.pop(0)
        
        # Recalcular promedio
        if self._tick_times:
            self.avg_tick_time_ms = sum(self._tick_times) / len(self._tick_times)
    
    def update_uptime(self):
        """Actualizar uptime"""
        self.uptime_seconds = (datetime.utcnow() - self.start_time).total_seconds()
    
    @property
    def api_success_rate(self) -> float:
        """Tasa de éxito de API calls"""
        if self.api_calls == 0:
            return 100.0
        return ((self.api_calls - self.api_errors) / self.api_calls) * 100
    
    @property
    def uptime_str(self) -> str:
        """Uptime formateado"""
        td = timedelta(seconds=int(self.uptime_seconds))
        days = td.days
        hours, remainder = divmod(td.seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f"{days}d {hours}h {minutes}m {seconds}s"


class MetricsCollector:
    """
    Collector central de métricas
    
    Features:
    - Tracking de orders, trades, positions, system
    - Agregación por símbolo
    - Snapshots periódicos
    - Export a dict/JSON
    
    Usage:
        collector = MetricsCollector()
        collector.record_order_placed("BTCUSD_PERP", "LIMIT", "BUY")
        collector.record_trade_closed("BTCUSD_PERP", pnl=100, fees=2, duration=3600)
        
        # Get snapshot
        snapshot = collector.get_snapshot()
    """
    
    def __init__(self):
    # Métricas globales
        self.orders = OrderMetrics()
        self.trades = TradeMetrics()
        self.positions = PositionMetrics()
        self.system = SystemMetrics()
        
        # Métricas por símbolo
        self.orders_by_symbol: Dict[str, OrderMetrics] = defaultdict(OrderMetrics)
        self.trades_by_symbol: Dict[str, TradeMetrics] = defaultdict(TradeMetrics)
        
        # Timers activos
        self._active_timers: Dict[str, float] = {}
    
    # ========================================================================
    # ORDER TRACKING
    # ========================================================================
    
    def record_order_placed(
        self,
        symbol: str,
        order_type: str,
        side: str
    ):
        """Registrar orden colocada"""
        self.orders.record_order_placed(order_type, side)
        self.orders_by_symbol[symbol].record_order_placed(order_type, side)
    
    def record_order_filled(
        self,
        symbol: str,
        fill_time_ms: float
    ):
        """Registrar orden ejecutada"""
        self.orders.record_order_filled(fill_time_ms)
        self.orders_by_symbol[symbol].record_order_filled(fill_time_ms)
    
    def record_order_cancelled(self, symbol: str):
        """Registrar orden cancelada"""
        self.orders.record_order_cancelled()
        self.orders_by_symbol[symbol].record_order_cancelled()
    
    def record_order_rejected(self, symbol: str):
        """Registrar orden rechazada"""
        self.orders.record_order_rejected()
        self.orders_by_symbol[symbol].record_order_rejected()
    
    # ========================================================================
    # TRADE TRACKING
    # ========================================================================
    
    def record_trade_closed(
        self,
        symbol: str,
        pnl: float,
        fees: float,
        duration_sec: float
    ):
        """Registrar trade cerrado"""
        self.trades.record_trade(pnl, fees, duration_sec)
        self.trades_by_symbol[symbol].record_trade(pnl, fees, duration_sec)
    
    # ========================================================================
    # POSITION TRACKING
    # ========================================================================
    
    def update_position(
        self,
        symbol: str,
        position_value: float,
        unrealized_pnl: float,
        is_open: bool
    ):
        """Actualizar posición"""
        self.positions.update_position(
            symbol,
            position_value,
            unrealized_pnl,
            is_open
        )
    
    # ========================================================================
    # SYSTEM TRACKING
    # ========================================================================
    
    def record_api_call(self, success: bool = True):
        """Registrar API call"""
        self.system.record_api_call(success)
    
    def record_websocket_reconnect(self):
        """Registrar WebSocket reconnect"""
        self.system.record_websocket_reconnect()
    
    def record_state_transition(self):
        """Registrar state transition"""
        self.system.record_state_transition()
    
    def record_error(self):
        """Registrar error"""
        self.system.record_error()
    
    def record_tick_time(self, tick_time_ms: float):
        """Registrar tick time"""
        self.system.record_tick_time(tick_time_ms)
    
    # ========================================================================
    # TIMERS
    # ========================================================================
    
    def start_timer(self, timer_id: str):
        """Iniciar timer"""
        self._active_timers[timer_id] = time.time()
    
    def stop_timer(self, timer_id: str) -> float:
        """
        Detener timer y retornar duración en ms
        
        Returns:
            Duración en milisegundos
        """
        if timer_id not in self._active_timers:
            return 0.0
        
        start_time = self._active_timers.pop(timer_id)
        duration_ms = (time.time() - start_time) * 1000
        return duration_ms
    
    # ========================================================================
    # SNAPSHOT
    # ========================================================================
    
    def get_snapshot(self) -> Dict:
        """
        Obtener snapshot completo de métricas
        
        Returns:
            Dict con todas las métricas
        """
        self.system.update_uptime()
        
        # Helper to convert dataclass to dict, excluding internal fields
        def dataclass_to_dict(obj):
            result = {}
            for field_name, field_value in asdict(obj).items():
                if not field_name.startswith('_'):
                    # Convert datetime to ISO string
                    if isinstance(field_value, datetime):
                        result[field_name] = field_value.isoformat() + "Z"
                    else:
                        result[field_name] = field_value
            return result
        
        return {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "uptime": self.system.uptime_str,
            
            "orders": {
                "global": dataclass_to_dict(self.orders),
                "by_symbol": {
                    symbol: dataclass_to_dict(metrics)
                    for symbol, metrics in self.orders_by_symbol.items()
                }
            },
            
            "trades": {
                "global": dataclass_to_dict(self.trades),
                "by_symbol": {
                    symbol: dataclass_to_dict(metrics)
                    for symbol, metrics in self.trades_by_symbol.items()
                }
            },
            
            "positions": dataclass_to_dict(self.positions),
            
            "system": dataclass_to_dict(self.system)
        }
    
    def reset(self):
        """Reset todas las métricas (útil para tests)"""
        self.__init__()


# ============================================================================
# GLOBAL METRICS INSTANCE
# ============================================================================

_global_metrics: Optional[MetricsCollector] = None


def get_metrics() -> MetricsCollector:
    """Get or create global metrics collector"""
    global _global_metrics
    
    if _global_metrics is None:
        _global_metrics = MetricsCollector()
    
    return _global_metrics


def reset_metrics():
    """Reset global metrics"""
    global _global_metrics
    _global_metrics = None


# ============================================================================
# EJEMPLO DE USO
# ============================================================================

if __name__ == "__main__":
    import json
    
    collector = get_metrics()
    
    # Simular actividad
    print("Simulando actividad de trading...")
    
    # Orders
    for i in range(10):
        collector.record_order_placed("BTCUSD_PERP", "LIMIT", "BUY")
        collector.record_order_filled("BTCUSD_PERP", 50 + i * 5)
    
    for i in range(3):
        collector.record_order_placed("ETHUSD_PERP", "MARKET", "SELL")
        collector.record_order_filled("ETHUSD_PERP", 20 + i * 2)
    
    collector.record_order_placed("BTCUSD_PERP", "LIMIT", "BUY")
    collector.record_order_cancelled("BTCUSD_PERP")
    
    # Trades
    collector.record_trade_closed("BTCUSD_PERP", pnl=150, fees=3, duration_sec=3600)
    collector.record_trade_closed("BTCUSD_PERP", pnl=-50, fees=2, duration_sec=1800)
    collector.record_trade_closed("BTCUSD_PERP", pnl=200, fees=4, duration_sec=7200)
    collector.record_trade_closed("ETHUSD_PERP", pnl=75, fees=1.5, duration_sec=2400)
    
    # System
    for _ in range(100):
        collector.record_api_call(success=True)
    for _ in range(5):
        collector.record_api_call(success=False)
    
    collector.record_websocket_reconnect()
    collector.record_websocket_reconnect()
    
    for _ in range(50):
        collector.record_state_transition()
    
    for i in range(100):
        collector.record_tick_time(10 + i * 0.5)
    
    # Get snapshot
    snapshot = collector.get_snapshot()
    
    print()
    print("=" * 80)
    print("📊 MÉTRICAS SNAPSHOT")
    print("=" * 80)
    print(json.dumps(snapshot, indent=2))
    
    print()
    print("=" * 80)
    print("📈 RESUMEN")
    print("=" * 80)
    print(f"Total Orders: {collector.orders.total_orders}")
    print(f"Fill Rate: {collector.orders.fill_rate * 100:.1f}%")
    print(f"Total Trades: {collector.trades.total_trades}")
    print(f"Win Rate: {collector.trades.win_rate:.1f}%")
    print(f"Profit Factor: {collector.trades.profit_factor:.2f}")
    print(f"Net PnL: ${collector.trades.net_pnl:.2f}")
    print(f"API Success Rate: {collector.system.api_success_rate:.1f}%")
    print(f"Uptime: {collector.system.uptime_str}")
