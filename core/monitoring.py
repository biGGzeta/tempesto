"""
Sistema de monitoring y health checks
Monitorea estado del sistema, conexiones, performance
"""

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable
from datetime import datetime, timedelta
from enum import Enum
from threading import Thread, Lock


class HealthStatus(Enum):
    """Estados de salud"""
    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


class ComponentType(Enum):
    """Tipos de componentes"""
    API = "api"
    WEBSOCKET = "websocket"
    DATABASE = "database"
    EXECUTION = "execution"
    FSM = "fsm"
    RISK = "risk"
    CUSTOM = "custom"


@dataclass
class HealthCheck:
    """
    Definición de health check
    
    Attributes:
        name: Nombre del check
        component_type: Tipo de componente
        check_fn: Función que retorna (bool, str) - (is_healthy, message)
        interval_sec: Intervalo entre checks
        timeout_sec: Timeout del check
        critical: Si es crítico (afecta status global)
    """
    name: str
    component_type: ComponentType
    check_fn: Callable[[], tuple[bool, str]]
    interval_sec: float = 30.0
    timeout_sec: float = 5.0
    critical: bool = True
    
    # Estado interno
    last_check_time: Optional[datetime] = None
    last_status: HealthStatus = HealthStatus.UNKNOWN
    last_message: str = ""
    consecutive_failures: int = 0


@dataclass
class ComponentHealth:
    """Estado de salud de un componente"""
    component_type: ComponentType
    status: HealthStatus
    message: str
    last_check: datetime
    checks_passed: int = 0
    checks_failed: int = 0
    uptime_pct: float = 100.0


