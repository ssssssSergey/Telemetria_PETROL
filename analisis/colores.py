"""Gamas de color de las sesiones y vueltas (sin interfaz).

Cada sesión (o vuelta comparada) tiene una GAMA: una familia de tonos parecidos. En una gráfica con varios canales, el primer
canal usa el primer tono de la gama, el segundo canal el segundo tono, etc. Así, con dos vueltas y TPS + freno en la misma
gráfica, la vuelta de la gama cálida se ve en rojo y naranja y la de la gama fría en morado y azul: se sabe de un vistazo
qué vuelta es y qué canal es.

Donde solo hay un canal por sesión (histograma, dispersión, mapa, tablas) se usa el primer tono, el «color base».
Una gama de un solo tono («color único») pinta todos los canales igual; entonces se distinguen solo por el tipo de línea.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Gama:
    nombre: str
    tonos: tuple[str, ...]  # El primero es el color base

    @property
    def base(self) -> str:
        return self.tonos[0]

    def tono(self, i: int) -> str:
        """Tono del canal número «i» de una gráfica (si hay más canales que tonos, se repiten)."""
        return self.tonos[i % len(self.tonos)]

    @property
    def es_unica(self) -> bool:
        return len(self.tonos) == 1

    @classmethod
    def unica(cls, color: str) -> "Gama":
        """Gama de un solo color: todos los canales de la sesión del mismo color (se distinguen por el tipo de línea)."""
        return cls("Color único", (color,))


def como_gama(valor: "Gama | str") -> Gama:
    """Admite una gama o un color suelto («#RRGGBB»), que se toma como color único."""
    return valor if isinstance(valor, Gama) else Gama.unica(valor)


# Gamas predefinidas. Los tonos de una misma gama se distinguen bien entre sí y sobre fondo blanco (4 = máximo de canales por gráfica).
CALIDA = Gama("Cálida (rojo · naranja · amarillo)", ("#D32F2F", "#F57C00", "#F9A825", "#8D6E63"))
FRIA = Gama("Fría (morado · azul · verde)", ("#7B2CBF", "#1E88E5", "#2E7D32", "#00ACC1"))
VERDES = Gama("Verdes (verde · lima · turquesa)", ("#1B5E20", "#7CB342", "#00897B", "#C0CA33"))
ROSAS = Gama("Rosas (magenta · rosa · lila)", ("#AD1457", "#F06292", "#9575CD", "#FF8A65"))
AZULES = Gama("Azules (marino · celeste · añil)", ("#0D47A1", "#29B6F6", "#5C6BC0", "#26A69A"))
TIERRA = Gama("Tierra (marrón · gris · ocre)", ("#5D4037", "#9E9E9E", "#BF8F00", "#37474F"))

GAMAS = (CALIDA, FRIA, VERDES, ROSAS, AZULES, TIERRA)
