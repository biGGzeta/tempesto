"""
Session Manager - Controla CUÁNDO operar y CUÁNDO parar

Replica exactamente:
"Cuando ya hice el día, paro"
"Si pierdo X%, reviso y paro"
"""
from dataclasses import dataclass
from typing import Dict


@dataclass
class SessionState:
    """
    Estado de la sesión de trading
    """
    session_pnl_usd: float = 0.0
    session_pnl_pct: float = 0.0
    trades_count: int = 0
    winners: int = 0
    losers: int = 0
    active_positions: int = 0
    balance: float = 0.0


class SessionManager:
    """
    Gestiona el estado de la sesión y decide cuándo pausar
    
    Criterios de pausa:
    - Pérdida máxima alcanzada (ej: -2% balance)
    - Profit objetivo alcanzado (ej: +1% balance)
    - Máximo de trades alcanzado
    """

    def __init__(
        self,
        initial_balance: float,
        max_loss_pct: float = 2.0,
        target_profit_pct: float = 1.0,
        max_trades_per_session: int = 10,
    ):
        """
        Args:
            initial_balance: Balance inicial de la sesión
            max_loss_pct: Pérdida máxima antes de pausar (%)
            target_profit_pct: Profit objetivo antes de pausar (%)
            max_trades_per_session: Máximo de trades en la sesión
        """
        self.initial_balance = initial_balance
        self.max_loss_pct = max_loss_pct
        self.target_profit_pct = target_profit_pct
        self.max_trades_per_session = max_trades_per_session
        
        self.state = SessionState(balance=initial_balance)
        self._paused = False
        self._pause_reason = None

    # ---------------- UPDATE ----------------

    def update(self, market_snapshot: Dict) -> None:
        """
        Actualiza el estado de la sesión con datos de mercado
        
        Args:
            market_snapshot: Dict con datos de todos los símbolos
                {
                    symbol: {
                        position_state: {...},
                        ...
                    }
                }
        """
        # Calcular PnL total de posiciones
        total_pnl_usd = 0.0
        active_count = 0
        
        for symbol_data in market_snapshot.values():
            if "position_state" in symbol_data:
                pos_state = symbol_data["position_state"]
                if pos_state.get("is_open", False):
                    total_pnl_usd += pos_state.get("unrealized_pnl_usd", 0.0)
                    active_count += 1
        
        # Actualizar estado
        self.state.session_pnl_usd = total_pnl_usd
        self.state.session_pnl_pct = (total_pnl_usd / self.initial_balance) * 100
        self.state.active_positions = active_count
        self.state.balance = self.initial_balance + total_pnl_usd

    # ---------------- CONTROL ----------------

    def should_pause(self) -> bool:
        """
        ¿Debe pausar la sesión?
        
        Returns:
            True si debe pausar, False si puede continuar
        """
        if self._paused:
            return True
        
        # Pérdida máxima alcanzada
        if self.state.session_pnl_pct <= -self.max_loss_pct:
            self._pause("Max loss reached")
            return True
        
        # Profit objetivo alcanzado
        if self.state.session_pnl_pct >= self.target_profit_pct:
            self._pause("Target profit reached")
            return True
        
        # Máximo de trades alcanzado
        if self.state.trades_count >= self.max_trades_per_session:
            self._pause("Max trades reached")
            return True
        
        return False

    def _pause(self, reason: str) -> None:
        """Pausa la sesión con razón"""
        self._paused = True
        self._pause_reason = reason

    def is_paused(self) -> bool:
        """¿Está pausada la sesión?"""
        return self._paused

    def get_pause_reason(self) -> str:
        """Obtiene la razón de pausa"""
        return self._pause_reason or "Not paused"

    # ---------------- REGISTRO DE TRADES ----------------

    def register_trade_opened(self) -> None:
        """Registra apertura de trade"""
        self.state.trades_count += 1

    def register_trade_closed(self, pnl_usd: float) -> None:
        """Registra cierre de trade"""
        if pnl_usd > 0:
            self.state.winners += 1
        else:
            self.state.losers += 1

    # ---------------- HELPERS ----------------

    def get_state_summary(self) -> str:
        """Resumen legible del estado de sesión"""
        output = []
        output.append("=" * 80)
        output.append("📊 SESSION STATE")
        output.append("=" * 80)
        output.append(f"Balance:         ${self.state.balance:.2f} (initial: ${self.initial_balance:.2f})")
        output.append(f"PnL:             ${self.state.session_pnl_usd:.2f} ({self.state.session_pnl_pct:+.2f}%)")
        output.append(f"Active pos:      {self.state.active_positions}")
        output.append(f"Trades:          {self.state.trades_count} / {self.max_trades_per_session}")
        output.append(f"W/L:             {self.state.winners}W / {self.state.losers}L")
        output.append("")
        output.append(f"Status:          {'PAUSED' if self._paused else 'ACTIVE'}")
        if self._paused:
            output.append(f"Reason:          {self._pause_reason}")
        output.append("=" * 80)
        
        return "\n".join(output)

    def reset(self) -> None:
        """Resetea la sesión"""
        self.state = SessionState(balance=self.initial_balance)
        self._paused = False
        self._pause_reason = None
