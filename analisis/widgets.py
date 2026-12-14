"""Piezas reutilizables de la interfaz del analizador: filas de listas, gráficas y eje de tiempo."""
from __future__ import annotations

from PyQt6 import QtCore, QtGui, QtWidgets  # PyQt6 ANTES que pyqtgraph
from PyQt6.QtCore import Qt
import numpy as np
import pyqtgraph as pg

from comun.canales import canal
from . import estilo
from .colores import GAMAS, Gama
from .sesion import Abscisa, Sesion, TIEMPO, formato_tiempo


# ---------------- Utilidades ----------------
def muestra_color(color: str, lado: int, radio: int) -> QtWidgets.QLabel:
    """Cuadradito del color de una sesión."""
    sw = QtWidgets.QLabel()
    sw.setFixedSize(lado, lado)
    sw.setStyleSheet(f"background: {color}; border-radius: {radio}px; border: none;")
    return sw


def icono_gama(gama: Gama, ancho: int, alto: int, radio: int = 3) -> QtGui.QPixmap:
    """Muestra de una gama: una franja vertical por tono (el primero, el color base, más ancho)."""
    pm = QtGui.QPixmap(ancho, alto)
    pm.fill(Qt.GlobalColor.transparent)
    p = QtGui.QPainter(pm)
    p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
    camino = QtGui.QPainterPath()
    camino.addRoundedRect(0, 0, ancho, alto, radio, radio)
    p.setClipPath(camino)
    n = len(gama.tonos)
    base = ancho if n == 1 else ancho * 0.4  # El color base ocupa más
    resto = (ancho - base) / max(1, n - 1)
    x = 0.0
    for i, tono in enumerate(gama.tonos):
        w = base if i == 0 else resto
        p.fillRect(QtCore.QRectF(x, 0, w + 0.5, alto), QtGui.QColor(tono))
        x += w
    p.end()
    return pm


def menu_gamas(padre: QtWidgets.QWidget, actual: Gama, al_elegir) -> QtWidgets.QMenu:
    """Menú para elegir la gama de una sesión o vuelta: las predefinidas o un color único (con el selector de colores).
    «al_elegir(gama)» se llama con la elegida."""
    menu = QtWidgets.QMenu(padre)
    menu.setToolTipsVisible(True)
    titulo = menu.addAction("Colores (un tono por canal de cada gráfica):")
    titulo.setEnabled(False)
    for g in GAMAS:
        accion = menu.addAction(QtGui.QIcon(icono_gama(g, 40, 14)), g.nombre)
        accion.setCheckable(True)
        accion.setChecked(g == actual)
        accion.triggered.connect(lambda _c=False, g=g: al_elegir(g))
    menu.addSeparator()
    unico = menu.addAction(QtGui.QIcon(icono_gama(Gama.unica(actual.base), 40, 14)), "Color único…")
    unico.setCheckable(True)
    unico.setChecked(actual.es_unica)
    unico.setToolTip("Todos los canales del mismo color; en una misma gráfica se distinguen por el tipo de línea")

    def elegir_unico():
        color = QtWidgets.QColorDialog.getColor(QtGui.QColor(actual.base), padre, "Color de la sesión / vuelta")
        if color.isValid():
            al_elegir(Gama.unica(color.name()))
    unico.triggered.connect(elegir_unico)
    return menu


def vaciar(layout: QtWidgets.QLayout) -> None:
    """Borra todos los widgets de un layout."""
    while layout.count():
        w = layout.takeAt(0).widget()
        if w is not None:
            w.setParent(None)
            w.deleteLater()


# ---------------- Filas de las listas del panel izquierdo ----------------
class FilaLista(QtWidgets.QFrame):
    """Base de las filas de lista: fondo blanco, línea inferior y botón «×» para quitar.

    «_lay» es la línea principal (donde cada fila pone sus cosas); las filas que necesiten más líneas las añaden a «_raiz».
    """

    def __init__(self, tooltip_quitar: str, al_quitar, margen_vertical: int, separacion: int):
        super().__init__()
        self.setObjectName("fila")
        self._raiz = QtWidgets.QVBoxLayout(self)
        self._raiz.setContentsMargins(6, margen_vertical, 6, margen_vertical)
        self._raiz.setSpacing(2)
        self._lay = QtWidgets.QHBoxLayout()
        self._lay.setContentsMargins(0, 0, 0, 0)
        self._lay.setSpacing(separacion)
        self._raiz.addLayout(self._lay)
        quitar = QtWidgets.QToolButton()
        quitar.setObjectName("quitar")
        quitar.setText("×")
        quitar.setToolTip(tooltip_quitar)
        quitar.clicked.connect(al_quitar)
        self._lay.addWidget(quitar)


