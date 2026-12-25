"""Catálogo único de canales de telemetría.

Antes cada programa tenía su propia tabla de unidades y decimales (UNIDADES/DECIMALES en el
analizador y VARIABLES en el dashboard). Ahora hay una sola: si añades o cambias un canal aquí,
cambia en los dos programas a la vez.
"""
from __future__ import annotations

import math
from dataclasses import dataclass


@dataclass(frozen=True)
class Canal:
    """Descripción de un canal: cómo se llama, en qué unidad va y cómo se escribe su valor."""

    clave: str                    # Nombre en el JSON / columna del CSV
    nombre: str = ""              # Texto legible (lo usa el dashboard en las casillas)
    unidad: str = ""
    decimales: int | None = None  # None = automático (entero si lo es, si no 2 decimales)
    escala: float = 1.0           # Factor que pasa el valor recibido a la unidad que se muestra (p. ej. 0.1: décimas de segundo → s)

    @property
    def etiqueta(self) -> str:
        """Nombre con unidad, como RaceStudio: «RPM [rpm]»."""
        return f"{self.clave} [{self.unidad}]" if self.unidad else self.clave

    @property
    def titulo(self) -> str:
        """Texto para mostrar al usuario (si no hay nombre legible, la clave)."""
        return self.nombre or self.clave

    def formatear(self, valor: float | None, entero: bool | None = None) -> str:
        """Valor como texto. «entero» fuerza 0 decimales (True) o 2 (False); None = decidir por el valor."""
        if valor is None or not math.isfinite(valor):
            return "—"
        valor = valor * self.escala
        if self.decimales is not None:
            decimales = self.decimales
        else:
            if entero is None:
                entero = float(valor).is_integer()
            decimales = 0 if entero else 2
        return f"{valor:.{decimales}f}"


_CATALOGO = {c.clave: c for c in (
    Canal("RPM", "Revoluciones", "rpm", 0),
    Canal("GEAR", "Marcha", "#", 0),
    Canal("TPS", "Acelerador", "%", 1),
    Canal("ECT", "Temp. motor", "°C", 1),
    Canal("IAT", "Temp. aire", "°C", 1),
    Canal("VBAT", "Batería", "V", 2),
    Canal("MAP", "Presión colector", "mbar", 0),
    Canal("SPEED", "Velocidad", "km/h", 0),
    Canal("ROLL", "Inclinación", "º", 1),
    Canal("P_FRENOS", "Presión freno", "bar", 1),
    Canal("Latencia", "Latencia", "ms", 0),
    Canal("LAT_TOTAL", "Latencia total", "ms", 0),  # La calcula el dashboard: de la toma de datos en la moto a la llegada al PC
    Canal("t", "Tiempo desde el arranque", "s", 1, escala=0.1),  # El firmware lo envía en décimas de segundo
)}


CANAL_VELOCIDAD = "SPEED"  # Canal en km/h del que el analizador calcula la distancia recorrida (integrándolo en el tiempo)

# Parejas de canales (latitud, longitud) en grados con las que el analizador dibuja el recorrido en el mapa. La primera que exista en una
# sesión es la que se usa; las mayúsculas no importan. Cuando tu sistema grabe el GPS en el CSV, ponle a las columnas uno de estos nombres
# (o añade aquí el tuyo) y la sesión tendrá mapa, vueltas y sectores igual que un .xrk.
CANALES_POSICION = (("GPS Latitude", "GPS Longitude"), ("LAT", "LON"), ("LATITUDE", "LONGITUDE"), ("LATITUD", "LONGITUD"),
                    ("GPS_LAT", "GPS_LON"), ("GPS_LATITUDE", "GPS_LONGITUDE"))


_DERIVADOS: dict[str, Canal] = {}  # Canales que calcula el analizador (matemáticos): existen mientras estén definidos
_EXTERNOS: dict[str, Canal] = {}   # Canales que traen los archivos de otros sistemas (RaceStudio3...) con su propia unidad; el catálogo manda sobre ellos


def claves_catalogo() -> list[str]:
    """Claves de los canales del catálogo, en su orden."""
    return list(_CATALOGO)


def registrar_derivado(c: Canal) -> None:
    """Da a un canal calculado su unidad y decimales (el analizador lo hace al definir un canal matemático)."""
    _DERIVADOS[c.clave] = c


def olvidar_derivado(clave: str) -> None:
    _DERIVADOS.pop(clave, None)


def registrar_externo(c: Canal) -> None:
    """Da unidad y decimales a un canal que viene de otro sistema (p. ej. un .xrk). Si el canal ya está en el catálogo, se respeta el catálogo."""
    if c.clave not in _CATALOGO:
        _EXTERNOS[c.clave] = c


def canal(clave: str) -> Canal:
    """Devuelve la descripción de un canal; los que no están en el catálogo van sin unidad y con decimales automáticos."""
    return _CATALOGO.get(clave) or _DERIVADOS.get(clave) or _EXTERNOS.get(clave) or Canal(clave)
