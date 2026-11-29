"""Histograma de un canal (sin interfaz): cómo se reparten sus valores, sesión por sesión y con los mismos intervalos."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .sesion import Abscisa, Sesion, TIEMPO


@dataclass(frozen=True)
class SerieHistograma:
    """El histograma de una sesión y unos números que lo resumen."""

    sesion: Sesion
    alturas: np.ndarray       # Altura de cada intervalo, en las unidades del modo elegido
    muestras: int
    tiempo: float             # Segundos de datos que entran en el histograma
    media: float
    mediana: float
    desviacion: float
    minimo: float
    maximo: float


@dataclass(frozen=True)
class ResultadoHistograma:
    canal: str
    bordes: np.ndarray        # Extremos de los intervalos (uno más que alturas)
    series: list[SerieHistograma]
    modo: str

    def intervalo_en(self, valor: float) -> int | None:
        """Número del intervalo donde cae un valor (None si queda fuera)."""
        if not self.bordes[0] <= valor <= self.bordes[-1]:
            return None
        return min(int(np.searchsorted(self.bordes, valor, "right")) - 1, len(self.bordes) - 2)


class Histograma:
    """Calcula el histograma de un canal para varias sesiones. Por defecto, mide qué parte del tiempo está el canal en cada intervalo."""

    MODOS = {"porcentaje": "% del tiempo", "tiempo": "Tiempo [s]", "muestras": "Muestras"}
    MAX_INTERVALOS_AUTO = 100

    @classmethod
    def calcular(cls, sesiones: list[Sesion], nombre: str, tramo: tuple[float, float] | None = None,
                 abscisa: Abscisa = TIEMPO, intervalos: int = 0, modo: str = "porcentaje") -> ResultadoHistograma | None:
        """«tramo»: (inicio, fin) en las unidades del eje X, o None para la sesión entera. «intervalos»: 0 = automático.
        Devuelve None si ninguna sesión tiene datos de ese canal en el tramo."""
        datos = [(s, m) for s in sesiones if (m := s.muestras(nombre, tramo, abscisa)) is not None and len(m[0])]
        if not datos:
            return None
        bordes = cls._bordes(np.concatenate([m[0] for _, m in datos]), intervalos)
        series = [cls._serie(s, valores, pesos, bordes, modo) for s, (valores, pesos) in datos]
        return ResultadoHistograma(nombre, bordes, series, modo)

    @classmethod
    def _bordes(cls, valores: np.ndarray, intervalos: int) -> np.ndarray:
        lo, hi = float(valores.min()), float(valores.max())
        if lo == hi:
            return np.array([lo - 0.5, lo + 0.5])
        if intervalos <= 0:  # Automático
            if np.all(valores % 1 == 0) and hi - lo <= 40:  # Datos enteros (como la marcha): un intervalo por valor, centrado en él
                return np.arange(lo - 0.5, hi + 1.5, 1.0)
            intervalos = min(cls.MAX_INTERVALOS_AUTO, max(20, len(np.histogram_bin_edges(valores, bins="auto")) - 1))
        return np.linspace(lo, hi, intervalos + 1)

    @staticmethod
    def _serie(ses: Sesion, valores: np.ndarray, pesos: np.ndarray, bordes: np.ndarray, modo: str) -> SerieHistograma:
        tiempo = float(pesos.sum())
        if modo == "muestras":
            alturas = np.histogram(valores, bins=bordes)[0].astype(float)
        else:
            alturas = np.histogram(valores, bins=bordes, weights=pesos)[0]
            if modo == "porcentaje":
                alturas = alturas / tiempo * 100.0 if tiempo > 0 else alturas
        return SerieHistograma(ses, alturas, len(valores), tiempo, float(valores.mean()), float(np.median(valores)),
                               float(valores.std()), float(valores.min()), float(valores.max()))