class FilaSesion(FilaLista):
    """Sesión cargada: quitar, colores (gama), nombre (con fecha y duración), botón del perfil de rodada y casilla «Ver»."""

    def __init__(self, ses: Sesion, al_quitar, al_visible, al_perfil, al_gama):
        super().__init__("Quitar esta sesión", lambda: al_quitar(ses), 4, 8)
        colores = QtWidgets.QToolButton()
        colores.setIcon(QtGui.QIcon(icono_gama(ses.gama, 26, 16)))
        colores.setIconSize(QtCore.QSize(26, 16))
        colores.setAutoRaise(True)
        colores.setCursor(Qt.CursorShape.PointingHandCursor)
        colores.setStyleSheet("QToolButton { border: none; padding: 0; background: transparent; }")
        colores.setToolTip(f"Colores de la sesión: {ses.gama.nombre}\nClic para cambiarlos (un tono por canal de cada gráfica)")
        colores.clicked.connect(lambda: menu_gamas(colores, ses.gama, lambda g: al_gama(ses, g)).exec(
            colores.mapToGlobal(QtCore.QPoint(0, colores.height()))))
        self._lay.addWidget(colores)
        txt = QtWidgets.QVBoxLayout()
        txt.setSpacing(0)
        cuando = ses.inicio.strftime("%d/%m/%Y %H:%M:%S") + "  ·  " if ses.inicio else ""
        for texto, css in ((ses.nombre, "font-weight: 600;"),
                           (cuando + formato_tiempo(ses.duracion), f"color: {estilo.TENUE}; font-size: 11px;")):
            lbl = QtWidgets.QLabel(texto)
            lbl.setStyleSheet(css)
            lbl.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
            txt.addWidget(lbl)
        self._lay.addLayout(txt, 1)
        perfil = QtWidgets.QPushButton("Perfil ✓" if ses.perfil else "Perfil")
        perfil.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        perfil.setFixedHeight(24)
        perfil.setStyleSheet("padding: 1px 8px; font-size: 11px;" + (f"font-weight: 700; color: {estilo.PRIMARIO};" if ses.perfil else ""))
        perfil.setToolTip("Datos de la rodada: piloto, condiciones, asfalto..." + (f"\n\n{ses.perfil.texto()}" if ses.perfil else "\n(todavía sin rellenar)"))
        perfil.clicked.connect(lambda: al_perfil(ses))
        self._lay.addWidget(perfil)
        ver = QtWidgets.QCheckBox("Ver")
        ver.setChecked(ses.visible)
        ver.toggled.connect(lambda v: al_visible(ses, v))
        self._lay.addWidget(ver)
        self.setToolTip(ses.detalle())


