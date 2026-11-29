"""Instrumentos y decoración del dashboard. Todos heredan de las bases de neon.py y redefinen pintar()."""
from __future__ import annotations

import math
import time
from collections import deque

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from comun.canales import canal
from . import config as C
from .neon import PanelNeon, WidgetNeon, color, con_brillo, etiqueta, fuente, mezclar, texto_neon


def color_rpm(rpm: float) -> QtGui.QColor:
    """Del cian (bajas) al morado (altas), y rosa en zona roja."""
    return QtGui.QColor(C.ROJO) if rpm >= C.RPM_ZONA_ROJA else mezclar(C.CIAN, C.ACENTO, rpm / C.RPM_ZONA_ROJA)


class Instrumento:
    """Interfaz de todo lo que muestra datos: la ventana le pasa cada variable con recibir() y llama a animar() en cada refresco."""

    def recibir(self, clave: str, t: float, valor: float) -> None:
        raise NotImplementedError

    def animar(self) -> None:
        """Por defecto no hay animación."""


# ---------------- Decoración ----------------
class TituloGlitch(WidgetNeon):
    """Título con efecto «glitch» (copias rosa y cian desplazadas) y subtítulo."""

    def __init__(self, titulo: str, subtitulo: str):
        super().__init__()
        self._titulo, self._subtitulo = titulo, subtitulo
        self.setFixedHeight(56)
        self.setMinimumWidth(640)

    def pintar(self, p, w, h):
        rect = QtCore.QRectF(0, 2, w, 34)
        fl = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter
        p.setFont(fuente(26, True, espaciado=5))
        for dx, col in ((-2, color(C.ROJO, 210)), (2, color(C.CIAN, 210)), (0, color(C.TEXTO))):
            p.setPen(col)
            p.drawText(rect.translated(dx, 0), fl, self._titulo)
        p.setFont(fuente(12, False, True, 3))
        p.setPen(color(C.CLARO))
        p.drawText(QtCore.QRectF(2, 36, w, 18), fl, self._subtitulo)


class LineaNeon(WidgetNeon):
    """Línea decorativa bajo la cabecera."""

    SUAVIZADO = False

    def __init__(self):
        super().__init__()
        self.setFixedHeight(6)

    def pintar(self, p, w, h):
        g = QtGui.QLinearGradient(0, 0, w, 0)
        for pos, col in ((0, color(C.CIAN)), (0.45, color(C.ACENTO)), (0.8, color(C.ROJO, 200)), (1, color(C.ROJO, 0))):
            g.setColorAt(pos, col)
        p.fillRect(QtCore.QRectF(0, 2, w, 2), QtGui.QBrush(g))
        p.fillRect(QtCore.QRectF(0, 1, 70, 4), color(C.CIAN))


class Indicador(QtWidgets.QLabel):
    """Texto de estado tipo «[ ● EN VIVO ]» con resplandor del mismo color."""

    def __init__(self, texto: str, col: str, brillo: bool = True):
        super().__init__(texto)
        self.setFont(fuente(14, True, True, 2))
        self._efecto = con_brillo(self, col, 16, 220)
        self.poner(texto, col, brillo)

    def poner(self, texto: str, col: str, brillo: bool = True) -> None:
        self.setText(texto)
        self.setStyleSheet(f"color: {col}; background: transparent;")
        self._efecto.setColor(color(col, 220))
        self._efecto.setEnabled(brillo)


class AvisoConexion(PanelNeon):
    """Aviso rosa de falta de conexión (oculto mientras haya conexión)."""

    def __init__(self):
        super().__init__(C.ROJO, 14)
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(20, 8, 20, 8)
        lay.setSpacing(16)
        lay.addWidget(etiqueta("[ ! ]", 22, C.ROJO, True, 0.0, True))
        txt = QtWidgets.QVBoxLayout()
        txt.setSpacing(2)
        self._titulo = etiqueta("SIN CONEXIÓN", 16, C.ROJO, True, 3)
        con_brillo(self._titulo, C.ROJO, 16, 220)
        self._detalle = etiqueta("", 13, C.TEXTO, False, 0.0, True)
        self._detalle.setWordWrap(True)
        txt.addWidget(self._titulo)
        txt.addWidget(self._detalle)
        lay.addLayout(txt, 1)
        self.setVisible(False)

    def mostrar(self, error) -> None:
        """error = (título, detalle), o None para ocultar."""
        if error is not None:
            self._titulo.setText(error[0])
            self._detalle.setText(error[1])
        self.setVisible(error is not None)


