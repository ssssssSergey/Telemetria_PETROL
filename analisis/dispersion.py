"""Gráfica de puntos de dos canales y su regresión (sin interfaz): un canal en cada eje, una muestra = un punto."""
from __future__ import annotations

import warnings
from dataclasses import dataclass

import numpy as np
from numpy.polynomial import Polynomial

from .sesion import Abscisa, Sesion, TIEMPO


def _numero(v: float) -> str:
    return f"{abs(v):.4g}"


@dataclass(frozen=True)
class Ajuste:
    """Un polinomio ajustado por mínimos cuadrados a los puntos de una sesión (grado 1 = recta, grado 2 = parábola)."""

    grado: int
    polinomio: Polynomial      # Para evaluar (ajustado sobre x reescalada: numéricamente estable aunque x valga miles)
    coeficientes: np.ndarray   # Del término independiente al de mayor grado, en las unidades reales de x
    r2: float                  # Coeficiente de determinación (nan si todos los y son iguales)
    rmse: float                # Error típico: raíz del error cuadrático medio, en las unidades de y
    puntos: int

    @property
    def nombre(self) -> str:
        return {1: "Lineal", 2: "Cuadrática"}.get(self.grado, f"Grado {self.grado}")

    def evaluar(self, x: np.ndarray) -> np.ndarray:
        return self.polinomio(x)

    def ecuacion(self, nombre_x: str, nombre_y: str) -> str:
        """Texto como «TPS = 0.0123·RPM² − 4.5·RPM + 3200»."""
        texto = ""
        for k in range(self.grado, -1, -1):
            c = float(self.coeficientes[k])
            termino = _numero(c) + ("" if k == 0 else f"·{nombre_x}" + ("²" if k == 2 else "" if k == 1 else f"^{k}"))
            signo = ("−" if c < 0 else "") if not texto else (" − " if c < 0 else " + ")
            texto += signo + termino
        return f"{nombre_y} = {texto}"


@dataclass(frozen=True)
class SerieDispersion:
    sesion: Sesion
    x: np.ndarray
    y: np.ndarray
    ajustes: list[Ajuste]      # Uno por cada grado pedido (los que se han podido calcular)


@dataclass(frozen=True)
class ResultadoDispersion:
    canal_x: str
    canal_y: str
    series: list[SerieDispersion]


class Dispersion:
    """Reúne los puntos (x, y) de cada sesión y les ajusta las regresiones pedidas."""

    GRADOS = {"ninguna": (), "lineal": (1,), "cuadratica": (2,), "ambas": (1, 2)}  # Qué regresiones se pueden pedir

    @classmethod
    def calcular(cls, sesiones: list[Sesion], canal_x: str, canal_y: str, tramo: tuple[float, float] | None = None,
                 abscisa: Abscisa = TIEMPO, grados: tuple[int, ...] = ()) -> ResultadoDispersion | None:
        """«tramo»: (inicio, fin) en las unidades del eje X de las gráficas de tiempo/distancia, o None para la sesión entera.
        Devuelve None si ninguna sesión tiene puntos con los dos canales en el tramo."""
        series = []
        for s in sesiones:
            par = s.pares(canal_x, canal_y, tramo, abscisa)
            if par is not None and len(par[0]):
                series.append(SerieDispersion(s, par[0], par[1], [a for g in grados if (a := cls.ajustar(par[0], par[1], g))]))
        return ResultadoDispersion(canal_x, canal_y, series) if series else None

    @staticmethod
    def ajustar(x: np.ndarray, y: np.ndarray, grado: int) -> Ajuste | None:
        """Regresión polinómica de un grado; None si no hay datos suficientes (hacen falta más valores distintos de x que el grado)."""
        if len(np.unique(x)) <= grado:
            return None
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            polinomio = Polynomial.fit(x, y, grado)
        residuo = y - polinomio(x)
        total = float(((y - y.mean()) ** 2).sum())
        r2 = 1.0 - float((residuo ** 2).sum()) / total if total > 0 else float("nan")
        coeficientes = polinomio.convert(domain=[-1, 1], window=[-1, 1]).coef  # En x real, no reescalada
        coeficientes = np.pad(coeficientes, (0, grado + 1 - len(coeficientes)))
        return Ajuste(grado, polinomio, coeficientes, r2, float(np.sqrt((residuo ** 2).mean())), len(x))