class FilaCanalMostrado(FilaLista):
    """Canal mostrado. Línea 1: quitar, nombre y valor bajo el cursor de cada sesión visible.
    Línea 2: en qué gráfica va el canal y su escala vertical."""

    def __init__(self, nombre: str, sesiones: list[Sesion], n_graficas: int, grafica: int, escala: tuple[float, float] | None,
                 al_quitar, al_mover, al_escala, posicion: int = 0):
        """«posicion»: qué canal es dentro de su gráfica (0 = el primero): decide el tono de la gama de cada sesión."""
        super().__init__("Dejar de mostrar este canal", lambda: al_quitar(nombre), 3, 6)
        negrita = "font-weight: 700; font-size: 13px;"
        lbl = QtWidgets.QLabel(canal(nombre).etiqueta)
        lbl.setStyleSheet(negrita)
        lbl.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)  # Cede espacio a los valores
        lbl.setMinimumWidth(60)
        self._lay.addWidget(lbl, 1)
        self._valores = []
        for s in sesiones:
            self._lay.addWidget(muestra_color(s.gama.tono(posicion), 14, 2))
            v = QtWidgets.QLabel("—")
            v.setMinimumWidth(46)
            v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            v.setStyleSheet(negrita)
            self._lay.addWidget(v)
            self._valores.append(v)
        self._raiz.addLayout(self._linea_ajustes(nombre, n_graficas, grafica, escala, al_mover, al_escala))

    @staticmethod
    def _linea_ajustes(nombre, n_graficas, grafica, escala, al_mover, al_escala) -> QtWidgets.QHBoxLayout:
        lay = QtWidgets.QHBoxLayout()
        lay.setContentsMargins(22, 0, 0, 0)  # Alineada bajo el nombre, no bajo la «×»
        lay.setSpacing(6)
        chico = f"color: {estilo.TENUE}; font-size: 11px;"
        etiqueta = QtWidgets.QLabel("Gráfica")
        etiqueta.setStyleSheet(chico)
        lay.addWidget(etiqueta)
        combo = QtWidgets.QComboBox()
        combo.addItems([str(i + 1) for i in range(n_graficas)] + ["Nueva"])
        combo.setCurrentIndex(grafica)
        combo.setFixedHeight(22)
        combo.setStyleSheet("padding: 1px 6px; font-size: 11px;")
        combo.setToolTip("Gráfica en la que se dibuja este canal (cada canal lleva su propio eje y escala)")
        combo.activated.connect(lambda i: al_mover(nombre, None if i == n_graficas else i))  # «activated»: solo cuando lo elige el usuario
        lay.addWidget(combo)
        lay.addStretch(1)
        boton = QtWidgets.QPushButton("Escala: " + ("auto" if escala is None else f"{canal(nombre).formatear(escala[0])} – {canal(nombre).formatear(escala[1])}"))
        boton.setFixedHeight(22)
        boton.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        boton.setStyleSheet("padding: 1px 8px; font-size: 11px;" + (f"font-weight: 600; color: {estilo.PRIMARIO};" if escala else ""))
        boton.setToolTip("Elegir la escala del eje vertical de este canal")
        boton.clicked.connect(lambda: al_escala(nombre))
        lay.addWidget(boton)
        return lay

    def poner(self, textos: list[str]) -> None:
        for lbl, texto in zip(self._valores, textos):
            lbl.setText(texto)


# ---------------- Gráficas ----------------
class EjeHorizontal(pg.AxisItem):
    """Eje X: escribe sus marcas según lo que se muestre (tiempo como m:ss.mmm, distancia en metros)."""

    _abscisa: Abscisa = TIEMPO

    def poner_abscisa(self, abscisa: Abscisa) -> None:
        self._abscisa = abscisa

    def tickStrings(self, values, scale, spacing):
        return self._abscisa.marcas_eje(values, spacing)


class VistaAuxiliar(pg.ViewBox):
    """Vista de un canal secundario de una gráfica. Va encima de la principal, así que no recoge el ratón: lo deja pasar a la de abajo."""

    def __init__(self):
        super().__init__(enableMenu=False)
        self.setMouseEnabled(x=False, y=False)

    def wheelEvent(self, ev, axis=None):
        ev.ignore()

    def mouseDragEvent(self, ev, axis=None):
        ev.ignore()

    def mouseClickEvent(self, ev):
        ev.ignore()


class GraficaBase(pg.PlotWidget):
    """Base de las gráficas: sin menú ni botones; dibuja un canal de varias sesiones superpuestas."""

    ANCHO_LINEA = 1.6

    def __init__(self, fondo: str, **kwargs):
        super().__init__(**kwargs)
        self.setBackground(fondo)
        self.getPlotItem().setMenuEnabled(False)
        self.getPlotItem().hideButtons()

    @property
    def vista(self) -> pg.ViewBox:
        return self.getPlotItem().getViewBox()

    def dibujar(self, sesiones: list[Sesion], nombre: str, abscisa: Abscisa = TIEMPO) -> None:
        pi = self.getPlotItem()
        for item in list(pi.listDataItems()):
            pi.removeItem(item)
        for s in sesiones:
            xs = abscisa.valores(s)
            if nombre in s.canales and xs is not None:
                self._preparar_curva(pi.plot(xs, s.canales[nombre], pen=pg.mkPen(s.color, width=self.ANCHO_LINEA), connect="finite"))

    def _preparar_curva(self, curva: pg.PlotDataItem) -> None:
        """Gancho para que cada tipo de gráfica ajuste sus curvas (por defecto, nada)."""


