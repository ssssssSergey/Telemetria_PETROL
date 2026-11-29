"""Instrumentos y piezas visuales del dashboard. Los que se pintan a mano heredan de WidgetPintado y redefinen pintar()."""
from __future__ import annotations

import math
import time
from collections import deque

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from comun.canales import canal
from comun.estilo import CabeceraBase
from . import config as C
from . import estilo
from .dibujo import WidgetPintado, color, fuente, mezclar


def color_rpm(rpm: float) -> QtGui.QColor:
    """Del morado claro (bajas) al oscuro (altas), y rojo en zona roja."""
    return QtGui.QColor(estilo.ROJO) if rpm >= C.RPM_ZONA_ROJA else mezclar(estilo.MEDIO, estilo.OSCURO, rpm / C.RPM_ZONA_ROJA)


def tenue(col, f: float = 0.82) -> QtGui.QColor:
    """El color muy aclarado (apagado), para lo que aún no se ha alcanzado."""
    return mezclar(col, "#FFFFFF", f)


class Instrumento:
    """Interfaz de todo lo que muestra datos: la ventana le pasa cada variable con recibir() y llama a animar() en cada refresco."""

    def recibir(self, clave: str, t: float, valor: float) -> None:
        raise NotImplementedError

    def animar(self) -> None:
        """Por defecto no hay animación."""


# ---------------- Cabecera y avisos ----------------
class Indicador(QtWidgets.QLabel):
    """Etiqueta de estado de la cabecera, tipo «● EN VIVO»: texto y borde del color, y fondo del mismo color muy suave."""

    def __init__(self, texto: str, col: str):
        super().__init__()
        self.poner(texto, col)

    def poner(self, texto: str, col: str) -> None:
        self.setText(texto)
        q = QtGui.QColor(col)
        self.setStyleSheet(f"color: {col}; background: rgba({q.red()}, {q.green()}, {q.blue()}, 40); border: 1px solid {col}; "
                           "border-radius: 11px; padding: 3px 14px; font-size: 12px; font-weight: 700;")


class Cabecera(CabeceraBase):
    """Cabecera del dashboard: logo y nombre del equipo, y a la derecha si se está grabando y el estado de los datos."""

    def __init__(self, logo: QtGui.QPixmap):
        super().__init__(logo, estilo.SUBTITULO)
        self._lay.addStretch(1)
        self._rec = Indicador(*estilo.TEXTO_REC)
        self._rec.setVisible(False)
        self._lay.addWidget(self._rec, 0, Qt.AlignmentFlag.AlignVCenter)  # Sin estirarse a lo alto de la cabecera
        self._estado = Indicador(*estilo.ESTADOS["sin_datos"])
        self._lay.addWidget(self._estado, 0, Qt.AlignmentFlag.AlignVCenter)

    def poner_estado(self, clave: str) -> None:
        self._estado.poner(*estilo.ESTADOS[clave])

    def poner_grabando(self, grabando: bool) -> None:
        self._rec.setVisible(grabando)


class AvisoConexion(QtWidgets.QFrame):
    """Aviso rojo de falta de conexión (oculto mientras haya conexión)."""

    def __init__(self):
        super().__init__()
        self.setObjectName("aviso")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(16)
        self._titulo = QtWidgets.QLabel("SIN CONEXIÓN")
        self._titulo.setStyleSheet(f"color: {estilo.ROJO}; font-size: 14px; font-weight: 800; letter-spacing: 1px;")
        self._detalle = QtWidgets.QLabel()
        self._detalle.setWordWrap(True)
        lay.addWidget(self._titulo)
        lay.addWidget(self._detalle, 1)
        self.setVisible(False)

    def mostrar(self, error) -> None:
        """error = (título, detalle), o None para ocultar."""
        if error is not None:
            self._titulo.setText(error[0].upper())
            self._detalle.setText(error[1])
        self.setVisible(error is not None)


