"""Lectura de archivos .xrk de RaceStudio3 / AiM (sin interfaz).

El .xrk guarda cada canal con su propia frecuencia (el acelerómetro a 50 Hz, el GPS a 10 Hz, las temperaturas a 1 Hz...),
pero el analizador trabaja con UN solo eje de tiempo para todos los canales. Por eso aquí se pasan todos los canales a una
rejilla común, con el paso del canal más rápido:
  · canales continuos (RPM, velocidad, temperaturas...): se unen las muestras con rectas;
  · canales discretos (marcha, estados, contadores...): se mantiene el último valor, para que no salgan marchas «2.4».
El tiempo es el del registrador: 0 = inicio del registro, igual que en RaceStudio3.

La lectura del formato la hace la librería libxrk (pip install libxrk); si no está instalada, leer_xrk() lo explica.
"""
from __future__ import annotations

import contextlib
import io
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

PASO_MIN_MS, PASO_MAX_MS = 10, 100  # Límites del paso de la rejilla común (100 Hz ... 10 Hz)
UMBRAL_HUECO = 5.0                  # Un hueco de más de 5 periodos sin muestras en un canal continuo se deja sin dato (no se une con una recta)
INICIO_GPS = datetime(1980, 1, 6)   # Origen de la semana GPS

# Unidades de RaceStudio -> como se escriben en el analizador
UNIDADES = {"C": "°C", "deg": "°", "deg/s": "°/s", "gear": ""}
UNIDADES_DISCRETAS = {"gear", "#"}  # Canales con estas unidades son contadores/estados: no se interpolan
CANAL_FIX = "GPS_Fix"               # 0 = el GPS todavía no tiene posición; 2 = solo 2D (posición poco fiable); 3 = 3D
CANAL_PRECISION = "GPS_Position_Accuracy"  # Precisión estimada de la posición, en metros
FIX_MINIMO = 3                      # Por debajo (sin fix o fix 2D) la muestra del GPS no se usa
PRECISION_MAX_M = 100.0             # Una muestra con la precisión peor que esto no se usa (en marcha suele ser de 2 a 10 m)
MEDIDAS_GPS = ("GPS Speed", "GPS Latitude", "GPS Longitude", "GPS Altitude", "GPS_InlineAcc", "GPS_LateralAcc", "GPS_Yaw_Rate")  # Lo que no vale sin fix


class ErrorXRK(ValueError):
    """El archivo .xrk no se puede leer (o falta la librería para hacerlo)."""


@dataclass(frozen=True)
class VueltaXRK:
    numero: int
    inicio: float  # s desde el inicio del registro
    fin: float
    tipo: str      # «full», «in», «out»...

    @property
    def duracion(self) -> float:
        return self.fin - self.inicio


@dataclass
class DatosXRK:
    """Lo leído de un .xrk, ya en la rejilla común."""

    t: np.ndarray                                                      # s desde el inicio del registro, paso constante
    canales: dict[str, np.ndarray] = field(default_factory=dict)
    unidades: dict[str, str] = field(default_factory=dict)
    decimales: dict[str, int | None] = field(default_factory=dict)
    metadatos: dict = field(default_factory=dict)                      # Piloto, moto, circuito... tal como los guarda RaceStudio
    vueltas: list[VueltaXRK] = field(default_factory=list)
    inicio: datetime | None = None                                     # Fecha y hora del registro


def disponible() -> bool:
    """True si está instalada la librería que lee los .xrk."""
    try:
        import libxrk  # noqa: F401
    except ImportError:
        return False
    return True


