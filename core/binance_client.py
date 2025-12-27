"""
Binance Client - COIN-M Futures API Wrapper

Responsabilidad única:
- Comunicación con Binance COIN-M Futures API
- Autenticación y firma de requests
- Rate limiting
- Error handling y retries
- NO decide qué tradear (eso es ExecutionEngine)

API Base: https://dapi.binance.com
Documentación: https://binance-docs.github.io/apidocs/delivery/en/

Endpoints principales:
- GET /dapi/v1/exchangeInfo - Info de mercado
- GET /dapi/v1/ticker/price - Precio actual
- GET /dapi/v1/balance - Balance de cuenta
- GET /dapi/v1/positionRisk - Posiciones abiertas
- POST /dapi/v1/order - Colocar orden
- DELETE /dapi/v1/order - Cancelar orden
- GET /dapi/v1/openOrders - Órdenes abiertas
"""

import hmac
import hashlib
import time
import requests
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field
from enum import Enum
import logging

logger = logging.getLogger(__name__)


class BinanceEnvironment(Enum):
    """Entorno de Binance"""
    TESTNET = "TESTNET"
    MAINNET = "MAINNET"


@dataclass
class BinanceConfig:
    """Configuración de conexión a Binance"""
    api_key: str
    api_secret: str
    environment: BinanceEnvironment = BinanceEnvironment.TESTNET
    
    # Rate limiting (peticiones por minuto)
    max_requests_per_minute: int = 1200
    max_orders_per_second: int = 10
    
    # Timeouts
    request_timeout: int = 10
    
    # Retry logic
    max_retries: int = 3
    retry_delay: float = 1.0
    
    def get_base_url(self) -> str:
        """Retorna base URL según environment"""
        if self.environment == BinanceEnvironment.TESTNET:
            return "https://testnet.binancefuture.com"
        else:
            return "https://dapi.binance.com"


@dataclass
class RateLimiter:
    """
    Rate limiter simple
    
    Binance limits:
    - 1200 requests/minute
    - 300 requests/minute con peso
    - 10 orders/second
    """
    max_per_minute: int = 1200
    max_per_second: int = 10
    
    _minute_requests: List[float] = field(default_factory=list)
    _second_requests: List[float] = field(default_factory=list)
    
    def can_request(self) -> bool:
        """Verifica si puede hacer request"""
        now = time.time()
        
        # Limpiar requests antiguos
        self._minute_requests = [t for t in self._minute_requests if now - t < 60]
        self._second_requests = [t for t in self._second_requests if now - t < 1]
        
        # Verificar límites
        if len(self._minute_requests) >= self.max_per_minute:
            return False
        if len(self._second_requests) >= self.max_per_second:
            return False
        
        return True
    
    def record_request(self) -> None:
        """Registra un request"""
        now = time.time()
        self._minute_requests.append(now)
        self._second_requests.append(now)
    
    def wait_if_needed(self) -> None:
        """Espera si es necesario para cumplir rate limits"""
        while not self.can_request():
            time.sleep(0.1)


class BinanceError(Exception):
    """Error de Binance API"""
    def __init__(self, code: int, msg: str):
        self.code = code
        self.msg = msg
        super().__init__(f"Binance Error {code}: {msg}")


