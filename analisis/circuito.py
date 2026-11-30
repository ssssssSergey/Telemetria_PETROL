"""Geometría del circuito (sin interfaz): el recorrido GPS, las líneas de cruce (meta y sectores), la detección de vueltas y la base de circuitos.

Como en RaceStudio3, un circuito es una línea de meta y, si se quiere, unas líneas de sector. Las vueltas salen de las veces que la moto
cruza la meta. Los .xrk ya traen las vueltas calculadas por el registrador (de ahí se deduce dónde está la meta); un CSV con GPS las
calculará con una meta guardada en la base de circuitos o colocada a mano en el mapa.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from comun.canales import CANALES_POSICION

RADIO_TIERRA = 6_371_000.0      # m
SEMIANCHO_LINEA = 25.0          # m a cada lado del centro de una línea de meta o de sector
SEPARACION_MIN_CRUCES = 10.0    # s: dos cruces más juntos que esto se toman por uno (rebotes del GPS)
VELOCIDAD_MIN_CRUCE = 2.0       # m/s: un cruce a menos velocidad que esta no es una vuelta, es el GPS bailando con la moto parada sobre la meta
HUECO_MAX_GPS = 1.0             # s: entre dos posiciones seguidas con más tiempo que esto no se busca cruce (el GPS se perdió)
VUELTA_PARCIAL_MIN = 5.0        # s: lo que queda antes de la primera meta o después de la última solo cuenta como vuelta de salida / entrada si dura más que esto
DISPERSION_MAX_META = 30.0      # m: al deducir la meta de las vueltas del registrador, las fronteras más lejos que esto del centro se descartan
DISTANCIA_MAX_LINEA = 60.0       # m: una meta o un sector colocados más lejos que esto del recorrido de una sesión no son de esa sesión


def proyectar(origen: tuple[float, float], lat, lon) -> tuple:
    """(x, y) en metros (x = este, y = norte) de uno o varios puntos geográficos, sobre el plano local con el origen dado."""
    lat0, lon0 = origen
    return (np.radians(np.asarray(lon, dtype=float) - lon0) * RADIO_TIERRA * math.cos(math.radians(lat0)),
            np.radians(np.asarray(lat, dtype=float) - lat0) * RADIO_TIERRA)


def deproyectar(origen: tuple[float, float], x: float, y: float) -> tuple[float, float]:
    """(latitud, longitud) de un punto en metros del plano local con el origen dado."""
    lat0, lon0 = origen
    return lat0 + math.degrees(y / RADIO_TIERRA), lon0 + math.degrees(x / (RADIO_TIERRA * math.cos(math.radians(lat0))))


@dataclass(frozen=True)
class Vuelta:
    """Una vuelta de la sesión: cuándo empieza y acaba, en segundos de la sesión."""

    numero: int
    inicio: float
    fin: float
    tipo: str = ""  # «full», «in», «out»...

    @property
    def duracion(self) -> float:
        return self.fin - self.inicio


class Trayectoria:
    """Recorrido de una sesión, muestra a muestra: tiempo, latitud y longitud, y la posición en metros sobre un plano local
    (x = este, y = norte, con el origen en el centro del recorrido). Donde no hay posición (sin fix de GPS) hay NaN.

    Un recorte (una vuelta) conserva el mismo origen que el recorrido entero: así sus puntos caen en el mismo sitio del mapa.
    """

    def __init__(self, t: np.ndarray, lat: np.ndarray, lon: np.ndarray, origen: tuple[float, float] | None = None):
        lat, lon = np.asarray(lat, dtype=float), np.asarray(lon, dtype=float)
        bien = np.isfinite(lat) & np.isfinite(lon) & ~((lat == 0) & (lon == 0))  # (0, 0) es lo que graban muchos GPS sin fix
        self.t = np.asarray(t, dtype=float)
        self.lat, self.lon = np.where(bien, lat, np.nan), np.where(bien, lon, np.nan)
        self.origen = origen or ((float(lat[bien].mean()), float(lon[bien].mean())) if bien.any() else (0.0, 0.0))
        self.x, self.y = self.proyectar(self.lat, self.lon)

    @classmethod
    def desde_canales(cls, t: np.ndarray, canales: dict[str, np.ndarray]) -> "Trayectoria | None":
        """La trayectoria de una sesión a partir de su pareja de canales de posición (ver CANALES_POSICION); None si no tiene o no hay posiciones."""
        por_mayusculas = {n.upper(): n for n in canales}
        for lat, lon in CANALES_POSICION:
            if lat.upper() in por_mayusculas and lon.upper() in por_mayusculas:
                tray = cls(t, canales[por_mayusculas[lat.upper()]], canales[por_mayusculas[lon.upper()]])
                if tray.n_validas >= 2:
                    return tray
        return None

    def recortar(self, i: int, j: int, desplazamiento: float = 0.0) -> "Trayectoria":
        """El tramo de muestras i..j (sin copiar los datos) y con el tiempo contado desde «desplazamiento»."""
        r = object.__new__(Trayectoria)
        r.t, r.lat, r.lon = self.t[i:j] - desplazamiento, self.lat[i:j], self.lon[i:j]
        r.x, r.y, r.origen = self.x[i:j], self.y[i:j], self.origen
        return r

    # ----- Consultas -----
    @property
    def validas(self) -> np.ndarray:
        return np.isfinite(self.x) & np.isfinite(self.y)

    @property
    def n_validas(self) -> int:
        return int(self.validas.sum())

    def proyectar(self, lat, lon) -> tuple:
        """(x, y) en metros de uno o varios puntos geográficos, sobre el plano de esta trayectoria."""
        return proyectar(self.origen, lat, lon)

    def geografica(self, x: float, y: float) -> tuple[float, float]:
        """(latitud, longitud) de un punto en metros del plano de esta trayectoria."""
        return deproyectar(self.origen, x, y)

    def posicion_en(self, instantes) -> tuple[np.ndarray, np.ndarray]:
        """(x, y) en los instantes dados (interpolando); NaN fuera del tramo con posición."""
        v = self.validas
        if not v.any():
            nan = np.full(np.shape(instantes), np.nan)
            return nan, nan.copy()
        instantes = np.asarray(instantes, dtype=float)
        return (np.interp(instantes, self.t[v], self.x[v], left=np.nan, right=np.nan),
                np.interp(instantes, self.t[v], self.y[v], left=np.nan, right=np.nan))

    def rumbo_en(self, instantes, ventana: float = 1.0) -> np.ndarray:
        """Rumbo de marcha (grados, 0 = norte, 90 = este) en los instantes dados, según el movimiento en ±ventana/2 segundos."""
        instantes = np.asarray(instantes, dtype=float)
        x0, y0 = self.posicion_en(instantes - ventana / 2)
        x1, y1 = self.posicion_en(instantes + ventana / 2)
        return np.degrees(np.arctan2(x1 - x0, y1 - y0)) % 360.0

    def muestra_mas_cercana(self, x: float, y: float) -> tuple[int, float] | None:
        """(índice de la muestra más cercana al punto, distancia en metros); None si no hay ninguna posición."""
        v = self.validas
        if not v.any():
            return None
        d = np.hypot(np.where(v, self.x, np.inf) - x, np.where(v, self.y, np.inf) - y)
        i = int(np.argmin(d))
        return i, float(d[i])

    def pasa_cerca(self, lat: float, lon: float, distancia: float = DISTANCIA_MAX_LINEA) -> bool:
        """True si el recorrido pasa a menos de «distancia» metros de ese punto (para saber si una meta o un sector colocados son de este circuito)."""
        x, y = self.proyectar(lat, lon)
        cerca = self.muestra_mas_cercana(float(x), float(y))
        return cerca is not None and cerca[1] <= distancia

    def centro(self) -> tuple[float, float] | None:
        """(latitud, longitud) del punto medio del recorrido (mediana de las posiciones con dato); None si no hay ninguna."""
        v = self.validas
        return (float(np.median(self.lat[v])), float(np.median(self.lon[v]))) if v.any() else None

    def longitud(self) -> float:
        """Metros que mide el recorrido (suma de los tramos entre posiciones seguidas, sin saltar huecos grandes)."""
        v = self.validas
        par = v[:-1] & v[1:] & (np.diff(self.t) <= HUECO_MAX_GPS)
        return float(np.hypot(np.diff(self.x), np.diff(self.y))[par].sum())


@dataclass(frozen=True)
class LineaCruce:
    """Línea de meta o de sector: un punto del circuito (en grados), el rumbo en que se cruza y la mitad de su ancho.

    Se guarda en coordenadas geográficas para valer en cualquier sesión del mismo circuito, sea cual sea el origen de su plano local.
    """

    lat: float
    lon: float
    rumbo: float                       # grados: 0 = norte, 90 = este; sentido en el que se cruza
    semiancho: float = SEMIANCHO_LINEA  # m

    def extremos(self, origen: tuple[float, float]) -> tuple[tuple[float, float], tuple[float, float]]:
        """Los dos extremos de la línea (en metros) sobre el plano con el origen dado (para dibujarla en el mapa)."""
        cx, cy = proyectar(origen, self.lat, self.lon)
        b = math.radians(self.rumbo)
        nx, ny = math.cos(b) * self.semiancho, -math.sin(b) * self.semiancho  # Perpendicular al rumbo
        return (float(cx - nx), float(cy - ny)), (float(cx + nx), float(cy + ny))

    def cruces(self, tray: Trayectoria, separacion: float = SEPARACION_MIN_CRUCES) -> np.ndarray:
        """Instantes (s de la sesión) en que la trayectoria cruza la línea en su sentido, con el tiempo interpolado entre las dos
        muestras que la rodean. Un cruce en sentido contrario, o fuera de los extremos, no cuenta."""
        cx, cy = tray.proyectar(self.lat, self.lon)
        b = math.radians(self.rumbo)
        dx, dy = math.sin(b), math.cos(b)               # Sentido de marcha
        x, y, t = tray.x - cx, tray.y - cy, tray.t
        if len(t) < 2:
            return np.empty(0)
        s = x * dx + y * dy                              # Posición a lo largo del sentido de marcha (0 = sobre la línea)
        u = x * dy - y * dx                              # Posición a lo largo de la línea (0 = centro)
        valido = np.isfinite(s) & np.isfinite(u)
        par = valido[:-1] & valido[1:] & (np.diff(t) <= HUECO_MAX_GPS)
        s0, s1 = s[:-1], s[1:]
        i = np.flatnonzero(par & (s0 < 0) & (s1 >= 0))
        if not len(i):
            return np.empty(0)
        f = -s0[i] / (s1[i] - s0[i])
        dentro = np.abs(u[i] + f * (u[i + 1] - u[i])) <= self.semiancho
        instantes = (t[i] + f * (t[i + 1] - t[i]))[dentro]
        if len(instantes):  # Con la moto parada sobre la línea, el ruido del GPS la cruza y la «descruza»: solo valen los cruces en marcha
            x0, y0 = tray.posicion_en(instantes - 0.5)
            x1, y1 = tray.posicion_en(instantes + 0.5)
            instantes = instantes[np.hypot(x1 - x0, y1 - y0) >= VELOCIDAD_MIN_CRUCE]  # Medio segundo antes y después (1 s en total)
        if len(instantes) > 1:  # Rebotes: de cada grupo de cruces muy seguidos, el primero
            instantes = instantes[np.concatenate(([True], np.diff(instantes) >= separacion))]
        return instantes

    def a_dict(self) -> dict:
        return {"lat": self.lat, "lon": self.lon, "rumbo": round(self.rumbo, 2), "semiancho": self.semiancho}

    @classmethod
    def desde_dict(cls, d: dict) -> "LineaCruce":
        return cls(float(d["lat"]), float(d["lon"]), float(d["rumbo"]) % 360.0, float(d.get("semiancho", SEMIANCHO_LINEA)))

    @classmethod
    def en_muestra(cls, tray: Trayectoria, i: int, semiancho: float = SEMIANCHO_LINEA) -> "LineaCruce":
        """Línea que pasa por la muestra i de la trayectoria, perpendicular al sentido de marcha en ese punto."""
        rumbo = float(tray.rumbo_en([tray.t[i]])[0])
        if not math.isfinite(rumbo):  # Sin movimiento medible alrededor: se prueba con una ventana más ancha
            rumbo = float(tray.rumbo_en([tray.t[i]], 5.0)[0])
        return cls(float(tray.lat[i]), float(tray.lon[i]), rumbo if math.isfinite(rumbo) else 0.0, semiancho)


@dataclass
class Circuito:
    """Un circuito: su línea de meta y sus líneas de sector (en el orden en que se colocaron)."""

    nombre: str = ""
    meta: LineaCruce | None = None
    sectores: list[LineaCruce] = field(default_factory=list)
    origen: str = ""  # De dónde sale (texto para el usuario): «deducida de las vueltas del registrador», «de la base de circuitos», «colocada a mano»...

    def copia(self) -> "Circuito":
        return Circuito(self.nombre, self.meta, list(self.sectores), self.origen)

    def a_dict(self) -> dict:
        return {"nombre": self.nombre, "meta": self.meta.a_dict() if self.meta else None, "sectores": [s.a_dict() for s in self.sectores]}

    @classmethod
    def desde_dict(cls, d: dict) -> "Circuito":
        return cls(str(d.get("nombre", "")), LineaCruce.desde_dict(d["meta"]) if d.get("meta") else None,
                   [LineaCruce.desde_dict(s) for s in d.get("sectores", [])])

    @classmethod
    def deducir(cls, tray: Trayectoria, vueltas: list[Vuelta], nombre: str = "") -> "Circuito | None":
        """Circuito con la meta deducida de las vueltas que trae el registrador: la meta está donde terminan y empiezan vueltas.
        None si no hay fronteras entre vueltas con posición. Un valor atípico (p. ej. una frontera en el pit) no desplaza el resultado."""
        instantes = np.array([v.fin for v in vueltas[:-1]])
        if not len(instantes):
            return None
        x, y = tray.posicion_en(instantes)
        rumbos = np.radians(tray.rumbo_en(instantes))
        bien = np.isfinite(x) & np.isfinite(y) & np.isfinite(rumbos)
        if not bien.any():
            return None
        cx, cy = np.median(x[bien]), np.median(y[bien])
        cerca = bien & (np.hypot(x - cx, y - cy) <= DISPERSION_MAX_META)
        if not cerca.any():
            return None
        cx, cy = float(np.mean(x[cerca])), float(np.mean(y[cerca]))
        rumbo = math.degrees(math.atan2(np.sin(rumbos[cerca]).sum(), np.cos(rumbos[cerca]).sum())) % 360.0
        lat, lon = tray.geografica(cx, cy)
        return cls(nombre, LineaCruce(lat, lon, rumbo), [], f"deducida de las vueltas del registrador ({int(cerca.sum())} cruces)")

    def detectar_vueltas(self, tray: Trayectoria) -> list[Vuelta]:
        """Las vueltas de la trayectoria según la meta: una por cada par de cruces seguidos, más la de salida (antes del primer cruce)
        y la de entrada (después del último) si duran más de VUELTA_PARCIAL_MIN. Sin meta o sin cruces, ninguna."""
        if self.meta is None:
            return []
        cruces = self.meta.cruces(tray)
        if not len(cruces) or not len(tray.t):
            return []
        vueltas, numero = [], 1
        if cruces[0] - tray.t[0] > VUELTA_PARCIAL_MIN:
            vueltas.append(Vuelta(0, float(tray.t[0]), float(cruces[0]), "out"))
        for a, b in zip(cruces[:-1], cruces[1:]):
            vueltas.append(Vuelta(numero, float(a), float(b), "full"))
            numero += 1
        if tray.t[-1] - cruces[-1] > VUELTA_PARCIAL_MIN:
            vueltas.append(Vuelta(numero, float(cruces[-1]), float(tray.t[-1]), "in"))
        return vueltas


class BaseCircuitos:
    """Los circuitos guardados (un JSON legible, como los canales matemáticos): se reconocen por donde pasa la trayectoria."""

    def __init__(self, circuitos: list[Circuito] | None = None):
        self._circuitos: dict[str, Circuito] = {c.nombre: c for c in circuitos or [] if c.nombre}

    def __iter__(self):
        return iter(self._circuitos.values())

    def __len__(self):
        return len(self._circuitos)

    def __contains__(self, nombre: str) -> bool:
        return nombre in self._circuitos

    def poner(self, circuito: Circuito) -> None:
        """Guarda un circuito (si ya había uno con ese nombre, lo sustituye)."""
        self._circuitos[circuito.nombre] = circuito.copia()

    def quitar(self, nombre: str) -> None:
        self._circuitos.pop(nombre, None)

    def reconocer(self, tray: Trayectoria) -> Circuito | None:
        """El circuito guardado cuya meta cruza más veces la trayectoria (None si ninguna la cruza). Devuelve una copia."""
        mejor, mas = None, 0
        for c in self._circuitos.values():
            n = len(c.meta.cruces(tray)) if c.meta else 0
            if n > mas:
                mejor, mas = c, n
        if mejor is None:
            return None
        copia = mejor.copia()
        copia.origen = "de la base de circuitos"
        return copia

    def guardar(self, ruta: Path) -> None:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"version": 1, "circuitos": [c.a_dict() for c in self._circuitos.values()]}, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: Path) -> "BaseCircuitos":
        """Lee el JSON; lo que no se entienda se ignora (nunca impide arrancar el programa)."""
        try:
            crudos = json.loads(Path(ruta).read_text(encoding="utf-8"))["circuitos"]
        except (OSError, ValueError, KeyError, TypeError):
            return cls()
        circuitos = []
        for d in crudos if isinstance(crudos, list) else []:
            try:
                circuitos.append(Circuito.desde_dict(d))
            except (ValueError, KeyError, TypeError):
                continue
        return cls(circuitos)
