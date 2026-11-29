"""Base gráfica del dashboard: utilidades de dibujo, la clase base de los widgets pintados a mano y el panel con barra de título."""
from __future__ import annotations

from PyQt6 import QtGui, QtWidgets

from comun.estilo import FUENTES, BarraTitulo


# ---------------- Utilidades de dibujo ----------------
def color(c, alfa: int = 255) -> QtGui.QColor:
    """Color Qt a partir de "#rrggbb" (u otro color) con transparencia 0-255."""
    q = QtGui.QColor(c)
    q.setAlpha(alfa)
    return q


def mezclar(c1, c2, f: float) -> QtGui.QColor:
    """Mezcla dos colores: f=0 da c1, f=1 da c2."""
    f = max(0.0, min(1.0, f))
    a, b = QtGui.QColor(c1), QtGui.QColor(c2)
    return QtGui.QColor(*(int(x + (y - x) * f) for x, y in ((a.red(), b.red()), (a.green(), b.green()), (a.blue(), b.blue()))))


def fuente(px: float, negrita=False) -> QtGui.QFont:
    f = QtGui.QFont()
    f.setFamilies(FUENTES)
    f.setPixelSize(max(1, int(px)))
    f.setBold(negrita)
    return f


# ---------------- Clases base ----------------
class Pintable:
    """Mezcla para widgets dibujados a mano: prepara el QPainter y llama a pintar(), que cada clase redefine."""

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self.pintar(p, self.width(), self.height())
        p.end()

    def pintar(self, p: QtGui.QPainter, w: int, h: int) -> None:
        raise NotImplementedError


class WidgetPintado(Pintable, QtWidgets.QWidget):
    """Widget genérico pintado a mano."""


class PanelTitulo(QtWidgets.QFrame):
    """Panel blanco con borde y una barra morada de título arriba (como los del analizador). El contenido va en self.cuerpo."""

    def __init__(self, titulo: str, margenes: tuple[int, int, int, int] = (10, 10, 10, 10)):
        super().__init__()
        self.setObjectName("panel")
        raiz = QtWidgets.QVBoxLayout(self)
        raiz.setContentsMargins(1, 1, 1, 1)  # Dentro del borde
        raiz.setSpacing(0)
        self.barra = BarraTitulo(titulo)
        raiz.addWidget(self.barra)
        self.cuerpo = QtWidgets.QVBoxLayout()
        self.cuerpo.setContentsMargins(*margenes)
        raiz.addLayout(self.cuerpo, 1)