class GraficaCanales(GraficaBase):
    """Gráfica con uno o varios canales, cada uno con su eje vertical y su escala; cursor, marcas de medida y leyenda.

    El primer canal usa el eje de la izquierda y los demás ejes a la derecha. Cada sesión pinta su canal número i con el tono i de
    su gama (ver colores.py), y además cada canal lleva su tipo de línea (continua, rayas, puntos...), por si la gama es de un solo color.
    """

    cursorMovido = QtCore.pyqtSignal(float)
    dobleClic = QtCore.pyqtSignal()
    clicMedir = QtCore.pyqtSignal(float)          # Clic con «Medir» activo: posición X
    marcaArrastrada = QtCore.pyqtSignal(int, float)  # Se ha arrastrado la marca 0 (A) o 1 (B) a esta posición X
    _leyenda = None  # pyqtgraph llama a resizeEvent al crearse, antes de que exista la leyenda

    _ESTILOS = [Qt.PenStyle.SolidLine, Qt.PenStyle.DashLine, Qt.PenStyle.DotLine, Qt.PenStyle.DashDotLine]
    _SIMBOLOS = ["──", "╌╌", "┈┈", "─·"]  # Cómo se ve cada estilo en la leyenda
    _PIXELES_MARCA = 5                      # Un clic así de cerca de una marca no coloca otra (se está agarrando la marca)

    def __init__(self, canales: list[str], escalas, es_ultima: bool, xmax: float, abscisa: Abscisa, ranuras: int):
        """«ranuras»: cuántos ejes de la derecha reservan TODAS las gráficas, para que sus zonas de dibujo queden alineadas."""
        super().__init__("w", axisItems={"bottom": EjeHorizontal(orientation="bottom")})
        self.canales = list(canales)
        self._abscisa = abscisa
        self._xmax = xmax
        self._midiendo = False
        self._vistas: dict[str, pg.ViewBox] = {}
        self._lineas_vuelta: list[pg.InfiniteLine] = []
        self.setMinimumHeight(estilo.ALTURA_GRAFICA)
        pi = self.getPlotItem()
        pi.showGrid(x=True, y=True, alpha=0.35)
        pi.getAxis("bottom").poner_abscisa(abscisa)
        letra = {"color": estilo.OSCURO, "font-size": "10pt"}
        if es_ultima:  # Solo la de abajo lleva los números y el título del eje X
            pi.setLabel("bottom", abscisa.etiqueta, **letra)
        else:
            pi.getAxis("bottom").setStyle(showValues=False)
        self.vista.setMouseEnabled(x=True, y=False)  # Rueda = zoom en X; arrastrar = desplazar
        self.vista.setLimits(xMin=0, xMax=xmax, minXRange=min(abscisa.zoom_minimo, xmax))
        self._crear_ejes(pi, escalas, ranuras, letra)
        self._linea = pg.InfiniteLine(pos=0, angle=90, movable=False, pen=pg.mkPen("#000000", width=1.5))
        pi.addItem(self._linea, ignoreBounds=True)
        self._crear_marcas(pi)
        self._leyenda = QtWidgets.QLabel(self.viewport())
        self._leyenda.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._leyenda.setTextFormat(Qt.TextFormat.RichText)
        self._leyenda.setStyleSheet(f"background: rgba(255,255,255,225); border: 1px solid {estilo.BORDE}; "
                                    "border-radius: 4px; padding: 3px 8px; font-size: 12px;")
        self._proxy = pg.SignalProxy(self.scene().sigMouseMoved, rateLimit=60, slot=self._raton_movido)
        self.scene().sigMouseClicked.connect(self._clic)

    # ----- Construcción -----
    def _crear_ejes(self, pi, escalas, ranuras: int, letra: dict) -> None:
        """Un eje y una vista por canal (la del primero es la propia de la gráfica) y los huecos reservados."""
        pi.getAxis("left").setWidth(estilo.ANCHO_EJE)
        pi.getAxis("left").enableAutoSIPrefix(False)
        for i, nombre in enumerate(self.canales):
            etiqueta = canal(nombre).etiqueta
            if i == 0:
                vb, eje = self.vista, pi.getAxis("left")
                pi.setLabel("left", etiqueta, **letra)
            else:
                vb = VistaAuxiliar()
                pi.scene().addItem(vb)  # Encima de la principal; la ventana la sincroniza con ella (ver _sincronizar)
                eje = self._eje_derecho(pi, i - 1)
                eje.setLabel(etiqueta, **letra)
                eje.linkToView(vb)
                vb.setXLink(pi)
            self._vistas[nombre] = vb
            self._aplicar_escala(vb, escalas.de(nombre))
        for k in range(len(self.canales) - 1, ranuras):  # Huecos vacíos para igualar el ancho con las gráficas que tienen más ejes
            eje = self._eje_derecho(pi, k)
            eje.setPen(None)
            eje.setStyle(showValues=False, tickLength=0)
        self.vista.sigResized.connect(self._sincronizar)
        self.vista.sigResized.connect(self._colocar_leyenda)

    @staticmethod
    def _eje_derecho(pi, posicion: int) -> pg.AxisItem:
        """Eje de la derecha número «posicion» (0 = el más pegado a la zona de dibujo)."""
        if posicion == 0:
            pi.showAxis("right")
            eje = pi.getAxis("right")
        else:
            eje = pg.AxisItem("right")
            pi.layout.addItem(eje, 2, 2 + posicion)
        eje.setWidth(estilo.ANCHO_EJE)
        eje.enableAutoSIPrefix(False)
        return eje

    @staticmethod
    def _aplicar_escala(vb: pg.ViewBox, manual: tuple[float, float] | None) -> None:
        if manual is None:  # Automática: se ajusta a lo que se ve en pantalla
            vb.setAutoVisible(y=True)
            vb.enableAutoRange(axis=pg.ViewBox.YAxis, enable=True)
        else:
            vb.enableAutoRange(axis=pg.ViewBox.YAxis, enable=False)
            vb.setYRange(manual[0], manual[1], padding=0)

    def _sincronizar(self) -> None:
        """Las vistas de los canales secundarios ocupan exactamente la zona de dibujo de la principal."""
        for nombre, vb in self._vistas.items():
            if vb is not self.vista:
                vb.setGeometry(self.vista.sceneBoundingRect())
                vb.linkedViewChanged(self.vista, vb.XAxis)

    def _crear_marcas(self, pi) -> None:
        """Marcas A y B (arrastrables) y la zona sombreada entre ellas; ocultas hasta que haya medida."""
        self._tramo = pg.LinearRegionItem(values=(0, 1), movable=False, pen=pg.mkPen(None), brush=pg.mkBrush(21, 101, 192, 38))
        self._tramo.setZValue(-10)
        pi.addItem(self._tramo, ignoreBounds=True)
        self._marcas = []
        for i, color in enumerate((estilo.COLOR_MARCA_A, estilo.COLOR_MARCA_B)):
            linea = pg.InfiniteLine(pos=0, angle=90, movable=True, pen=pg.mkPen(color, width=2), hoverPen=pg.mkPen(color, width=4),
                                    label="AB"[i], labelOpts={"position": 0.93, "color": color, "fill": (255, 255, 255, 215), "movable": False})
            linea.sigDragged.connect(lambda ln, i=i: self.marcaArrastrada.emit(i, float(ln.value())))  # Solo al arrastrar con el ratón
            pi.addItem(linea, ignoreBounds=True)
            self._marcas.append(linea)
        self.poner_marcas(None, None)

    # ----- Dibujo -----
    def dibujar_canales(self, sesiones: list[Sesion]) -> None:
        for i, nombre in enumerate(self.canales):
            vb = self._vistas[nombre]
            for s in sesiones:
                xs = self._abscisa.valores(s)
                if nombre in s.canales and xs is not None:
                    pluma = pg.mkPen(s.gama.tono(i), width=self.ANCHO_LINEA, style=self._ESTILOS[i % len(self._ESTILOS)])
                    curva = pg.PlotDataItem(xs, s.canales[nombre], pen=pluma, connect="finite")
                    (self.getPlotItem() if vb is self.vista else vb).addItem(curva)  # La principal, por el PlotItem (como pi.plot)
                    self._preparar_curva(curva)
        self._sincronizar()

    def _preparar_curva(self, curva):
        curva.setDownsampling(auto=True, method="peak")  # Con muchos puntos, dibuja solo los necesarios
        curva.setClipToView(True)

    # ----- Cursor y leyenda -----
    def _raton_movido(self, args):
        pos = args[0]
        if self.vista.sceneBoundingRect().contains(pos):
            self.cursorMovido.emit(self.vista.mapSceneToView(pos).x())

    def poner_cursor(self, x: float, valores: dict[str, list[tuple[str, str]]]) -> None:
        """Mueve el cursor y escribe la leyenda; valores = {canal: [(color, texto)]} con una entrada por sesión visible."""
        self._linea.setPos(x)
        varios = len(self.canales) > 1
        lineas = []
        for i, nombre in enumerate(self.canales):  # Una línea por canal: «■ RPM 5566 ■ 6266 rpm» (un valor por sesión)
            simbolo = f" {self._SIMBOLOS[i % len(self._SIMBOLOS)]}" if varios else ""
            texto = ""
            for j, (color, valor) in enumerate(valores.get(nombre, [])):
                cuadro = f"<span style='color:{color}; font-size:14px;'>■</span>"
                texto += f"{cuadro}{simbolo} <b>{nombre}</b> <b>{valor}</b>" if j == 0 else f" {cuadro} <b>{valor}</b>"
            if texto:
                lineas.append(f"{texto} {canal(nombre).unidad}")
        self._leyenda.setText("<br>".join(lineas))
        self._colocar_leyenda()

    def _colocar_leyenda(self):
        """Arriba a la derecha de la zona de dibujo (los ejes de la derecha quedan libres)."""
        if self._leyenda is not None:
            zona = self.mapFromScene(self.vista.sceneBoundingRect()).boundingRect()
            self._leyenda.adjustSize()
            self._leyenda.move(max(0, zona.right() - self._leyenda.width() - 8), zona.top() + 6)

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._colocar_leyenda()

    # ----- Medida entre dos puntos -----
    def modo_medir(self, activo: bool) -> None:
        self._midiendo = activo
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if activo else Qt.CursorShape.ArrowCursor)

    def poner_marcas(self, a: float | None, b: float | None) -> None:
        """Coloca (o esconde, si es None) las marcas A y B y sombrea el tramo entre ellas."""
        for linea, x in zip(self._marcas, (a, b)):
            linea.setVisible(x is not None)
            if x is not None:
                linea.setPos(x)
        self._tramo.setVisible(a is not None and b is not None)
        if a is not None and b is not None:
            self._tramo.setRegion((min(a, b), max(a, b)))

    def poner_vueltas(self, lineas: list[tuple[float, str]]) -> None:
        """Líneas verticales de puntos donde empieza cada vuelta (posición X, rótulo); lista vacía = sin líneas."""
        pi = self.getPlotItem()
        for linea in self._lineas_vuelta:
            pi.removeItem(linea)
        self._lineas_vuelta = []
        for x, texto in lineas:
            linea = pg.InfiniteLine(pos=x, angle=90, movable=False, pen=pg.mkPen(estilo.COLOR_LINEA_VUELTA, width=1.2, style=Qt.PenStyle.DotLine),
                                    label=texto, labelOpts={"position": 0.05, "color": estilo.COLOR_LINEA_VUELTA, "fill": (255, 255, 255, 215),
                                                            "movable": False})
            linea.setZValue(-5)
            pi.addItem(linea, ignoreBounds=True)
            self._lineas_vuelta.append(linea)

    def _clic(self, ev):
        if ev.button() != Qt.MouseButton.LeftButton or not self.vista.sceneBoundingRect().contains(ev.scenePos()):
            return
        if ev.double():
            if not self._midiendo:  # Midiendo, dos clics rápidos son A y B, no «ver todo»
                self.dobleClic.emit()
            return
        if not self._midiendo:
            return
        x = self.vista.mapSceneToView(ev.scenePos()).x()
        margen = self._PIXELES_MARCA * self.vista.viewPixelSize()[0]
        if any(m.isVisible() and abs(m.value() - x) <= margen for m in self._marcas):
            return  # Se está agarrando una marca, no colocando otra
        self.clicMedir.emit(min(max(x, 0.0), self._xmax))


