"""Arranque del analizador:  python -m analisis [archivo.csv | archivo.xrk ...]"""
import sys

from PyQt6 import QtWidgets  # PyQt6 se importa ANTES que pyqtgraph para que este lo use
import pyqtgraph as pg

from .sesion import sufijos_admitidos
from .ventana import Analizador


def main() -> None:
    pg.setConfigOptions(antialias=True, background="w", foreground="#444444")
    app = QtWidgets.QApplication(sys.argv)
    ventana = Analizador()
    ventana.show()
    ventana.abrir_archivos([r for r in sys.argv[1:] if r.lower().endswith(sufijos_admitidos())])  # Archivos pasados al abrir (o soltados sobre el lanzador)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
