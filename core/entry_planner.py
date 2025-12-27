"""
Entry Planner - Decide cómo entrar con spacing dinámico
NO es grid, NO es SL/TP rígido
Spacing y notional adaptativos al contexto
"""
from dataclasses import dataclass
from typing import Optional


@dataclass
class EntryPlan:
    """Plan de entrada específico"""
    price: float           # Precio objetivo
    size: float            # Tamaño (en contratos o notional base)
    risk_usd: float        # Riesgo USD de esta entrada
    spacing: float         # Spacing usado (en USD)
    quality: str           # EXCELLENT / GOOD / ACCEPTABLE / POOR


class EntryPlanner:
    """
    Diseña entradas escalonadas NO GRID
    
    Características:
    - Spacing dinámico basado en confianza y niveles
    - Size adaptativo según lectura del mercado
    - Notional NO simétrico
    - Sabe cuándo dejar de agregar
    
    Uso:
        planner = EntryPlanner(atr=150, max_probe_usd=2.5, max_total_risk_usd=10)
        
        # Primera entrada
        probe = planner.first_probe(price=87000, size=0.03)
        
        # Siguientes entradas
        next_plan = planner.next_entry(
            current_price=86850,
            avg_price=87000,
            direction="LONG",
            confidence=75,
            nearby_level=False
        )
    """
    
    # Porcentajes de riesgo
    MAX_RISK_PCT = 0.02      # 2% del balance máximo total
    PROBE_RISK_PCT = 0.004   # 0.4% primera entrada
    
    def __init__(
        self,
        atr: float,
        max_probe_usd: float,
        max_total_risk_usd: float,
        balance_usd: float = None
    ):
        self.atr = atr
        self.max_probe_usd = max_probe_usd
        self.max_total_risk_usd = max_total_risk_usd
        self.balance_usd = balance_usd
        
        # Config de spacing (multiplicadores de ATR)
        self.SPACING_TIGHT = 0.35    # Alta confianza
        self.SPACING_NORMAL = 0.6    # Confianza media
        self.SPACING_WIDE = 0.9      # Cerca de nivel o baja confianza
        
        # Config de size (multiplicadores)
        self.SIZE_AGGRESSIVE = 1.0   # Alta confianza
        self.SIZE_NORMAL = 0.7       # Media confianza
        self.SIZE_CONSERVATIVE = 0.4 # Baja confianza
    
    def update_atr(self, new_atr: float):
        """Actualiza el ATR con nueva data"""
        self.atr = new_atr
    
    # ============================================
    # PLANIFICACIÓN DE ENTRADAS
    # ============================================
    
    def first_probe(
        self,
        price: float,
        size: float,
        timestamp: Optional[str] = None
    ) -> EntryPlan:
        """
        Primera entrada: daño mínimo, sin compromiso
        
        Args:
            price: Precio de entrada
            size: Size del probe
            timestamp: Timestamp opcional
        
        Returns:
            EntryPlan para el probe inicial
        """
        return EntryPlan(
            price=price,
            size=size,
            risk_usd=self.max_probe_usd,
            spacing=0.0,  # Primera entrada
            quality="PROBE"
        )
    
    def next_entry(
        self,
        current_price: float,
        avg_price: float,
        direction: str,
        confidence: float,
        nearby_level: bool = False,
        has_absorption: bool = False,
        num_entries: int = 1
    ) -> EntryPlan:
        """
        Calcula la siguiente entrada óptima
        
        Args:
            current_price: Precio actual del mercado
            avg_price: Precio promedio de entradas existentes
            direction: "LONG" o "SHORT"
            confidence: Nivel de confianza actual (0-100)
            nearby_level: ¿Hay un nivel estructural cerca?
            has_absorption: ¿Hay absorción detectada?
            num_entries: Número de entradas actuales
        
        Returns:
            EntryPlan con la siguiente entrada sugerida
        """
        # 📏 SPACING DINÁMICO
        spacing_multiplier = self._calculate_spacing_multiplier(
            confidence=confidence,
            nearby_level=nearby_level,
            has_absorption=has_absorption,
            num_entries=num_entries
        )
        
        spacing = spacing_multiplier * self.atr
        
        # Calcular precio de entrada
        if direction == "LONG":
            entry_price = current_price - spacing
        else:  # SHORT
            entry_price = current_price + spacing
        
        # 💰 SIZE ADAPTATIVO
        size_multiplier = self._calculate_size_multiplier(
            confidence=confidence,
            num_entries=num_entries
        )
        
        size = size_multiplier
        
        # Calcular riesgo
        risk = min(
            self.max_probe_usd * size_multiplier,
            self.max_total_risk_usd
        )
        
        # Evaluar calidad
        quality = self._evaluate_quality(
            current_price=current_price,
            avg_price=avg_price,
            direction=direction,
            confidence=confidence,
            has_absorption=has_absorption
        )
        
        return EntryPlan(
            price=entry_price,
            size=size,
            risk_usd=risk,
            spacing=spacing,
            quality=quality
        )
    
    # ============================================
    # CÁLCULOS INTERNOS
    # ============================================
    
    def _calculate_spacing_multiplier(
        self,
        confidence: float,
        nearby_level: bool,
        has_absorption: bool,
        num_entries: int
    ) -> float:
        """
        Calcula el multiplicador de spacing según contexto
        
        Lógica:
        - Alta confianza = spacing tight (entrar más agresivo)
        - Cerca de nivel = spacing wide (dar espacio)
        - Absorción = spacing normal (mercado consolidado)
        - Más entradas = spacing más wide (más conservador)
        """
        # Base según confianza
        if confidence > 70:
            base = self.SPACING_TIGHT
        elif confidence > 55:
            base = self.SPACING_NORMAL
        else:
            base = self.SPACING_WIDE
        
        # Ajustes
        if nearby_level:
            base = max(base, self.SPACING_WIDE)
        
        if has_absorption:
            base = min(base * 0.85, self.SPACING_NORMAL)
        
        # Aumentar spacing con más entradas
        entry_adjustment = 1 + (num_entries * 0.15)
        
        return base * entry_adjustment
    
    def _calculate_size_multiplier(
        self,
        confidence: float,
        num_entries: int
    ) -> float:
        """
        Calcula el multiplicador de size según confianza
        
        Lógica:
        - Alta confianza = size agresivo
        - Media confianza = size normal
        - Baja confianza = size conservador
        - Más entradas = size más pequeño
        """
        # Base según confianza
        if confidence > 70:
            base = self.SIZE_AGGRESSIVE
        elif confidence > 55:
            base = self.SIZE_NORMAL
        else:
            base = self.SIZE_CONSERVATIVE
        
        # Reducir size con más entradas
        decay = 0.85 ** (num_entries - 1)  # Cada entrada 15% más pequeña
        
        return base * decay
    
    def _evaluate_quality(
        self,
        current_price: float,
        avg_price: float,
        direction: str,
        confidence: float,
        has_absorption: bool
    ) -> str:
        """
        Evalúa la calidad de esta entrada potencial
        
        Returns:
            "EXCELLENT" / "GOOD" / "ACCEPTABLE" / "POOR"
        """
        # Calcular mejora de precio
        if direction == "LONG":
            price_improvement = (avg_price - current_price) / avg_price
        else:  # SHORT
            price_improvement = (current_price - avg_price) / avg_price
        
        # Scoring
        if confidence > 70 and price_improvement > 0.01:
            return "EXCELLENT"
        elif confidence > 60 and price_improvement > 0.005:
            return "GOOD"
        elif confidence > 50 or has_absorption:
            return "ACCEPTABLE"
        else:
            return "POOR"
    
    # ============================================
    # VALIDACIONES
    # ============================================
    
    def should_take_entry(
        self,
        quality: str,
        current_risk_usd: float
    ) -> bool:
        """
        Decide si tomar esta entrada o no
        
        Args:
            quality: Calidad del plan (EXCELLENT/GOOD/ACCEPTABLE/POOR)
            current_risk_usd: Riesgo actual en USD
        
        Returns:
            True si debe tomar la entrada
        """
        # Verificar límite de riesgo
        if current_risk_usd >= self.max_total_risk_usd:
            return False
        
        # Solo entradas de calidad aceptable o mejor
        return quality in ["EXCELLENT", "GOOD", "ACCEPTABLE"]
    
    def calculate_distance_to_entry(
        self,
        current_price: float,
        plan: EntryPlan
    ) -> float:
        """
        Calcula distancia al precio de entrada planificado
        
        Returns:
            Distancia en % (positivo = lejos, negativo = pasado)
        """
        return abs(plan.price - current_price) / current_price
    
    # ============================================
    # INFORMACIÓN
    # ============================================
    
    # ============================================
    # MÉTODOS SIMPLIFICADOS (trading real)
    # ============================================
    
    def calculate_probe_from_stop(
        self,
        entry_price: float,
        stop_price: float,
        balance_usd: float = None
    ) -> EntryPlan:
        """
        Calcula probe inicial basado en distancia a stop
        "Entro chico a ver reacción"
        
        Args:
            entry_price: Precio de entrada
            stop_price: Precio de stop loss
            balance_usd: Balance disponible (opcional, usa self.balance_usd)
        
        Returns:
            EntryPlan con el probe
        """
        balance = balance_usd or self.balance_usd or 1000
        risk_usd = balance * self.PROBE_RISK_PCT
        risk_per_unit = abs(entry_price - stop_price)
        
        size = risk_usd / risk_per_unit if risk_per_unit > 0 else 0
        
        return EntryPlan(
            price=entry_price,
            size=round(size, 4),
            risk_usd=round(risk_usd, 2),
            spacing=0.0,
            quality="PROBE"
        )
    
    def calculate_add_from_confidence(
        self,
        entry_price: float,
        stop_price: float,
        current_risk_usd: float,
        confidence: float,
        balance_usd: float = None
    ) -> Optional[EntryPlan]:
        """
        Calcula siguiente entrada basada en confianza
        "Si absorbe, agrego"
        
        Args:
            entry_price: Precio de nueva entrada
            stop_price: Precio de stop
            current_risk_usd: Riesgo ya usado
            confidence: Confianza del setup (0-100)
            balance_usd: Balance disponible
        
        Returns:
            EntryPlan o None si no se puede agregar
        """
        balance = balance_usd or self.balance_usd or 1000
        max_risk = balance * self.MAX_RISK_PCT
        remaining_risk = max_risk - current_risk_usd
        
        if remaining_risk <= 0:
            return None
        
        # Aggressiveness basado en confianza
        aggressiveness = confidence / 100  # 0.4-0.9
        allowed_risk = remaining_risk * aggressiveness
        
        risk_per_unit = abs(entry_price - stop_price)
        if risk_per_unit <= 0:
            return None
        
        size = allowed_risk / risk_per_unit
        
        if size <= 0:
            return None
        
        # Calidad según confianza
        if confidence >= 70:
            quality = "EXCELLENT"
        elif confidence >= 60:
            quality = "GOOD"
        else:
            quality = "ACCEPTABLE"
        
        return EntryPlan(
            price=entry_price,
            size=round(size, 4),
            risk_usd=round(allowed_risk, 2),
            spacing=0.0,  # Calculado externamente si es necesario
            quality=quality
        )
    
    def should_abort_position(
        self,
        current_loss_usd: float,
        max_allowed_loss_usd: float = None
    ) -> bool:
        """
        Decide si invalidar el setup
        "No me caso si falla"
        
        Args:
            current_loss_usd: Pérdida actual
            max_allowed_loss_usd: Máxima pérdida aceptable
        
        Returns:
            True si debe cerrar/invalidar
        """
        max_loss = max_allowed_loss_usd or self.max_total_risk_usd
        return current_loss_usd >= max_loss
    
    def explain_plan(self, plan: EntryPlan, current_price: float) -> str:
        """
        Explica el plan de entrada
        """
        distance = abs(plan.price - current_price)
        distance_pct = (distance / current_price) * 100
        
        output = []
        output.append("📋 PLAN DE ENTRADA:")
        output.append("")
        output.append(f"Precio objetivo:  ${plan.price:,.2f}")
        output.append(f"Precio actual:    ${current_price:,.2f}")
        output.append(f"Distancia:        ${distance:.2f} ({distance_pct:.2f}%)")
        output.append("")
        output.append(f"Size:             {plan.size:.4f}")
        output.append(f"Risk USD:         ${plan.risk_usd:.2f}")
        if plan.spacing > 0:
            output.append(f"Spacing:          ${plan.spacing:.2f} ({(plan.spacing/self.atr):.2f}x ATR)")
        output.append("")
        output.append(f"Calidad:          {plan.quality}")
        
        if plan.quality == "EXCELLENT":
            output.append("  → Setup óptimo, entrada agresiva recomendada")
        elif plan.quality == "GOOD":
            output.append("  → Setup sólido, entrada favorable")
        elif plan.quality == "ACCEPTABLE":
            output.append("  → Setup aceptable, entrada válida")
        elif plan.quality == "PROBE":
            output.append("  → Entrada inicial pequeña, probando reacción")
        else:
            output.append("  → Setup débil, considerar esperar")
        
        return "\n".join(output)