class GraficaResumen(GraficaBase):
    """Tira de resumen: toda la sesión con una zona arrastrable que marca (y cambia) el tramo visible."""

    ANCHO_LINEA = 1.2
    regionCambiada = QtCore.pyqtSignal(float, float)

    def __init__(self):
        super().__init__("#F3ECFB")
        self.setFixedHeight(100)
        pi = self.getPlotItem()
        pi.hideAxis("left")
        pi.hideAxis("bottom")
        pi.setMouseEnabled(x=False, y=False)
        pi.setContentsMargins(0, 0, 0, 0)
        self._sync = False  # Evita bucles entre el zoom y la región
        self._region = pg.LinearRegionItem(values=(0, 1), brush=pg.mkBrush(123, 44, 191, 55), pen=pg.mkPen(estilo.PRIMARIO, width=2))
        self._region.sigRegionChanged.connect(self._region_movida)
        pi.addItem(self._region)

    def preparar(self, sesiones: list[Sesion], nombre: str | None, xmax: float, abscisa: Abscisa = TIEMPO) -> None:
        self.dibujar(sesiones if nombre else [], nombre or "", abscisa)
        self._region.setVisible(bool(nombre))
        if nombre:
            self.vista.setLimits(xMin=0, xMax=xmax)  # Primero los límites nuevos: si no, el rango se recorta a los de antes
            self.vista.setXRange(0, xmax, padding=0)
            self._region.setBounds((0, xmax))

    def marcar(self, a: float, b: float) -> None:
        """Mueve la región sin volver a avisar (el cambio viene del zoom de las gráficas)."""
        self._sync = True
        self._region.setRegion((a, b))
        self._sync = False

    def _region_movida(self):
        if not self._sync:
            self.regionCambiada.emit(*self._region.getRegion())


