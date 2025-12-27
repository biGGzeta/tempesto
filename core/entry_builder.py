"""
Entry Planner - Construye arquitectura de entradas escalonadas

Decide:
- Dónde entrar
- Cómo espaciar
- Cuánto size asignar
- Si escalar o no

NO gestiona riesgo → solo arquitectura de entradas
"""
from dataclasses import dataclass
from typing import List


@dataclass
class EntryOrder:
    price: float
    size: float
    is_market: bool = False


class EntryPlanner:
    """
    Construye entradas escalonadas según:
    - Calidad del setup
    - Momentum observado
    - Niveles cercanos
    """

    def __init__(
        self,
        base_spacing_pct: float = 0.25,
        max_spacing_pct: float = 0.6,
        max_entries: int = 5,
    ):
        self.base_spacing_pct = base_spacing_pct
        self.max_spacing_pct = max_spacing_pct
        self.max_entries = max_entries

    def plan_entries(
        self,
        current_price: float,
        total_size: float,
        setup_quality: int,
        nearby_level: float | None = None,
    ) -> List[EntryOrder]:

        spacing = self._calculate_spacing(setup_quality, current_price, nearby_level)
        sizes = self._size_distribution(total_size, setup_quality)

        orders = []
        price = current_price

        for i in range(len(sizes)):
            orders.append(
                EntryOrder(
                    price=round(price, 5),
                    size=round(sizes[i], 4),
                    is_market=(i == 0)
                )
            )
            price *= (1 - spacing / 100)

        return orders

    # ---------------- helpers ----------------

    def _calculate_spacing(
        self,
        setup_quality: int,
        current_price: float,
        nearby_level: float | None
    ) -> float:
        """
        Setup bueno → spacing ajustado
        Setup dudoso o nivel cercano → spacing amplio
        """
        spacing = self.base_spacing_pct

        if setup_quality <= 1:
            spacing = self.max_spacing_pct
        elif setup_quality == 2:
            spacing *= 1.2

        if nearby_level and nearby_level < current_price:
            distance = abs((current_price - nearby_level) / current_price) * 100
            spacing = min(spacing * 1.3, distance / 2)

        return min(spacing, self.max_spacing_pct)

    def _size_distribution(self, total_size: float, setup_quality: int) -> List[float]:
        """
        Mejor setup → más size arriba
        Peor setup → más size abajo
        """
        if setup_quality >= 3:
            weights = [0.35, 0.25, 0.2, 0.12, 0.08]
        elif setup_quality == 2:
            weights = [0.25, 0.25, 0.2, 0.18, 0.12]
        else:
            weights = [0.15, 0.2, 0.25, 0.25, 0.15]

        weights = weights[:self.max_entries]
        total_weight = sum(weights)

        return [(w / total_weight) * total_size for w in weights]
