"""Medida entre dos puntos (sin interfaz): guarda las marcas A y B sobre el eje X actual."""
from __future__ import annotations

from typing import Callable


class Medicion:
    """Dos marcas, A y B. Cada clic coloca la siguiente: A, B, otra vez A (y B se borra)..."""

    def __init__(self):
        self._marcas: list[float | None] = [None, None]
        self._proxima = 0

    @property
    def a(self) -> float | None:
        return self._marcas[0]

    @property
    def b(self) -> float | None:
        return self._marcas[1]

    @property
    def vacia(self) -> bool:
        return self.a is None

    @property
    def completa(self) -> bool:
        return self.a is not None and self.b is not None

    @property
    def tramo(self) -> tuple[float, float] | None:
        """(inicio, fin) ordenados, sea cual sea la marca que esté antes; None si falta alguna."""
        return (min(self.a, self.b), max(self.a, self.b)) if self.completa else None

    def marcar(self, x: float) -> int:
        """Coloca la siguiente marca y devuelve cuál ha sido (0 = A, 1 = B)."""
        i = self._proxima
        if i == 0:
            self._marcas = [x, None]  # Empezar otra medida borra la anterior
        else:
            self._marcas[1] = x
        self._proxima = 1 - i
        return i

    def mover(self, i: int, x: float) -> None:
        """Mueve una marca ya colocada (al arrastrarla)."""
        if self._marcas[i] is not None:
            self._marcas[i] = x

    def limpiar(self) -> None:
        self._marcas = [None, None]
        self._proxima = 0

    def transformar(self, funcion: Callable[[float], float | None]) -> None:
        """Aplica una conversión a las marcas (p. ej. al pasar de tiempo a distancia); si alguna no se puede convertir, se borra todo."""
        nuevas = [None if m is None else funcion(m) for m in self._marcas]
        if any(n is None and m is not None for n, m in zip(nuevas, self._marcas)):
            self.limpiar()
        else:
            self._marcas = nuevas
