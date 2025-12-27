"""
Sistema de reporting y dashboard
Genera reportes de performance y visualización de métricas
"""

import json
from datetime import datetime, timedelta
from typing import Dict, List, Optional
from dataclasses import asdict

from .metrics import MetricsCollector, get_metrics
from .monitoring import HealthMonitor, PerformanceMonitor, get_health_monitor, get_perf_monitor


class PerformanceReporter:
    """
    Generador de reportes de performance
    
    Features:
    - Reportes diarios/semanales/mensuales
    - Métricas de trading
    - Health status
    - Performance stats
    """
    
    def __init__(
        self,
        metrics: Optional[MetricsCollector] = None,
        health_monitor: Optional[HealthMonitor] = None,
        perf_monitor: Optional[PerformanceMonitor] = None
    ):
        """
        Initialize reporter
        
        Args:
            metrics: MetricsCollector instance
            health_monitor: HealthMonitor instance
            perf_monitor: PerformanceMonitor instance
        """
        self.metrics = metrics or get_metrics()
        self.health_monitor = health_monitor or get_health_monitor()
        self.perf_monitor = perf_monitor or get_perf_monitor()
    
    def generate_summary_report(self) -> str:
        """
        Generar reporte resumen de texto
        
        Returns:
            String formateado con reporte
        """
        snapshot = self.metrics.get_snapshot()
        health = self.health_monitor.get_system_health()
        
        lines = []
        lines.append("=" * 80)
        lines.append("📊 TRADING SYSTEM REPORT")
        lines.append("=" * 80)
        lines.append(f"Generated: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S UTC')}")
        lines.append(f"Uptime: {snapshot['uptime']}")
        lines.append("")
        
        # System Health
        lines.append("🏥 SYSTEM HEALTH")
        lines.append("-" * 80)
        status_emoji = {
            "healthy": "✅",
            "degraded": "⚠️",
            "unhealthy": "❌",
            "unknown": "❓"
        }
        emoji = status_emoji.get(health['status'], "❓")
        lines.append(f"Status: {emoji} {health['status'].upper()}")
        lines.append(f"Total Checks: {health['total_checks']}")
        lines.append(f"Success Rate: {health['success_rate']:.1f}%")
        lines.append("")
        
        # Orders
        orders = snapshot['orders']['global']
        lines.append("📦 ORDERS")
        lines.append("-" * 80)
        lines.append(f"Total Orders: {orders['total_orders']}")
        lines.append(f"  ├─ Filled: {orders['filled_orders']} ({orders['filled_orders']/orders['total_orders']*100 if orders['total_orders'] > 0 else 0:.1f}%)")
        lines.append(f"  ├─ Cancelled: {orders['cancelled_orders']}")
        lines.append(f"  └─ Rejected: {orders['rejected_orders']}")
        lines.append(f"Order Types:")
        lines.append(f"  ├─ LIMIT: {orders['limit_orders']}")
        lines.append(f"  └─ MARKET: {orders['market_orders']}")
        lines.append(f"Order Sides:")
        lines.append(f"  ├─ BUY: {orders['buy_orders']}")
        lines.append(f"  └─ SELL: {orders['sell_orders']}")
        
        if orders['filled_orders'] > 0:
            lines.append(f"Avg Fill Time: {orders['avg_fill_time_ms']:.1f}ms")
        lines.append("")
        
        # Trades
        trades = snapshot['trades']['global']
        if trades['total_trades'] > 0:
            lines.append("💰 TRADES")
            lines.append("-" * 80)
            lines.append(f"Total Trades: {trades['total_trades']}")
            lines.append(f"  ├─ Winners: {trades['winning_trades']} ({trades['winning_trades']/trades['total_trades']*100:.1f}%)")
            lines.append(f"  ├─ Losers: {trades['losing_trades']} ({trades['losing_trades']/trades['total_trades']*100:.1f}%)")
            lines.append(f"  └─ Breakeven: {trades['breakeven_trades']}")
            lines.append("")
            lines.append(f"PnL:")
            lines.append(f"  ├─ Gross PnL: ${trades['total_pnl']:,.2f}")
            lines.append(f"  ├─ Total Fees: ${trades['total_fees']:,.2f}")
            lines.append(f"  └─ Net PnL: ${trades['net_pnl']:,.2f}")
            lines.append("")
            lines.append(f"Performance:")
            lines.append(f"  ├─ Avg Win: ${trades['avg_win']:,.2f}")
            lines.append(f"  ├─ Avg Loss: ${trades['avg_loss']:,.2f}")
            lines.append(f"  ├─ Largest Win: ${trades['largest_win']:,.2f}")
            lines.append(f"  ├─ Largest Loss: ${trades['largest_loss']:,.2f}")
            lines.append(f"  ├─ Avg Duration: {trades['avg_trade_duration_sec']/60:.1f}m")
            
            # Calcular métricas derivadas
            win_rate = (trades['winning_trades'] / trades['total_trades']) * 100
            profit_factor = (
                sum([trades['avg_win']] * trades['winning_trades']) / 
                sum([trades['avg_loss']] * trades['losing_trades'])
                if trades['losing_trades'] > 0 else float('inf')
            )
            
            lines.append(f"  ├─ Win Rate: {win_rate:.1f}%")
            lines.append(f"  └─ Profit Factor: {profit_factor:.2f}")
            lines.append("")
        
        # Positions
        positions = snapshot['positions']
        lines.append("📈 POSITIONS")
        lines.append("-" * 80)
        lines.append(f"Open Positions: {positions['open_positions']}")
        lines.append(f"Max Concurrent: {positions['max_concurrent_positions']}")
        lines.append(f"Unrealized PnL: ${positions['total_unrealized_pnl']:,.2f}")
        
        if positions['positions_by_symbol']:
            lines.append(f"Active Symbols:")
            for symbol in positions['positions_by_symbol']:
                lines.append(f"  └─ {symbol}")
        lines.append("")
        
        # System Stats
        system = snapshot['system']
        lines.append("⚙️  SYSTEM")
        lines.append("-" * 80)
        lines.append(f"API Calls: {system['api_calls']}")
        lines.append(f"API Errors: {system['api_errors']} ({(system['api_errors']/system['api_calls']*100) if system['api_calls'] > 0 else 0:.1f}%)")
        lines.append(f"WebSocket Reconnects: {system['websocket_reconnects']}")
        lines.append(f"State Transitions: {system['state_transitions']}")
        lines.append(f"Errors: {system['errors_count']}")
        
        if system['avg_tick_time_ms'] > 0:
            lines.append(f"Avg Tick Time: {system['avg_tick_time_ms']:.1f}ms")
            lines.append(f"Max Tick Time: {system['max_tick_time_ms']:.1f}ms")
        lines.append("")
        
        # Performance by operation
        perf_stats = self.perf_monitor.get_all_stats()
        if perf_stats:
            lines.append("⚡ PERFORMANCE")
            lines.append("-" * 80)
            for op, stats in perf_stats.items():
                if stats:
                    lines.append(f"{op}:")
                    lines.append(f"  ├─ Samples: {stats['samples']}")
                    lines.append(f"  ├─ Avg: {stats['avg_ms']:.1f}ms")
                    lines.append(f"  ├─ P95: {stats['p95_ms']:.1f}ms")
                    lines.append(f"  └─ P99: {stats['p99_ms']:.1f}ms")
            lines.append("")
        
        lines.append("=" * 80)
        
        return "\n".join(lines)
    
    def generate_json_report(self) -> Dict:
        """
        Generar reporte en formato JSON
        
        Returns:
            Dict con todas las métricas
        """
        snapshot = self.metrics.get_snapshot()
        health = self.health_monitor.get_system_health()
        perf_stats = self.perf_monitor.get_all_stats()
        
        return {
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "metrics": snapshot,
            "health": health,
            "performance": perf_stats
        }
    
    def generate_html_report(self) -> str:
        """
        Generar reporte HTML simple
        
        Returns:
            HTML string
        """
        json_report = self.generate_json_report()
        
        html = """
<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>Trading System Report</title>
    <style>
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            margin: 20px;
            background: #1e1e1e;
            color: #d4d4d4;
        }
        .container {
            max-width: 1200px;
            margin: 0 auto;
            background: #252526;
            padding: 30px;
            border-radius: 8px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.3);
        }
        h1 {
            color: #569cd6;
            border-bottom: 2px solid #569cd6;
            padding-bottom: 10px;
        }
        h2 {
            color: #4ec9b0;
            margin-top: 30px;
            border-left: 4px solid #4ec9b0;
            padding-left: 10px;
        }
        .metric-grid {
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
            gap: 20px;
            margin: 20px 0;
        }
        .metric-card {
            background: #2d2d30;
            padding: 20px;
            border-radius: 8px;
            border-left: 4px solid #569cd6;
        }
        .metric-card.success {
            border-left-color: #4ec9b0;
        }
        .metric-card.warning {
            border-left-color: #ce9178;
        }
        .metric-card.error {
            border-left-color: #f48771;
        }
        .metric-label {
            font-size: 0.9em;
            color: #858585;
            margin-bottom: 5px;
        }
        .metric-value {
            font-size: 2em;
            font-weight: bold;
            color: #d4d4d4;
        }
        .status-badge {
            display: inline-block;
            padding: 5px 15px;
            border-radius: 20px;
            font-weight: bold;
            font-size: 0.9em;
        }
        .status-healthy {
            background: #4ec9b0;
            color: #1e1e1e;
        }
        .status-degraded {
            background: #ce9178;
            color: #1e1e1e;
        }
        .status-unhealthy {
            background: #f48771;
            color: #1e1e1e;
        }
        table {
            width: 100%;
            border-collapse: collapse;
            margin: 20px 0;
        }
        th {
            background: #2d2d30;
            padding: 12px;
            text-align: left;
            color: #569cd6;
            border-bottom: 2px solid #569cd6;
        }
        td {
            padding: 10px 12px;
            border-bottom: 1px solid #3e3e42;
        }
        tr:hover {
            background: #2d2d30;
        }
        .timestamp {
            color: #858585;
            font-size: 0.9em;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>📊 Trading System Report</h1>
        <p class="timestamp">Generated: {timestamp}</p>
        
        <h2>System Health</h2>
        <span class="status-badge status-{health_class}">{health_status}</span>
        
        <div class="metric-grid">
            <div class="metric-card">
                <div class="metric-label">Total Orders</div>
                <div class="metric-value">{total_orders}</div>
            </div>
            <div class="metric-card success">
                <div class="metric-label">Filled Orders</div>
                <div class="metric-value">{filled_orders}</div>
            </div>
            <div class="metric-card">
                <div class="metric-label">Total Trades</div>
                <div class="metric-value">{total_trades}</div>
            </div>
            <div class="metric-card {pnl_class}">
                <div class="metric-label">Net PnL</div>
                <div class="metric-value">${net_pnl}</div>
            </div>
        </div>
        
        <h2>Trading Performance</h2>
        <table>
            <tr>
                <th>Metric</th>
                <th>Value</th>
            </tr>
            <tr>
                <td>Win Rate</td>
                <td>{win_rate}%</td>
            </tr>
            <tr>
                <td>Average Win</td>
                <td>${avg_win}</td>
            </tr>
            <tr>
                <td>Average Loss</td>
                <td>${avg_loss}</td>
            </tr>
            <tr>
                <td>Largest Win</td>
                <td>${largest_win}</td>
            </tr>
            <tr>
                <td>Largest Loss</td>
                <td>${largest_loss}</td>
            </tr>
        </table>
        
        <h2>System Statistics</h2>
        <table>
            <tr>
                <th>Metric</th>
                <th>Value</th>
            </tr>
            <tr>
                <td>Uptime</td>
                <td>{uptime}</td>
            </tr>
            <tr>
                <td>API Calls</td>
                <td>{api_calls}</td>
            </tr>
            <tr>
                <td>API Success Rate</td>
                <td>{api_success_rate}%</td>
            </tr>
            <tr>
                <td>WebSocket Reconnects</td>
                <td>{ws_reconnects}</td>
            </tr>
        </table>
    </div>
</body>
</html>
"""
        
        # Extract data
        metrics = json_report['metrics']
        health = json_report['health']
        
        orders = metrics['orders']['global']
        trades = metrics['trades']['global']
        system = metrics['system']
        
        # Format values
        health_status = health['status'].upper()
        health_class = health['status']
        
        total_orders = orders['total_orders']
        filled_orders = orders['filled_orders']
        total_trades = trades['total_trades']
        net_pnl = f"{trades['net_pnl']:,.2f}"
        pnl_class = "success" if trades['net_pnl'] >= 0 else "error"
        
        win_rate = f"{(trades['winning_trades']/trades['total_trades']*100) if trades['total_trades'] > 0 else 0:.1f}"
        avg_win = f"{trades['avg_win']:,.2f}"
        avg_loss = f"{trades['avg_loss']:,.2f}"
        largest_win = f"{trades['largest_win']:,.2f}"
        largest_loss = f"{trades['largest_loss']:,.2f}"
        
        uptime = metrics['uptime']
        api_calls = system['api_calls']
        api_success_rate = f"{((system['api_calls']-system['api_errors'])/system['api_calls']*100) if system['api_calls'] > 0 else 100:.1f}"
        ws_reconnects = system['websocket_reconnects']
        
        timestamp = json_report['generated_at']
        
        # Fill template
        html = html.format(
            timestamp=timestamp,
            health_status=health_status,
            health_class=health_class,
            total_orders=total_orders,
            filled_orders=filled_orders,
            total_trades=total_trades,
            net_pnl=net_pnl,
            pnl_class=pnl_class,
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            largest_win=largest_win,
            largest_loss=largest_loss,
            uptime=uptime,
            api_calls=api_calls,
            api_success_rate=api_success_rate,
            ws_reconnects=ws_reconnects
        )
        
        return html
    
    def save_report(
        self,
        format: str = "txt",
        filename: Optional[str] = None
    ) -> str:
        """
        Guardar reporte a archivo
        
        Args:
            format: "txt", "json", o "html"
            filename: Nombre de archivo (auto-generado si None)
        
        Returns:
            Path del archivo generado
        """
        if filename is None:
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"report_{timestamp}.{format}"
        
        if format == "txt":
            content = self.generate_summary_report()
        elif format == "json":
            content = json.dumps(self.generate_json_report(), indent=2)
        elif format == "html":
            content = self.generate_html_report()
        else:
            raise ValueError(f"Unknown format: {format}")
        
        with open(filename, "w", encoding="utf-8") as f:
            f.write(content)
        
        return filename


