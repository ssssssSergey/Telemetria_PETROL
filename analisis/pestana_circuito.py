"""Pestaña «Circuito» (como el mapa y la lista de vueltas de RaceStudio3): mapa GPS con el cursor compartido, tabla de vueltas con sus
tiempos, mejor vuelta y sectores, y gráfica de tiempos por vuelta. Marcar vueltas en la tabla las pone en las gráficas de tiempo."""
from __future__ import annotations

import numpy as np
from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from comun.canales import CANAL_VELOCIDAD, canal
from comun.estilo import barra_titulo
from . import estilo
from .circuito import DISTANCIA_MAX_LINEA, LineaCruce, proyectar
from .mapa import GraficaMapa, GraficaTiemposVuelta, LineaMapa, Traza
from .widgets import menu_gamas
from .sesion import Abscisa, ConjuntoSesiones, TIEMPO, formato_distancia, formato_tiempo

ANCHO_TABLA = 580          # Ancho inicial de la columna izquierda (tabla y gráfica de tiempos); se puede cambiar arrastrando el divisor
MIN_TABLA = 340            # Lo menos que puede medir esa columna (la tabla tiene scroll si no cabe)
MIN_MAPA = 600
DISTANCIA_MAX_MAPA = 20_000  # m: una sesión más lejos que esto de la primera no sale en el mapa (otro circuito u otra ciudad)
MAX_CANALES_LECTURA = 8  # Cuántos canales se leen bajo el mapa
COLOR_NO_VALIDA = "#9E9E9E"
COLOR_MEJOR_SECTOR = "#2E7D32"


def _boton(texto: str, tooltip: str, checkable: bool = False) -> QtWidgets.QPushButton:
    b = QtWidgets.QPushButton(texto)
    b.setToolTip(tooltip)
    b.setCheckable(checkable)
    b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    b.setStyleSheet("padding: 4px 8px;")
    return b