class HealthMonitor:
    """
    Monitor de salud del sistema
    
    Features:
    - Health checks periódicos
    - Alertas en degradación
    - Tracking de uptime
    - Component-level y system-level status
    
    Usage:
        monitor = HealthMonitor()
        
        # Registrar checks
        monitor.register_check(
            "binance_api",
            ComponentType.API,
            lambda: check_binance_connection(),
            interval_sec=30,
            critical=True
        )
        
        # Start monitoring
        monitor.start()
        
        # Get status
        status = monitor.get_system_health()
    """
    
    def __init__(
        self,
        failure_threshold: int = 3,
        alert_callback: Optional[Callable[[str, str], None]] = None
    ):
        """
        Initialize health monitor
        
        Args:
            failure_threshold: Fallos consecutivos antes de marcar unhealthy
            alert_callback: Callback para alertas (component_name, message)
        """
        self.failure_threshold = failure_threshold
        self.alert_callback = alert_callback
        
        # Checks registrados
        self.checks: Dict[str, HealthCheck] = {}
        
        # Estado de componentes
        self.component_health: Dict[str, ComponentHealth] = {}
        
        # Monitoring thread
        self._monitor_thread: Optional[Thread] = None
        self._running = False
        self._lock = Lock()
        
        # Stats
        self.start_time = datetime.utcnow()
        self.total_checks = 0
        self.total_failures = 0
    
    def register_check(
        self,
        name: str,
        component_type: ComponentType,
        check_fn: Callable[[], tuple[bool, str]],
        interval_sec: float = 30.0,
        timeout_sec: float = 5.0,
        critical: bool = True
    ):
        """
        Registrar health check
        
        Args:
            name: Nombre único del check
            component_type: Tipo de componente
            check_fn: Función que retorna (is_healthy, message)
            interval_sec: Intervalo entre checks
            timeout_sec: Timeout del check
            critical: Si es crítico
        """
        with self._lock:
            self.checks[name] = HealthCheck(
                name=name,
                component_type=component_type,
                check_fn=check_fn,
                interval_sec=interval_sec,
                timeout_sec=timeout_sec,
                critical=critical
            )
            
            # Inicializar component health
            if name not in self.component_health:
                self.component_health[name] = ComponentHealth(
                    component_type=component_type,
                    status=HealthStatus.UNKNOWN,
                    message="Not checked yet",
                    last_check=datetime.utcnow()
                )
    
    def unregister_check(self, name: str):
        """Remover health check"""
        with self._lock:
            if name in self.checks:
                del self.checks[name]
            if name in self.component_health:
                del self.component_health[name]
    
    def start(self):
        """Iniciar monitoring"""
        if self._running:
            return
        
        self._running = True
        self._monitor_thread = Thread(target=self._monitor_loop, daemon=True)
        self._monitor_thread.start()
    
    def stop(self):
        """Detener monitoring"""
        self._running = False
        if self._monitor_thread:
            self._monitor_thread.join(timeout=5.0)
    
    def _monitor_loop(self):
        """Loop principal de monitoring"""
        while self._running:
            try:
                self._run_checks()
                time.sleep(1)  # Check cada segundo si hay checks pendientes
            except Exception as e:
                print(f"Error in monitoring loop: {e}")
    
    def _run_checks(self):
        """Ejecutar checks pendientes"""
        now = datetime.utcnow()
        
        with self._lock:
            checks_to_run = []
            
            for name, check in self.checks.items():
                # Determinar si es momento de ejecutar
                if check.last_check_time is None:
                    checks_to_run.append((name, check))
                else:
                    elapsed = (now - check.last_check_time).total_seconds()
                    if elapsed >= check.interval_sec:
                        checks_to_run.append((name, check))
        
        # Ejecutar checks (fuera del lock)
        for name, check in checks_to_run:
            self._execute_check(name, check)
    
    def _execute_check(self, name: str, check: HealthCheck):
        """Ejecutar un health check"""
        self.total_checks += 1
        
        try:
            # TODO: Implementar timeout real con threading
            is_healthy, message = check.check_fn()
            
            with self._lock:
                check.last_check_time = datetime.utcnow()
                
                if is_healthy:
                    check.last_status = HealthStatus.HEALTHY
                    check.last_message = message
                    check.consecutive_failures = 0
                    
                    # Update component health
                    if name in self.component_health:
                        comp = self.component_health[name]
                        comp.status = HealthStatus.HEALTHY
                        comp.message = message
                        comp.last_check = check.last_check_time
                        comp.checks_passed += 1
                        
                        # Recalcular uptime
                        total = comp.checks_passed + comp.checks_failed
                        comp.uptime_pct = (comp.checks_passed / total) * 100 if total > 0 else 100
                else:
                    check.consecutive_failures += 1
                    self.total_failures += 1
                    
                    # Determinar severidad
                    if check.consecutive_failures >= self.failure_threshold:
                        check.last_status = HealthStatus.UNHEALTHY
                    else:
                        check.last_status = HealthStatus.DEGRADED
                    
                    check.last_message = message
                    
                    # Update component health
                    if name in self.component_health:
                        comp = self.component_health[name]
                        comp.status = check.last_status
                        comp.message = message
                        comp.last_check = check.last_check_time
                        comp.checks_failed += 1
                        
                        # Recalcular uptime
                        total = comp.checks_passed + comp.checks_failed
                        comp.uptime_pct = (comp.checks_passed / total) * 100 if total > 0 else 100
                    
                    # Alertar
                    if self.alert_callback and check.last_status == HealthStatus.UNHEALTHY:
                        self.alert_callback(name, message)
        
        except Exception as e:
            with self._lock:
                check.last_check_time = datetime.utcnow()
                check.last_status = HealthStatus.UNHEALTHY
                check.last_message = f"Check failed: {str(e)}"
                check.consecutive_failures += 1
                self.total_failures += 1
                
                if name in self.component_health:
                    comp = self.component_health[name]
                    comp.status = HealthStatus.UNHEALTHY
                    comp.message = check.last_message
                    comp.last_check = check.last_check_time
                    comp.checks_failed += 1
    
    def get_system_health(self) -> Dict:
        """
        Obtener estado de salud del sistema
        
        Returns:
            Dict con status global y por componente
        """
        with self._lock:
            # Determinar status global
            critical_unhealthy = any(
                check.critical and check.last_status == HealthStatus.UNHEALTHY
                for check in self.checks.values()
            )
            
            critical_degraded = any(
                check.critical and check.last_status == HealthStatus.DEGRADED
                for check in self.checks.values()
            )
            
            if critical_unhealthy:
                global_status = HealthStatus.UNHEALTHY
            elif critical_degraded:
                global_status = HealthStatus.DEGRADED
            else:
                global_status = HealthStatus.HEALTHY
            
            # Calcular uptime
            uptime_sec = (datetime.utcnow() - self.start_time).total_seconds()
            
            return {
                "status": global_status.value,
                "timestamp": datetime.utcnow().isoformat() + "Z",
                "uptime_seconds": uptime_sec,
                "total_checks": self.total_checks,
                "total_failures": self.total_failures,
                "success_rate": (
                    ((self.total_checks - self.total_failures) / self.total_checks * 100)
                    if self.total_checks > 0 else 100.0
                ),
                "components": {
                    name: {
                        "type": comp.component_type.value,
                        "status": comp.status.value,
                        "message": comp.message,
                        "last_check": comp.last_check.isoformat() + "Z" if comp.last_check else None,
                        "checks_passed": comp.checks_passed,
                        "checks_failed": comp.checks_failed,
                        "uptime_pct": comp.uptime_pct
                    }
                    for name, comp in self.component_health.items()
                }
            }
    
    def get_component_health(self, name: str) -> Optional[Dict]:
        """Obtener salud de un componente específico"""
        with self._lock:
            if name not in self.component_health:
                return None
            
            comp = self.component_health[name]
            return {
                "type": comp.component_type.value,
                "status": comp.status.value,
                "message": comp.message,
                "last_check": comp.last_check.isoformat() + "Z",
                "checks_passed": comp.checks_passed,
                "checks_failed": comp.checks_failed,
                "uptime_pct": comp.uptime_pct
            }
    
    def is_healthy(self) -> bool:
        """Check si el sistema está healthy"""
        status = self.get_system_health()
        return status["status"] == HealthStatus.HEALTHY.value


