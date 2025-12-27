"""
Market Context - Lectura del mercado
Lee QUÉ está pasando, NO decide trades
"""
from dataclasses import dataclass
from typing import Dict, Optional


@dataclass
class MarketContext:
    """
    Representa el estado actual del mercado
    Todas las decisiones parten de aquí
    """
    symbol: str
    current_price: float
    
    # Estados de mercado
    volatility_state: str        # "LOW", "NORMAL", "HIGH"
    trend_state: str             # "BULL", "BEAR", "NEUTRAL"
    
    # Condiciones de setup
    expansion_detected: bool     # Movimiento brusco detectado
    momentum_decay: bool         # El impulso está muriendo
    absorption_detected: bool    # El mercado está absorbiendo el exceso
    
    # Datos técnicos
    atr_1m: Optional[float] = None
    atr_15m: Optional[float] = None
    ma200_distance: Optional[float] = None
    adx_value: Optional[float] = None
    
    # Confianza agregada
    confidence: float = 0.0

    def is_reactive_opportunity(self) -> bool:
        """
        Mercado apto para probes tras exceso
        
        Traducción directa:
        "mercado neutral, baja vol, aparece caída fuerte + absorción"
        """
        return (
            self.volatility_state in ["LOW", "NORMAL"]
            and self.expansion_detected
            and self.momentum_decay
        )
    
    def is_low_volatility(self) -> bool:
        """Volatilidad baja = entornos controlados"""
        return self.volatility_state == "LOW"
    
    def has_absorption(self) -> bool:
        """Hay absorción visible en el precio"""
        return self.absorption_detected
    
    def assess_confidence(self) -> float:
        """
        Evalúa la confianza del setup basado en condiciones
        0.0 - 1.0
        """
        score = 0.0
        
        # Volatilidad controlada = +30%
        if self.volatility_state == "LOW":
            score += 0.30
        elif self.volatility_state == "NORMAL":
            score += 0.15
        
        # Expansión detectada = +25%
        if self.expansion_detected:
            score += 0.25
        
        # Momentum decayendo = +25%
        if self.momentum_decay:
            score += 0.25
        
        # Absorción visible = +20%
        if self.absorption_detected:
            score += 0.20
        
        self.confidence = min(score, 1.0)
        return self.confidence
    
    def explain_conditions(self) -> str:
        """Explica detalladamente por qué se clasificó así"""
        output = []
        output.append("🔍 ANÁLISIS DE CONDICIONES:")
        output.append("")
        
        # Volatilidad
        if self.atr_1m:
            atr_pct = (self.atr_1m / self.current_price) * 100
            output.append(f"Volatilidad: {self.volatility_state}")
            output.append(f"  ATR 1m: ${self.atr_1m:.2f} ({atr_pct:.2f}% del precio)")
            if self.volatility_state == "LOW":
                output.append(f"  ✓ Condición controlada, ideal para setups precisos")
            elif self.volatility_state == "HIGH":
                output.append(f"  ⚠️ Demasiada volatilidad, riesgo de whipsaw")
        output.append("")
        
        # Tendencia
        output.append(f"Tendencia: {self.trend_state}")
        if self.ma200_distance is not None:
            output.append(f"  Distancia a MA200: {self.ma200_distance:.2f}%")
        if self.trend_state == "NEUTRAL":
            output.append(f"  → Timeframes no alineados, búsqueda de reversión")
        elif self.trend_state == "BULL":
            output.append(f"  → Tendencia alcista, buscar pullbacks largos")
        else:
            output.append(f"  → Tendencia bajista, buscar pullbacks cortos")
        output.append("")
        
        # Expansión
        output.append(f"Expansión detectada: {self.expansion_detected}")
        if self.expansion_detected:
            output.append(f"  ✓ Precio se alejó de MA200 ({abs(self.ma200_distance or 0):.2f}%)")
            output.append(f"  → Posible sobre-extensión, atento a reversión")
        else:
            output.append(f"  ✗ Precio cerca de MA200, sin exceso claro")
            output.append(f"  → Esperando movimiento más definido")
        output.append("")
        
        # Momentum Decay
        output.append(f"Momentum Decay: {self.momentum_decay}")
        if self.adx_value:
            output.append(f"  ADX: {self.adx_value:.1f}")
        if self.momentum_decay:
            output.append(f"  ✓ Impulso muriendo tras expansión")
            output.append(f"  → Ventana para entrada anticipada")
        else:
            if not self.expansion_detected:
                output.append(f"  ✗ No hubo expansión previa para que decaiga")
            elif self.adx_value and self.adx_value > 30:
                output.append(f"  ✗ ADX alto, impulso aún fuerte")
                output.append(f"  → Esperar debilitamiento del momentum")
        output.append("")
        
        # Absorción
        output.append(f"Absorción visible: {self.absorption_detected}")
        if self.absorption_detected:
            output.append(f"  ✓ Precio revirtiendo hacia MA200")
            output.append(f"  → Señal de que el exceso se está corrigiendo")
        else:
            output.append(f"  ✗ Sin señales de absorción")
            output.append(f"  → Precio no muestra intención de revertir")
        output.append("")
        
        # Confianza agregada
        output.append(f"Confianza total: {self.confidence:.1%}")
        output.append("  Componentes:")
        
        if self.volatility_state == "LOW":
            output.append("    +30% Volatilidad baja")
        elif self.volatility_state == "NORMAL":
            output.append("    +15% Volatilidad normal")
        
        if self.expansion_detected:
            output.append("    +25% Expansión detectada")
        
        if self.momentum_decay:
            output.append("    +25% Momentum decayendo")
        
        if self.absorption_detected:
            output.append("    +20% Absorción visible")
        
        return "\n".join(output)
    
    @classmethod
    def from_indicators(cls, symbol: str, indicators_1m: Dict, 
                       indicators_15m: Dict, trend_classification: Dict) -> 'MarketContext':
        """
        Construye MarketContext desde los indicadores existentes
        """
        price = indicators_1m['close']
        
        # Determinar volatilidad
        atr_1m = indicators_1m.get('atr', 0)
        atr_pct = (atr_1m / price) * 100 if atr_1m else 0
        
        if atr_pct < 0.3:
            vol_state = "LOW"
        elif atr_pct < 0.6:
            vol_state = "NORMAL"
        else:
            vol_state = "HIGH"
        
        # Determinar trend
        trend_1m = trend_classification['1m']['trend']
        trend_15m = trend_classification['15m']['trend']
        
        if trend_1m == trend_15m:
            trend_state = "BULL" if trend_1m == "bullish" else "BEAR"
        else:
            trend_state = "NEUTRAL"
        
        # Detectar expansión (precio lejos de MA200)
        ma200_distance = abs(indicators_1m.get('ma200_distance_pct', 0))
        expansion = ma200_distance > 0.15  # Más de 0.15% lejos
        
        # Detectar momentum decay (ADX bajo pero hubo movimiento)
        adx = indicators_1m.get('adx', 0)
        momentum_decay = expansion and adx < 30
        
        # Detectar absorción (precio volviendo hacia MA200)
        ma200_dist = indicators_1m.get('ma200_distance_pct', 0)
        absorption = abs(ma200_dist) < 0.5 and expansion
        
        ctx = cls(
            symbol=symbol,
            current_price=price,
            volatility_state=vol_state,
            trend_state=trend_state,
            expansion_detected=expansion,
            momentum_decay=momentum_decay,
            absorption_detected=absorption,
            atr_1m=atr_1m,
            atr_15m=indicators_15m.get('atr'),
            ma200_distance=ma200_dist,
            adx_value=adx
        )
        
        ctx.assess_confidence()
        return ctx
    
    def __str__(self) -> str:
        return (
            f"MarketContext({self.symbol})\n"
            f"  Price: ${self.current_price:,.2f}\n"
            f"  Volatility: {self.volatility_state}\n"
            f"  Trend: {self.trend_state}\n"
            f"  Expansion: {self.expansion_detected}\n"
            f"  Momentum Decay: {self.momentum_decay}\n"
            f"  Absorption: {self.absorption_detected}\n"
            f"  Confidence: {self.confidence:.2%}"
        )
