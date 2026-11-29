"""Arranque del dashboard:  python -m dashboard"""
import signal
import sys

from PyQt6 import QtWidgets

from comun.rutas import carpeta_grabaciones
from . import config as C
from .fuente_mqtt import FuenteMQTT
from .ventana import VentanaDashboard


def main() -> None:
    app = QtWidgets.QApplication(sys.argv)
    fuente = FuenteMQTT(C.BROKER, C.PUERTO, C.TOPIC, C.USUARIO, C.PASSWORD, C.USAR_TLS)
    ventana = VentanaDashboard(fuente)
    app.aboutToQuit.connect(ventana.cerrar)                # Al cerrar la ventana (o app.quit())
    signal.signal(signal.SIGINT, lambda *_: app.quit())    # Ctrl+C en la consola cierra limpiamente
    print(f"Dashboard listo. Carpeta de grabaciones: {carpeta_grabaciones()}")
    ventana.iniciar()
    fuente.iniciar()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