class GraficaHistograma(GraficaBase):
    """Histograma: una silueta rellena por sesión (con su color), con los mismos intervalos, y una raya discontinua en la media."""

    valorBajoRaton = QtCore.pyqtSignal(float)  # Valor del canal (eje X) que hay bajo el ratón

    def __init__(self):
        super().__init__("w")
        pi = self.getPlotItem()
        pi.showGrid(x=True, y=True, alpha=0.35)
        pi.getAxis("left").setWidth(estilo.ANCHO_EJE)
        pi.getAxis("left").enableAutoSIPrefix(False)
        self.vista.setLimits(yMin=0)
        self._proxy = pg.SignalProxy(self.scene().sigMouseMoved, rateLimit=30, slot=self._raton_movido)
        self.scene().sigMouseClicked.connect(self._clic)

    def dibujar_histograma(self, resultado, etiqueta_x: str, etiqueta_y: str) -> None:
        """«resultado»: ResultadoHistograma (histograma.py)."""
        pi = self.getPlotItem()
        pi.clear()
        letra = {"color": estilo.OSCURO, "font-size": "10pt"}
        pi.setLabel("bottom", etiqueta_x, **letra)
        pi.setLabel("left", etiqueta_y, **letra)
        for serie in resultado.series:
            color = QtGui.QColor(serie.sesion.color)
            relleno = pg.mkBrush(color.red(), color.green(), color.blue(), 80)
            pi.addItem(pg.PlotCurveItem(resultado.bordes, serie.alturas, stepMode="center", fillLevel=0, brush=relleno,
                                        pen=pg.mkPen(color, width=1.6)))
            pi.addItem(pg.InfiniteLine(pos=serie.media, angle=90, pen=pg.mkPen(color, width=1.6, style=Qt.PenStyle.DashLine)),
                       ignoreBounds=True)
        alto = max(float(s.alturas.max()) for s in resultado.series) or 1.0
        self.vista.setXRange(float(resultado.bordes[0]), float(resultado.bordes[-1]), padding=0.03)
        self.vista.setYRange(0, alto * 1.1, padding=0)

    def limpiar(self) -> None:
        self.getPlotItem().clear()

    def _raton_movido(self, args):
        pos = args[0]
        if self.vista.sceneBoundingRect().contains(pos):
            self.valorBajoRaton.emit(self.vista.mapSceneToView(pos).x())

    def _clic(self, ev):
        if ev.double() and ev.button() == Qt.MouseButton.LeftButton and self.vista.sceneBoundingRect().contains(ev.scenePos()):
            self.vista.autoRange()  # Doble clic: volver a ver todo el histograma


