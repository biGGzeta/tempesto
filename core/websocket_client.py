"""
Binance WebSocket Client - Real-time market data para COIN-M Futures

Responsabilidad única:
- Stream de market data en tiempo real
- Reconnection automática
- Subscription management
- NO decide qué tradear

WebSocket Base: wss://dstream.binance.com (COIN-M)
Streams disponibles:
- <symbol>@ticker - Precio y stats en tiempo real
- <symbol>@kline_<interval> - Velas en tiempo real
- <symbol>@depth - Order book
- <symbol>@aggTrade - Trades agregados
"""

import json
import threading
import time
import websocket
from typing import Dict, Callable, Optional, List, Any
from dataclasses import dataclass
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class StreamType(Enum):
    """Tipos de streams disponibles"""
    TICKER = "ticker"           # Precio 24h
    KLINE = "kline"            # Velas
    DEPTH = "depth"            # Order book
    AGG_TRADE = "aggTrade"     # Trades agregados
    MARK_PRICE = "markPrice"   # Mark price


@dataclass
class StreamSubscription:
    """Suscripción a un stream"""
    symbol: str
    stream_type: StreamType
    interval: Optional[str] = None  # Para klines (1m, 5m, etc)
    
    def get_stream_name(self) -> str:
        """Genera nombre del stream"""
        symbol_lower = self.symbol.lower()
        
        if self.stream_type == StreamType.TICKER:
            return f"{symbol_lower}@ticker"
        elif self.stream_type == StreamType.KLINE:
            if not self.interval:
                raise ValueError("Kline stream requires interval")
            return f"{symbol_lower}@kline_{self.interval}"
        elif self.stream_type == StreamType.DEPTH:
            return f"{symbol_lower}@depth"
        elif self.stream_type == StreamType.AGG_TRADE:
            return f"{symbol_lower}@aggTrade"
        elif self.stream_type == StreamType.MARK_PRICE:
            return f"{symbol_lower}@markPrice"
        else:
            raise ValueError(f"Unknown stream type: {self.stream_type}")


