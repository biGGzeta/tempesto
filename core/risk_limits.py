"""
Risk Limits - Define los límites de riesgo para operativa real
NO estrategia, solo límites hard
"""
from dataclasses import dataclass


@dataclass
class RiskLimits:
    """
    Límites de riesgo absolutos
    Estos son tus barreras de supervivencia
    """
    max_risk_usd: float          # Riesgo máximo total (ej: 4 USD)
    max_symbol_exposure_usd: float  # Exposición máxima por símbolo
    probe_risk_usd: float        # Riesgo del probe inicial (ej: 0.5 USD)
    max_additions: int           # Cuántas escaladas permitidas (ej: 3)
    
    balance_partial_threshold: float = 0.01  # 1% del balance = tomar parcial
    
    def validate(self):
        """Valida que los límites sean coherentes"""
        assert self.probe_risk_usd < self.max_risk_usd, "Probe risk debe ser menor que max risk"
        assert self.max_risk_usd < self.max_symbol_exposure_usd, "Max risk debe ser menor que exposure"
        assert self.max_additions > 0, "Debe permitir al menos 1 adición"
        assert 0 < self.balance_partial_threshold < 1, "Threshold de parcial debe estar entre 0 y 1"
    
    @classmethod
    def conservative(cls, balance_usd: float) -> 'RiskLimits':
        """Preset conservador - para cuentas pequeñas"""
        return cls(
            max_risk_usd=balance_usd * 0.01,      # 1% máximo
            max_symbol_exposure_usd=balance_usd * 0.15,  # 15% exposure
            probe_risk_usd=balance_usd * 0.0025,  # 0.25% probe
            max_additions=4,
            balance_partial_threshold=0.01
        )
    
    @classmethod
    def moderate(cls, balance_usd: float) -> 'RiskLimits':
        """Preset moderado - balance normal"""
        return cls(
            max_risk_usd=balance_usd * 0.02,      # 2% máximo
            max_symbol_exposure_usd=balance_usd * 0.20,
            probe_risk_usd=balance_usd * 0.005,   # 0.5% probe
            max_additions=3,
            balance_partial_threshold=0.01
        )
    
    @classmethod
    def aggressive(cls, balance_usd: float) -> 'RiskLimits':
        """Preset agresivo - solo para cuentas grandes"""
        return cls(
            max_risk_usd=balance_usd * 0.03,      # 3% máximo
            max_symbol_exposure_usd=balance_usd * 0.25,
            probe_risk_usd=balance_usd * 0.0075,  # 0.75% probe
            max_additions=3,
            balance_partial_threshold=0.015
        )
