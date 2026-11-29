"""Cómo se presentan las gráficas (sin interfaz): qué canal va en qué gráfica y qué escala vertical tiene cada canal."""
from __future__ import annotations

import math


class Disposicion:
    """Las gráficas apiladas de la pestaña de tiempo/distancia. Cada gráfica es una lista de canales (el primero, a la izquierda)."""

    def __init__(self, max_por_grafica: int = 4):
        self.max_por_grafica = max_por_grafica
        self._graficas: list[list[str]] = []

    def __len__(self) -> int:
        return len(self._graficas)

    def __contains__(self, canal: str) -> bool:
        return any(canal in g for g in self._graficas)

    @property
    def graficas(self) -> list[list[str]]:
        return [list(g) for g in self._graficas]

    @property
    def canales(self) -> list[str]:
        """Todos los canales mostrados, gráfica a gráfica y de arriba abajo."""
        return [c for g in self._graficas for c in g]

    def grafica_de(self, canal: str) -> int | None:
        """Posición (0, 1, 2...) de la gráfica donde está el canal; None si no se muestra."""
        return next((i for i, g in enumerate(self._graficas) if canal in g), None)

    def anadir(self, canal: str, grafica: int | None = None) -> bool:
        """Muestra un canal en la gráfica indicada (None = en una gráfica nueva, abajo del todo). False si no se pudo."""
        if canal in self:
            return False
        if grafica is None:
            self._graficas.append([canal])
            return True
        if not self._cabe(grafica):
            return False
        self._graficas[grafica].append(canal)
        return True

    def quitar(self, canal: str) -> None:
        """Deja de mostrar el canal; si su gráfica se queda vacía, desaparece."""
        for g in self._graficas:
            if canal in g:
                g.remove(canal)
        self._graficas = [g for g in self._graficas if g]

    def mover(self, canal: str, destino: int | None) -> bool:
        """Pasa un canal a otra gráfica (None = a una gráfica nueva). False si no se pudo (no existe o la gráfica está llena)."""
        origen = self.grafica_de(canal)
        if origen is None:
            return False
        if destino == origen:
            return True
        if destino is None:
            if len(self._graficas[origen]) > 1:  # Si ya está solo en su gráfica, no hay nada que hacer
                self._graficas[origen].remove(canal)
                self._graficas.append([canal])
            return True
        if not self._cabe(destino):
            return False
        lista_destino = self._graficas[destino]  # Se guarda la lista, no el número: al vaciarse el origen los números se corren
        self._graficas[origen].remove(canal)
        lista_destino.append(canal)
        self._graficas = [g for g in self._graficas if g]
        return True

    def conservar(self, disponibles) -> None:
        """Quita los canales que ya no existen en ninguna sesión."""
        for c in self.canales:
            if c not in disponibles:
                self.quitar(c)

    def _cabe(self, grafica: int) -> bool:
        return 0 <= grafica < len(self._graficas) and len(self._graficas[grafica]) < self.max_por_grafica


class Escalas:
    """Escala vertical de cada canal: (mínimo, máximo) fijados a mano; si no hay, se ajusta sola a los datos."""

    def __init__(self):
        self._manual: dict[str, tuple[float, float]] = {}

    def de(self, canal: str) -> tuple[float, float] | None:
        """(mínimo, máximo) fijados, o None si el canal va en automático."""
        return self._manual.get(canal)

    def fijar(self, canal: str, minimo: float, maximo: float) -> None:
        if not (math.isfinite(minimo) and math.isfinite(maximo) and minimo < maximo):
            raise ValueError("el mínimo debe ser menor que el máximo")
        self._manual[canal] = (float(minimo), float(maximo))

    def automatica(self, canal: str) -> None:
        self._manual.pop(canal, None)
