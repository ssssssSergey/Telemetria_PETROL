"""Análisis de vueltas (sin interfaz): tiempos, vueltas válidas, mejor vuelta, diferencias, sectores y vuelta ideal; y qué vueltas se están comparando."""
from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np

from .circuito import Vuelta
from .colores import Gama

if TYPE_CHECKING:
    from .sesion import Sesion

RELACION_MIN = 0.6  # Una vuelta que dura menos que esta fracción de la vuelta típica no cuenta para la mejor (se cortó, o es un atajo)
RELACION_MAX = 1.4  # ...ni la que dura más que esta (parada, bandera roja...)


@dataclass(frozen=True)
class DatosVuelta:
    """Una fila de la tabla de vueltas: la vuelta y lo que se ha medido en ella."""

    vuelta: Vuelta
    valida: bool                           # Si cuenta para la mejor vuelta, la media y la vuelta ideal (como RaceStudio, las de entrada y salida no)
    motivo: str                            # Por qué no es válida («vuelta de salida», «muy corta»...); vacío si lo es
    distancia: float | None                # m (con la velocidad integrada)
    vel_max: float | None                  # km/h
    vel_media: float | None                # km/h
    sectores: tuple[float, ...]            # Tiempo de cada sector (s); vacío si no hay sectores o la moto no los cruzó todos

    @property
    def numero(self) -> int:
        return self.vuelta.numero

    @property
    def tiempo(self) -> float:
        return self.vuelta.duracion


class AnalisisVueltas:
    """Las vueltas de una sesión ya medidas, con la mejor, la media, los mejores sectores y la vuelta ideal (suma de los mejores sectores)."""

    def __init__(self, ses: "Sesion"):
        self.filas: list[DatosVuelta] = []
        self.sectores = self._ordenar_sectores(ses)  # Líneas de sector en el orden en que se cruzan en la vuelta
        self._cruces = [linea.cruces(ses.trayectoria) for linea in self.sectores] if ses.trayectoria else []
        validez = self._validez(ses.vueltas)
        for v, (valida, motivo) in zip(ses.vueltas, validez):
            self.filas.append(self._medir(ses, v, valida, motivo))
        validas = self.validas
        self.mejor = min(validas, key=lambda f: f.tiempo) if validas else None
        self.media = float(np.mean([f.tiempo for f in validas])) if validas else None
        self.desviacion = float(np.std([f.tiempo for f in validas])) if len(validas) > 1 else None
        self.mejores_sectores = self._mejores_sectores(validas)
        self.ideal = (sum(m[0] for m in self.mejores_sectores) if self.mejores_sectores and all(self.mejores_sectores) else None)

    def __len__(self) -> int:
        return len(self.filas)

    @property
    def validas(self) -> list[DatosVuelta]:
        return [f for f in self.filas if f.valida]

    def fila(self, numero: int) -> DatosVuelta | None:
        return next((f for f in self.filas if f.numero == numero), None)

    def diferencia(self, fila: DatosVuelta) -> float | None:
        """Lo que se tarda de más (+) o de menos (−) que en la mejor vuelta; None si la vuelta no es válida o no hay mejor."""
        return fila.tiempo - self.mejor.tiempo if fila.valida and self.mejor else None

    # ----- Cálculo -----
    @staticmethod
    def _validez(vueltas: list[Vuelta]) -> list[tuple[bool, str]]:
        completas = [v.duracion for v in vueltas if v.tipo not in ("in", "out")]
        tipica = float(np.median(completas)) if completas else None
        resultado = []
        for v in vueltas:
            if v.tipo == "out":
                resultado.append((False, "vuelta de salida"))
            elif v.tipo == "in":
                resultado.append((False, "vuelta de entrada"))
            elif tipica and v.duracion < RELACION_MIN * tipica:
                resultado.append((False, "mucho más corta que las demás"))
            elif tipica and v.duracion > RELACION_MAX * tipica:
                resultado.append((False, "mucho más larga que las demás"))
            else:
                resultado.append((True, ""))
        return resultado

    @staticmethod
    def _ordenar_sectores(ses: "Sesion") -> list:
        """Las líneas de sector que cruza la moto, ordenadas por el punto de la vuelta en que se cruzan (así «sector 1» es el primero que se encuentra)."""
        if not ses.circuito or not ses.circuito.sectores or not ses.trayectoria or not ses.vueltas:
            return []
        puntos = []
        for linea in ses.circuito.sectores:
            cruces = linea.cruces(ses.trayectoria)
            fracciones = [(c - v.inicio) / v.duracion for v in ses.vueltas if v.tipo not in ("in", "out") and v.duracion > 0
                          for c in cruces if v.inicio < c < v.fin]
            if fracciones:
                puntos.append((float(np.median(fracciones)), linea))
        return [linea for _, linea in sorted(puntos, key=lambda p: p[0])]

    def _tiempos_sector(self, v: Vuelta) -> tuple[float, ...]:
        """Tiempo de cada sector de la vuelta (n líneas = n+1 sectores); vacío si falta algún cruce."""
        if not self._cruces:
            return ()
        pasos, previo = [], v.inicio
        for cruces in self._cruces:
            i = int(np.searchsorted(cruces, previo, "right"))
            if i >= len(cruces) or cruces[i] >= v.fin:
                return ()
            pasos.append(float(cruces[i]))
            previo = cruces[i]
        limites = [v.inicio, *pasos, v.fin]
        return tuple(b - a for a, b in zip(limites[:-1], limites[1:]))

    def _medir(self, ses: "Sesion", v: Vuelta, valida: bool, motivo: str) -> DatosVuelta:
        est = ses.estadisticas("SPEED", (v.inicio, v.fin))
        d0, d1 = ses.distancia_en(v.inicio), ses.distancia_en(v.fin)
        return DatosVuelta(v, valida, motivo, None if d0 is None or d1 is None else d1 - d0,
                           est[1] if est else None, est[2] if est else None, self._tiempos_sector(v))

    def _mejores_sectores(self, validas: list[DatosVuelta]) -> list[tuple[float, int] | None]:
        """Para cada sector, (mejor tiempo, número de la vuelta en que se hizo) entre las vueltas válidas."""
        if not self.sectores:
            return []
        resultado = []
        for k in range(len(self.sectores) + 1):
            candidatas = [(f.sectores[k], f.numero) for f in validas if len(f.sectores) == len(self.sectores) + 1]
            resultado.append(min(candidatas) if candidatas else None)
        return resultado