# ============================================================================
# GLOBAL REPORTER
# ============================================================================

_global_reporter: Optional[PerformanceReporter] = None


def get_reporter(**kwargs) -> PerformanceReporter:
    """Get or create global reporter"""
    global _global_reporter
    
    if _global_reporter is None:
        _global_reporter = PerformanceReporter(**kwargs)
    
    return _global_reporter


def reset_reporter():
    """Reset global reporter"""
    global _global_reporter
    _global_reporter = None


# ============================================================================
# EJEMPLO DE USO
# ============================================================================

if __name__ == "__main__":
    # Simular métricas (usar ejemplo de metrics.py primero)
    from .metrics import get_metrics
    
    metrics = get_metrics()
    
    # Simular actividad
    for i in range(20):
        metrics.record_order_placed("BTCUSD_PERP", "LIMIT", "BUY")
        metrics.record_order_filled("BTCUSD_PERP", 50 + i * 2)
    
    metrics.record_trade_closed("BTCUSD_PERP", pnl=250, fees=5, duration_sec=3600)
    metrics.record_trade_closed("BTCUSD_PERP", pnl=-100, fees=3, duration_sec=1800)
    metrics.record_trade_closed("BTCUSD_PERP", pnl=180, fees=4, duration_sec=5400)
    
    for _ in range(150):
        metrics.record_api_call(success=True)
    
    # Generar reportes
    reporter = get_reporter()
    
    print("Generating reports...")
    
    # Text report
    print(reporter.generate_summary_report())
    
    # Save reports
    txt_file = reporter.save_report("txt")
    json_file = reporter.save_report("json")
    html_file = reporter.save_report("html")
    
    print()
    print("=" * 80)
    print("✅ Reports generated:")
    print(f"  - {txt_file}")
    print(f"  - {json_file}")
    print(f"  - {html_file}")
    print()
    print(f"Open {html_file} in browser to view HTML report")