# ---------------- Instrumentos ----------------
class LucesCambio(WidgetNeon):
    """Barra de luces de cambio, como la de un coche de carreras."""

    def __init__(self):
        super().__init__()
        self._rpm = 0.0
        self.setFixedHeight(28)

    def set_rpm(self, rpm: float) -> None:
        self._rpm = rpm
        self.update()  # También mantiene el parpadeo

    def pintar(self, p, w, h):
        sep, incl, n = 6, 8, C.N_LUCES
        ancho = (w - incl - sep * (n - 1)) / n
        frac = (self._rpm - C.RPM_LUCES_INICIO) / (C.RPM_ZONA_ROJA - C.RPM_LUCES_INICIO)
        encendidas = math.ceil(max(0.0, min(1.0, frac)) * n)
        parpadeo = self._rpm >= C.RPM_ZONA_ROJA
        fase = int(time.monotonic() * 8) % 2 == 0
        y, alto = 4, h - 8
        for i in range(n):
            x = i * (ancho + sep)
            poly = QtGui.QPolygonF([QtCore.QPointF(x + incl, y), QtCore.QPointF(x + incl + ancho, y),
                                    QtCore.QPointF(x + ancho, y + alto), QtCore.QPointF(x, y + alto)])
            if (fase if parpadeo else i < encendidas):
                f = i / (n - 1)
                col = (QtGui.QColor(C.ROJO) if parpadeo else
                       mezclar(C.CIAN, C.ACENTO, f * 2) if f < 0.5 else mezclar(C.ACENTO, C.ROJO, (f - 0.5) * 2))
                p.setPen(QtGui.QPen(color(col, 70), 7))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawPolygon(poly)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
            else:
                p.setPen(QtGui.QPen(color(C.BORDE, 170), 1))
                p.setBrush(color(C.PANEL, 220))
            p.drawPolygon(poly)


