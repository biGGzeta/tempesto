"""
Signal Evaluator - Lee el mercado sin generar órdenes
Detecta: momentum loss, absorción, validez del setup
"""
from dataclasses import dataclass
from typing import List, Dict


@dataclass
class SignalContext:
    """Contexto de la señal activa"""
    direction: str              # "LONG" / "SHORT"
    confidence: float           # 0-100
    bias: str                   # "NEUTRAL" / "BULLISH" / "BEARISH"
    volatility: str             # "LOW" / "NORMAL" / "HIGH"
    atr: float                  # ATR actual del timeframe


class SignalEvaluator:
    """
    Traduce lectura de mercado a eventos lógicos
    NO decide entradas, solo EVALÚA condiciones
    
    Uso:
        evaluator = SignalEvaluator(atr=150.0)
        
        if evaluator.detect_momentum_loss(candles):
            # Considerar parcial o dejar de agregar
        
        if not evaluator.is_setup_valid(candles, context):
            # Invalidar posición
    """
    
    def __init__(self, atr: float):
        self.atr = atr
    
    def update_atr(self, new_atr: float):
        """Actualiza el ATR con nueva data"""
        self.atr = new_atr
    
    # ============================================
    # DETECCIÓN DE EVENTOS
    # ============================================
    
    def detect_momentum_loss(self, candles: List[Dict]) -> bool:
        """
        Detecta pérdida de momentum:
        - Velas grandes → luego velas pequeñas
        - Mechas largas (rechazo)
        - Cuerpo decreciente
        
        Args:
            candles: Lista de velas [{open, high, low, close}, ...]
        
        Returns:
            True si detecta pérdida de momentum
        """
        if len(candles) < 3:
            return False
        
        last = candles[-1]
        prev = candles[-2]
        
        # Calcular cuerpos
        body_last = abs(last["close"] - last["open"])
        body_prev = abs(prev["close"] - prev["open"])
        
        # Calcular mechas (wicks)
        upper_wick_last = last["high"] - max(last["close"], last["open"])
        lower_wick_last = min(last["close"], last["open"]) - last["low"]
        total_wick_last = upper_wick_last + lower_wick_last
        
        # Ratio mecha/cuerpo
        wick_ratio = total_wick_last / max(body_last, 1e-6)
        
        # Condiciones de momentum loss
        body_shrinking = body_last < body_prev * 0.6
        high_wick_ratio = wick_ratio > 1.5
        
        return body_shrinking and high_wick_ratio
    
    def detect_absorption(self, candles: List[Dict]) -> bool:
        """
        Detecta absorción (consolidación):
        - Velas de rango similar
        - Poco avance direccional
        - Precio "atascado"
        
        Args:
            candles: Lista de velas
        
        Returns:
            True si detecta absorción
        """
        if len(candles) < 4:
            return False
        
        # Calcular rangos de las últimas 4 velas
        ranges = [(c["high"] - c["low"]) for c in candles[-4:]]
        avg_range = sum(ranges) / len(ranges)
        
        # Todas las velas tienen rango similar (no hay expansión)
        similar_ranges = all(r < avg_range * 1.2 for r in ranges)
        
        # Poco movimiento direccional
        start_price = candles[-4]["close"]
        end_price = candles[-1]["close"]
        net_move = abs(end_price - start_price)
        
        total_range_sum = sum(ranges)
        
        # Net move < 40% del total range sum = absorción
        low_net_move = net_move < total_range_sum * 0.4
        
        return similar_ranges and low_net_move
    
    # ============================================
    # EVALUACIÓN INTEGRADA (5 SEÑALES)
    # ============================================
    
    def evaluate_setup(self, candles: List[Dict], direction: str) -> Dict:
        """
        Evalúa si un movimiento tiene edge operativo
        Combina las 5 señales micro-estructurales
        
        Args:
            candles: Lista de velas
            direction: "LONG" o "SHORT"
        
        Returns:
            {
                'valid': bool,          # Score >= 3
                'score': int,           # 0-5
                'signals': dict,        # Detalle de cada señal
                'confidence': float     # 40-90%
            }
        """
        signals = {
            "exhaustion": self.detect_fast_drop_or_spike(candles),
            "body_compression": self.detect_momentum_loss(candles),
            "wick_absorption": self._wick_dominance_single(candles[-1]),
            "range_stall": self.detect_absorption(candles),
            "weak_retest": self._weak_retest_simple(candles, direction)
        }
        
        score = sum(signals.values())
        
        # Confianza escala con el score: 40% base + 15% por señal
        confidence = min(90, 40 + score * 15)
        
        return {
            "valid": score >= 3,
            "score": score,
            "signals": signals,
            "confidence": confidence
        }
    
    def _wick_dominance_single(self, candle: Dict) -> bool:
        """Helper: detecta mechas dominantes en una sola vela"""
        body = abs(candle["close"] - candle["open"])
        upper = candle["high"] - max(candle["close"], candle["open"])
        lower = min(candle["close"], candle["open"]) - candle["low"]
        total_wick = upper + lower
        return total_wick > body * 1.5
    
    def _weak_retest_simple(self, candles: List[Dict], direction: str) -> bool:
        """Helper: detecta retest débil simplificado"""
        if len(candles) < 2:
            return False
        
        last = candles[-1]
        prev = candles[-2]
        
        if direction == "LONG":
            return last["low"] >= prev["low"]
        else:
            return last["high"] <= prev["high"]
    
    def detect_fast_drop_or_spike(
        self,
        candles: List[Dict],
        threshold_pct: float = 2.0
    ) -> bool:
        """
        Detecta caída o spike rápido
        Útil para detectar setup de mean reversion
        
        Args:
            candles: Lista de velas
            threshold_pct: % mínimo de movimiento (default 2%)
        
        Returns:
            True si hubo movimiento rápido
        """
        if len(candles) < 4:
            return False
        
        start = candles[-4]["close"]
        end = candles[-1]["close"]
        
        move_pct = abs(end - start) / start * 100
        
        return move_pct >= threshold_pct
    
    def detect_expansion(self, candles: List[Dict]) -> bool:
        """
        Detecta expansión de volatilidad
        Útil para detectar inicio de movimiento
        
        Args:
            candles: Lista de velas
        
        Returns:
            True si hay expansión
        """
        if len(candles) < 5:
            return False
        
        # Comparar últimas 2 velas vs anteriores
        recent_ranges = [(c["high"] - c["low"]) for c in candles[-2:]]
        older_ranges = [(c["high"] - c["low"]) for c in candles[-5:-2]]
        
        avg_recent = sum(recent_ranges) / len(recent_ranges)
        avg_older = sum(older_ranges) / len(older_ranges)
        
        # Expansión = velas recientes >1.5x más grandes
        return avg_recent > avg_older * 1.5
    
    # ============================================
    # VALIDACIÓN DE SETUP
    # ============================================
    
    def is_setup_valid(
        self,
        candles: List[Dict],
        context: SignalContext
    ) -> bool:
        """
        Decide si el setup sigue teniendo sentido
        
        Args:
            candles: Lista de velas
            context: Contexto de la señal actual
        
        Returns:
            True si el setup sigue válido
        """
        # Confianza mínima
        if context.confidence < 40:
            return False
        
        # Si hay movimiento rápido = oportunidad
        if self.detect_fast_drop_or_spike(candles):
            return True
        
        # Si hay absorción = setup sigue vivo
        if self.detect_absorption(candles):
            return True
        
        # Si hay expansión reciente = oportunidad
        if self.detect_expansion(candles):
            return True
        
        # Default: válido si no hay señales negativas
        return True
    
    def should_stop_adding(
        self,
        candles: List[Dict],
        context: SignalContext,
        current_entries: int
    ) -> bool:
        """
        Decide si dejar de agregar entradas
        
        Args:
            candles: Lista de velas
            context: Contexto de señal
            current_entries: Número de entradas actuales
        
        Returns:
            True si debe dejar de agregar
        """
        # Momentum loss = no agregar más
        if self.detect_momentum_loss(candles):
            return True
        
        # Ya tiene muchas entradas
        if current_entries >= 4:
            return True
        
        # Confianza cayó demasiado
        if context.confidence < 35:
            return True
        
        return False
    
    # ============================================
    # ANÁLISIS DE CALIDAD
    # ============================================
    
    def evaluate_entry_quality(
        self,
        current_price: float,
        avg_entry: float,
        direction: str,
        candles: List[Dict]
    ) -> str:
        """
        Evalúa la calidad de una posible entrada adicional
        
        Returns:
            "EXCELLENT" / "GOOD" / "ACCEPTABLE" / "POOR"
        """
        # Calcular mejora de precio
        if direction == "LONG":
            price_improvement = (avg_entry - current_price) / avg_entry
        else:  # SHORT
            price_improvement = (current_price - avg_entry) / avg_entry
        
        # Condiciones
        has_expansion = self.detect_expansion(candles)
        has_absorption = self.detect_absorption(candles)
        
        # Scoring
        if price_improvement > 0.01 and has_expansion:
            return "EXCELLENT"
        elif price_improvement > 0.005 and has_absorption:
            return "GOOD"
        elif price_improvement > 0.002:
            return "ACCEPTABLE"
        else:
            return "POOR"
    
    def explain_market_state(self, candles: List[Dict], context: SignalContext) -> str:
        """
        Explica el estado actual del mercado
        """
        output = []
        output.append("📊 ESTADO DEL MERCADO:")
        output.append("")
        
        # Eventos detectados
        momentum_loss = self.detect_momentum_loss(candles)
        absorption = self.detect_absorption(candles)
        fast_move = self.detect_fast_drop_or_spike(candles)
        expansion = self.detect_expansion(candles)
        
        output.append(f"Momentum Loss:  {'✓ SÍ' if momentum_loss else '✗ NO'}")
        output.append(f"Absorción:      {'✓ SÍ' if absorption else '✗ NO'}")
        output.append(f"Movimiento:     {'✓ RÁPIDO' if fast_move else '✗ Normal'}")
        output.append(f"Expansión:      {'✓ SÍ' if expansion else '✗ NO'}")
        output.append("")
        
        # Validez
        valid = self.is_setup_valid(candles, context)
        output.append(f"Setup válido:   {'✓ SÍ' if valid else '✗ NO'}")
        output.append("")
        
        # Recomendación
        if momentum_loss:
            output.append("⚠️ Considerar parcial o dejar de agregar")
        elif absorption and valid:
            output.append("✅ Condiciones aceptables para agregar")
        elif fast_move and valid:
            output.append("🔥 Oportunidad de entrada activa")
        elif not valid:
            output.append("🚫 Setup invalidado - considerar salida")
        
        return "\n".join(output)