def leer_xrk(ruta: str | Path) -> DatosXRK:
    """Lee un .xrk. Lanza OSError si no se puede abrir y ErrorXRK si no es un .xrk válido o falta libxrk."""
    try:
        import libxrk
    except ImportError as e:
        raise ErrorXRK("para abrir archivos .xrk hace falta la librería «libxrk» (instálala con:  pip install libxrk).") from e
    try:
        with contextlib.redirect_stdout(io.StringIO()):  # libxrk escribe avisos por pantalla (p. ej. un tipo de calibración que no conoce): no son errores
            log = libxrk.aim_xrk(str(ruta))
    except OSError:
        raise
    except Exception as e:  # Es una librería externa en C: cualquier fallo al interpretar el archivo se cuenta como archivo no válido
        raise ErrorXRK(f"no es un archivo .xrk válido ({e}).") from e
    if not log.channels:
        raise ErrorXRK("no se ha encontrado ningún canal (¿es un .xrk de RaceStudio3 / AiM?).")

    crudos = {n: _canal_crudo(tabla, n) for n, tabla in log.channels.items()}
    _quitar_gps_sin_fix(crudos)
    paso = _paso_rejilla(crudos)
    final = max(tc[-1] for tc, _v, _m in crudos.values())
    rejilla = np.arange(0.0, final + 1e-9, paso)

    datos = DatosXRK(t=rejilla / 1000.0, metadatos=dict(log.metadata or {}))
    for nombre, (tc, v, meta) in crudos.items():
        y = _remuestrear(tc, v, rejilla, continuo=_es_continuo(meta))
        if np.isnan(y).all():
            continue
        datos.canales[nombre] = y
        unidad = meta.get("units", "")
        datos.unidades[nombre] = UNIDADES.get(unidad, unidad)
        datos.decimales[nombre] = _entero(meta.get("dec_pts"))
    if not datos.canales:
        raise ErrorXRK("los canales del archivo no contienen datos.")
    datos.vueltas = _vueltas(log)
    datos.inicio = _inicio_registro(datos.metadatos, _fecha_gps(crudos))
    return datos


# ---------- Canales ----------
def _canal_crudo(tabla, nombre: str) -> tuple[np.ndarray, np.ndarray, dict[str, str]]:
    """(milisegundos, valores, metadatos) de un canal, con el tiempo en orden creciente."""
    tc = tabla.column("timecodes").to_numpy(zero_copy_only=False).astype(float)
    v = tabla.column(nombre).to_numpy(zero_copy_only=False).astype(float)
    meta = {k.decode(): x.decode() for k, x in (tabla.schema.field(nombre).metadata or {}).items()}
    if len(tc) > 1 and np.any(np.diff(tc) < 0):
        orden = np.argsort(tc, kind="stable")
        tc, v = tc[orden], v[orden]
    return tc, v, meta


def _quitar_gps_sin_fix(crudos: dict) -> None:
    """Deja sin dato las muestras del GPS que no son una medida fiable, para que no se unan con una recta a las buenas:
      · antes del primer fix vienen ceros de relleno (velocidad 0, aceleración 0...);
      · al coger señal, el receptor puede dar una o dos muestras con fix 2D, pocos satélites y una precisión de kilómetros:
        una posición lejos del circuito y una velocidad inventada (p. ej. 190 km/h parado), que dibujaría una línea en el
        mapa, falsearía la velocidad máxima y la distancia.
    Se descartan las muestras con fix menor que FIX_MINIMO o con precisión peor que PRECISION_MAX_M."""
    fix = crudos.get(CANAL_FIX)
    if fix is None:
        return
    tc_fix, v_fix, _ = fix
    malas = ~(v_fix >= FIX_MINIMO)
    precision = crudos.get(CANAL_PRECISION)
    if precision is not None and np.array_equal(precision[0], tc_fix):
        malas |= precision[1] > PRECISION_MAX_M
    for nombre in MEDIDAS_GPS:
        if nombre in crudos and len(crudos[nombre][0]) == len(tc_fix) and np.array_equal(crudos[nombre][0], tc_fix):  # Mismas muestras que el fix
            crudos[nombre][1][malas] = np.nan


def _es_continuo(meta: dict[str, str]) -> bool:
    """Un canal se interpola si RaceStudio lo marca así y no es un contador o un estado (la marcha, un indicador...)."""
    return meta.get("interpolate") == "True" and meta.get("units", "") not in UNIDADES_DISCRETAS and meta.get("function") != "Gear"