class Cuentarrevoluciones(Instrumento, WidgetNeon):
    """Reloj de revoluciones con aguja suavizada, marcha en el centro y valor digital."""

    def __init__(self):
        super().__init__()
        self._objetivo = 0.0  # RPM reales recibidas
        self._aguja = 0.0     # RPM que dibuja la aguja (se acerca poco a poco al objetivo)
        self._hay_rpm = False
        self._marcha: str | None = None
        self.setMinimumSize(380, 340)

    @property
    def rpm_visibles(self) -> float:
        return self._aguja

    def recibir(self, clave, t, valor):
        if clave == C.VAR_MARCHA:
            m = int(round(valor))
            self._marcha = "N" if m == 0 else str(m)
        else:
            self._objetivo = float(valor)
            self._hay_rpm = True

    def animar(self):
        dif = self._objetivo - self._aguja
        anterior = self._aguja
        self._aguja = self._objetivo if abs(dif) < 2 else self._aguja + dif * 0.25  # Avanza un cuarto del camino
        if self._aguja != anterior:
            self.update()

    def pintar(self, p, w, h):
        r = max(10.0, min(w / 2 - 14, h / 1.9 - 14))
        cx, cy = w / 2, (h - 1.85 * r) / 2 + r

        def punto(ang, rad):  # Grados, 0 = derecha, antihorario
            a = math.radians(ang)
            return QtCore.QPointF(cx + rad * math.cos(a), cy - rad * math.sin(a))

        def angulo(rpm):  # 225° (abajo izq.) a -45° (abajo der.)
            return 225 - 270 * max(0.0, min(rpm, C.RPM_MAX)) / C.RPM_MAX

        # Resplandor detrás del reloj
        brillo = QtGui.QRadialGradient(QtCore.QPointF(cx, cy), r * 1.05)
        brillo.setColorAt(0, color(C.ACENTO, 60))
        brillo.setColorAt(0.75, color(C.PANEL, 110))
        brillo.setColorAt(1, color(C.ACENTO, 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QBrush(brillo))
        p.drawEllipse(QtCore.QPointF(cx, cy), r * 1.05, r * 1.05)

        # Anillo exterior y arco punteado interior
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QtGui.QPen(color(C.CIAN, 120), 1.3))
        p.drawArc(QtCore.QRectF(cx - r, cy - r, 2 * r, 2 * r), 233 * 16, -286 * 16)
        pen = QtGui.QPen(color(C.ACENTO, 90), 1.2)
        pen.setStyle(Qt.PenStyle.DotLine)
        p.setPen(pen)
        ri = r * 0.40
        p.drawArc(QtCore.QRectF(cx - ri, cy - ri, 2 * ri, 2 * ri), 225 * 16, -270 * 16)

        # Arco de segmentos
        ra, grosor = r * 0.88, r * 0.085
        rect = QtCore.QRectF(cx - ra, cy - ra, 2 * ra, 2 * ra)

        def arco(desde, hasta, col, ancho):
            pen = QtGui.QPen(col, ancho)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            p.drawArc(rect, int(angulo(desde) * 16), int((angulo(hasta) - angulo(desde)) * 16))  # Qt: 1/16 de grado

        paso = 200
        v = min(self._aguja, C.RPM_MAX)
        for ini in range(0, int(C.RPM_MAX), paso):
            fin, col = ini + paso * 0.78, color_rpm(ini + paso / 2)
            if v >= ini + paso / 2:
                arco(ini, fin, color(col, 55), grosor * 1.9)
                arco(ini, fin, col, grosor)
            else:
                arco(ini, fin, color(col, 38), grosor)

        # Marcas y números (miles de RPM)
        r_ext = ra - grosor / 2 - r * 0.04
        for rpm in range(0, int(C.RPM_MAX) + 1, 500):
            mayor = rpm % 1000 == 0
            ang = angulo(rpm)
            col = C.ROJO if rpm >= C.RPM_ZONA_ROJA else (C.TEXTO if mayor else C.TENUE)
            pen = QtGui.QPen(color(col), 2.2 if mayor else 1.1)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            largo = r * (0.10 if mayor else 0.05)
            p.drawLine(punto(ang, r_ext), punto(ang, r_ext - largo))
            if mayor:
                c = punto(ang, r_ext - largo - r * 0.085)
                p.setFont(fuente(r * 0.095, True, True))
                p.drawText(QtCore.QRectF(c.x() - r * 0.1, c.y() - r * 0.07, r * 0.2, r * 0.14), Qt.AlignmentFlag.AlignCenter, str(rpm // 1000))

        # Marcha
        p.setFont(fuente(r * 0.075, False, True, 2))
        p.setPen(color(C.CLARO))
        p.drawText(QtCore.QRectF(cx - r * 0.3, cy + r * 0.12, r * 0.6, r * 0.11), Qt.AlignmentFlag.AlignCenter, "MARCHA")
        texto_neon(p, QtCore.QRectF(cx - r * 0.3, cy + r * 0.23, r * 0.6, r * 0.45), self._marcha or "-", fuente(r * 0.40, True), C.CIAN)

        # Valor digital
        fnum, funi = fuente(r * 0.17, True, True), fuente(r * 0.09, True, True, 2)
        num = f"{self._objetivo:.0f}" if self._hay_rpm else "---"
        wn = QtGui.QFontMetricsF(fnum).horizontalAdvance(num)
        wu = QtGui.QFontMetricsF(funi).horizontalAdvance("RPM")
        gap = r * 0.05
        x0 = cx - (wn + gap + wu) / 2
        fl = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom
        texto_neon(p, QtCore.QRectF(x0, cy + r * 0.68, wn + 2, r * 0.22), num, fnum, C.CIAN, fl)
        p.setFont(funi)
        p.setPen(color(C.ROJO))
        p.drawText(QtCore.QRectF(x0 + wn + gap, cy + r * 0.68, wu + 2, r * 0.22), fl, "RPM")

        # Aguja
        ang = angulo(self._aguja)
        aguja = QtGui.QPolygonF([punto(ang, r_ext), punto(ang + 90, r * 0.03), punto(ang + 180, r * 0.14), punto(ang - 90, r * 0.03)])
        p.setPen(QtGui.QPen(color(C.AMARILLO, 70), 7))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPolygon(aguja)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color(C.AMARILLO))
        p.drawPolygon(aguja)
        p.setPen(QtGui.QPen(color(C.CIAN), 2))
        p.setBrush(color(C.FONDO))
        p.drawEllipse(QtCore.QPointF(cx, cy), r * 0.085, r * 0.085)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color(C.AMARILLO))
        p.drawEllipse(QtCore.QPointF(cx, cy), r * 0.03, r * 0.03)


