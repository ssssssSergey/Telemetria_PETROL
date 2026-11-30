"""Gráficas de la pestaña «Circuito»: el mapa GPS (traza, meta, sectores, cursor) y los tiempos por vuelta."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from . import estilo
from .circuito import deproyectar, proyectar
from .widgets import GraficaBase

PASOS_COLOR = 28            # En cuántos tonos se reparte la escala de color de la traza
PIXELES_CLIC = 40           # Un clic más lejos que esto de la traza no mueve el cursor
COLOR_CONTEXTO = "#CFC7DB"  # Traza de la sesión entera cuando se comparan vueltas (de fondo)


def color_escala(f: float) -> QtGui.QColor:
    """Color de una escala de azul (f = 0, valor bajo) a rojo (f = 1, valor alto), como la traza de velocidad de RaceStudio."""
    return QtGui.QColor.fromHsvF((1.0 - min(max(f, 0.0), 1.0)) * 0.66, 0.85, 0.85)


@dataclass
class Traza:
    """Una línea del mapa: la posición de cada muestra de una sesión (o de una vuelta), su color y, si se colorea por un canal, sus valores."""

    sesion: object                          # La sesión o la vuelta a la que pertenece (se devuelve al hacer clic)
    lat: np.ndarray
    lon: np.ndarray
    color: str
    ancho: float = 3.0
    valores: np.ndarray | None = None       # Valores del canal con el que se colorea (uno por muestra)
    interactiva: bool = True                # Si un clic sobre ella mueve el cursor


@dataclass
class LineaMapa:
    """Meta o sector: dos extremos en metros del plano del mapa (ver GraficaMapa.origen), con su rótulo."""

    p0: tuple[float, float]
    p1: tuple[float, float]
    texto: str
    color: str
    discontinua: bool = False


class BarraColor(QtWidgets.QWidget):
    """Leyenda de la escala de color de la traza: una barra de azul a rojo con el canal y sus valores mínimo y máximo."""

    def __init__(self, padre: QtWidgets.QWidget):
        super().__init__(padre)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setFixedSize(210, 46)
        self._texto = ("", "", "")
        self.hide()

    def poner(self, canal: str, minimo: str, maximo: str) -> None:
        self._texto = (canal, minimo, maximo)
        self.show()
        self.update()

    def paintEvent(self, _ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        p.setBrush(QtGui.QColor(255, 255, 255, 225))
        p.setPen(QtGui.QColor(estilo.BORDE))
        p.drawRoundedRect(QtCore.QRectF(0.5, 0.5, self.width() - 1, self.height() - 1), 4, 4)
        barra = QtCore.QRectF(8, 18, self.width() - 16, 9)
        grad = QtGui.QLinearGradient(barra.left(), 0, barra.right(), 0)
        for k in range(PASOS_COLOR + 1):
            grad.setColorAt(k / PASOS_COLOR, color_escala(k / PASOS_COLOR))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QtGui.QBrush(grad))
        p.drawRoundedRect(barra, 3, 3)
        canal, minimo, maximo = self._texto
        p.setPen(QtGui.QColor(estilo.OSCURO))
        negrita = p.font()
        negrita.setBold(True)
        p.setFont(negrita)
        p.drawText(QtCore.QRectF(8, 2, self.width() - 16, 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, canal)
        normal = p.font()
        normal.setBold(False)
        p.setFont(normal)
        p.drawText(QtCore.QRectF(8, 28, self.width() / 2 - 8, 15), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, minimo)
        p.drawText(QtCore.QRectF(self.width() / 2, 28, self.width() / 2 - 8, 15), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, maximo)


class GraficaMapa(GraficaBase):
    """Mapa del circuito: las trazas GPS de las sesiones o vueltas, la meta y los sectores, y un punto por traza con la posición del cursor.

    Se dibuja en metros sobre un plano con el origen común «origen» (así sesiones distintas del mismo circuito coinciden).
    Arrastrar mueve el mapa, la rueda hace zoom y el doble clic lo encuadra entero. Un clic sobre una traza pide mover el cursor a ese punto;
    con el modo «colocar» activo, el clic pide una línea de meta o sector en ese sitio.
    """

    muestraElegida = QtCore.pyqtSignal(object, int)  # (sesión o vuelta de la traza, índice de la muestra más cercana al clic)
    puntoElegido = QtCore.pyqtSignal(float, float)   # (latitud, longitud) del clic cuando se está colocando una línea

    def __init__(self):
        super().__init__(estilo.COLOR_FONDO_MAPA)
        pi = self.getPlotItem()
        pi.hideAxis("left")
        pi.hideAxis("bottom")
        self.vista.setAspectLocked(True)
        self.vista.setMouseEnabled(x=True, y=True)
        self.origen: tuple[float, float] = (0.0, 0.0)
        self._items: list = []
        self._muestreables: list[tuple[object, np.ndarray, np.ndarray]] = []  # (traza, x, y) de las trazas sobre las que se puede hacer clic
        self._firma = None
        self._colocando = False
        self._puntos = pg.ScatterPlotItem(size=15, pen=pg.mkPen("w", width=2.2))
        self._puntos.setZValue(100)
        pi.addItem(self._puntos, ignoreBounds=True)
        self._leyenda = BarraColor(self.viewport())
        self._mensaje = QtWidgets.QLabel(self.viewport())
        self._mensaje.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._mensaje.setStyleSheet(f"color: {estilo.TENUE}; font-size: 15px; background: transparent;")
        self._mensaje.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.scene().sigMouseClicked.connect(self._clic)

    # ----- Dibujo -----
    def dibujar(self, trazas: list[Traza], lineas: list[LineaMapa], origen: tuple[float, float], firma, color_canal: tuple | None = None,
                mensaje: str = "") -> None:
        """Redibuja el mapa. «firma» identifica lo que se ve (las sesiones): si cambia, se encuadra todo el mapa; si no, se conserva el zoom.
        «color_canal» = (nombre, mínimo, máximo, texto mínimo, texto máximo) si las trazas con «valores» se colorean por ese canal."""
        pi = self.getPlotItem()
        for item in self._items:
            pi.removeItem(item)
        self._items, self._muestreables, self.origen = [], [], origen
        self._puntos.setData([], [])  # Los puntos del cursor son del dibujo anterior: quien dibuja los vuelve a poner
        self._mensaje.setText(mensaje)
        self._mensaje.setVisible(bool(mensaje))
        for tr in trazas:
            x, y = proyectar(origen, tr.lat, tr.lon)
            if tr.valores is not None and color_canal:
                self._anadir_coloreada(x, y, tr.valores, color_canal[1], color_canal[2], tr.ancho)
            else:
                self._anadir(pg.PlotCurveItem(x, y, pen=pg.mkPen(tr.color, width=tr.ancho, cap=Qt.PenCapStyle.RoundCap,
                                                                 join=Qt.PenJoinStyle.RoundJoin), connect="finite"))
            if tr.interactiva:
                self._muestreables.append((tr.sesion, x, y))
        for linea in lineas:
            self._anadir_linea(linea)
        if color_canal:
            self._leyenda.poner(color_canal[0], color_canal[3], color_canal[4])
        else:
            self._leyenda.hide()
        if firma != self._firma:
            self._firma = firma
            self.encuadrar()
        self._colocar_leyenda()

    def _anadir(self, item) -> None:
        self._items.append(item)
        self.getPlotItem().addItem(item, ignoreBounds=False)

    def _anadir_coloreada(self, x: np.ndarray, y: np.ndarray, v: np.ndarray, minimo: float, maximo: float, ancho: float) -> None:
        """Traza coloreada por un canal: los tramos entre muestras seguidas se reparten en PASOS_COLOR grupos del mismo color (un elemento gráfico por grupo)."""
        bien = np.isfinite(x[:-1]) & np.isfinite(x[1:]) & np.isfinite(y[:-1]) & np.isfinite(y[1:]) & np.isfinite(v[:-1]) & np.isfinite(v[1:])
        i = np.flatnonzero(bien)
        if not len(i):
            return
        medio = (v[i] + v[i + 1]) / 2
        rango = maximo - minimo if maximo > minimo else 1.0
        paso = np.clip(((medio - minimo) / rango * PASOS_COLOR).astype(int), 0, PASOS_COLOR - 1)
        for k in np.unique(paso):
            j = i[paso == k]
            xs, ys = np.empty(2 * len(j)), np.empty(2 * len(j))
            xs[0::2], xs[1::2], ys[0::2], ys[1::2] = x[j], x[j + 1], y[j], y[j + 1]
            self._anadir(pg.PlotCurveItem(xs, ys, connect="pairs", pen=pg.mkPen(color_escala((k + 0.5) / PASOS_COLOR), width=ancho,
                                                                                  cap=Qt.PenCapStyle.RoundCap)))

    def _anadir_linea(self, linea: LineaMapa) -> None:
        estilo_linea = Qt.PenStyle.DashLine if linea.discontinua else Qt.PenStyle.SolidLine
        self._anadir(pg.PlotCurveItem([linea.p0[0], linea.p1[0]], [linea.p0[1], linea.p1[1]], pen=pg.mkPen(linea.color, width=3.5, style=estilo_linea)))
        rotulo = pg.TextItem(linea.texto, color=linea.color, anchor=(0.5, 1.2), fill=(255, 255, 255, 210))
        rotulo.setPos(*linea.p1)
        rotulo.setZValue(90)
        self._items.append(rotulo)
        self.getPlotItem().addItem(rotulo, ignoreBounds=True)

    def encuadrar(self) -> None:
        """Ajusta el zoom para ver el circuito entero."""
        self.vista.autoRange(padding=0.06)

    # ----- Cursor -----
    def poner_cursor(self, puntos: list[tuple[float, float, str]]) -> None:
        """Un punto por traza: (latitud, longitud, color); las posiciones sin dato se omiten."""
        validos = [(lat, lon, c) for lat, lon, c in puntos if np.isfinite(lat) and np.isfinite(lon)]
        if not validos:
            self._puntos.setData([], [])
            return
        x, y = proyectar(self.origen, [p[0] for p in validos], [p[1] for p in validos])
        self._puntos.setData(x=x, y=y, brush=[pg.mkBrush(p[2]) for p in validos])

    # ----- Ratón -----
    def modo_colocar(self, activo: bool) -> None:
        self._colocando = activo
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if activo else Qt.CursorShape.ArrowCursor)

    def _clic(self, ev) -> None:
        if ev.button() != Qt.MouseButton.LeftButton or not self.vista.sceneBoundingRect().contains(ev.scenePos()):
            return
        if ev.double():
            self.encuadrar()
            return
        p = self.vista.mapSceneToView(ev.scenePos())
        if self._colocando:
            self.puntoElegido.emit(*deproyectar(self.origen, p.x(), p.y()))
            return
        cercana = self.muestra_mas_cercana(p.x(), p.y())
        if cercana is not None:
            self.muestraElegida.emit(cercana[0], cercana[1])

    def muestra_mas_cercana(self, x: float, y: float) -> tuple[object, int] | None:
        """(traza, índice de muestra) del punto de las trazas interactivas más cercano a (x, y), si está a menos de PIXELES_CLIC; si no, None."""
        mejor, distancia = None, np.inf
        for traza, xs, ys in self._muestreables:
            d = np.hypot(np.where(np.isfinite(xs), xs, np.inf) - x, np.where(np.isfinite(ys), ys, np.inf) - y)
            if not len(d):
                continue
            i = int(np.argmin(d))
            if d[i] < distancia:
                mejor, distancia = (traza, i), float(d[i])
        return mejor if mejor is not None and distancia <= PIXELES_CLIC * self.vista.viewPixelSize()[0] else None

    # ----- Colocación de los cuadros flotantes -----
    def _colocar_leyenda(self) -> None:
        self._leyenda.move(10, 10)
        self._mensaje.setGeometry(0, 0, self.viewport().width(), self.viewport().height())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if hasattr(self, "_leyenda"):
            self._colocar_leyenda()


class GraficaTiemposVuelta(GraficaBase):
    """Tiempo de cada vuelta contra el número de vuelta (como el «Laps Summary» de RaceStudio): un punto por vuelta, la mejor con estrella.

    Las vueltas válidas se unen con una línea; las no válidas (entrada, salida, cortadas) salen como cruces grises. Un clic en un punto
    elige o quita esa vuelta de la comparación.
    """

    vueltaPulsada = QtCore.pyqtSignal(object, int)  # (sesión, número de vuelta)

    def __init__(self):
        super().__init__("w")
        pi = self.getPlotItem()
        pi.showGrid(x=True, y=True, alpha=0.35)
        pi.getAxis("left").enableAutoSIPrefix(False)
        letra = {"color": estilo.OSCURO, "font-size": "9pt"}
        pi.setLabel("bottom", "Vuelta", **letra)
        pi.setLabel("left", "Tiempo [s]", **letra)
        self.vista.setMouseEnabled(x=True, y=False)

    def dibujar(self, sesiones: list, seleccion) -> None:
        pi = self.getPlotItem()
        pi.clear()
        minimo, maximo = np.inf, -np.inf
        for ses in sesiones:
            a = ses.analisis_vueltas
            validas = a.validas
            if validas:
                tiempos = [f.tiempo for f in validas]
                minimo, maximo = min(minimo, min(tiempos)), max(maximo, max(tiempos))
                pi.addItem(pg.PlotCurveItem([f.numero for f in validas], tiempos, pen=pg.mkPen(ses.color, width=1.6)))
            puntos = []
            for f in a.filas:
                elegida = seleccion.contiene(ses, f.numero)
                color = seleccion.color(ses, f.numero) if elegida else ses.color
                mejor = a.mejor is not None and f is a.mejor
                puntos.append({"pos": (f.numero, f.tiempo), "data": (ses, f.numero), "size": 17 if mejor else 12 if elegida else 9,
                               "symbol": "star" if mejor else ("o" if f.valida else "x"),
                               "brush": pg.mkBrush(color if f.valida else "#9E9E9E"),
                               "pen": pg.mkPen("#111111" if elegida else "w", width=2.2 if elegida else 1.2)})
            dispersion = pg.ScatterPlotItem(puntos)
            dispersion.sigClicked.connect(self._clic)
            pi.addItem(dispersion)
        if np.isfinite(minimo):
            margen = max((maximo - minimo) * 0.25, 0.5)
            self.vista.setYRange(minimo - margen, maximo + margen, padding=0)  # Solo se encuadran las válidas; las muy cortas quedan fuera de vista
        self.vista.enableAutoRange(axis=pg.ViewBox.XAxis, enable=True)

    def _clic(self, _item, puntos) -> None:
        if len(puntos):
            ses, numero = puntos[0].data()
            self.vueltaPulsada.emit(ses, numero)