class PerformanceMonitor:
    """
    Monitor de performance del sistema
    
    Tracking de:
    - Latencia de operaciones
    - Throughput
    - Resource usage
    """
    
    def __init__(self, window_size: int = 1000):
        """
        Initialize performance monitor
        
        Args:
            window_size: Ventana de samples para métricas
        """
        self.window_size = window_size
        
        # Métricas
        self.latencies: Dict[str, List[float]] = {}
        self.throughput: Dict[str, int] = {}
        
        self._lock = Lock()
    
    def record_latency(self, operation: str, latency_ms: float):
        """Registrar latencia de operación"""
        with self._lock:
            if operation not in self.latencies:
                self.latencies[operation] = []
            
            self.latencies[operation].append(latency_ms)
            
            # Mantener window
            if len(self.latencies[operation]) > self.window_size:
                self.latencies[operation].pop(0)
    
    def record_throughput(self, operation: str):
        """Registrar throughput"""
        with self._lock:
            if operation not in self.throughput:
                self.throughput[operation] = 0
            
            self.throughput[operation] += 1
    
    def get_stats(self, operation: str) -> Optional[Dict]:
        """Obtener stats de operación"""
        with self._lock:
            if operation not in self.latencies:
                return None
            
            latencies = self.latencies[operation]
            if not latencies:
                return None
            
            sorted_latencies = sorted(latencies)
            n = len(sorted_latencies)
            
            return {
                "operation": operation,
                "samples": n,
                "avg_ms": sum(latencies) / n,
                "min_ms": min(latencies),
                "max_ms": max(latencies),
                "p50_ms": sorted_latencies[n // 2],
                "p95_ms": sorted_latencies[int(n * 0.95)],
                "p99_ms": sorted_latencies[int(n * 0.99)],
                "throughput": self.throughput.get(operation, 0)
            }
    
    def get_all_stats(self) -> Dict[str, Dict]:
        """Obtener stats de todas las operaciones"""
        with self._lock:
            return {
                op: self.get_stats(op)
                for op in self.latencies.keys()
            }


# ============================================================================
# GLOBAL MONITORS
# ============================================================================

_global_health_monitor: Optional[HealthMonitor] = None
_global_perf_monitor: Optional[PerformanceMonitor] = None


def get_health_monitor(**kwargs) -> HealthMonitor:
    """Get or create global health monitor"""
    global _global_health_monitor
    
    if _global_health_monitor is None:
        _global_health_monitor = HealthMonitor(**kwargs)
    
    return _global_health_monitor


def get_perf_monitor(**kwargs) -> PerformanceMonitor:
    """Get or create global performance monitor"""
    global _global_perf_monitor
    
    if _global_perf_monitor is None:
        _global_perf_monitor = PerformanceMonitor(**kwargs)
    
    return _global_perf_monitor


def reset_monitors():
    """Reset global monitors"""
    global _global_health_monitor, _global_perf_monitor
    
    if _global_health_monitor:
        _global_health_monitor.stop()
    
    _global_health_monitor = None
    _global_perf_monitor = None


# ============================================================================
# EJEMPLO DE USO
# ============================================================================

if __name__ == "__main__":
    import json
    import random
    
    # Setup health monitor
    def alert_handler(component: str, message: str):
        print(f"🚨 ALERT: {component} - {message}")
    
    health_monitor = get_health_monitor(
        failure_threshold=3,
        alert_callback=alert_handler
    )
    
    # Registrar checks de ejemplo
    def check_api():
        """Simular check de API"""
        # 90% success rate
        is_healthy = random.random() < 0.9
        message = "API responding" if is_healthy else "API timeout"
        return is_healthy, message
    
    def check_websocket():
        """Simular check de WebSocket"""
        # 95% success rate
        is_healthy = random.random() < 0.95
        message = "WebSocket connected" if is_healthy else "WebSocket disconnected"
        return is_healthy, message
    
    def check_database():
        """Simular check de Database"""
        # 99% success rate
        is_healthy = random.random() < 0.99
        message = "Database OK" if is_healthy else "Database unreachable"
        return is_healthy, message
    
    health_monitor.register_check(
        "binance_api",
        ComponentType.API,
        check_api,
        interval_sec=5,
        critical=True
    )
    
    health_monitor.register_check(
        "binance_websocket",
        ComponentType.WEBSOCKET,
        check_websocket,
        interval_sec=5,
        critical=True
    )
    
    health_monitor.register_check(
        "local_database",
        ComponentType.DATABASE,
        check_database,
        interval_sec=10,
        critical=False
    )
    
    # Start monitoring
    health_monitor.start()
    
    # Setup performance monitor
    perf_monitor = get_perf_monitor()
    
    # Simular actividad
    print("Monitoring iniciado... (30 segundos)")
    
    for i in range(30):
        # Simular operaciones
        latency = random.uniform(10, 100)
        perf_monitor.record_latency("order_placement", latency)
        perf_monitor.record_throughput("order_placement")
        
        latency = random.uniform(5, 50)
        perf_monitor.record_latency("market_data_update", latency)
        perf_monitor.record_throughput("market_data_update")
        
        time.sleep(1)
    
    # Stop monitoring
    health_monitor.stop()
    
    # Get results
    print()
    print("=" * 80)
    print("🏥 SYSTEM HEALTH")
    print("=" * 80)
    health_status = health_monitor.get_system_health()
    print(json.dumps(health_status, indent=2))
    
    print()
    print("=" * 80)
    print("⚡ PERFORMANCE STATS")
    print("=" * 80)
    perf_stats = perf_monitor.get_all_stats()
    print(json.dumps(perf_stats, indent=2))