class MiniGrafica(WidgetNeon):
    """Evolución de los últimos VENTANA_MINI_S segundos de una variable."""

    def __init__(self):
        super().__init__()
        self._puntos: deque[tuple[float, float]] = deque()
        self.setFixedHeight(40)

    def anadir(self, t: float, v: float) -> None:
        self._puntos.append((t, v))
        while self._puntos[0][0] < t - C.VENTANA_MINI_S:
            self._puntos.popleft()
        self.update()

    def pintar(self, p, w, h):
        if len(self._puntos) < 2:
            return
        ys = [y for _, y in self._puntos]
        ymin, ymax = min(ys), max(ys)
        ymax = ymax if ymax != ymin else ymin + 1
        x0 = self._puntos[-1][0] - C.VENTANA_MINI_S
        pts = [QtCore.QPointF((x - x0) / C.VENTANA_MINI_S * w, h - 3 - (y - ymin) / (ymax - ymin) * (h - 6)) for x, y in self._puntos]
        linea = QtGui.QPainterPath(pts[0])
        for pt in pts[1:]:
            linea.lineTo(pt)
        area = QtGui.QPainterPath(linea)
        area.lineTo(pts[-1].x(), h)
        area.lineTo(pts[0].x(), h)
        area.closeSubpath()
        degradado = QtGui.QLinearGradient(0, 0, 0, h)
        degradado.setColorAt(0, color(C.CIAN, 90))
        degradado.setColorAt(1, color(C.ACENTO, 0))
        p.fillPath(area, QtGui.QBrush(degradado))
        p.setBrush(Qt.BrushStyle.NoBrush)
        for col, ancho in ((color(C.CIAN, 60), 4), (color(C.CIAN), 1.6)):  # Resplandor y línea
            p.setPen(QtGui.QPen(col, ancho))
            p.drawPath(linea)


class Casilla(Instrumento, PanelNeon):
    """Casilla con el nombre de la variable y su valor en grande (y mini gráfica si está en MINIGRAFICA)."""

    def __init__(self, clave: str):
        super().__init__(C.CIAN, 14)
        self._canal = canal(clave)
        con_mini = clave in C.MINIGRAFICA
        self.setMinimumHeight(C.ALTURA_CASILLA + (46 if con_mini else 0))
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(18, 10, 18, 10)
        lay.setSpacing(0)
        lay.addWidget(etiqueta("// " + self._canal.titulo.upper(), 11, C.CLARO, True, 1.5, True))
        fila = QtWidgets.QHBoxLayout()
        self._valor = etiqueta("--", 38, C.TEXTO, True)
        con_brillo(self._valor, C.CIAN, 18, 190)
        fila.addWidget(self._valor)
        unidad = etiqueta(self._canal.unidad, 14, C.ROJO, True, 0.0, True)
        unidad.setStyleSheet(f"color: {C.ROJO}; background: transparent; padding-bottom: 7px;")
        fila.addWidget(unidad, alignment=Qt.AlignmentFlag.AlignBottom)
        fila.addStretch(1)
        lay.addLayout(fila)
        self._mini = MiniGrafica() if con_mini else None
        if self._mini:
            lay.addWidget(self._mini)
        lay.addStretch(1)

    def recibir(self, clave, t, valor):
        self._valor.setText(self._canal.formatear(valor))
        if self._mini is not None:
            self._mini.anadir(t, float(valor))