class BinanceClient:
    """
    Cliente para Binance COIN-M Futures
    
    Uso:
        config = BinanceConfig(
            api_key="your_key",
            api_secret="your_secret",
            environment=BinanceEnvironment.TESTNET
        )
        
        client = BinanceClient(config)
        
        # Obtener precio
        price = client.get_symbol_price("BTCUSD_PERP")
        
        # Colocar orden
        order = client.place_order(
            symbol="BTCUSD_PERP",
            side="BUY",
            order_type="LIMIT",
            quantity=1,
            price=85000
        )
    """
    
    def __init__(self, config: BinanceConfig):
        """
        Args:
            config: Configuración de conexión
        """
        self.config = config
        self.base_url = config.get_base_url()
        self.session = requests.Session()
        self.session.headers.update({
            'X-MBX-APIKEY': config.api_key
        })
        
        # Rate limiter
        self.rate_limiter = RateLimiter(
            max_per_minute=config.max_requests_per_minute,
            max_per_second=config.max_orders_per_second
        )
        
        logger.info(f"BinanceClient initialized - {config.environment.value}")
    
    def _generate_signature(self, params: Dict[str, Any]) -> str:
        """
        Genera firma HMAC SHA256 para request
        
        Args:
            params: Parámetros del request
        
        Returns:
            Firma en hexadecimal
        """
        query_string = '&'.join([f"{k}={v}" for k, v in params.items()])
        signature = hmac.new(
            self.config.api_secret.encode('utf-8'),
            query_string.encode('utf-8'),
            hashlib.sha256
        ).hexdigest()
        return signature
    
    def _request(
        self,
        method: str,
        endpoint: str,
        params: Optional[Dict] = None,
        signed: bool = False
    ) -> Dict[str, Any]:
        """
        Request HTTP genérico con rate limiting y retry
        
        Args:
            method: GET, POST, DELETE, etc.
            endpoint: Endpoint (ej: "/dapi/v1/ticker/price")
            params: Parámetros del request
            signed: Si requiere firma (endpoints privados)
        
        Returns:
            Response JSON
        
        Raises:
            BinanceError: Si hay error de API
        """
        if params is None:
            params = {}
        
        # Rate limiting
        self.rate_limiter.wait_if_needed()
        
        # Agregar timestamp si es signed
        if signed:
            params['timestamp'] = int(time.time() * 1000)
            params['signature'] = self._generate_signature(params)
        
        # URL completa
        url = f"{self.base_url}{endpoint}"
        
        # Retry logic
        for attempt in range(self.config.max_retries):
            try:
                self.rate_limiter.record_request()
                
                if method == "GET":
                    response = self.session.get(
                        url,
                        params=params,
                        timeout=self.config.request_timeout
                    )
                elif method == "POST":
                    response = self.session.post(
                        url,
                        params=params,
                        timeout=self.config.request_timeout
                    )
                elif method == "DELETE":
                    response = self.session.delete(
                        url,
                        params=params,
                        timeout=self.config.request_timeout
                    )
                else:
                    raise ValueError(f"Unsupported method: {method}")
                
                # Parsear response
                data = response.json()
                
                # Error handling
                if response.status_code != 200:
                    code = data.get('code', response.status_code)
                    msg = data.get('msg', 'Unknown error')
                    raise BinanceError(code, msg)
                
                return data
            
            except (requests.RequestException, BinanceError) as e:
                if attempt == self.config.max_retries - 1:
                    logger.error(f"Request failed after {self.config.max_retries} attempts: {e}")
                    raise
                
                logger.warning(f"Request failed (attempt {attempt + 1}): {e}")
                time.sleep(self.config.retry_delay * (attempt + 1))
        
        raise Exception("Should not reach here")
    
    # ============================================================================
    # MARKET DATA (públicos)
    # ============================================================================
    
    def get_exchange_info(self) -> Dict[str, Any]:
        """
        Obtiene información del exchange (símbolos, límites, etc)
        
        Returns:
            Exchange info completa
        """
        return self._request("GET", "/dapi/v1/exchangeInfo")
    
    def get_symbol_price(self, symbol: str) -> float:
        """
        Obtiene precio actual de un símbolo
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
        
        Returns:
            Precio actual
        """
        data = self._request("GET", "/dapi/v1/ticker/price", {"symbol": symbol})
        return float(data['price'])
    
    def get_ticker_24h(self, symbol: str) -> Dict[str, Any]:
        """
        Obtiene estadísticas 24h de un símbolo
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
        
        Returns:
            Ticker 24h (volume, high, low, etc)
        """
        return self._request("GET", "/dapi/v1/ticker/24hr", {"symbol": symbol})
    
    def get_klines(
        self,
        symbol: str,
        interval: str = "1m",
        limit: int = 100
    ) -> List[List]:
        """
        Obtiene velas históricas
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
            interval: Intervalo (1m, 5m, 15m, 1h, etc)
            limit: Cantidad de velas (max 1500)
        
        Returns:
            Lista de velas [[timestamp, open, high, low, close, volume, ...], ...]
        """
        return self._request("GET", "/dapi/v1/klines", {
            "symbol": symbol,
            "interval": interval,
            "limit": limit
        })
    
    # ============================================================================
    # ACCOUNT (privados, requieren firma)
    # ============================================================================
    
    def get_account_balance(self) -> List[Dict[str, Any]]:
        """
        Obtiene balance de cuenta
        
        Returns:
            Lista de balances por asset
        """
        data = self._request("GET", "/dapi/v1/balance", signed=True)
        return data
    
    def get_position_risk(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Obtiene información de posiciones
        
        Args:
            symbol: Símbolo opcional (None = todas)
        
        Returns:
            Lista de posiciones
        """
        params = {}
        if symbol:
            params['symbol'] = symbol
        
        return self._request("GET", "/dapi/v1/positionRisk", params, signed=True)
    
    def get_account_info(self) -> Dict[str, Any]:
        """
        Obtiene información completa de cuenta
        
        Returns:
            Account info (balance, posiciones, etc)
        """
        return self._request("GET", "/dapi/v1/account", signed=True)
    
    # ============================================================================
    # TRADING (privados)
    # ============================================================================
    
    def place_order(
        self,
        symbol: str,
        side: str,
        order_type: str,
        quantity: float,
        price: Optional[float] = None,
        time_in_force: str = "GTC",
        reduce_only: bool = False,
        client_order_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Coloca orden en exchange
        
        Args:
            symbol: Símbolo (ej: "BTCUSD_PERP")
            side: "BUY" o "SELL"
            order_type: "LIMIT", "MARKET", "STOP", "TAKE_PROFIT"
            quantity: Cantidad en contratos
            price: Precio (requerido para LIMIT)
            time_in_force: "GTC", "IOC", "FOK"
            reduce_only: Si solo puede reducir posición
            client_order_id: ID custom opcional
        
        Returns:
            Order info del exchange
        """
        params = {
            "symbol": symbol,
            "side": side,
            "type": order_type,
            "quantity": quantity,
            "timeInForce": time_in_force,
        }
        
        if price is not None:
            params['price'] = price
        
        if reduce_only:
            params['reduceOnly'] = "true"
        
        if client_order_id:
            params['newClientOrderId'] = client_order_id
        
        return self._request("POST", "/dapi/v1/order", params, signed=True)
    
    def cancel_order(
        self,
        symbol: str,
        order_id: Optional[int] = None,
        client_order_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Cancela orden
        
        Args:
            symbol: Símbolo
            order_id: ID de orden del exchange
            client_order_id: ID custom (alternativo a order_id)
        
        Returns:
            Confirmación de cancelación
        """
        params = {"symbol": symbol}
        
        if order_id:
            params['orderId'] = order_id
        elif client_order_id:
            params['origClientOrderId'] = client_order_id
        else:
            raise ValueError("Must provide order_id or client_order_id")
        
        return self._request("DELETE", "/dapi/v1/order", params, signed=True)
    
    def cancel_all_orders(self, symbol: str) -> Dict[str, Any]:
        """
        Cancela todas las órdenes de un símbolo
        
        Args:
            symbol: Símbolo
        
        Returns:
            Confirmación
        """
        return self._request("DELETE", "/dapi/v1/allOpenOrders", {"symbol": symbol}, signed=True)
    
    def get_open_orders(self, symbol: Optional[str] = None) -> List[Dict[str, Any]]:
        """
        Obtiene órdenes abiertas
        
        Args:
            symbol: Símbolo opcional (None = todas)
        
        Returns:
            Lista de órdenes abiertas
        """
        params = {}
        if symbol:
            params['symbol'] = symbol
        
        return self._request("GET", "/dapi/v1/openOrders", params, signed=True)
    
    def get_order(
        self,
        symbol: str,
        order_id: Optional[int] = None,
        client_order_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Obtiene información de una orden específica
        
        Args:
            symbol: Símbolo
            order_id: ID de orden del exchange
            client_order_id: ID custom
        
        Returns:
            Order info
        """
        params = {"symbol": symbol}
        
        if order_id:
            params['orderId'] = order_id
        elif client_order_id:
            params['origClientOrderId'] = client_order_id
        else:
            raise ValueError("Must provide order_id or client_order_id")
        
        return self._request("GET", "/dapi/v1/order", params, signed=True)
    
    # ============================================================================
    # HELPERS
    # ============================================================================
    
    def test_connectivity(self) -> bool:
        """
        Testea conectividad con API
        
        Returns:
            True si hay conectividad
        """
        try:
            self._request("GET", "/dapi/v1/ping")
            return True
        except Exception as e:
            logger.error(f"Connectivity test failed: {e}")
            return False
    
    def get_server_time(self) -> int:
        """
        Obtiene tiempo del servidor
        
        Returns:
            Timestamp en ms
        """
        data = self._request("GET", "/dapi/v1/time")
        return data['serverTime']
    
    def sync_time(self) -> int:
        """
        Sincroniza tiempo local con servidor
        
        Returns:
            Diferencia en ms (server - local)
        """
        server_time = self.get_server_time()
        local_time = int(time.time() * 1000)
        diff = server_time - local_time
        logger.info(f"Time sync: {diff}ms difference")
        return diff
