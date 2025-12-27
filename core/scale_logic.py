"""
Scale Logic - Escalás por lectura, no por grid
"""


class ScaleLogic:
    """
    Decide CUÁNDO agregar size
    No es grid, es lectura del mercado
    """
    
    def __init__(self):
        # Parámetros de spacing
        self.HIGH_CONFIDENCE_SPACING = 0.08   # 8% más cerca
        self.MEDIUM_CONFIDENCE_SPACING = 0.12  # 12% spacing
        self.LOW_CONFIDENCE_SPACING = 0.18     # 18% más separado
        
        # Límites
        self.MAX_SCALES = 4  # Máximo 4 entradas totales
    
    def allow_add(
        self,
        momentum_decay: bool,
        last_candle_weaker: bool,
        acceleration_against: bool,
        num_entries: int
    ) -> bool:
        """
        Reglas EXACTAS de escalado
        
        Args:
            momentum_decay: El impulso está muriendo
            last_candle_weaker: Última vela más débil
            acceleration_against: Aceleración en contra
            num_entries: Número actual de entradas
            
        Returns:
            True si se permite agregar
        """
        # No más de MAX_SCALES entradas
        if num_entries >= self.MAX_SCALES:
            return False
        
        # Si hay aceleración contra, NO agregar
        if acceleration_against:
            return False
        
        # Condiciones para agregar:
        # 1. Momentum decayendo Y vela más débil
        if momentum_decay and last_candle_weaker:
            return True
        
        return False
    
    def compute_spacing(self, confidence: float, atr: float) -> float:
        """
        Spacing adaptativo basado en confianza
        
        Args:
            confidence: Confianza del setup (0-1)
            atr: ATR actual para volatilidad
            
        Returns:
            Distancia al siguiente nivel
        """
        if confidence > 0.6:
            spacing_pct = self.HIGH_CONFIDENCE_SPACING
        elif confidence > 0.4:
            spacing_pct = self.MEDIUM_CONFIDENCE_SPACING
        else:
            spacing_pct = self.LOW_CONFIDENCE_SPACING
        
        # Usar ATR como base
        return atr * spacing_pct
    
    def should_stop_scaling(
        self,
        num_entries: int,
        current_loss_pct: float,
        max_loss_threshold: float = 0.015  # 1.5%
    ) -> bool:
        """
        ¿Debe dejar de escalar?
        
        Args:
            num_entries: Número de entradas
            current_loss_pct: Pérdida actual en %
            max_loss_threshold: Umbral de pérdida
            
        Returns:
            True si debe dejar de escalar
        """
        # Si ya alcanzó el máximo
        if num_entries >= self.MAX_SCALES:
            return True
        
        # Si la pérdida supera el umbral
        if abs(current_loss_pct) > max_loss_threshold:
            return True
        
        return False
    
    def evaluate_scale_quality(
        self,
        price_improvement: float,
        volume_absorption: bool,
        spread_normalized: bool
    ) -> str:
        """
        Evalúa la calidad de la oportunidad de escala
        
        Args:
            price_improvement: Mejora de precio vs último entry
            volume_absorption: Hay absorción visible
            spread_normalized: El spread está normal
            
        Returns:
            "EXCELLENT", "GOOD", "POOR"
        """
        score = 0
        
        if price_improvement > 0.003:  # >0.3% mejor
            score += 2
        elif price_improvement > 0.001:  # >0.1% mejor
            score += 1
        
        if volume_absorption:
            score += 1
        
        if spread_normalized:
            score += 1
        
        if score >= 3:
            return "EXCELLENT"
        elif score >= 2:
            return "GOOD"
        else:
            return "POOR"
