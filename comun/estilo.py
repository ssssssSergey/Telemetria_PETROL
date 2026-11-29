"""Aspecto común de los dos programas (analizador y dashboard): paleta, hoja de estilos de Qt, logo y cabecera.

Es la «única tabla» del aspecto, como comun/canales.py lo es de los canales: si cambias un color o el estilo de los botones aquí,
cambia en los dos programas a la vez. Cada programa añade en su propio estilo.py lo que solo usa él.
"""
from __future__ import annotations

from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

NOMBRE_EQUIPO = "UPM MOTOSTUDENT PETROL"
ALTO_LOGO = 52             # Altura del logo en la cabecera (px)
FUENTES = ["Segoe UI", "Arial"]  # Tipografía de los dos programas (la primera que haya en el equipo)

# Paleta: morado de Petrol sobre fondo claro, como RaceStudio3
PRIMARIO = "#7B2CBF"
OSCURO = "#4A1D7A"
CABECERA = "#2E1156"
MEDIO = "#9D4EDD"
CLARO = "#EFE6FA"
RESALTE = "#E3D3F7"
BORDE = "#CDBBE6"
FONDO = "#F7F3FC"
CELDA = "#ECE7F3"
TEXTO = "#222222"
TENUE = "#777777"
ROJO = "#D32F2F"
VERDE = "#2E7D32"
# Para escribir sobre la cabecera y la barra de estado (fondo morado oscuro)
TEXTO_CABECERA = "#D9C8F0"
ROJO_CLARO = "#FF8A80"
VERDE_CLARO = "#8DE39B"

# Hoja de estilos de Qt: la usan los dos programas (el dashboard le añade unas pocas reglas suyas)
HOJA = f"""
QMainWindow, QWidget#fondo {{ background: {FONDO}; }}
QWidget {{ font-family: "Segoe UI", Arial; font-size: 12px; color: {TEXTO}; }}
QFrame#cab {{ background: {CABECERA}; border-bottom: 3px solid {MEDIO}; }}
QFrame#cab QPushButton {{ background: rgba(255, 255, 255, 26); color: white; border: 1px solid rgba(255, 255, 255, 90); border-radius: 4px; padding: 6px 14px; }}
QFrame#cab QPushButton:hover {{ background: rgba(255, 255, 255, 55); border-color: white; }}
QFrame#cab QPushButton:checked {{ background: {MEDIO}; border-color: #D9B8F5; }}
QFrame#barra {{ background: {CLARO}; border: 1px solid {BORDE}; }}
QFrame#barra QLabel {{ background: transparent; border: none; }}
QFrame#barra QPushButton {{ padding: 4px 12px; }}
QFrame#fila {{ background: white; border-bottom: 1px solid {BORDE}; }}
QFrame#fila QLabel, QFrame#fila QCheckBox {{ background: transparent; border: none; }}
QToolButton#quitar {{ border: none; color: {ROJO}; font-size: 18px; font-weight: bold; background: transparent; }}
QTabWidget::pane {{ border: 1px solid {BORDE}; top: -1px; background: white; }}
QTabBar::tab {{ background: {CLARO}; border: 1px solid {BORDE}; border-bottom: none; padding: 9px 22px;
               margin-right: 2px; font-size: 13px; font-weight: 600; color: {OSCURO}; }}
QTabBar::tab:selected {{ background: white; color: {PRIMARIO}; border-top: 3px solid {PRIMARIO}; }}
QTabBar::tab:hover:!selected {{ background: {RESALTE}; }}
QPushButton {{ background: white; border: 1px solid {BORDE}; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: {CLARO}; border-color: {PRIMARIO}; }}
QPushButton:checked {{ background: {PRIMARIO}; color: white; border-color: {PRIMARIO}; }}
QLineEdit, QComboBox {{ border: 1px solid {BORDE}; border-radius: 3px; padding: 4px 6px; background: white; }}
QTableWidget {{ background: white; gridline-color: #E6E0EE; border: 1px solid {BORDE}; alternate-background-color: #FAF7FD; }}
QHeaderView::section {{ background: {OSCURO}; color: white; padding: 5px; border: none; font-weight: 600; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea#lista {{ background: white; border: 1px solid {BORDE}; }}
QScrollBar:vertical {{ background: {FONDO}; width: 11px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {BORDE}; min-height: 30px; border-radius: 5px; }}
QScrollBar::handle:vertical:hover {{ background: {MEDIO}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QStatusBar {{ background: {OSCURO}; color: white; }}
QStatusBar QLabel {{ color: white; }}
"""