# ---------------- Instrumentos ----------------
class LucesCambio(WidgetPintado):
    """Barra de luces de cambio, como la de un coche de carreras."""

    def __init__(self):
        super().__init__()
        self._rpm = 0.0
        self.setFixedHeight(26)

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
        y, alto = 3, h - 6
        for i in range(n):
            x = i * (ancho + sep)
            poly = QtGui.QPolygonF([QtCore.QPointF(x + incl, y), QtCore.QPointF(x + incl + ancho, y),
                                    QtCore.QPointF(x + ancho, y + alto), QtCore.QPointF(x, y + alto)])
            if fase if parpadeo else i < encendidas:
                f = i / (n - 1)
                col = (QtGui.QColor(estilo.ROJO) if parpadeo else
                       mezclar(estilo.MEDIO, estilo.PRIMARIO, f / 0.6) if f < 0.6 else mezclar(estilo.PRIMARIO, estilo.ROJO, (f - 0.6) / 0.4))
                p.setPen(QtGui.QPen(col.darker(125), 1))
                p.setBrush(col)
            else:
                p.setPen(QtGui.QPen(QtGui.QColor(estilo.BORDE), 1))
                p.setBrush(QtGui.QColor(estilo.RESALTE))
            p.drawPolygon(poly)


class Cuentarrevoluciones(Instrumento, WidgetPintado):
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
        r = max(10.0, (min(w, h) / 2 - 6) / 1.02)  # El reloj es un disco entero: cabe en el lado más corto
        cx, cy = w / 2, h / 2

        def punto(ang, rad):  # Grados, 0 = derecha, antihorario
            a = math.radians(ang)
            return QtCore.QPointF(cx + rad * math.cos(a), cy - rad * math.sin(a))

        def angulo(rpm):  # 225° (abajo izq.) a -45° (abajo der.)
            return 225 - 270 * max(0.0, min(rpm, C.RPM_MAX)) / C.RPM_MAX

        # Fondo del reloj: disco claro con degradado suave y un anillo exterior
        fondo = QtGui.QRadialGradient(QtCore.QPointF(cx, cy), r * 1.02)
        fondo.setColorAt(0, QtGui.QColor("white"))
        fondo.setColorAt(1, QtGui.QColor(estilo.CLARO))
        p.setPen(QtGui.QPen(QtGui.QColor(estilo.BORDE), 1.5))
        p.setBrush(QtGui.QBrush(fondo))
        p.drawEllipse(QtCore.QPointF(cx, cy), r * 1.02, r * 1.02)
        p.setBrush(Qt.BrushStyle.NoBrush)
        pen = QtGui.QPen(QtGui.QColor(estilo.BORDE), 1.2)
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
            arco(ini, fin, col if v >= ini + paso / 2 else tenue(col), grosor)

        # Marcas y números (miles de RPM)
        r_ext = ra - grosor / 2 - r * 0.04
        for rpm in range(0, int(C.RPM_MAX) + 1, 500):
            mayor = rpm % 1000 == 0
            ang = angulo(rpm)
            col = estilo.ROJO if rpm >= C.RPM_ZONA_ROJA else (estilo.TEXTO if mayor else estilo.TENUE)
            pen = QtGui.QPen(QtGui.QColor(col), 2.2 if mayor else 1.1)
            pen.setCapStyle(Qt.PenCapStyle.FlatCap)
            p.setPen(pen)
            largo = r * (0.10 if mayor else 0.05)
            p.drawLine(punto(ang, r_ext), punto(ang, r_ext - largo))
            if mayor:
                c = punto(ang, r_ext - largo - r * 0.085)
                p.setFont(fuente(r * 0.095, True))
                p.drawText(QtCore.QRectF(c.x() - r * 0.1, c.y() - r * 0.07, r * 0.2, r * 0.14), Qt.AlignmentFlag.AlignCenter, str(rpm // 1000))

        # Marcha
        p.setFont(fuente(r * 0.075))
        p.setPen(QtGui.QColor(estilo.TENUE))
        p.drawText(QtCore.QRectF(cx - r * 0.3, cy + r * 0.12, r * 0.6, r * 0.11), Qt.AlignmentFlag.AlignCenter, "MARCHA")
        p.setFont(fuente(r * 0.40, True))
        p.setPen(QtGui.QColor(estilo.OSCURO))
        p.drawText(QtCore.QRectF(cx - r * 0.3, cy + r * 0.23, r * 0.6, r * 0.45), Qt.AlignmentFlag.AlignCenter, self._marcha or "-")

        # Valor digital
        fnum, funi = fuente(r * 0.17, True), fuente(r * 0.09, True)
        num = f"{self._objetivo:.0f}" if self._hay_rpm else "---"
        wn = QtGui.QFontMetricsF(fnum).horizontalAdvance(num)
        wu = QtGui.QFontMetricsF(funi).horizontalAdvance("rpm")
        gap = r * 0.05
        x0 = cx - (wn + gap + wu) / 2
        fl = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom
        p.setFont(fnum)
        p.setPen(QtGui.QColor(estilo.TEXTO))
        p.drawText(QtCore.QRectF(x0, cy + r * 0.68, wn + 2, r * 0.22), fl, num)
        p.setFont(funi)
        p.setPen(QtGui.QColor(estilo.PRIMARIO))
        p.drawText(QtCore.QRectF(x0 + wn + gap, cy + r * 0.68, wu + 2, r * 0.22), fl, "rpm")

        # Aguja
        ang = angulo(self._aguja)
        aguja = QtGui.QPolygonF([punto(ang, r_ext), punto(ang + 90, r * 0.03), punto(ang + 180, r * 0.14), punto(ang - 90, r * 0.03)])
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(estilo.CABECERA))
        p.drawPolygon(aguja)
        p.setPen(QtGui.QPen(QtGui.QColor(estilo.PRIMARIO), 2))
        p.setBrush(QtGui.QColor("white"))
        p.drawEllipse(QtCore.QPointF(cx, cy), r * 0.085, r * 0.085)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QColor(estilo.CABECERA))
        p.drawEllipse(QtCore.QPointF(cx, cy), r * 0.03, r * 0.03)


