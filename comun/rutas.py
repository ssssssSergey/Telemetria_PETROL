"""Rutas compartidas: la carpeta de grabaciones que escribe el dashboard y abre el analizador."""
from pathlib import Path

from PyQt6 import QtCore


def carpeta_grabaciones() -> Path:
    """Carpeta «grabaciones» dentro del Escritorio real del usuario (vale aunque Windows esté en otro idioma o con OneDrive).

    Si prefieres una ruta fija, devuélvela aquí, por ejemplo: return Path(r"D:\\Telemetria\\grabaciones")
    """
    escritorio = QtCore.QStandardPaths.writableLocation(QtCore.QStandardPaths.StandardLocation.DesktopLocation)
    return Path(escritorio or Path.home()) / "grabaciones"


def archivo_canales_matematicos() -> Path:
    """Archivo donde el analizador guarda los canales matemáticos definidos (para que no haya que crearlos cada vez).

    Es un JSON legible: se puede copiar a otro ordenador o compartir con el equipo.
    """
    return Path.home() / "Telemetria_PETROL" / "canales_matematicos.json"


def archivo_circuitos() -> Path:
    """Archivo donde el analizador guarda los circuitos (meta y sectores) para reconocerlos al abrir otras sesiones.

    Es un JSON legible: se puede copiar a otro ordenador o compartir con el equipo.
    """
    return Path.home() / "Telemetria_PETROL" / "circuitos.json"