class SeleccionVueltas:
    """Qué vueltas se comparan en las gráficas (con su gama de color). Sin ninguna elegida, las gráficas muestran las sesiones enteras."""

    def __init__(self, gamas: list[Gama]):
        self._gamas = gamas
        self._elegidas: list[tuple["Sesion", int, Gama]] = []  # (sesión, número de vuelta, gama), en el orden en que se eligieron

    def __iter__(self):
        return iter([(s, n) for s, n, _ in self._elegidas])

    def __len__(self) -> int:
        return len(self._elegidas)

    def __bool__(self) -> bool:
        return bool(self._elegidas)

    def _indice(self, ses: "Sesion", numero: int) -> int | None:
        return next((i for i, (s, n, _) in enumerate(self._elegidas) if s is ses and n == numero), None)

    def contiene(self, ses: "Sesion", numero: int) -> bool:
        return self._indice(ses, numero) is not None

    def gama(self, ses: "Sesion", numero: int) -> Gama | None:
        i = self._indice(ses, numero)
        return self._elegidas[i][2] if i is not None else None

    def color(self, ses: "Sesion", numero: int) -> str | None:
        """Color base de la vuelta (primer tono de su gama)."""
        g = self.gama(ses, numero)
        return g.base if g else None

    def poner_gama(self, ses: "Sesion", numero: int, gama: Gama) -> bool:
        """Cambia la gama de una vuelta elegida. Devuelve False si la vuelta no está elegida."""
        i = self._indice(ses, numero)
        if i is None:
            return False
        self._elegidas[i] = (ses, numero, gama)
        return True

    def _gama_libre(self) -> Gama:
        usadas = [g for _, _, g in self._elegidas]
        return next((g for g in self._gamas if g not in usadas), self._gamas[len(self._elegidas) % len(self._gamas)])

    def alternar(self, ses: "Sesion", numero: int) -> bool:
        """Elige o quita una vuelta. Devuelve True si queda elegida."""
        i = self._indice(ses, numero)
        if i is not None:
            del self._elegidas[i]
            return False
        self._elegidas.append((ses, numero, self._gama_libre()))
        return True

    def elegir(self, ses: "Sesion", numeros: list[int]) -> None:
        """Deja elegidas exactamente estas vueltas de la sesión (las de otras sesiones no se tocan)."""
        self._elegidas = [e for e in self._elegidas if e[0] is not ses or e[1] in numeros]
        for n in numeros:
            if not self.contiene(ses, n):
                self._elegidas.append((ses, n, self._gama_libre()))

    def solo(self, ses: "Sesion", numero: int) -> None:
        """Deja elegida únicamente esta vuelta."""
        self._elegidas = [(ses, numero, self._gamas[0])]

    def limpiar(self) -> None:
        self._elegidas = []

    def quitar_sesion(self, ses: "Sesion") -> None:
        self._elegidas = [e for e in self._elegidas if e[0] is not ses]

    def conservar_existentes(self, sesiones) -> None:
        """Quita las vueltas elegidas que ya no existen (se han cambiado las vueltas de la sesión o se ha quitado la sesión)."""
        self._elegidas = [(s, n, c) for s, n, c in self._elegidas
                          if any(s is x for x in sesiones) and any(v.numero == n for v in s.vueltas)]
