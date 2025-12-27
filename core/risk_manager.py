"""
Core Risk Manager - Regla madre de supervivencia
"""


class CoreRiskManager:
    """
    Gestiona el riesgo del ciclo completo
    
    Principios:
    - Si el primer fill ya duele, algo está mal
    - Si un parcial me libera presión, lo tomo
    - Nunca comprometer más del 1% en un setup
    """
    
    def __init__(self, balance: float):
        self.balance = balance
        
        # Límites de riesgo
        self.MAX_PROBE_RISK_PCT = 0.005   # 0.5% para el probe inicial
        self.MAX_TOTAL_RISK_PCT = 0.01    # 1.0% máximo total
        self.PARTIAL_TP_THRESHOLD = 0.01  # 1.0% de ganancia = tomar parcial
    
    def max_probe_risk(self) -> float:
        """
        Riesgo máximo aceptable del primer fill
        
        Returns:
            USD de riesgo para el probe
        """
        return self.balance * self.MAX_PROBE_RISK_PCT
    
    def max_total_risk(self) -> float:
        """
        Invalida el setup si se supera esto
        
        Returns:
            USD de riesgo máximo total
        """
        return self.balance * self.MAX_TOTAL_RISK_PCT
    
    def allow_scale(self, current_risk: float) -> bool:
        """
        ¿Se permite agregar más size?
        
        Args:
            current_risk: Riesgo actual en USD
            
        Returns:
            True si se puede escalar
        """
        return current_risk < self.max_total_risk()
    
    def should_take_partial(self, realized_pnl: float, unrealized_pnl: float) -> bool:
        """
        TP parcial si supera umbral
        
        Args:
            realized_pnl: PnL ya realizado
            unrealized_pnl: PnL flotante actual
            
        Returns:
            True si debe tomar parcial
        """
        total_pnl = realized_pnl + unrealized_pnl
        threshold = self.balance * self.PARTIAL_TP_THRESHOLD
        
        return total_pnl >= threshold
    
    def calculate_probe_size(self, stop_distance: float, price: float) -> float:
        """
        Calcula el tamaño del probe inicial
        
        Args:
            stop_distance: Distancia al stop en USD
            price: Precio de entrada
            
        Returns:
            Tamaño en contratos
        """
        risk_usd = self.max_probe_risk()
        
        # Riesgo = size * stop_distance
        # size = risk / stop_distance
        size = risk_usd / stop_distance
        
        return size
    
    def calculate_scale_size(self, confidence: float, probe_size: float) -> float:
        """
        Calcula el tamaño de una escala adicional
        
        Args:
            confidence: Confianza del setup (0-1)
            probe_size: Tamaño del probe inicial
            
        Returns:
            Tamaño para la escala
        """
        # El size crece con la confianza
        # Confianza alta = size más grande
        if confidence >= 0.7:
            multiplier = 2.0  # 2x el probe
        elif confidence >= 0.5:
            multiplier = 1.5  # 1.5x el probe
        else:
            multiplier = 1.0  # Igual al probe
        
        return probe_size * multiplier
    
    def invalidate_setup(self, current_risk: float) -> bool:
        """
        ¿Se debe invalidar el setup por riesgo excesivo?
        
        Args:
            current_risk: Riesgo actual acumulado
            
        Returns:
            True si debe cerrar todo
        """
        return current_risk > self.max_total_risk()
    
    def suggest_partial_size(self, total_size: float) -> float:
        """
        Sugiere el tamaño del parcial a cerrar
        
        Args:
            total_size: Tamaño total de la posición
            
        Returns:
            Tamaño a cerrar (50% típicamente)
        """
        return total_size * 0.5  # Cerrar 50%
    
    def update_balance(self, new_balance: float):
        """Actualiza el balance disponible"""
        self.balance = new_balance
