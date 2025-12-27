"""
Advanced Risk Manager - Gestión de riesgo para operativa real
Controla cuánto daño puede hacer una posición
NO decide entradas ni salidas, solo autoriza o bloquea
"""
from .risk_limits import RiskLimits


class AdvancedRiskManager:
    """
    Gestor de riesgo profesional
    
    Principios:
    - El primer fill nunca te mata
    - Riesgo acotado en USD reales
    - Multi-símbolo sin sobrecarga
    - Puede aguantar, escalar, aliviar, salir
    """
    
    def __init__(self, balance_usd: float, limits: RiskLimits):
        self.balance = balance_usd
        self.limits = limits
        
        # Validar límites
        self.limits.validate()
        
        # Tracking por símbolo
        self.symbol_risk: dict = {}  # {symbol: current_risk_usd}
        self.total_risk_usd = 0.0
    
    def update_balance(self, new_balance_usd: float):
        """Actualiza el balance disponible"""
        self.balance = new_balance_usd
    
    # ============================================
    # AUTORIZACIONES
    # ============================================
    
    def can_open_probe(self, current_risk_usd: float) -> bool:
        """
        ¿Se puede abrir un probe?
        Verifica que el probe no exceda límites
        """
        new_total_risk = self.total_risk_usd + self.limits.probe_risk_usd
        return new_total_risk <= self.limits.max_risk_usd
    
    def can_add_position(self, current_risk_usd: float, additional_risk_usd: float = 0) -> bool:
        """
        ¿Se puede agregar a la posición?
        Verifica límites antes de escalar
        """
        new_risk = current_risk_usd + additional_risk_usd
        return new_risk < self.limits.max_risk_usd
    
    def can_open_symbol(self, symbol: str, probe_risk_usd: float) -> bool:
        """
        ¿Se puede abrir posición en este símbolo?
        Verifica exposure por símbolo
        """
        current_symbol_risk = self.symbol_risk.get(symbol, 0.0)
        new_symbol_risk = current_symbol_risk + probe_risk_usd
        
        return new_symbol_risk <= self.limits.max_symbol_exposure_usd
    
    # ============================================
    # KILL SWITCHES
    # ============================================
    
    def should_force_exit(self, current_risk_usd: float) -> bool:
        """
        Kill switch absoluto
        Si el riesgo está fuera de control, CERRAR YA
        """
        return current_risk_usd >= self.limits.max_risk_usd
    
    def should_reduce_exposure(self) -> bool:
        """
        ¿Está cerca del límite total?
        Señal de alerta para ser más conservador
        """
        return self.total_risk_usd >= self.limits.max_risk_usd * 0.8
    
    # ============================================
    # TOMA DE GANANCIAS
    # ============================================
    
    def should_take_partial(
        self,
        unrealized_pnl_usd: float,
        position_notional_usd: float
    ) -> bool:
        """
        Regla directa de operativa real:
        Si la mitad del PnL ya representa >threshold del balance
        
        Args:
            unrealized_pnl_usd: PnL flotante
            position_notional_usd: Valor nocional de la posición
        """
        threshold = self.balance * self.limits.balance_partial_threshold
        return unrealized_pnl_usd >= threshold
    
    def should_close_full(
        self,
        unrealized_pnl_usd: float,
        peak_pnl_usd: float
    ) -> bool:
        """
        ¿Cerrar completamente?
        Si el PnL cayó mucho desde el peak
        """
        if peak_pnl_usd <= 0:
            return False
        
        drawdown_from_peak = (peak_pnl_usd - unrealized_pnl_usd) / peak_pnl_usd
        return drawdown_from_peak > 0.5  # Perdió 50% desde el peak
    
    # ============================================
    # TRACKING
    # ============================================
    
    def register_position_opened(self, symbol: str, risk_usd: float):
        """Registra que se abrió posición en un símbolo"""
        if symbol not in self.symbol_risk:
            self.symbol_risk[symbol] = 0.0
        
        self.symbol_risk[symbol] += risk_usd
        self.total_risk_usd += risk_usd
    
    def register_position_closed(self, symbol: str):
        """Registra que se cerró posición en un símbolo"""
        if symbol in self.symbol_risk:
            self.total_risk_usd -= self.symbol_risk[symbol]
            self.symbol_risk[symbol] = 0.0
    
    def update_symbol_risk(self, symbol: str, new_risk_usd: float):
        """Actualiza el riesgo de un símbolo específico"""
        old_risk = self.symbol_risk.get(symbol, 0.0)
        delta = new_risk_usd - old_risk
        
        self.symbol_risk[symbol] = new_risk_usd
        self.total_risk_usd += delta
    
    # ============================================
    # INFORMACIÓN
    # ============================================
    
    def get_risk_status(self) -> dict:
        """Retorna estado completo del riesgo"""
        return {
            'balance_usd': self.balance,
            'total_risk_usd': self.total_risk_usd,
            'total_risk_pct': (self.total_risk_usd / self.balance) * 100 if self.balance > 0 else 0,
            'max_risk_usd': self.limits.max_risk_usd,
            'available_risk_usd': self.limits.max_risk_usd - self.total_risk_usd,
            'symbol_risks': self.symbol_risk.copy(),
            'num_active_symbols': len([v for v in self.symbol_risk.values() if v > 0])
        }
    
    def get_available_probe_size(self) -> float:
        """Retorna cuánto puede arriesgar en el próximo probe"""
        available = self.limits.max_risk_usd - self.total_risk_usd
        return min(available, self.limits.probe_risk_usd)
    
    def explain_limits(self) -> str:
        """Explica los límites configurados"""
        output = []
        output.append("⚙️ LÍMITES DE RIESGO CONFIGURADOS:")
        output.append("")
        output.append(f"Balance:              ${self.balance:,.2f}")
        output.append(f"Max Risk Total:       ${self.limits.max_risk_usd:.2f} ({(self.limits.max_risk_usd/self.balance)*100:.2f}%)")
        output.append(f"Max Exposure/Symbol:  ${self.limits.max_symbol_exposure_usd:.2f}")
        output.append(f"Probe Risk:           ${self.limits.probe_risk_usd:.2f}")
        output.append(f"Max Additions:        {self.limits.max_additions}")
        output.append(f"Partial TP Threshold: {self.limits.balance_partial_threshold:.1%} del balance")
        output.append("")
        output.append("Estado actual:")
        output.append(f"  Riesgo en uso:      ${self.total_risk_usd:.2f}")
        output.append(f"  Disponible:         ${self.limits.max_risk_usd - self.total_risk_usd:.2f}")
        output.append(f"  Símbolos activos:   {len([v for v in self.symbol_risk.values() if v > 0])}")
        
        return "\n".join(output)
