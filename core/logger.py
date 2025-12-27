"""
Sistema de logging estructurado para trading system
Soporta rotación, niveles, formato JSON, y múltiples handlers
"""

import logging
import json
import sys
from datetime import datetime
from pathlib import Path
from logging.handlers import RotatingFileHandler, TimedRotatingFileHandler
from typing import Optional, Dict, Any
from enum import Enum


class LogLevel(Enum):
    """Niveles de log"""
    DEBUG = logging.DEBUG
    INFO = logging.INFO
    WARNING = logging.WARNING
    ERROR = logging.ERROR
    CRITICAL = logging.CRITICAL


class LogCategory(Enum):
    """Categorías de eventos para filtrado"""
    SYSTEM = "system"
    MARKET = "market"
    SIGNAL = "signal"
    ENTRY = "entry"
    EXECUTION = "execution"
    POSITION = "position"
    RISK = "risk"
    PNL = "pnl"
    ERROR = "error"
    ALERT = "alert"


class JSONFormatter(logging.Formatter):
    """Formatter que genera logs en formato JSON"""
    
    def format(self, record: logging.LogRecord) -> str:
        log_data = {
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }
        
        # Agregar campos custom si existen
        if hasattr(record, "category"):
            log_data["category"] = record.category
        
        if hasattr(record, "symbol"):
            log_data["symbol"] = record.symbol
        
        if hasattr(record, "extra_data"):
            log_data["data"] = record.extra_data
        
        # Agregar exception info si existe
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
        
        return json.dumps(log_data)


class ColoredConsoleFormatter(logging.Formatter):
    """Formatter con colores para consola"""
    
    # ANSI color codes
    COLORS = {
        'DEBUG': '\033[36m',      # Cyan
        'INFO': '\033[32m',       # Green
        'WARNING': '\033[33m',    # Yellow
        'ERROR': '\033[31m',      # Red
        'CRITICAL': '\033[35m',   # Magenta
        'RESET': '\033[0m'        # Reset
    }
    
    def format(self, record: logging.LogRecord) -> str:
        # Color por nivel
        color = self.COLORS.get(record.levelname, self.COLORS['RESET'])
        reset = self.COLORS['RESET']
        
        # Timestamp
        timestamp = datetime.now().strftime("%H:%M:%S")
        
        # Symbol si existe
        symbol_str = f" [{record.symbol}]" if hasattr(record, "symbol") else ""
        
        # Category si existe
        category_str = f" 🏷️ {record.category}" if hasattr(record, "category") else ""
        
        # Construir mensaje
        msg = (
            f"{color}[{timestamp}] {record.levelname:8s}{reset}"
            f"{symbol_str}{category_str} {record.getMessage()}"
        )
        
        # Agregar exception si existe
        if record.exc_info:
            msg += f"\n{self.formatException(record.exc_info)}"
        
        return msg