class PestanaCircuito(QtWidgets.QWidget):
    """Mapa del circuito + vueltas. Solo muestra y avisa con señales; quien cambia el modelo es la ventana."""

    vueltaAlternada = QtCore.pyqtSignal(object, int)      # (sesión, número): marcar o desmarcar una vuelta
    vueltaSola = QtCore.pyqtSignal(object, int)           # Ver solo esa vuelta
    seleccionPedida = QtCore.pyqtSignal(str)              # «mejor», «validas» o «ninguna»
    muestraElegida = QtCore.pyqtSignal(object, int)       # (sesión o vuelta, índice de muestra): clic en el mapa
    lineaColocada = QtCore.pyqtSignal(str, object)        # («meta» o «sector», LineaCruce)
    sectoresQuitados = QtCore.pyqtSignal()
    circuitoGuardado = QtCore.pyqtSignal()
    vueltasRestauradas = QtCore.pyqtSignal()
    aviso = QtCore.pyqtSignal(str)                        # Texto para la barra de estado
    gamaVuelta = QtCore.pyqtSignal(object, int, object)   # (sesión, número, gama): colores de una vuelta comparada

    def __init__(self):
        super().__init__()
        self._conjunto: ConjuntoSesiones | None = None
        self._poblando = False
        self._modo = ""  # Qué línea se está colocando: «», «meta» o «sector»
        self._color_elegido = False  # Si ya se puso el color inicial (velocidad)
        raiz = QtWidgets.QHBoxLayout(self)
        raiz.setContentsMargins(6, 6, 6, 6)
        divisor = QtWidgets.QSplitter(Qt.Orientation.Horizontal)  # El reparto entre la tabla y el mapa se puede cambiar arrastrando
        divisor.setChildrenCollapsible(False)
        for columna in (self._columna_vueltas(), self._columna_mapa()):
            cont = QtWidgets.QWidget()
            columna.setContentsMargins(0, 0, 0, 0)
            cont.setLayout(columna)
            divisor.addWidget(cont)
        divisor.widget(0).setMinimumWidth(MIN_TABLA)
        divisor.widget(1).setMinimumWidth(MIN_MAPA)
        divisor.setStretchFactor(0, 0)
        divisor.setStretchFactor(1, 1)
        divisor.setSizes([ANCHO_TABLA, 10_000])
        raiz.addWidget(divisor)

    # ----- Construcción -----
    def _columna_vueltas(self) -> QtWidgets.QVBoxLayout:
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(0)
        col.addWidget(barra_titulo("Vueltas  (marca las que quieras comparar)"))
        self._tabla = QtWidgets.QTableWidget(0, 0)
        self._tabla.verticalHeader().setVisible(False)
        self._tabla.verticalHeader().setDefaultSectionSize(24)
        self._tabla.setShowGrid(False)
        self._tabla.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tabla.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self._tabla.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._tabla.itemChanged.connect(self._casilla_cambiada)
        self._tabla.cellDoubleClicked.connect(self._doble_clic)
        self._tabla.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)  # Clic derecho: colores de la vuelta
        self._tabla.customContextMenuRequested.connect(self._menu_vuelta)
        col.addWidget(self._tabla, 1)
        self._resumen = QtWidgets.QLabel("")
        self._resumen.setTextFormat(Qt.TextFormat.RichText)
        self._resumen.setWordWrap(True)
        self._resumen.setStyleSheet(f"background: {estilo.CLARO}; border: 1px solid {estilo.BORDE}; padding: 4px 8px;")
        col.addWidget(self._resumen)
        fila = QtWidgets.QHBoxLayout()
        fila.setContentsMargins(0, 6, 0, 6)
        for texto, clave, ayuda in (("Mejor", "mejor", "Comparar solo la mejor vuelta de cada sesión"),
                                    ("Todas las válidas", "validas", "Comparar todas las vueltas válidas"),
                                    ("Ninguna", "ninguna", "Quitar la comparación: las gráficas vuelven a mostrar las sesiones enteras")):
            b = _boton(texto, ayuda)
            b.clicked.connect(lambda _=False, c=clave: self.seleccionPedida.emit(c))
            fila.addWidget(b)
        fila.addStretch(1)
        col.addLayout(fila)
        col.addWidget(barra_titulo("Tiempo por vuelta  (clic en un punto: marcar la vuelta)"))
        self._tiempos = GraficaTiemposVuelta()
        self._tiempos.setFixedHeight(170)
        self._tiempos.vueltaPulsada.connect(self.vueltaAlternada.emit)
        col.addWidget(self._tiempos)
        return col

    def _columna_mapa(self) -> QtWidgets.QVBoxLayout:
        col = QtWidgets.QVBoxLayout()
        col.setSpacing(0)
        barra = QtWidgets.QFrame()
        barra.setObjectName("barra")
        filas = QtWidgets.QVBoxLayout(barra)
        filas.setContentsMargins(8, 5, 8, 5)
        filas.setSpacing(5)
        lay = QtWidgets.QHBoxLayout()  # Primera fila: cómo se colorea y el encuadre
        lay.setSpacing(8)
        lay.addWidget(QtWidgets.QLabel("Colorear por:"))
        self._color = QtWidgets.QComboBox()
        self._color.setMinimumWidth(170)
        self._color.setMinimumContentsLength(16)
        self._color.setSizeAdjustPolicy(QtWidgets.QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._color.setToolTip("Canal con el que se colorea la traza (de azul = valor bajo a rojo = valor alto), o el color de cada sesión / vuelta")
        self._color.currentIndexChanged.connect(lambda _i: self._dibujar_mapa())
        lay.addWidget(self._color)
        lay.addStretch(1)
        encuadrar = _boton("Ver todo", "Encuadrar el circuito entero (también con doble clic en el mapa)")
        lay.addWidget(encuadrar)
        filas.addLayout(lay)
        lay = QtWidgets.QHBoxLayout()  # Segunda fila: meta, sectores y base de circuitos
        lay.setSpacing(8)
        lay.addWidget(QtWidgets.QLabel("Circuito:"))
        self._b_meta = _boton("Meta", "Colocar la línea de meta: haz clic sobre la traza donde está. Las vueltas se vuelven a calcular al cruzarla.", True)
        self._b_sector = _boton("+ Sector", "Colocar una línea de sector: haz clic sobre la traza. Puedes poner varias.", True)
        self._b_meta.toggled.connect(lambda v: self._poner_modo("meta" if v else ""))
        self._b_sector.toggled.connect(lambda v: self._poner_modo("sector" if v else ""))
        quitar = _boton("Quitar sectores", "Borrar todas las líneas de sector")
        quitar.clicked.connect(self.sectoresQuitados.emit)
        guardar = _boton("Guardar circuito", "Guardar la meta y los sectores para reconocer este circuito en otras sesiones (también las de CSV con GPS)")
        guardar.clicked.connect(self.circuitoGuardado.emit)
        self._b_restaurar = _boton("Vueltas del archivo", "Volver a las vueltas que traía el archivo (las del registrador en un .xrk), si se han recalculado con otra meta")
        self._b_restaurar.clicked.connect(self.vueltasRestauradas.emit)
        for w in (self._b_meta, self._b_sector, quitar, guardar, self._b_restaurar):
            lay.addWidget(w)
        lay.addStretch(1)
        filas.addLayout(lay)
        col.addWidget(barra)
        self._mapa = GraficaMapa()
        encuadrar.clicked.connect(self._mapa.encuadrar)
        self._mapa.muestraElegida.connect(self.muestraElegida.emit)
        self._mapa.puntoElegido.connect(self._punto_elegido)
        col.addWidget(self._mapa, 1)
        self._lectura = QtWidgets.QLabel("")
        self._lectura.setTextFormat(Qt.TextFormat.RichText)
        self._lectura.setWordWrap(True)  # Sin esto, el texto largo fija un ancho mínimo enorme y ensancha la ventana
        self._lectura.setStyleSheet(f"background: {estilo.CLARO}; border-top: 1px solid {estilo.BORDE}; padding: 4px 8px;")
        self._lectura.hide()
        col.addWidget(self._lectura)
        self._pie = QtWidgets.QLabel("")
        self._pie.setTextFormat(Qt.TextFormat.RichText)
        self._pie.setWordWrap(True)
        self._pie.setMinimumHeight(22)
        self._pie.setStyleSheet("padding: 3px 6px;")
        col.addWidget(self._pie)
        return col

    # ----- Actualización -----
    def actualizar(self, conjunto: ConjuntoSesiones) -> None:
        """Rehace la tabla, la gráfica de tiempos y el mapa con lo que hay cargado (lo llama la ventana al cambiar sesiones, vueltas o circuito)."""
        self._conjunto = conjunto
        self._rellenar_selector_color(conjunto)
        con_vueltas = [s for s in conjunto.sesiones_visibles if s.vueltas]
        self._rellenar_tabla(con_vueltas, conjunto)
        self._tiempos.dibujar(con_vueltas, conjunto.seleccion)
        self._b_restaurar.setEnabled(any(s.vueltas_restaurables for s in conjunto.sesiones_visibles))
        self._dibujar_mapa()

    def _rellenar_selector_color(self, conjunto: ConjuntoSesiones) -> None:
        canales = conjunto.canales
        if [self._color.itemData(i) for i in range(1, self._color.count())] == canales and self._color.count():
            return
        actual = self._color.currentData()
        self._color.blockSignals(True)
        self._color.clear()
        self._color.addItem("Color de la sesión / vuelta", None)
        for c in canales:
            self._color.addItem(canal(c).etiqueta, c)
        if not self._color_elegido and CANAL_VELOCIDAD in canales:  # La primera vez que hay velocidad, se colorea por ella (como RaceStudio)
            actual, self._color_elegido = CANAL_VELOCIDAD, True
        self._color.setCurrentIndex(max(0, self._color.findData(actual)))
        self._color.blockSignals(False)

    def _rellenar_tabla(self, sesiones: list, conjunto: ConjuntoSesiones) -> None:
        t = self._tabla
        self._poblando = True
        t.setRowCount(0)
        sectores = max((len(s.analisis_vueltas.sectores) + 1 if s.analisis_vueltas.sectores else 0 for s in sesiones), default=0)
        cabecera = ["", "Vuelta", "Tiempo", "Δ mejor"] + [f"S{k + 1}" for k in range(sectores)] + ["V. máx", "V. media", "Dist."]
        t.setColumnCount(len(cabecera))
        t.setHorizontalHeaderLabels(cabecera)
        for col in range(1, len(cabecera)):  # Los títulos se alinean como sus números
            t.horizontalHeaderItem(col).setTextAlignment((Qt.AlignmentFlag.AlignCenter if col == 1 else Qt.AlignmentFlag.AlignRight)
                                                         | Qt.AlignmentFlag.AlignVCenter)
        cab = t.horizontalHeader()
        cab.setSectionResizeMode(QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        cab.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Fixed)
        cab.setStretchLastSection(True)
        t.setColumnWidth(0, 30)
        for ses in sesiones:
            a = ses.analisis_vueltas
            self._fila_sesion(ses, len(cabecera))
            for datos in a.filas:
                self._fila_vuelta(ses, a, datos, sectores, conjunto)
        self._poblando = False
        self._resumen.setText("<br>".join(self._texto_resumen(s) for s in sesiones) if sesiones else
                              "Ninguna sesión visible tiene vueltas. Los .xrk de RaceStudio3 las traen; con GPS en un CSV, coloca la meta en el mapa.")

    def _fila_sesion(self, ses, columnas: int) -> None:
        t = self._tabla
        i = t.rowCount()
        t.insertRow(i)
        item = QtWidgets.QTableWidgetItem(f"{ses.nombre}  ·  {len(ses.vueltas)} vueltas")
        item.setToolTip(f"{len(ses.vueltas)} vueltas" + (f" ({ses.origen_vueltas})" if ses.origen_vueltas else ""))
        item.setBackground(QtGui.QColor(ses.color))
        item.setForeground(QtGui.QColor("white"))
        f = item.font()
        f.setBold(True)
        item.setFont(f)
        t.setItem(i, 0, item)
        t.setSpan(i, 0, 1, columnas)

    def _fila_vuelta(self, ses, a, datos, n_sectores: int, conjunto: ConjuntoSesiones) -> None:
        t = self._tabla
        i = t.rowCount()
        t.insertRow(i)
        elegida = conjunto.seleccion.contiene(ses, datos.numero)
        casilla = QtWidgets.QTableWidgetItem()
        casilla.setFlags(Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsEnabled)
        casilla.setCheckState(Qt.CheckState.Checked if elegida else Qt.CheckState.Unchecked)
        casilla.setData(Qt.ItemDataRole.UserRole, (ses, datos.numero))
        if elegida:
            casilla.setBackground(QtGui.QColor(conjunto.seleccion.color(ses, datos.numero)))
            casilla.setToolTip(f"Colores: {conjunto.seleccion.gama(ses, datos.numero).nombre}\nClic derecho para cambiarlos")
        t.setItem(i, 0, casilla)
        mejor = a.mejor is not None and datos is a.mejor
        dif = a.diferencia(datos)
        celdas = [f"★ {datos.numero}" if mejor else str(datos.numero), formato_tiempo(datos.tiempo),
                  "—" if dif is None else ("mejor" if mejor else f"+{dif:.3f}")]
        celdas += [f"{s:.3f}" for s in datos.sectores] + ["—"] * (n_sectores - len(datos.sectores))
        celdas += [f"{datos.vel_max:.0f}" if datos.vel_max is not None else "—", f"{datos.vel_media:.0f}" if datos.vel_media is not None else "—",
                   formato_distancia(datos.distancia) if datos.distancia is not None else "—"]
        for col, texto in enumerate(celdas, start=1):
            item = QtWidgets.QTableWidgetItem(texto)
            item.setTextAlignment((Qt.AlignmentFlag.AlignCenter if col == 1 else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
            item.setData(Qt.ItemDataRole.UserRole, (ses, datos.numero))
            if not datos.valida:
                item.setForeground(QtGui.QColor(COLOR_NO_VALIDA))
                item.setToolTip(f"No cuenta para la mejor vuelta: {datos.motivo}")
            if mejor:
                f = item.font()
                f.setBold(True)
                item.setFont(f)
                item.setBackground(QtGui.QColor(estilo.RESALTE))
            sector = col - 4  # Las columnas de sector empiezan en la 4
            if datos.valida and 0 <= sector < len(datos.sectores) and a.mejores_sectores and a.mejores_sectores[sector] \
                    and a.mejores_sectores[sector][1] == datos.numero:
                item.setForeground(QtGui.QColor(COLOR_MEJOR_SECTOR))
                f = item.font()
                f.setBold(True)
                item.setFont(f)
            t.setItem(i, col, item)

    @staticmethod
    def _texto_resumen(ses) -> str:
        a = ses.analisis_vueltas
        cuadro = f"<span style='color:{ses.color}; font-size:14px;'>■</span>"
        if a.mejor is None:
            return f"{cuadro} <b>{ses.nombre}</b>: ninguna vuelta válida."
        texto = (f"{cuadro} <b>{ses.nombre}</b>: mejor <b>V{a.mejor.numero} {formato_tiempo(a.mejor.tiempo)}</b>"
                 f"  ·  media {formato_tiempo(a.media)}" + (f" (± {a.desviacion:.2f} s)" if a.desviacion is not None else "")
                 + f"  ·  {len(a.validas)} válidas de {len(a)}")
        if a.ideal is not None:
            texto += f"  ·  ideal {formato_tiempo(a.ideal)} (suma de los mejores sectores)"
        return texto

    # ----- Mapa -----
    def _dibujar_mapa(self) -> None:
        conjunto = self._conjunto
        if conjunto is None:
            return
        con_gps = [s for s in conjunto.sesiones_visibles if s.trayectoria]
        if not con_gps:
            msg = "Abre un archivo de telemetría para ver el circuito." if not len(conjunto) else \
                  "Ninguna sesión visible tiene posición GPS (canales «GPS Latitude» y «GPS Longitude», o LAT y LON en un CSV)."
            self._mapa.dibujar([], [], (0.0, 0.0), None, None, msg)
            self._pie.setText("")
            return
        con_gps, lejanas = self._separar_lejanas(con_gps)
        nombre_canal = self._color.currentData()
        vistas = [v for v in conjunto.visibles if v.trayectoria]
        trazas = []
        if conjunto.seleccion:  # Comparando vueltas: la sesión entera de fondo, y encima cada vuelta con su color
            trazas += [Traza(s, s.trayectoria.lat, s.trayectoria.lon, estilo_contexto(), 2.0, interactiva=False) for s in con_gps]
        trazas += [Traza(v, v.trayectoria.lat, v.trayectoria.lon, v.color, 4.0 if conjunto.seleccion else 3.5,
                         v.canales.get(nombre_canal) if nombre_canal else None) for v in vistas]
        color_canal = self._escala_color(nombre_canal, [t for t in trazas if t.valores is not None], conjunto)
        origen = con_gps[0].trayectoria.origen
        self._mapa.dibujar(trazas, self._lineas(con_gps, origen), origen, tuple(id(s) for s in con_gps), color_canal)
        self._pie.setText(self._texto_pie(con_gps, lejanas))

    @staticmethod
    def _separar_lejanas(sesiones: list) -> tuple[list, list]:
        """(sesiones que se dibujan, sesiones grabadas en otro sitio): el mapa es de un solo circuito, el de la primera sesión con vueltas
        (o la primera con GPS); las que están a más de DISTANCIA_MAX_MAPA de él se dejan fuera, si no el circuito quedaría diminuto."""
        referencia = next((s for s in sesiones if s.vueltas), sesiones[0])
        origen = referencia.trayectoria.origen
        cerca, lejos = [], []
        for s in sesiones:
            c = s.trayectoria.centro()
            x, y = proyectar(origen, c[0], c[1])
            (cerca if np.hypot(x, y) <= DISTANCIA_MAX_MAPA or s is referencia else lejos).append(s)
        return cerca, lejos

    @staticmethod
    def _escala_color(nombre: str | None, trazas: list[Traza], conjunto: ConjuntoSesiones) -> tuple | None:
        if not nombre or not trazas:
            return None
        todos = np.concatenate([t.valores[np.isfinite(t.valores)] for t in trazas])
        if not len(todos):
            return None
        lo, hi = float(todos.min()), float(todos.max())
        info = canal(nombre)
        return (info.etiqueta, lo, hi, conjunto.formatear(nombre, lo), conjunto.formatear(nombre, hi))

    @staticmethod
    def _lineas(sesiones: list, origen) -> list[LineaMapa]:
        """Meta y sectores de las sesiones visibles (si varias comparten circuito, cada línea se dibuja una sola vez)."""
        lineas, vistas = [], []

        def nueva(linea: LineaCruce) -> bool:
            return all(abs(linea.lat - o.lat) > 3e-5 or abs(linea.lon - o.lon) > 3e-5 for o in vistas)  # Más de unos 3 m de distancia

        for s in sesiones:
            c = s.circuito
            if c is None:
                continue
            if c.meta is not None and nueva(c.meta):
                vistas.append(c.meta)
                p0, p1 = c.meta.extremos(origen)
                lineas.append(LineaMapa(p0, p1, "META", estilo.COLOR_META))
            ordenados = s.analisis_vueltas.sectores or c.sectores
            for k, linea in enumerate(ordenados, start=1):
                if nueva(linea):
                    vistas.append(linea)
                    p0, p1 = linea.extremos(origen)
                    lineas.append(LineaMapa(p0, p1, f"S{k}", estilo.COLOR_SECTOR, True))
        return lineas

    @staticmethod
    def _texto_pie(sesiones: list, lejanas: list) -> str:
        partes = []
        for s in sesiones:
            tray = s.trayectoria
            partes.append(f"<span style='color:{s.color}; font-size:14px;'>■</span> {s.nombre}: recorrido de {formato_distancia(tray.longitud())}")
            if s.circuito and s.circuito.meta is not None:
                partes[-1] += f" · meta {s.circuito.origen or 'colocada a mano'}"
        if lejanas:
            partes.append("No se dibuja en este mapa (grabada en otro lugar): " + ", ".join(s.nombre for s in lejanas))
        return "  |  ".join(partes) + "  ·  Clic en el mapa: mueve el cursor. Rueda: zoom. Arrastrar: desplazar. Doble clic: ver todo."

    def poner_cursor(self, conjunto: ConjuntoSesiones, x: float, abscisa: Abscisa = TIEMPO, canales: list[str] | tuple = ()) -> None:
        """Un punto en el mapa por cada sesión o vuelta visible, en la posición que tenía en la posición X del cursor, y debajo del mapa
        el valor de los «canales» (los que se muestran en las gráficas) en ese punto."""
        puntos, lineas = [], []
        for v in conjunto.visibles:
            i = v.indice_en(x, abscisa)
            if v.trayectoria is not None and i is not None and np.hypot(*proyectar(self._mapa.origen, float(v.trayectoria.lat[i]),
                                                                              float(v.trayectoria.lon[i]))) <= DISTANCIA_MAX_MAPA:
                puntos.append((float(v.trayectoria.lat[i]), float(v.trayectoria.lon[i]), v.color))
            valores = []
            for c in list(canales)[:MAX_CANALES_LECTURA]:
                texto = conjunto.formatear(c, v.valor_en(c, x, abscisa))
                valores.append(f"{canal(c).clave} <b>{texto}</b>" + (f" {canal(c).unidad}" if texto != "—" else ""))
            lineas.append(f"<span style='color:{v.color}; font-size:14px;'>■</span> {v.nombre}  ·  {abscisa.nombre.lower()} <b>{abscisa.formatear(x)}</b>"
                          + "".join(f"  ·  {t}" for t in valores))
        self._mapa.poner_cursor(puntos)
        self._lectura.setText("<br>".join(lineas))
        self._lectura.setVisible(bool(lineas) and bool(canales))

    # ----- Interacción -----
    def _casilla_cambiada(self, item) -> None:
        if self._poblando or item.column() != 0:
            return
        datos = item.data(Qt.ItemDataRole.UserRole)
        if datos is not None:  # Se avisa tras volver al bucle de eventos: la ventana rehace la tabla y no debe hacerlo dentro de esta señal
            QtCore.QTimer.singleShot(0, lambda: self.vueltaAlternada.emit(*datos))

    def _menu_vuelta(self, pos: QtCore.QPoint) -> None:
        """Clic derecho en una vuelta: elegir su gama de colores (solo si está marcada para comparar)."""
        item = self._tabla.itemAt(pos)
        datos = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if datos is None or self._conjunto is None:
            return
        ses, numero = datos
        gama = self._conjunto.seleccion.gama(ses, numero)
        donde = self._tabla.viewport().mapToGlobal(pos)
        if gama is None:
            menu = QtWidgets.QMenu(self)
            menu.addAction("Marca la vuelta para compararla y elegir sus colores").setEnabled(False)
            menu.exec(donde)
            return
        menu_gamas(self, gama, lambda g: QtCore.QTimer.singleShot(0, lambda: self.gamaVuelta.emit(ses, numero, g))).exec(donde)

    def _doble_clic(self, fila: int, columna: int) -> None:
        item = self._tabla.item(fila, columna)
        datos = item.data(Qt.ItemDataRole.UserRole) if item is not None else None
        if datos is not None and columna > 0:
            QtCore.QTimer.singleShot(0, lambda: self.vueltaSola.emit(*datos))

    def _poner_modo(self, modo: str) -> None:
        """Activa colocar «meta» o «sector» (o ninguno): el siguiente clic en el mapa coloca la línea en vez de mover el cursor."""
        if modo == "meta" and self._b_sector.isChecked():
            self._b_sector.setChecked(False)
        if modo == "sector" and self._b_meta.isChecked():
            self._b_meta.setChecked(False)
        self._modo = modo if (self._b_meta.isChecked() or self._b_sector.isChecked()) else ""
        self._mapa.modo_colocar(bool(self._modo))
        if self._modo:
            self.aviso.emit("Haz clic sobre la traza en el punto donde está la " + ("línea de meta." if self._modo == "meta" else "línea de sector."))

    def _punto_elegido(self, lat: float, lon: float) -> None:
        """Clic en el mapa con un modo de colocar activo: la línea se pone en la muestra más cercana del recorrido, perpendicular a la marcha."""
        if self._conjunto is None or not self._modo:
            return
        mejor = None
        for s in self._conjunto.sesiones_visibles:
            tray = s.trayectoria
            if tray is None:
                continue
            x, y = tray.proyectar(lat, lon)
            cerca = tray.muestra_mas_cercana(float(x), float(y))
            if cerca is not None and (mejor is None or cerca[1] < mejor[2]):
                mejor = (tray, cerca[0], cerca[1])
        if mejor is None or mejor[2] > DISTANCIA_MAX_LINEA:
            self.aviso.emit("Haz clic más cerca de la traza para colocar la línea.")
            return
        modo = self._modo
        if modo == "meta":
            self._b_meta.setChecked(False)  # La meta es una sola; los sectores se pueden ir añadiendo
        self.lineaColocada.emit(modo, LineaCruce.en_muestra(mejor[0], mejor[1]))


def estilo_contexto() -> str:
    from .mapa import COLOR_CONTEXTO
    return COLOR_CONTEXTO
