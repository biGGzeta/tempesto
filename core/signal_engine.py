"""
Signal Engine - Decide si se permite iniciar ciclo
No hay magia. No hay RSI acá.
"""
from .market_context import MarketContext


class SignalEngine:
    """
    Motor de decisión pura
    Decide SI se permite iniciar ciclo, no CÓMO ejecutarlo
    """
    
    def __init__(self, min_confidence: float = 0.4):
        self.min_confidence = min_confidence
    
    def allow_probe(self, ctx: MarketContext) -> bool:
        """
        ¿Se permite iniciar un probe?
        
        Reglas:
        1. Mercado debe estar en condiciones reactivas
        2. Confianza mínima
        """
        if not ctx.is_reactive_opportunity():
            return False
        
        if ctx.confidence < self.min_confidence:
            return False
        
        return True
    
    def should_wait(self, ctx: MarketContext) -> bool:
        """
        ¿Debemos esperar antes de actuar?
        
        Casos:
        - Volatilidad demasiado alta
        - No hay absorción clara
        """
        if ctx.volatility_state == "HIGH":
            return True
        
        if not ctx.absorption_detected:
            return True
        
        return False
    
    def evaluate_side(self, ctx: MarketContext) -> str:
        """
        Determina la dirección del probe
        
        Returns:
            "LONG" o "SHORT"
        """
        # Si hay expansión bajista con absorción -> probe LONG
        if ctx.trend_state == "BEAR" and ctx.absorption_detected:
            return "LONG"
        
        # Si hay expansión alcista con absorción -> probe SHORT
        if ctx.trend_state == "BULL" and ctx.absorption_detected:
            return "SHORT"
        
        # Default: contra-tendencia en neutral
        if ctx.ma200_distance and ctx.ma200_distance < 0:
            return "LONG"  # Precio bajo MA200
        else:
            return "SHORT"  # Precio sobre MA200
    
    def get_setup_quality(self, ctx: MarketContext) -> str:
        """
        Clasifica la calidad del setup
        
        Returns:
            "EXCELLENT", "GOOD", "ACCEPTABLE", "POOR"
        """
        conf = ctx.confidence
        
        if conf >= 0.75:
            return "EXCELLENT"
        elif conf >= 0.60:
            return "GOOD"
        elif conf >= 0.40:
            return "ACCEPTABLE"
        else:
            return "POOR"
    
    def explain_decision(self, ctx: MarketContext) -> str:
        """
        Explica por qué se permite o no un probe
        """
        output = []
        output.append("📊 EVALUACIÓN DE SETUP:")
        output.append("")
        
        # Condiciones reactivas
        is_reactive = ctx.is_reactive_opportunity()
        output.append(f"¿Es oportunidad reactiva? {is_reactive}")
        
        if not is_reactive:
            output.append("  Razones:")
            if ctx.volatility_state == "HIGH":
                output.append("    ✗ Volatilidad HIGH (requiere LOW o NORMAL)")
            if not ctx.expansion_detected:
                output.append("    ✗ No hay expansión detectada")
            if not ctx.momentum_decay:
                output.append("    ✗ Momentum no está decayendo")
        else:
            output.append("  ✓ Volatilidad controlada + Expansión + Momentum decay")
        output.append("")
        
        # Confianza mínima
        meets_confidence = ctx.confidence >= self.min_confidence
        output.append(f"¿Confianza suficiente? {meets_confidence}")
        output.append(f"  Actual: {ctx.confidence:.1%} (mínimo: {self.min_confidence:.1%})")
        
        if not meets_confidence:
            needed = self.min_confidence - ctx.confidence
            output.append(f"  ✗ Falta {needed:.1%} de confianza")
        else:
            output.append(f"  ✓ Supera umbral mínimo")
        output.append("")
        
        # Decisión final
        allow = self.allow_probe(ctx)
        quality = self.get_setup_quality(ctx)
        side = self.evaluate_side(ctx)
        
        output.append("DECISIÓN:")
        if allow:
            output.append(f"  ✅ PERMITIR PROBE {side}")
            output.append(f"  Calidad: {quality}")
            output.append("")
            output.append("  Razonamiento:")
            output.append("    → Condiciones reactivas cumplidas")
            output.append("    → Confianza supera mínimo requerido")
            output.append("    → Setup tiene potencial de reversión")
        else:
            output.append(f"  ⏸️ NO OPERAR - Esperando mejores condiciones")
            output.append(f"  Calidad: {quality}")
            output.append("")
            output.append("  Qué falta:")
            
            if not is_reactive:
                if ctx.volatility_state == "HIGH":
                    output.append("    • Volatilidad debe bajar a LOW/NORMAL")
                if not ctx.expansion_detected:
                    output.append("    • Precio debe alejarse más de MA200 (>0.15%)")
                if not ctx.momentum_decay:
                    output.append("    • Necesita expansión previa + ADX < 30")
            
            if not meets_confidence:
                output.append(f"    • Confianza debe subir a mínimo {self.min_confidence:.1%}")
        
        return "\n".join(output)