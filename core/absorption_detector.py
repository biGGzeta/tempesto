"""
Absorption Detector - Detecta micro-estructuras de absorción
Traduce lectura discrecional a métricas cuantificables

NO es RSI < 30
ES: velas grandes → mechas → vela chica → retest débil
"""
from typing import Dict, List
from dataclasses import dataclass


@dataclass
class AbsorptionSignals:
    """Señales individuales de absorción"""
    exhaustion: bool        # Movimiento rápido previo (2-3%)
    compression: bool       # Velas pierden cuerpo
    wick_absorption: bool   # Mechas grandes = órdenes absorbiendo
    range_stall: bool       # Rango no se expande
    weak_retest: bool       # Retest sin convicción


class AbsorptionDetector:
    """
    Detecta absorción de mercado mediante 5 señales micro-estructurales
    
    Filosofía:
    - NO es indicador técnico
    - ES lectura de price action
    - Traduce lo que hacés manual a código
    
    Uso:
        detector = AbsorptionDetector()
        
        result = detector.detect(candles, direction="LONG")
        
        if result["is_absorption"]:
            # Setup válido para entrar/agregar
    """
    
    def __init__(
        self,
        exhaustion_threshold: float = 2.0,     # % movimiento para exhaustion
        exhaustion_window: int = 4,            # Velas para medir exhaustion
        compression_threshold: float = 0.6,    # Body < 60% del avg = compresión
        compression_lookback: int = 5,         # Velas para medir compresión
        wick_threshold: float = 1.5,           # Wicks > 1.5x body = absorción
        range_threshold: float = 1.2,          # Max range < 1.2x avg = stall
        range_lookback: int = 4,               # Velas para medir range stall
        min_score: int = 3                     # Score mínimo (de 5) para validar
    ):
        self.exhaustion_threshold = exhaustion_threshold
        self.exhaustion_window = exhaustion_window
        self.compression_threshold = compression_threshold
        self.compression_lookback = compression_lookback
        self.wick_threshold = wick_threshold
        self.range_threshold = range_threshold
        self.range_lookback = range_lookback
        self.min_score = min_score
    
    # ============================================
    # SEÑALES INDIVIDUALES
    # ============================================
    
    def body_compression(self, candles: List[Dict]) -> bool:
        """
        1️⃣ Body Compression - Las velas pierden cuerpo
        
        Detecta: velas grandes → vela chica
        Significa: momentum muere, indecisión real
        
        Args:
            candles: Lista de velas
        
        Returns:
            True si hay compresión de cuerpo
        """
        if len(candles) < self.compression_lookback:
            return False
        
        # Calcular cuerpos
        bodies = [
            abs(c["close"] - c["open"]) 
            for c in candles[-self.compression_lookback:]
        ]
        
        # Promedio de anteriores (excluir última)
        avg_body = sum(bodies[:-1]) / (len(bodies) - 1) if len(bodies) > 1 else bodies[0]
        
        # Última vela tiene cuerpo < 60% del promedio
        return bodies[-1] < avg_body * self.compression_threshold
    
    def wick_dominance(self, candle: Dict) -> bool:
        """
        2️⃣ Wick Dominance - Mechas grandes
        
        Detecta: mechas > cuerpo
        Significa: órdenes absorbiendo mercado
        
        Args:
            candle: Vela individual
        
        Returns:
            True si las mechas dominan
        """
        body = abs(candle["close"] - candle["open"])
        upper_wick = candle["high"] - max(candle["close"], candle["open"])
        lower_wick = min(candle["close"], candle["open"]) - candle["low"]
        
        total_wick = upper_wick + lower_wick
        
        # Mechas > 1.5x el cuerpo
        return total_wick > body * self.wick_threshold
    
    def range_stall(self, candles: List[Dict]) -> bool:
        """
        3️⃣ Range Stall - Precio deja de avanzar
        
        Detecta: rango no se expande
        Significa: absorción, consolidación antes de reversión
        
        Args:
            candles: Lista de velas
        
        Returns:
            True si el rango se estancó
        """
        if len(candles) < self.range_lookback:
            return False
        
        # Calcular rangos
        ranges = [
            (c["high"] - c["low"]) 
            for c in candles[-self.range_lookback:]
        ]
        
        avg_range = sum(ranges) / len(ranges)
        
        # Máximo rango < 1.2x el promedio = no hay expansión
        return max(ranges) < avg_range * self.range_threshold
    
    def weak_retest(self, candles: List[Dict], direction: str) -> bool:
        """
        4️⃣ Weak Retest - Retest sin convicción
        
        Detecta: precio reintenta pero no logra extender
        Significa: entrada óptima, no hay continuación
        
        Args:
            candles: Lista de velas
            direction: "LONG" o "SHORT"
        
        Returns:
            True si hay retest débil
        """
        if len(candles) < 2:
            return False
        
        last = candles[-1]
        prev = candles[-2]
        
        if direction == "LONG":
            # Para LONG: low no baja más, pero cierra arriba (rechazo alcista)
            no_lower_low = last["low"] >= prev["low"]
            bullish_close = last["close"] > last["open"]
            return no_lower_low and bullish_close
        
        else:  # SHORT
            # Para SHORT: high no sube más, pero cierra abajo (rechazo bajista)
            no_higher_high = last["high"] <= prev["high"]
            bearish_close = last["close"] < last["open"]
            return no_higher_high and bearish_close
    
    def exhaustion_move(self, candles: List[Dict]) -> bool:
        """
        5️⃣ Exhaustion Move - Caída/spike rápido
        
        Detecta: 2-3% en pocas velas
        Significa: contexto para mean reversion
        
        Args:
            candles: Lista de velas
        
        Returns:
            True si hubo movimiento de exhaustion
        """
        if len(candles) < self.exhaustion_window:
            return False
        
        start = candles[-self.exhaustion_window]["close"]
        end = candles[-1]["close"]
        
        move_pct = abs(end - start) / start * 100
        
        return move_pct >= self.exhaustion_threshold
    
    # ============================================
    # AGREGADOR
    # ============================================
    
    def detect(
        self,
        candles: List[Dict],
        direction: str
    ) -> Dict:
        """
        Detecta absorción combinando todas las señales
        
        Args:
            candles: Lista de velas
            direction: "LONG" o "SHORT"
        
        Returns:
            {
                'is_absorption': bool,      # 3 de 5 señales = válido
                'score': int,               # 0-5
                'signals': {
                    'exhaustion': bool,
                    'compression': bool,
                    'wick_absorption': bool,
                    'range_stall': bool,
                    'weak_retest': bool
                },
                'quality': str              # EXCELLENT/GOOD/ACCEPTABLE/POOR
            }
        """
        # Calcular cada señal
        signals = {
            "exhaustion": self.exhaustion_move(candles),
            "compression": self.body_compression(candles),
            "wick_absorption": self.wick_dominance(candles[-1]),
            "range_stall": self.range_stall(candles),
            "weak_retest": self.weak_retest(candles, direction)
        }
        
        # Score = suma de señales True
        score = sum(signals.values())
        
        # Validación
        is_absorption = score >= self.min_score
        
        # Calidad según score
        if score == 5:
            quality = "EXCELLENT"
        elif score == 4:
            quality = "GOOD"
        elif score == 3:
            quality = "ACCEPTABLE"
        else:
            quality = "POOR"
        
        return {
            "is_absorption": is_absorption,
            "score": score,
            "signals": signals,
            "quality": quality
        }
    
    # ============================================
    # DECISIONES
    # ============================================
    
    def should_enter_probe(self, candles: List[Dict], direction: str) -> bool:
        """
        ¿Abrir probe inicial?
        Score mínimo requerido
        """
        result = self.detect(candles, direction)
        return result["is_absorption"]
    
    def should_add_position(self, candles: List[Dict], direction: str) -> bool:
        """
        ¿Agregar a posición existente?
        Score >= 4 (más estricto)
        """
        result = self.detect(candles, direction)
        return result["score"] >= 4
    
    def should_stop_adding(self, candles: List[Dict], direction: str) -> bool:
        """
        ¿Dejar de agregar?
        Setup perdió validez (score <= 1)
        """
        result = self.detect(candles, direction)
        return result["score"] <= 1
    
    # ============================================
    # EXPLICACIÓN
    # ============================================
    
    def explain(self, candles: List[Dict], direction: str) -> str:
        """
        Explica la detección de absorción
        """
        result = self.detect(candles, direction)
        
        output = []
        output.append("🔬 ANÁLISIS DE ABSORCIÓN:")
        output.append("")
        
        signals = result["signals"]
        
        # Señales individuales
        output.append("Señales detectadas:")
        output.append(f"  1. Exhaustion Move:   {'✓' if signals['exhaustion'] else '✗'}")
        output.append(f"  2. Body Compression:  {'✓' if signals['compression'] else '✗'}")
        output.append(f"  3. Wick Dominance:    {'✓' if signals['wick_absorption'] else '✗'}")
        output.append(f"  4. Range Stall:       {'✓' if signals['range_stall'] else '✗'}")
        output.append(f"  5. Weak Retest:       {'✓' if signals['weak_retest'] else '✗'}")
        output.append("")
        
        # Score
        output.append(f"Score: {result['score']}/5")
        output.append(f"Calidad: {result['quality']}")
        output.append("")
        
        # Decisión
        if result["is_absorption"]:
            output.append("✅ ABSORCIÓN DETECTADA")
            
            if result["score"] >= 4:
                output.append("  → Setup robusto, agregar posición válido")
            else:
                output.append("  → Setup aceptable, probe permitido")
        else:
            output.append("⏸️ NO HAY ABSORCIÓN SUFICIENTE")
            output.append(f"  → Necesita {self.min_score - result['score']} señales más")
        
        return "\n".join(output)
    
    # ============================================
    # CONFIGURACIÓN
    # ============================================
    
    @classmethod
    def conservative(cls):
        """Preset conservador - requiere 4 de 5"""
        return cls(min_score=4)
    
    @classmethod
    def moderate(cls):
        """Preset moderado - requiere 3 de 5 (default)"""
        return cls(min_score=3)
    
    @classmethod
    def aggressive(cls):
        """Preset agresivo - requiere 2 de 5"""
        return cls(min_score=2)