class GraficaDispersion(GraficaBase):
    """Gráfica de puntos: un canal en cada eje, un color por sesión, y encima las curvas de regresión (recta continua, parábola a rayas)."""

    puntoBajoRaton = QtCore.pyqtSignal(float, float)  # (x, y) bajo el ratón, en las unidades de los canales
    TAMANO_PUNTO = 4
    MAX_PUNTOS_DIBUJADOS = 30000  # Con más puntos se dibujan solo algunos (el ajuste usa siempre todos)
    _ESTILOS = {1: Qt.PenStyle.SolidLine, 2: Qt.PenStyle.DashLine}

    def __init__(self):
        super().__init__("w")
        pi = self.getPlotItem()
        pi.showGrid(x=True, y=True, alpha=0.35)
        pi.getAxis("left").setWidth(estilo.ANCHO_EJE)
        pi.getAxis("left").enableAutoSIPrefix(False)
        pi.getAxis("bottom").enableAutoSIPrefix(False)
        self._proxy = pg.SignalProxy(self.scene().sigMouseMoved, rateLimit=30, slot=self._raton_movido)
        self.scene().sigMouseClicked.connect(self._clic)

    @classmethod
    def hay_submuestreo(cls, resultado) -> bool:
        return any(len(serie.x) > cls.MAX_PUNTOS_DIBUJADOS for serie in resultado.series)

    def dibujar_dispersion(self, resultado, etiqueta_x: str, etiqueta_y: str) -> None:
        """«resultado»: ResultadoDispersion (dispersion.py)."""
        pi = self.getPlotItem()
        pi.clear()
        letra = {"color": estilo.OSCURO, "font-size": "10pt"}
        pi.setLabel("bottom", etiqueta_x, **letra)
        pi.setLabel("left", etiqueta_y, **letra)
        for serie in resultado.series:
            color = QtGui.QColor(serie.sesion.color)
            paso = max(1, -(-len(serie.x) // self.MAX_PUNTOS_DIBUJADOS))
            pi.addItem(pg.ScatterPlotItem(serie.x[::paso], serie.y[::paso], size=self.TAMANO_PUNTO, pen=pg.mkPen(None),
                                          brush=pg.mkBrush(color.red(), color.green(), color.blue(), 110)))
            xs = np.linspace(float(serie.x.min()), float(serie.x.max()), 200)
            for ajuste in serie.ajustes:  # La curva más oscura que los puntos, para que se distinga encima de ellos
                pi.addItem(pg.PlotCurveItem(xs, ajuste.evaluar(xs), pen=pg.mkPen(color.darker(150), width=2.6,
                                                                                 style=self._ESTILOS.get(ajuste.grado, Qt.PenStyle.SolidLine))))
        self.vista.autoRange()

    def limpiar(self) -> None:
        self.getPlotItem().clear()

    def _raton_movido(self, args):
        pos = args[0]
        if self.vista.sceneBoundingRect().contains(pos):
            punto = self.vista.mapSceneToView(pos)
            self.puntoBajoRaton.emit(punto.x(), punto.y())

    def _clic(self, ev):
        if ev.double() and ev.button() == Qt.MouseButton.LeftButton and self.vista.sceneBoundingRect().contains(ev.scenePos()):
            self.vista.autoRange()  # Doble clic: volver a ver todos los puntos