class BinanceWebSocketClient:
    """
    Cliente WebSocket para Binance COIN-M Futures
    
    Uso:
        def on_ticker(data):
            print(f"Price: {data['c']}")
        
        ws = BinanceWebSocketClient()
        ws.subscribe_ticker("BTCUSD_PERP", on_ticker)
        ws.start()
        
        # ... hacer otras cosas ...
        
        ws.stop()
    """
    
    def __init__(
        self,
        testnet: bool = True,
        reconnect_delay: float = 5.0,
        ping_interval: int = 20
    ):
        """
        Args:
            testnet: Si usar testnet o mainnet
            reconnect_delay: Segundos antes de reconectar
            ping_interval: Segundos entre pings
        """
        self.testnet = testnet
        self.reconnect_delay = reconnect_delay
        self.ping_interval = ping_interval
        
        # Base URL
        if testnet:
            self.base_url = "wss://dstream.binancefuture.com"
        else:
            self.base_url = "wss://dstream.binance.com"
        
        # Subscriptions
        self.subscriptions: Dict[str, StreamSubscription] = {}
        self.callbacks: Dict[str, List[Callable]] = {}
        
        # WebSocket
        self.ws: Optional[websocket.WebSocketApp] = None
        self.ws_thread: Optional[threading.Thread] = None
        self.running = False
        
        # Reconnection
        self.should_reconnect = True
        self.reconnect_thread: Optional[threading.Thread] = None
        
        logger.info(f"WebSocket client initialized - {'testnet' if testnet else 'mainnet'}")
    
    def _get_stream_url(self) -> str:
        """
        Genera URL para streams combinados
        
        Returns:
            WebSocket URL con todos los streams
        """
        if not self.subscriptions:
            # Stream dummy para mantener conexión
            return f"{self.base_url}/ws/btcusd_perp@ticker"
        
        # Combinar múltiples streams
        stream_names = [sub.get_stream_name() for sub in self.subscriptions.values()]
        streams_param = "/".join(stream_names)
        return f"{self.base_url}/stream?streams={streams_param}"
    
    def _on_message(self, ws, message: str) -> None:
        """
        Handler de mensajes WebSocket
        
        Args:
            ws: WebSocket instance
            message: Mensaje JSON
        """
        try:
            data = json.loads(message)
            
            # Formato: {"stream": "btcusd_perp@ticker", "data": {...}}
            if "stream" in data and "data" in data:
                stream_name = data["stream"]
                stream_data = data["data"]
                
                # Ejecutar callbacks registrados
                if stream_name in self.callbacks:
                    for callback in self.callbacks[stream_name]:
                        try:
                            callback(stream_data)
                        except Exception as e:
                            logger.error(f"Callback error for {stream_name}: {e}")
        
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse message: {e}")
        except Exception as e:
            logger.error(f"Error handling message: {e}")
    
    def _on_error(self, ws, error) -> None:
        """Handler de errores"""
        logger.error(f"WebSocket error: {error}")
    
    def _on_close(self, ws, close_status_code, close_msg) -> None:
        """Handler de cierre"""
        logger.warning(f"WebSocket closed: {close_status_code} - {close_msg}")
        
        if self.should_reconnect and self.running:
            logger.info(f"Reconnecting in {self.reconnect_delay}s...")
            time.sleep(self.reconnect_delay)
            self._reconnect()
    
    def _on_open(self, ws) -> None:
        """Handler de conexión abierta"""
        logger.info("WebSocket connected")
    
    def _reconnect(self) -> None:
        """Reconecta WebSocket"""
        if not self.running:
            return
        
        logger.info("Attempting reconnection...")
        self.stop()
        time.sleep(1)
        self.start()
    
    def _run_websocket(self) -> None:
        """Thread que ejecuta WebSocket"""
        url = self._get_stream_url()
        logger.info(f"Connecting to: {url}")
        
        self.ws = websocket.WebSocketApp(
            url,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close,
            on_open=self._on_open
        )
        
        self.ws.run_forever(
            ping_interval=self.ping_interval,
            ping_timeout=10
        )
    
    def start(self) -> None:
        """Inicia WebSocket en thread separado"""
        if self.running:
            logger.warning("WebSocket already running")
            return
        
        self.running = True
        self.should_reconnect = True
        
        self.ws_thread = threading.Thread(target=self._run_websocket, daemon=True)
        self.ws_thread.start()
        
        logger.info("WebSocket thread started")
    
    def stop(self) -> None:
        """Detiene WebSocket"""
        logger.info("Stopping WebSocket...")
        
        self.running = False
        self.should_reconnect = False
        
        if self.ws:
            self.ws.close()
        
        if self.ws_thread and self.ws_thread.is_alive():
            self.ws_thread.join(timeout=5)
        
        logger.info("WebSocket stopped")
    
    def subscribe(
        self,
        subscription: StreamSubscription,
        callback: Callable[[Dict], None]
    ) -> None:
        """
        Suscribe a un stream
        
        Args:
            subscription: StreamSubscription
            callback: Función a llamar con cada update
        """
        stream_name = subscription.get_stream_name()
        
        # Registrar subscription
        self.subscriptions[stream_name] = subscription
        
        # Registrar callback
        if stream_name not in self.callbacks:
            self.callbacks[stream_name] = []
        self.callbacks[stream_name].append(callback)
        
        logger.info(f"Subscribed to {stream_name}")
        
        # Si ya está corriendo, reconectar para agregar nuevo stream
        if self.running:
            self._reconnect()
    
    def unsubscribe(self, stream_name: str) -> None:
        """
        Desuscribe de un stream
        
        Args:
            stream_name: Nombre del stream
        """
        if stream_name in self.subscriptions:
            del self.subscriptions[stream_name]
        
        if stream_name in self.callbacks:
            del self.callbacks[stream_name]
        
        logger.info(f"Unsubscribed from {stream_name}")
        
        # Reconectar para actualizar streams
        if self.running:
            self._reconnect()
    
    # ============================================================================
    # HELPERS para suscripciones comunes
    # ============================================================================
    
    def subscribe_ticker(
        self,
        symbol: str,
        callback: Callable[[Dict], None]
    ) -> None:
        """
        Suscribe a ticker (precio 24h)
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
            callback: Función a llamar con cada update
        
        Callback recibe:
            {
                "e": "24hrTicker",
                "s": "BTCUSD_PERP",
                "c": "85234.5",  # Precio actual
                "o": "84500.0",  # Precio apertura
                "h": "85500.0",  # High 24h
                "l": "84000.0",  # Low 24h
                "v": "12345",    # Volume 24h
                ...
            }
        """
        subscription = StreamSubscription(
            symbol=symbol,
            stream_type=StreamType.TICKER
        )
        self.subscribe(subscription, callback)
    
    def subscribe_kline(
        self,
        symbol: str,
        interval: str,
        callback: Callable[[Dict], None]
    ) -> None:
        """
        Suscribe a klines (velas)
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
            interval: Intervalo (1m, 5m, 15m, 1h, etc)
            callback: Función a llamar con cada update
        
        Callback recibe:
            {
                "e": "kline",
                "s": "BTCUSD_PERP",
                "k": {
                    "t": 1609459200000,  # Start time
                    "T": 1609459259999,  # Close time
                    "o": "85000.0",      # Open
                    "h": "85100.0",      # High
                    "l": "84950.0",      # Low
                    "c": "85050.0",      # Close
                    "v": "1234",         # Volume
                    "x": true            # Is closed
                }
            }
        """
        subscription = StreamSubscription(
            symbol=symbol,
            stream_type=StreamType.KLINE,
            interval=interval
        )
        self.subscribe(subscription, callback)
    
    def subscribe_depth(
        self,
        symbol: str,
        callback: Callable[[Dict], None]
    ) -> None:
        """
        Suscribe a order book (profundidad)
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
            callback: Función a llamar con cada update
        
        Callback recibe:
            {
                "e": "depthUpdate",
                "s": "BTCUSD_PERP",
                "b": [["85000.0", "100"], ...],  # Bids
                "a": [["85100.0", "50"], ...]    # Asks
            }
        """
        subscription = StreamSubscription(
            symbol=symbol,
            stream_type=StreamType.DEPTH
        )
        self.subscribe(subscription, callback)
    
    def subscribe_trades(
        self,
        symbol: str,
        callback: Callable[[Dict], None]
    ) -> None:
        """
        Suscribe a trades agregados
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
            callback: Función a llamar con cada update
        
        Callback recibe:
            {
                "e": "aggTrade",
                "s": "BTCUSD_PERP",
                "p": "85000.0",  # Precio
                "q": "10",       # Cantidad
                "m": true        # Es maker
            }
        """
        subscription = StreamSubscription(
            symbol=symbol,
            stream_type=StreamType.AGG_TRADE
        )
        self.subscribe(subscription, callback)
    
    def get_active_streams(self) -> List[str]:
        """Retorna lista de streams activos"""
        return list(self.subscriptions.keys())
    
    def is_connected(self) -> bool:
        """Verifica si WebSocket está conectado"""
        return self.running and self.ws is not None