class TradingLogger:
    """
    Logger principal del sistema de trading
    
    Features:
    - Múltiples handlers (console, file, JSON)
    - Rotación automática de logs
    - Logs estructurados con contexto
    - Categorización de eventos
    - Thread-safe
    
    Usage:
        logger = TradingLogger("my_bot", log_dir="logs")
        logger.info("Sistema iniciado", category=LogCategory.SYSTEM)
        logger.execution("Order placed", symbol="BTCUSD_PERP", order_id="123")
    """
    
    def __init__(
        self,
        name: str = "trading_system",
        log_dir: str = "logs",
        console_level: LogLevel = LogLevel.INFO,
        file_level: LogLevel = LogLevel.DEBUG,
        max_file_size_mb: int = 10,
        backup_count: int = 5,
        enable_json: bool = True,
        enable_console: bool = True,
        enable_file: bool = True
    ):
        """
        Initialize logging system
        
        Args:
            name: Logger name
            log_dir: Directory para logs
            console_level: Nivel para console output
            file_level: Nivel para file output
            max_file_size_mb: Tamaño máximo de archivo antes de rotar
            backup_count: Cantidad de archivos backup
            enable_json: Si generar logs JSON
            enable_console: Si loggear a consola
            enable_file: Si loggear a archivo
        """
        self.name = name
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        
        # Logger principal
        self.logger = logging.getLogger(name)
        self.logger.setLevel(logging.DEBUG)  # Capture all, filter in handlers
        self.logger.handlers.clear()  # Clear existing handlers
        
        # Console handler (colored)
        if enable_console:
            console_handler = logging.StreamHandler(sys.stdout)
            console_handler.setLevel(console_level.value)
            console_handler.setFormatter(ColoredConsoleFormatter())
            self.logger.addHandler(console_handler)
        
        # File handler (rotating)
        if enable_file:
            file_path = self.log_dir / f"{name}.log"
            file_handler = RotatingFileHandler(
                file_path,
                maxBytes=max_file_size_mb * 1024 * 1024,
                backupCount=backup_count
            )
            file_handler.setLevel(file_level.value)
            file_handler.setFormatter(
                logging.Formatter(
                    '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
                )
            )
            self.logger.addHandler(file_handler)
        
        # JSON handler (daily rotation)
        if enable_json:
            json_path = self.log_dir / f"{name}_json.log"
            json_handler = TimedRotatingFileHandler(
                json_path,
                when='midnight',
                interval=1,
                backupCount=30  # Keep 30 days
            )
            json_handler.setLevel(logging.DEBUG)
            json_handler.setFormatter(JSONFormatter())
            self.logger.addHandler(json_handler)
    
    def _log(
        self,
        level: int,
        message: str,
        category: Optional[LogCategory] = None,
        symbol: Optional[str] = None,
        extra_data: Optional[Dict[str, Any]] = None,
        exc_info: bool = False
    ):
        """Internal logging method"""
        extra = {}
        
        if category:
            extra['category'] = category.value
        
        if symbol:
            extra['symbol'] = symbol
        
        if extra_data:
            extra['extra_data'] = extra_data
        
        self.logger.log(
            level,
            message,
            extra=extra,
            exc_info=exc_info
        )
    
    # ========================================================================
    # LOG METHODS BY LEVEL
    # ========================================================================
    
    def debug(
        self,
        message: str,
        category: Optional[LogCategory] = None,
        symbol: Optional[str] = None,
        **kwargs
    ):
        """Debug level log"""
        self._log(logging.DEBUG, message, category, symbol, kwargs)
    
    def info(
        self,
        message: str,
        category: Optional[LogCategory] = None,
        symbol: Optional[str] = None,
        **kwargs
    ):
        """Info level log"""
        self._log(logging.INFO, message, category, symbol, kwargs)
    
    def warning(
        self,
        message: str,
        category: Optional[LogCategory] = None,
        symbol: Optional[str] = None,
        **kwargs
    ):
        """Warning level log"""
        self._log(logging.WARNING, message, category, symbol, kwargs)
    
    def error(
        self,
        message: str,
        category: Optional[LogCategory] = None,
        symbol: Optional[str] = None,
        exc_info: bool = True,
        **kwargs
    ):
        """Error level log"""
        self._log(logging.ERROR, message, category, symbol, kwargs, exc_info)
    
    def critical(
        self,
        message: str,
        category: Optional[LogCategory] = None,
        symbol: Optional[str] = None,
        exc_info: bool = True,
        **kwargs
    ):
        """Critical level log"""
        self._log(logging.CRITICAL, message, category, symbol, kwargs, exc_info)
    
    # ========================================================================
    # CONVENIENCE METHODS BY CATEGORY
    # ========================================================================
    
    def system(self, message: str, symbol: Optional[str] = None, **kwargs):
        """System event log"""
        self.info(message, LogCategory.SYSTEM, symbol, **kwargs)
    
    def market(self, message: str, symbol: str, **kwargs):
        """Market data log"""
        self.debug(message, LogCategory.MARKET, symbol, **kwargs)
    
    def signal(self, message: str, symbol: str, **kwargs):
        """Trading signal log"""
        self.info(message, LogCategory.SIGNAL, symbol, **kwargs)
    
    def entry(self, message: str, symbol: str, **kwargs):
        """Entry planning log"""
        self.info(message, LogCategory.ENTRY, symbol, **kwargs)
    
    def execution(self, message: str, symbol: str, **kwargs):
        """Order execution log"""
        self.info(message, LogCategory.EXECUTION, symbol, **kwargs)
    
    def position(self, message: str, symbol: str, **kwargs):
        """Position management log"""
        self.info(message, LogCategory.POSITION, symbol, **kwargs)
    
    def risk(self, message: str, symbol: Optional[str] = None, **kwargs):
        """Risk management log"""
        self.warning(message, LogCategory.RISK, symbol, **kwargs)
    
    def pnl(self, message: str, symbol: Optional[str] = None, **kwargs):
        """PnL tracking log"""
        self.info(message, LogCategory.PNL, symbol, **kwargs)
    
    def alert(self, message: str, symbol: Optional[str] = None, **kwargs):
        """Alert/notification log"""
        self.warning(message, LogCategory.ALERT, symbol, **kwargs)