# Logo del equipo: el primero que exista (analisis/logo.png es donde lo pedía la versión anterior)
RAIZ = Path(__file__).resolve().parent.parent
ARCHIVOS_LOGO = (RAIZ / "comun" / "logo.png", RAIZ / "analisis" / "logo.png")


def cargar_logo(alto: int) -> QtGui.QPixmap:
    """Logo del equipo (comun/logo.png); si no existe, uno provisional dibujado."""
    for archivo in ARCHIVOS_LOGO:
        pm = QtGui.QPixmap(str(archivo))
        if not pm.isNull():
            return pm.scaledToHeight(alto, Qt.TransformationMode.SmoothTransformation)
    pm = QtGui.QPixmap(alto, alto)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    g = QtGui.QLinearGradient(0, 0, alto, alto)
    g.setColorAt(0, QtGui.QColor(MEDIO))
    g.setColorAt(1, QtGui.QColor(OSCURO))
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QBrush(g))
    p.drawRoundedRect(QtCore.QRectF(0, 0, alto, alto), alto * 0.18, alto * 0.18)
    p.setPen(QtGui.QColor("white"))
    f = QtGui.QFont("Arial")
    f.setBold(True)
    for texto, y, h, tam in (("UPM", 0.14, 0.42, 0.34), ("PETROL", 0.54, 0.3, 0.19)):
        f.setPixelSize(int(alto * tam))
        p.setFont(f)
        p.drawText(QtCore.QRectF(0, alto * y, alto, alto * h), Qt.AlignmentFlag.AlignCenter, texto)
    p.end()
    return pm


def icono_ventana(logo: QtGui.QPixmap) -> QtGui.QIcon:
    """Icono cuadrado para la ventana y la barra de tareas: el logo (blanco) sobre fondo morado."""
    n = 128
    pm = QtGui.QPixmap(n, n)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QtGui.QColor(CABECERA))
    p.drawRoundedRect(QtCore.QRectF(0, 0, n, n), 22, 22)
    img = logo.scaledToWidth(n - 16, Qt.TransformationMode.SmoothTransformation)
    p.drawPixmap(8, (n - img.height()) // 2, img)
    p.end()
    return QtGui.QIcon(pm)


class BarraTitulo(QtWidgets.QFrame):
    """Barra morada oscura con título blanco (como las de RaceStudio) y botón opcional a la derecha."""

    def __init__(self, texto: str, boton: QtWidgets.QWidget | None = None):
        super().__init__()
        self.setStyleSheet(f"background: {OSCURO};")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(8, 3, 4, 3)
        self._titulo = QtWidgets.QLabel(texto)
        self._titulo.setStyleSheet("color: white; font-weight: 600; background: transparent;")
        lay.addWidget(self._titulo, 1)
        if boton is not None:
            lay.addWidget(boton)

    def poner_texto(self, texto: str) -> None:
        self._titulo.setText(texto)


def barra_titulo(texto: str, boton: QtWidgets.QWidget | None = None) -> BarraTitulo:
    return BarraTitulo(texto, boton)


class CabeceraBase(QtWidgets.QFrame):
    """Franja oscura de arriba de los dos programas: logo, nombre del equipo y subtítulo.
    Cada programa hace una subclase que añade a self._lay lo suyo (botones, indicadores...)."""

    def __init__(self, logo: QtGui.QPixmap, subtitulo: str):
        super().__init__()
        self.setObjectName("cab")
        self._lay = QtWidgets.QHBoxLayout(self)
        self._lay.setContentsMargins(16, 6, 16, 6)
        self._lay.setSpacing(10)
        lbl_logo = QtWidgets.QLabel()
        lbl_logo.setPixmap(logo)
        lbl_logo.setStyleSheet("background: transparent;")
        self._lay.addWidget(lbl_logo)
        txt = QtWidgets.QVBoxLayout()
        txt.setSpacing(0)
        for texto, css in ((NOMBRE_EQUIPO, "font-size: 15px; font-weight: 800; color: white; letter-spacing: 1px;"),
                           (subtitulo, f"font-size: 11px; color: {TEXTO_CABECERA};")):
            lbl = QtWidgets.QLabel(texto)
            lbl.setStyleSheet(css + " background: transparent;")
            txt.addWidget(lbl)
        self._lay.addLayout(txt)
