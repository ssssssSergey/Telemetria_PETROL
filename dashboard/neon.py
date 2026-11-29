"""Base gráfica del estilo neón: utilidades de dibujo y clases base de los widgets que se pintan a mano."""
from __future__ import annotations

import math
import time

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from . import config as C


# ---------------- Utilidades de dibujo ----------------
def color(c, alfa: int = 255) -> QtGui.QColor:
    """Color Qt a partir de "#rrggbb" (u otro color) con transparencia 0-255."""
    q = QtGui.QColor(c)
    q.setAlpha(alfa)
    return q


def mezclar(c1, c2, f: float) -> QtGui.QColor:
    """Mezcla dos colores: f=0 da c1, f=1 da c2."""
    a, b = QtGui.QColor(c1), QtGui.QColor(c2)
    return QtGui.QColor(*(int(x + (y - x) * f) for x, y in ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def fuente(px: float, negrita=False, mono=False, espaciado=0.0) -> QtGui.QFont:
    f = QtGui.QFont()
    f.setFamilies(C.FUENTES_MONO if mono else C.FUENTES)
    f.setPixelSize(max(1, int(px)))
    f.setBold(negrita)
    if espaciado:
        f.setLetterSpacing(QtGui.QFont.SpacingType.AbsoluteSpacing, espaciado)
    return f


def etiqueta(texto: str, px: float, col: str, negrita=False, espaciado=0.0, mono=False) -> QtWidgets.QLabel:
    lbl = QtWidgets.QLabel(texto)
    lbl.setFont(fuente(px, negrita, mono, espaciado))
    lbl.setStyleSheet(f"color: {col}; background: transparent;")
    return lbl


def con_brillo(widget: QtWidgets.QWidget, col: str, radio=14, alfa=200) -> QtWidgets.QGraphicsDropShadowEffect:
    """Resplandor de neón alrededor de un widget (sombra sin desplazamiento)."""
    ef = QtWidgets.QGraphicsDropShadowEffect(widget)
    ef.setBlurRadius(radio)
    ef.setOffset(0, 0)
    ef.setColor(color(col, alfa))
    widget.setGraphicsEffect(ef)
    return ef


def poligono(x, y, w, h, c) -> QtGui.QPolygonF:
    """Rectángulo con las esquinas superior derecha e inferior izquierda cortadas c píxeles."""
    return QtGui.QPolygonF([QtCore.QPointF(px, py) for px, py in (
        (x, y), (x + w - c, y), (x + w, y + c), (x + w, y + h), (x + c, y + h), (x, y + h - c))])


def texto_neon(p: QtGui.QPainter, rect, texto, fnt, glow, flags=Qt.AlignmentFlag.AlignCenter, brillo=40, principal=C.TEXTO):
    """Texto con halo: copias desplazadas y transparentes debajo y el texto nítido encima."""
    p.setFont(fnt)
    p.setPen(color(glow, brillo))
    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1.5, -1.5), (1.5, -1.5), (-1.5, 1.5), (1.5, 1.5)):
        p.drawText(rect.translated(dx, dy), flags, texto)
    p.setPen(color(principal))
    p.drawText(rect, flags, texto)


# ---------------- Clases base ----------------
class Pintable:
    """Mezcla para widgets dibujados a mano: prepara el QPainter y llama a pintar(), que cada clase redefine."""

    SUAVIZADO = True  # Bordes suavizados (las líneas rectas de 1 px se ven más nítidas sin él)

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, self.SUAVIZADO)
        self.pintar(p, self.width(), self.height())
        p.end()

    def pintar(self, p: QtGui.QPainter, w: int, h: int) -> None:
        raise NotImplementedError


class WidgetNeon(Pintable, QtWidgets.QWidget):
    """Widget genérico pintado a mano."""


class PanelNeon(Pintable, QtWidgets.QFrame):
    """Panel con esquinas cortadas, borde de neón y marcas en dos esquinas."""

    def __init__(self, neon=C.CIAN, chaflan=14):
        super().__init__()
        self._neon = QtGui.QColor(neon)
        self._chaflan = chaflan

    def pintar(self, p, w, h):
        poly = poligono(1.5, 1.5, w - 3, h - 3, self._chaflan)
        fondo = QtGui.QLinearGradient(0, 0, w, h)
        fondo.setColorAt(0, color(C.PANEL, 245))
        fondo.setColorAt(1, color(C.FONDO, 245))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QBrush(fondo))
        p.drawPolygon(poly)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QtGui.QPen(color(self._neon, 120), 1.2))
        p.drawPolygon(poly)
        pen = QtGui.QPen(self._neon, 2.4)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        L, m = 16, 1.5
        for pts in (((m, m + L), (m, m), (m + L, m)), ((w - m, h - m - L), (w - m, h - m), (w - m - L, h - m))):
            p.drawPolyline(QtGui.QPolygonF([QtCore.QPointF(*xy) for xy in pts]))


class BotonNeon(Pintable, QtWidgets.QPushButton):
    """Botón con esquinas cortadas y borde de neón. Con «peligro», al quedar pulsado se rellena de rosa y late."""

    def __init__(self, texto: str, neon=C.CIAN, peligro=False):
        super().__init__(texto)
        self._neon = neon
        self._peligro = peligro
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)  # Redibuja al entrar/salir el ratón
        self.setFont(fuente(14, True, espaciado=1))
        self.setMinimumHeight(38)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Que la barra espaciadora no lo pulse sin querer
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def pintar(self, p, w, h):
        activo = self.isEnabled()
        latiendo = self._peligro and self.isChecked()
        encima = self.underMouse() and activo
        base = QtGui.QColor(C.ROJO if latiendo else (self._neon if activo else C.BORDE))
        poly = poligono(3, 3, w - 6, h - 6, 12)
        if latiendo:
            fondo = color(C.ROJO, int(140 + 90 * (0.5 + 0.5 * math.sin(time.monotonic() * 5))))
        else:
            fondo = color(base, 100 if self.isDown() else 60 if encima else 22)
        if activo:  # Resplandor exterior
            p.setPen(QtGui.QPen(color(base, 70), 5))
            p.drawPolygon(poly)
        p.setPen(QtGui.QPen(base, 1.6))
        p.setBrush(fondo)
        p.drawPolygon(poly)
        p.setFont(self.font())
        p.setPen(QtGui.QColor(C.TEXTO) if latiendo or encima else (base if activo else QtGui.QColor(C.TENUE)))
        p.drawText(QtCore.QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, self.text())


class CapaCRT(WidgetNeon):
    """Capa transparente por encima de todo: líneas de escaneo y viñeta de monitor antiguo."""

    SUAVIZADO = False

    def __init__(self, padre: QtWidgets.QWidget):
        super().__init__(padre)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        img = QtGui.QImage(4, 3, QtGui.QImage.Format.Format_ARGB32)
        img.fill(Qt.GlobalColor.transparent)
        for x in range(4):
            img.setPixelColor(x, 2, QtGui.QColor(0, 0, 0, 50))
        self._lineas = QtGui.QBrush(QtGui.QPixmap.fromImage(img))

    def pintar(self, p, w, h):
        p.fillRect(self.rect(), self._lineas)
        vineta = QtGui.QRadialGradient(QtCore.QPointF(w / 2, h / 2), max(w, h) * 0.75)
        vineta.setColorAt(0.55, QtGui.QColor(0, 0, 0, 0))
        vineta.setColorAt(1, QtGui.QColor(0, 0, 0, 120))
        p.fillRect(self.rect(), QtGui.QBrush(vineta))