def _entero(texto: str | None) -> int | None:
    try:
        return int(texto)
    except (TypeError, ValueError):
        return None


def _paso_rejilla(crudos: dict) -> float:
    """Milisegundos entre muestras de la rejilla común: el periodo del canal más rápido (entre 10 y 100 ms)."""
    periodos = [float(np.median(np.diff(tc))) for tc, _v, _m in crudos.values() if len(tc) >= 20]
    periodos = [p for p in periodos if p > 0]
    return float(np.clip(round(min(periodos)), PASO_MIN_MS, PASO_MAX_MS)) if periodos else float(PASO_MAX_MS)


def _remuestrear(tc: np.ndarray, v: np.ndarray, rejilla: np.ndarray, continuo: bool) -> np.ndarray:
    """Valores del canal en los instantes de la rejilla. Fuera del tramo en que el canal tiene datos, NaN."""
    bien = np.isfinite(v)
    if not bien.any():
        return np.full(len(rejilla), np.nan)
    tc, v = tc[bien], v[bien]  # Las muestras sin dato se saltan
    periodo = float(np.median(np.diff(tc))) if len(tc) > 1 else 0.0
    if continuo:
        y = np.interp(rejilla, tc, v, left=np.nan, right=np.nan)
        if len(tc) > 1 and periodo > 0:  # Si el canal se queda sin datos un buen rato, no se inventa una recta sobre el hueco
            hueco = np.diff(tc) > UMBRAL_HUECO * periodo
            if hueco.any():
                tramo = np.clip(np.searchsorted(tc, rejilla, side="right") - 1, 0, len(hueco) - 1)
                y[hueco[tramo] & (rejilla > tc[0]) & (rejilla < tc[-1])] = np.nan
        return y
    i = np.searchsorted(tc, rejilla, side="right") - 1  # Última muestra anterior a cada instante
    y = np.where(i >= 0, v[np.clip(i, 0, None)], np.nan)
    y[rejilla > tc[-1] + periodo] = np.nan              # Pasado un periodo desde la última muestra, ya no se mantiene el valor
    return y


# ---------- Vueltas ----------
def _vueltas(log) -> list[VueltaXRK]:
    try:
        filas = log.laps.to_pylist() if log.laps is not None else []
    except Exception:  # Las vueltas son un extra: si no se entienden, la sesión se abre igualmente
        return []
    return [VueltaXRK(int(f["num"]), f["start_time"] / 1000.0, f["end_time"] / 1000.0, str(f.get("lap_type", ""))) for f in filas]


# ---------- Fecha y hora ----------
def _fecha_gps(crudos: dict):
    """Día que dice el GPS (semana GPS + milisegundos de la semana) en la primera muestra con fix; None si no hay GPS."""
    semana, itow = crudos.get("GPS_Week"), crudos.get("GPS_ITOW")
    if semana is None or itow is None or len(semana[1]) != len(itow[1]):
        return None
    validas = np.where((semana[1] > 0) & (itow[1] > 0))[0]
    if not len(validas):
        return None
    k = validas[0]
    return (INICIO_GPS + timedelta(weeks=float(semana[1][k]), milliseconds=float(itow[1][k]))).date()


def _inicio_registro(meta: dict, fecha_gps) -> datetime | None:
    """Fecha y hora del registro. RaceStudio guarda la fecha como mes/día/año, pero por si algún archivo la trae como día/mes/año
    se comprueba contra la fecha del GPS (si no hay GPS, se toma mes/día/año)."""
    fecha, hora = str(meta.get("Log Date", "")).strip(), str(meta.get("Log Time", "")).strip() or "00:00:00"
    candidatas = []
    for formato in ("%m/%d/%Y", "%d/%m/%Y"):
        try:
            candidatas.append(datetime.strptime(f"{fecha} {hora}", f"{formato} %H:%M:%S"))
        except ValueError:
            continue
    if not candidatas:
        return None
    if fecha_gps is not None:
        for c in candidatas:
            if abs((c.date() - fecha_gps).days) <= 1:
                return c
    return candidatas[0]