# ============================================================================
# GLOBAL LOGGER INSTANCE
# ============================================================================

# Singleton logger
_global_logger: Optional[TradingLogger] = None


def get_logger(
    name: str = "trading_system",
    **kwargs
) -> TradingLogger:
    """
    Get or create global logger instance
    
    Args:
        name: Logger name
        **kwargs: Logger configuration
    
    Returns:
        TradingLogger instance
    """
    global _global_logger
    
    if _global_logger is None:
        _global_logger = TradingLogger(name, **kwargs)
    
    return _global_logger


def reset_logger():
    """Reset global logger (útil para tests)"""
    global _global_logger
    _global_logger = None


# ============================================================================
# EJEMPLO DE USO
# ============================================================================

if __name__ == "__main__":
    # Setup logger
    logger = get_logger(
        "demo_bot",
        log_dir="logs",
        console_level=LogLevel.INFO
    )
    
    # System events
    logger.system("Bot iniciado")
    logger.system("Conectado a Binance", testnet=True)
    
    # Market data
    logger.market("Precio actualizado", symbol="BTCUSD_PERP", price=45000.0)
    
    # Trading signals
    logger.signal(
        "Signal LONG detectado",
        symbol="BTCUSD_PERP",
        confidence=0.85,
        indicators={"rsi": 35, "ema_cross": True}
    )
    
    # Entry planning
    logger.entry(
        "Entry plan generado",
        symbol="BTCUSD_PERP",
        entry_price=45000,
        scale_count=3
    )
    
    # Execution
    logger.execution(
        "Order placed",
        symbol="BTCUSD_PERP",
        order_id="abc123",
        side="BUY",
        quantity=0.01,
        price=45000
    )
    
    # Position updates
    logger.position(
        "Scale añadida",
        symbol="BTCUSD_PERP",
        scale_num=2,
        avg_entry=44950
    )
    
    # Risk events
    logger.risk(
        "Position size límite alcanzado",
        symbol="BTCUSD_PERP",
        current_size=0.05,
        max_size=0.05
    )
    
    # PnL tracking
    logger.pnl(
        "Position closed",
        symbol="BTCUSD_PERP",
        realized_pnl=125.50,
        roi_pct=2.5
    )
    
    # Alerts
    logger.alert(
        "Session profit target alcanzado",
        target_pct=1.0,
        current_pnl=250.0
    )
    
    # Errors
    try:
        raise ValueError("Test error")
    except Exception as e:
        logger.error(
            "Error en execution",
            category=LogCategory.EXECUTION,
            symbol="BTCUSD_PERP",
            order_id="abc123"
        )
    
    print()
    print("=" * 80)
    print("✅ Logs generados en logs/")
    print("   - demo_bot.log (texto con rotación)")
    print("   - demo_bot_json.log (JSON con rotación diaria)")