# ============================================================================
# MARKET DATA AGGREGATOR (opcional - helper para procesar streams)
# ============================================================================

@dataclass
class MarketSnapshot:
    """Snapshot de mercado procesado desde WebSocket"""
    symbol: str
    price: float
    timestamp: int
    
    # Ticker data
    volume_24h: Optional[float] = None
    high_24h: Optional[float] = None
    low_24h: Optional[float] = None
    
    # Kline data (última vela cerrada)
    last_candle_open: Optional[float] = None
    last_candle_high: Optional[float] = None
    last_candle_low: Optional[float] = None
    last_candle_close: Optional[float] = None
    last_candle_volume: Optional[float] = None


class MarketDataAggregator:
    """
    Agrega data de múltiples streams en snapshots consistentes
    
    Uso:
        aggregator = MarketDataAggregator()
        ws = BinanceWebSocketClient()
        
        ws.subscribe_ticker("BTCUSD_PERP", aggregator.on_ticker)
        ws.subscribe_kline("BTCUSD_PERP", "1m", aggregator.on_kline)
        ws.start()
        
        # En otro thread:
        snapshot = aggregator.get_snapshot("BTCUSD_PERP")
        print(f"Price: {snapshot.price}")
    """
    
    def __init__(self):
        self.snapshots: Dict[str, MarketSnapshot] = {}
        self.lock = threading.Lock()
    
    def on_ticker(self, data: Dict) -> None:
        """Procesa ticker update"""
        with self.lock:
            symbol = data['s']
            
            if symbol not in self.snapshots:
                self.snapshots[symbol] = MarketSnapshot(
                    symbol=symbol,
                    price=float(data['c']),
                    timestamp=data['E']
                )
            
            snapshot = self.snapshots[symbol]
            snapshot.price = float(data['c'])
            snapshot.timestamp = data['E']
            snapshot.volume_24h = float(data['v'])
            snapshot.high_24h = float(data['h'])
            snapshot.low_24h = float(data['l'])
    
    def on_kline(self, data: Dict) -> None:
        """Procesa kline update"""
        with self.lock:
            symbol = data['s']
            kline = data['k']
            
            if symbol not in self.snapshots:
                self.snapshots[symbol] = MarketSnapshot(
                    symbol=symbol,
                    price=float(kline['c']),
                    timestamp=kline['T']
                )
            
            snapshot = self.snapshots[symbol]
            
            # Solo actualizar si vela está cerrada
            if kline['x']:
                snapshot.last_candle_open = float(kline['o'])
                snapshot.last_candle_high = float(kline['h'])
                snapshot.last_candle_low = float(kline['l'])
                snapshot.last_candle_close = float(kline['c'])
                snapshot.last_candle_volume = float(kline['v'])
    
    def get_snapshot(self, symbol: str) -> Optional[MarketSnapshot]:
        """Obtiene snapshot actual de un símbolo"""
        with self.lock:
            return self.snapshots.get(symbol)
    
    def get_all_snapshots(self) -> Dict[str, MarketSnapshot]:
        """Obtiene todos los snapshots"""
        with self.lock:
            return dict(self.snapshots)
