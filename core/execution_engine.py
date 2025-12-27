"""
Execution Engine - Motor de ejecución de órdenes

Responsabilidad única:
- Colocar órdenes en exchange (o simularlas)
- Trackear fills y estados
- Gestionar retries en errores
- NO decide qué tradear (eso es TradingStateMachine)

Modos:
- PAPER_TRADING: Simulación sin API real
- LIVE: Ejecución real en exchange

Arquitectura:
    TradingStateMachine
           ↓
    ExecutionEngine (esta capa)
           ↓
    BinanceClient (próxima capa)
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Any
from datetime import datetime
import uuid


class ExecutionMode(Enum):
    """Modo de ejecución"""
    PAPER_TRADING = "PAPER_TRADING"  # Simulación (sin API)
    LIVE = "LIVE"                     # Ejecución real


class OrderType(Enum):
    """Tipo de orden"""
    LIMIT = "LIMIT"
    MARKET = "MARKET"
    STOP_LOSS = "STOP_LOSS"
    TAKE_PROFIT = "TAKE_PROFIT"


class OrderSide(Enum):
    """Lado de la orden"""
    BUY = "BUY"
    SELL = "SELL"


class OrderStatus(Enum):
    """Estado de la orden"""
    PENDING = "PENDING"       # Creada pero no enviada
    SUBMITTED = "SUBMITTED"   # Enviada a exchange
    PARTIAL = "PARTIAL"       # Fill parcial
    FILLED = "FILLED"         # Completamente llena
    CANCELLED = "CANCELLED"   # Cancelada
    REJECTED = "REJECTED"     # Rechazada por exchange
    FAILED = "FAILED"         # Error técnico


@dataclass
class Order:
    """
    Orden individual
    
    Lifecycle:
    PENDING → SUBMITTED → PARTIAL/FILLED
               ↓
          CANCELLED/REJECTED/FAILED
    """
    # Especificación
    symbol: str
    side: OrderSide
    order_type: OrderType
    quantity: float
    price: float = 0.0
    
    # Identificación
    id: str = ""                          # UUID interno (auto-generado)
    exchange_id: Optional[str] = None     # ID del exchange
    
    # Estado
    status: OrderStatus = OrderStatus.PENDING
    filled_quantity: float = 0.0
    remaining_quantity: float = 0.0
    avg_fill_price: float = 0.0
    
    # Timestamps
    created_at: datetime = field(default_factory=datetime.now)
    submitted_at: Optional[datetime] = None
    filled_at: Optional[datetime] = None
    cancelled_at: Optional[datetime] = None
    
    # Contexto
    reason: str = ""                 # Por qué se colocó
    metadata: Dict[str, Any] = field(default_factory=dict)
    
    def __post_init__(self):
        if self.id == "":
            self.id = str(uuid.uuid4())[:8]
        self.remaining_quantity = self.quantity
    
    def is_active(self) -> bool:
        """Orden activa (puede llenarse)"""
        return self.status in [OrderStatus.SUBMITTED, OrderStatus.PARTIAL]
    
    def is_terminal(self) -> bool:
        """Orden en estado terminal (no cambiará más)"""
        return self.status in [
            OrderStatus.FILLED,
            OrderStatus.CANCELLED,
            OrderStatus.REJECTED,
            OrderStatus.FAILED
        ]
    
    def fill_percentage(self) -> float:
        """Porcentaje llenado (0.0 a 1.0)"""
        if self.quantity == 0:
            return 0.0
        return self.filled_quantity / self.quantity


@dataclass
class Fill:
    """Registro de un fill (orden o parte de ella)"""
    order_id: str
    quantity: float
    price: float
    timestamp: datetime = field(default_factory=datetime.now)
    fee: float = 0.0
    fee_asset: str = "USDT"


@dataclass
class ExecutionResult:
    """Resultado de una ejecución"""
    success: bool
    order: Optional[Order] = None
    error: Optional[str] = None
    fills: List[Fill] = field(default_factory=list)


class OrderManager:
    """
    Gestiona lifecycle de órdenes
    
    Responsabilidad:
    - Trackear todas las órdenes
    - Actualizar estados
    - Query por símbolo/status
    """
    
    def __init__(self):
        self.orders: Dict[str, Order] = {}  # order_id → Order
        self.fills: List[Fill] = []
    
    def add_order(self, order: Order) -> None:
        """Registra nueva orden"""
        self.orders[order.id] = order
    
    def update_order(self, order_id: str, **kwargs) -> Optional[Order]:
        """Actualiza orden existente"""
        order = self.orders.get(order_id)
        if not order:
            return None
        
        for key, value in kwargs.items():
            if hasattr(order, key):
                setattr(order, key, value)
        
        return order
    
    def add_fill(self, fill: Fill) -> None:
        """Registra un fill"""
        self.fills.append(fill)
        
        order = self.orders.get(fill.order_id)
        if order:
            order.filled_quantity += fill.quantity
            order.remaining_quantity -= fill.quantity
            
            # Actualizar avg fill price
            if order.filled_quantity > 0:
                total_cost = sum(f.price * f.quantity for f in self.fills if f.order_id == fill.order_id)
                order.avg_fill_price = total_cost / order.filled_quantity
            
            # Actualizar status
            if order.remaining_quantity <= 0:
                order.status = OrderStatus.FILLED
                order.filled_at = datetime.now()
            elif order.filled_quantity > 0:
                order.status = OrderStatus.PARTIAL
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """Obtiene orden por ID"""
        return self.orders.get(order_id)
    
    def get_active_orders(self, symbol: Optional[str] = None) -> List[Order]:
        """Órdenes activas (submitted/partial)"""
        orders = [o for o in self.orders.values() if o.is_active()]
        if symbol:
            orders = [o for o in orders if o.symbol == symbol]
        return orders
    
    def get_orders_by_status(self, status: OrderStatus) -> List[Order]:
        """Órdenes por estado"""
        return [o for o in self.orders.values() if o.status == status]
    
    def cancel_order(self, order_id: str) -> bool:
        """Cancela orden"""
        order = self.orders.get(order_id)
        if not order or not order.is_active():
            return False
        
        order.status = OrderStatus.CANCELLED
        order.cancelled_at = datetime.now()
        return True


class ExecutionEngine:
    """
    Motor de ejecución
    
    Uso:
        engine = ExecutionEngine(mode=ExecutionMode.PAPER_TRADING)
        
        # Colocar orden
        result = engine.place_order(
            symbol="BTCUSDT",
            side=OrderSide.BUY,
            quantity=0.01,
            price=85000
        )
        
        # Actualizar (en cada tick de mercado)
        engine.on_market_update({"BTCUSDT": {"price": 85050}})
        
        # Cancelar
        engine.cancel_order(result.order.id)
    """
    
    def __init__(
        self,
        mode: ExecutionMode = ExecutionMode.PAPER_TRADING,
        client: Optional[Any] = None  # BinanceClient (próxima capa)
    ):
        """
        Args:
            mode: PAPER_TRADING o LIVE
            client: Cliente de exchange (None = paper trading)
        """
        self.mode = mode
        self.client = client
        self.order_manager = OrderManager()
        
        # Paper trading: simular fills automáticos
        self.paper_auto_fill = True  # Fill automático cuando price alcanza
    
    def place_order(
        self,
        symbol: str,
        side: OrderSide,
        quantity: float,
        price: Optional[float] = None,
        order_type: OrderType = OrderType.LIMIT,
        reason: str = "",
        metadata: Optional[Dict] = None
    ) -> ExecutionResult:
        """
        Coloca orden en exchange (o simula)
        
        Args:
            symbol: Símbolo (ej: "BTCUSDT")
            side: BUY o SELL
            quantity: Cantidad en contratos
            price: Precio límite (None = market)
            order_type: LIMIT/MARKET/STOP_LOSS/TAKE_PROFIT
            reason: Descripción (para logging)
            metadata: Datos extra
        
        Returns:
            ExecutionResult con orden creada o error
        """
        # Validación básica
        if quantity <= 0:
            return ExecutionResult(
                success=False,
                error="Quantity must be > 0"
            )
        
        if order_type == OrderType.LIMIT and (price is None or price <= 0):
            return ExecutionResult(
                success=False,
                error="LIMIT order requires valid price"
            )
        
        # Crear orden
        order = Order(
            symbol=symbol,
            side=side,
            order_type=order_type,
            quantity=quantity,
            price=price or 0.0,
            reason=reason,
            metadata=metadata or {}
        )
        
        # Registrar
        self.order_manager.add_order(order)
        
        # Ejecutar según modo
        if self.mode == ExecutionMode.PAPER_TRADING:
            return self._execute_paper(order)
        else:
            return self._execute_live(order)
    
    def _execute_paper(self, order: Order) -> ExecutionResult:
        """Ejecuta en modo paper trading (simulación)"""
        # Market orders se llenan inmediatamente al precio actual
        if order.order_type == OrderType.MARKET:
            order.status = OrderStatus.FILLED
            order.filled_quantity = order.quantity
            order.remaining_quantity = 0
            order.avg_fill_price = order.price  # Asumimos fill al precio dado
            order.submitted_at = datetime.now()
            order.filled_at = datetime.now()
            
            fill = Fill(
                order_id=order.id,
                quantity=order.quantity,
                price=order.price
            )
            # NO usar add_fill aquí porque duplica el tracking
            self.order_manager.fills.append(fill)
            
            return ExecutionResult(
                success=True,
                order=order,
                fills=[fill]
            )
        
        # LIMIT orders quedan submitted
        order.status = OrderStatus.SUBMITTED
        order.submitted_at = datetime.now()
        
        return ExecutionResult(
            success=True,
            order=order
        )
    
    def _execute_live(self, order: Order) -> ExecutionResult:
        """Ejecuta en exchange real (próxima implementación)"""
        if self.client is None:
            return ExecutionResult(
                success=False,
                error="No exchange client configured"
            )
        
        # TODO: Implementar cuando tengamos BinanceClient
        # response = self.client.place_order(
        #     symbol=order.symbol,
        #     side=order.side.value,
        #     type=order.order_type.value,
        #     quantity=order.quantity,
        #     price=order.price
        # )
        
        return ExecutionResult(
            success=False,
            error="LIVE mode not implemented yet"
        )
    
    def cancel_order(self, order_id: str) -> ExecutionResult:
        """
        Cancela orden
        
        Args:
            order_id: ID de la orden
        
        Returns:
            ExecutionResult indicando éxito o fallo
        """
        order = self.order_manager.get_order(order_id)
        if not order:
            return ExecutionResult(
                success=False,
                error=f"Order {order_id} not found"
            )
        
        if not order.is_active():
            return ExecutionResult(
                success=False,
                error=f"Order {order_id} is not active (status: {order.status.value})"
            )
        
        # Paper trading: cancelar inmediatamente
        if self.mode == ExecutionMode.PAPER_TRADING:
            self.order_manager.cancel_order(order_id)
            return ExecutionResult(success=True, order=order)
        
        # Live: cancelar en exchange
        # TODO: Implementar cuando tengamos BinanceClient
        return ExecutionResult(
            success=False,
            error="LIVE cancel not implemented yet"
        )
    
    def cancel_all_orders(self, symbol: Optional[str] = None) -> List[ExecutionResult]:
        """Cancela todas las órdenes activas (opcionalmente de un símbolo)"""
        active_orders = self.order_manager.get_active_orders(symbol)
        results = []
        
        for order in active_orders:
            result = self.cancel_order(order.id)
            results.append(result)
        
        return results
    
    def on_market_update(self, snapshot: Dict[str, Dict]) -> None:
        """
        Actualiza fills en paper trading cuando price alcanza límite
        
        Args:
            snapshot: {symbol: {"price": float}}
        
        En paper trading, simula fills automáticos de LIMIT orders
        cuando el precio cruza el límite.
        """
        if self.mode != ExecutionMode.PAPER_TRADING or not self.paper_auto_fill:
            return
        
        for order in self.order_manager.get_active_orders():
            if order.order_type != OrderType.LIMIT:
                continue
            
            # Obtener precio actual del símbolo
            symbol_data = snapshot.get(order.symbol, {})
            current_price = symbol_data.get("price")
            
            if current_price is None:
                continue
            
            # Simular fill si precio cruza límite
            should_fill = False
            
            if order.side == OrderSide.BUY:
                # BUY limit: fill si price <= limit
                should_fill = current_price <= order.price
            else:
                # SELL limit: fill si price >= limit
                should_fill = current_price >= order.price
            
            if should_fill:
                # Fill completo al precio límite
                fill = Fill(
                    order_id=order.id,
                    quantity=order.remaining_quantity,
                    price=order.price
                )
                self.order_manager.add_fill(fill)
    
    def get_active_orders(self, symbol: Optional[str] = None) -> List[Order]:
        """Obtiene órdenes activas"""
        return self.order_manager.get_active_orders(symbol)
    
    def get_order(self, order_id: str) -> Optional[Order]:
        """Obtiene orden por ID"""
        return self.order_manager.get_order(order_id)
    
    def get_fills(self, order_id: Optional[str] = None) -> List[Fill]:
        """Obtiene fills (opcionalmente de una orden específica)"""
        fills = self.order_manager.fills
        if order_id:
            fills = [f for f in fills if f.order_id == order_id]
        return fills
    
    def get_execution_summary(self) -> Dict[str, Any]:
        """Resumen del estado de ejecución"""
        all_orders = list(self.order_manager.orders.values())
        
        return {
            "mode": self.mode.value,
            "total_orders": len(all_orders),
            "active_orders": len(self.order_manager.get_active_orders()),
            "filled_orders": len(self.order_manager.get_orders_by_status(OrderStatus.FILLED)),
            "cancelled_orders": len(self.order_manager.get_orders_by_status(OrderStatus.CANCELLED)),
            "total_fills": len(self.order_manager.fills),
            "orders_by_status": {
                status.value: len(self.order_manager.get_orders_by_status(status))
                for status in OrderStatus
            }
        }