class MiniGrafica(WidgetPintado):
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
        degradado.setColorAt(0, color(estilo.MEDIO, 90))
        degradado.setColorAt(1, color(estilo.MEDIO, 0))
        p.fillPath(area, QtGui.QBrush(degradado))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QtGui.QPen(QtGui.QColor(estilo.PRIMARIO), 1.6))
        p.drawPath(linea)


class Casilla(Instrumento, QtWidgets.QFrame):
    """Casilla con el nombre de la variable y su valor en grande (y mini gráfica si está en MINIGRAFICA)."""

    def __init__(self, clave: str):
        super().__init__()
        self.setObjectName("casilla")
        self._canal = canal(clave)
        con_mini = clave in C.MINIGRAFICA
        self.setMinimumHeight(C.ALTURA_CASILLA + (46 if con_mini else 0))
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(14, 8, 14, 8)
        lay.setSpacing(0)
        nombre = QtWidgets.QLabel(self._canal.titulo)
        nombre.setStyleSheet(f"color: {estilo.OSCURO}; font-size: 12px; font-weight: 700;")
        lay.addWidget(nombre)
        fila = QtWidgets.QHBoxLayout()
        self._valor = QtWidgets.QLabel("--")
        self._valor.setStyleSheet(f"color: {estilo.TEXTO}; font-size: 34px; font-weight: 700;")
        fila.addWidget(self._valor)
        unidad = QtWidgets.QLabel(self._canal.unidad)
        unidad.setStyleSheet(f"color: {estilo.PRIMARIO}; font-size: 14px; font-weight: 700; padding-bottom: 6px;")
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
