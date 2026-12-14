"""Zonas de la ventana del analizador. Cada una guarda sus widgets y avisa con señales; la ventana las coordina."""
from __future__ import annotations

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from comun.canales import canal
from comun.estilo import CabeceraBase, barra_titulo
from . import estilo
from .disposicion import Disposicion, Escalas
from .dispersion import Dispersion
from .histograma import Histograma
from .sesion import ABSCISAS, Abscisa, ConjuntoSesiones, TIEMPO, formato_tiempo
from .widgets import (FilaCanalMostrado, FilaSesion, GraficaCanales, GraficaDispersion, GraficaHistograma, GraficaResumen,
                      vaciar)


def _rellenar_selector(combo: QtWidgets.QComboBox, canales: list[str], preferido: str | None) -> None:
    """Pone en un selector todos los canales (texto con unidad, dato = nombre del canal) y mantiene el que estaba elegido
    (o, la primera vez, el «preferido»). No toca nada si la lista no ha cambiado."""
    lista = [(c, canal(c).etiqueta) for c in canales]
    if lista == [(combo.itemData(i), combo.itemText(i)) for i in range(combo.count())]:
        return
    elegido = combo.currentData() or preferido
    combo.blockSignals(True)
    combo.clear()
    for c, etiqueta in lista:
        combo.addItem(etiqueta, c)
    combo.setCurrentIndex(max(0, combo.findData(elegido)))
    combo.blockSignals(False)


def _lista_con_scroll(alto: int) -> tuple[QtWidgets.QScrollArea, QtWidgets.QVBoxLayout]:
    """Zona blanca con scroll y una columna de filas dentro."""
    caja = QtWidgets.QVBoxLayout()
    caja.setContentsMargins(0, 0, 0, 0)
    caja.setSpacing(0)
    caja.addStretch(1)
    cont = QtWidgets.QWidget()
    cont.setLayout(caja)
    scroll = QtWidgets.QScrollArea()
    scroll.setObjectName("lista")
    scroll.setWidgetResizable(True)
    scroll.setWidget(cont)
    scroll.setFixedHeight(alto)
    return scroll, caja


class Cabecera(CabeceraBase):
    """Cabecera: logo, nombre del equipo y herramientas de la pestaña Tiempo."""

    abrir = QtCore.pyqtSignal()
    informe = QtCore.pyqtSignal()
    verTodo = QtCore.pyqtSignal()
    zoom = QtCore.pyqtSignal(float)

    def __init__(self, logo: QtGui.QPixmap):
        super().__init__(logo, estilo.SUBTITULO)
        lay = self._lay
        lay.addSpacing(10)
        sep = QtWidgets.QFrame()
        sep.setFixedSize(1, 30)
        sep.setStyleSheet("background: rgba(255, 255, 255, 70);")
        lay.addWidget(sep)
        lay.addSpacing(4)
        lay.addWidget(self._boton("Abrir archivo…", self.abrir.emit, "Abre telemetría: CSV de la STM32 o .xrk de RaceStudio3 / AiM"))
        lay.addWidget(self._boton("Informe PDF…", self.informe.emit, "Crea un PDF con el perfil de rodada, las estadísticas y las gráficas"))
        # Herramientas de la pestaña Tiempo (se ocultan en el informe)
        self._grupo = QtWidgets.QWidget()
        g = QtWidgets.QHBoxLayout(self._grupo)
        g.setContentsMargins(0, 0, 0, 0)
        g.setSpacing(10)
        g.addWidget(self._boton("Ver todo", self.verTodo.emit, "Ajusta el zoom para ver toda la sesión (también: doble clic en una gráfica)"))
        g.addWidget(self._boton("Zoom +", lambda: self.zoom.emit(0.5)))
        g.addWidget(self._boton("Zoom −", lambda: self.zoom.emit(2.0)))
        self._fijar = self._boton("Fijar cursor", None, "Con el cursor fijo, el ratón no lo mueve (atajo: barra espaciadora)")
        self._fijar.setCheckable(True)
        g.addWidget(self._fijar)
        g.addStretch(1)
        self._tiempo = QtWidgets.QLabel("0:00.000")
        self._tiempo.setStyleSheet("font-size: 17px; font-weight: 700; color: white; background: transparent;")
        g.addWidget(self._tiempo)
        g.addStretch(1)
        self._ayuda = QtWidgets.QLabel("Rueda: zoom  ·  Arrastrar: desplazar  ·  Doble clic: ver todo")
        self._ayuda.setStyleSheet(f"color: {estilo.TEXTO_CABECERA}; background: transparent;")
        g.addWidget(self._ayuda)
        lay.addWidget(self._grupo, 100)
        lay.addStretch(1)  # Con el grupo oculto, empuja todo a la izquierda
        self._ancho_con_ayuda = self.minimumSizeHint().width() + 10

    @staticmethod
    def _boton(texto, accion=None, tooltip=None) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(texto)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if accion:
            b.clicked.connect(accion)
        if tooltip:
            b.setToolTip(tooltip)
        return b

    @property
    def cursor_fijo(self) -> bool:
        return self._fijar.isChecked()

    def alternar_fijar(self) -> None:
        self._fijar.toggle()

    def poner_posicion(self, texto: str) -> None:
        """Posición del cursor ya escrita (tiempo o distancia, según el eje X)."""
        self._tiempo.setText(texto)

    def modo_tiempo(self, activo: bool) -> None:
        self._grupo.setVisible(activo)

    def ajustar_a_ancho(self, ancho: int) -> None:
        """Si la ventana es estrecha, oculta el texto de ayuda para que no obligue a ensancharla."""
        self._ayuda.setVisible(ancho >= self._ancho_con_ayuda)


class PanelLateral(QtWidgets.QWidget):
    """Panel izquierdo: sesiones cargadas, canales mostrados, buscador y lista de todos los canales."""

    abrir = QtCore.pyqtSignal()
    sesionQuitada = QtCore.pyqtSignal(object)
    sesionVisible = QtCore.pyqtSignal(object, bool)
    canalAlternado = QtCore.pyqtSignal(str)
    canalQuitado = QtCore.pyqtSignal(str)
    canalMovido = QtCore.pyqtSignal(str, object)  # (canal, gráfica de destino: número, o None = gráfica nueva)
    escalaPedida = QtCore.pyqtSignal(str)
    matematicosPedidos = QtCore.pyqtSignal()
    perfilPedido = QtCore.pyqtSignal(object)  # La sesión cuyo perfil de rodada se quiere ver o editar
    gamaElegida = QtCore.pyqtSignal(object, object)  # (sesión, gama nueva)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(estilo.ANCHO_PANEL)
        self._filas_mostrados: dict[str, FilaCanalMostrado] = {}
        self._celdas_valor: dict[str, QtWidgets.QTableWidgetItem] = {}
        self._filas_tabla: dict[str, int] = {}
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        mas = QtWidgets.QPushButton("+")
        mas.setToolTip("Abrir archivo… (CSV de la STM32 o .xrk de RaceStudio3)")
        mas.setStyleSheet(f"QPushButton {{ background: {estilo.MEDIO}; color: white; border: none; font-size: 16px; font-weight: bold; padding: 0 9px; }}"
                          f"QPushButton:hover {{ background: {estilo.PRIMARIO}; }}")
        mas.clicked.connect(self.abrir.emit)
        lay.addWidget(barra_titulo("Sesiones cargadas:", mas))
        scroll, self._caja_sesiones = _lista_con_scroll(104)
        lay.addWidget(scroll)
        lay.addWidget(barra_titulo("Canales mostrados:"))
        scroll, self._caja_mostrados = _lista_con_scroll(190)
        lay.addWidget(scroll)
        fila = QtWidgets.QHBoxLayout()
        fila.setContentsMargins(0, 6, 0, 6)
        fila.addWidget(QtWidgets.QLabel("Buscar cualquiera de:"))
        self._buscar = QtWidgets.QLineEdit()
        self._buscar.setPlaceholderText("p. ej. RPM TPS")
        self._buscar.setClearButtonEnabled(True)
        self._buscar.textChanged.connect(self._filtrar)
        fila.addWidget(self._buscar, 1)
        lay.addLayout(fila)
        fx = QtWidgets.QPushButton("ƒx  Matemáticos")
        fx.setToolTip("Crear canales calculados a partir de otros: sumas, restas, derivadas, integrales, recortes...")
        fx.setStyleSheet(mas.styleSheet().replace("font-size: 16px;", "font-size: 12px;").replace("padding: 0 9px;", "padding: 2px 8px;"))
        fx.clicked.connect(self.matematicosPedidos.emit)
        lay.addWidget(barra_titulo("Todos los canales:  (doble clic: mostrar)", fx))
        self._tabla = self._crear_tabla()
        lay.addWidget(self._tabla, 1)

    def _crear_tabla(self) -> QtWidgets.QTableWidget:
        t = QtWidgets.QTableWidget(0, 2)
        t.horizontalHeader().setVisible(False)
        t.verticalHeader().setVisible(False)
        t.verticalHeader().setDefaultSectionSize(26)
        t.setShowGrid(False)
        t.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        t.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        t.horizontalHeader().setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Fixed)
        t.setColumnWidth(1, 100)
        t.cellDoubleClicked.connect(self._doble_clic)
        return t

    # ----- Reconstrucción -----
    def mostrar_sesiones(self, conjunto: ConjuntoSesiones) -> None:
        vaciar(self._caja_sesiones)
        for s in conjunto:
            self._caja_sesiones.addWidget(FilaSesion(s, self.sesionQuitada.emit, self.sesionVisible.emit, self.perfilPedido.emit,
                                                     self.gamaElegida.emit))
        self._caja_sesiones.addStretch(1)

    def mostrar_canales(self, conjunto: ConjuntoSesiones, disposicion: Disposicion, escalas: Escalas) -> None:
        vaciar(self._caja_mostrados)
        visibles, mostrados = conjunto.visibles, disposicion.canales
        self._filas_mostrados = {c: FilaCanalMostrado(c, visibles, len(disposicion), disposicion.grafica_de(c), escalas.de(c),
                                                      self.canalQuitado.emit, self.canalMovido.emit, self.escalaPedida.emit,
                                                      disposicion.graficas[disposicion.grafica_de(c)].index(c))
                                 for c in mostrados}
        for fila in self._filas_mostrados.values():
            self._caja_mostrados.addWidget(fila)
        self._caja_mostrados.addStretch(1)
        self._rellenar_tabla(conjunto.origen, conjunto.reales, conjunto.derivados, mostrados)

    def _fila_grupo(self, fila: int, texto: str, color: str) -> None:
        grupo = QtWidgets.QTableWidgetItem(texto)
        grupo.setBackground(QtGui.QColor(color))
        grupo.setForeground(QtGui.QColor("white"))
        grupo.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        f = grupo.font()
        f.setBold(True)
        grupo.setFont(f)
        self._tabla.setItem(fila, 0, grupo)
        self._tabla.setSpan(fila, 0, 1, 2)

    def _rellenar_tabla(self, origen: str, reales: list[str], derivados: list[str], mostrados: list[str]) -> None:
        t = self._tabla
        t.setRowCount(0)
        self._celdas_valor, self._filas_tabla = {}, {}
        if not reales and not derivados:
            return
        t.setRowCount(len(reales) + 1 + (len(derivados) + 1 if derivados else 0))
        self._fila_grupo(0, f"{origen}  ·  {len(reales)} canales", "#6B5B7B")
        for i, c in enumerate(reales, start=1):
            self._fila_canal(i, c, c in mostrados)
        if derivados:  # Los canales matemáticos, en su propio grupo
            inicio = len(reales) + 1
            self._fila_grupo(inicio, f"Matemáticos  ·  {len(derivados)} canales", estilo.MEDIO)
            for i, c in enumerate(derivados, start=inicio + 1):
                self._fila_canal(i, c, c in mostrados)
        self._filtrar(self._buscar.text())

    def _fila_canal(self, i: int, c: str, mostrado: bool) -> None:
        nombre = QtWidgets.QTableWidgetItem(canal(c).etiqueta)
        nombre.setData(Qt.ItemDataRole.UserRole, c)
        nombre.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        nombre.setBackground(QtGui.QColor(estilo.RESALTE if mostrado else estilo.CELDA))
        if mostrado:
            nombre.setForeground(QtGui.QColor(estilo.OSCURO))
            fn = nombre.font()
            fn.setBold(True)
            nombre.setFont(fn)
        valor = QtWidgets.QTableWidgetItem("")
        valor.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self._tabla.setItem(i, 0, nombre)
        self._tabla.setItem(i, 1, valor)
        self._celdas_valor[c] = valor
        self._filas_tabla[c] = i

    # ----- Valores bajo el cursor -----
    def actualizar_valores(self, conjunto: ConjuntoSesiones, x: float, abscisa: Abscisa = TIEMPO) -> None:
        visibles = conjunto.visibles
        for c, fila in self._filas_mostrados.items():
            fila.poner([conjunto.formatear(c, s.valor_en(c, x, abscisa)) for s in visibles])
        ref = visibles[0] if visibles else None  # La lista completa muestra la primera sesión visible
        for c, celda in self._celdas_valor.items():
            celda.setText(conjunto.formatear(c, ref.valor_en(c, x, abscisa)) if ref else "")

    # ----- Interacción -----
    def _filtrar(self, texto: str) -> None:
        palabras = texto.lower().split()
        for c, fila in self._filas_tabla.items():
            self._tabla.setRowHidden(fila, bool(palabras) and not any(p in c.lower() for p in palabras))

    def _doble_clic(self, fila: int, _col: int) -> None:
        item = self._tabla.item(fila, 0)
        nombre = item.data(Qt.ItemDataRole.UserRole) if item else None
        if nombre is not None:
            self.canalAlternado.emit(nombre)


class BarraGraficas(QtWidgets.QFrame):
    """Herramientas de las gráficas: eje X (tiempo o distancia), medida entre dos puntos y panel de estadísticas."""

    abscisaCambiada = QtCore.pyqtSignal(str)  # clave de la abscisa: «tiempo» o «distancia»
    medir = QtCore.pyqtSignal(bool)
    borrarMedida = QtCore.pyqtSignal()
    estadisticas = QtCore.pyqtSignal(bool)

    def __init__(self):
        super().__init__()
        self.setObjectName("barra")
        lay = QtWidgets.QHBoxLayout(self)
        lay.setContentsMargins(8, 5, 8, 5)
        lay.setSpacing(6)
        lay.addWidget(QtWidgets.QLabel("Eje X:"))
        self._botones_eje = {}
        grupo = QtWidgets.QButtonGroup(self)  # Exclusivo: siempre hay uno elegido
        for a in ABSCISAS:
            b = self._boton(a.nombre, checkable=True)
            b.setChecked(a is TIEMPO)
            grupo.addButton(b)
            b.clicked.connect(lambda _c, clave=a.clave: self.abscisaCambiada.emit(clave))
            lay.addWidget(b)
            self._botones_eje[a.clave] = b
        lay.addSpacing(10)
        self._medir = self._boton("Medir", "Clic en una gráfica = marca A; otro clic = marca B (se pueden arrastrar). Muestra tiempo y distancia", True)
        self._medir.toggled.connect(self.medir.emit)
        lay.addWidget(self._medir)
        self._borrar = self._boton("Borrar medida", "Quita las marcas A y B")
        self._borrar.clicked.connect(self.borrarMedida.emit)
        self._borrar.setEnabled(False)
        lay.addWidget(self._borrar)
        lay.addSpacing(10)
        stats = self._boton("Estadísticas", "Mostrar u ocultar el panel de mínimo / media / máximo", True)
        stats.setChecked(True)
        stats.toggled.connect(self.estadisticas.emit)
        lay.addWidget(stats)
        lay.addStretch(1)
        self._medida = QtWidgets.QLabel("")
        self._medida.setTextFormat(Qt.TextFormat.RichText)
        self._medida.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self._medida)

    @staticmethod
    def _boton(texto, tooltip=None, checkable=False) -> QtWidgets.QPushButton:
        b = QtWidgets.QPushButton(texto)
        b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        b.setCheckable(checkable)
        if tooltip:
            b.setToolTip(tooltip)
        return b

    def poner_abscisa(self, clave: str) -> None:
        """Marca el eje X elegido sin avisar (el cambio viene de la ventana)."""
        boton = self._botones_eje[clave]
        boton.blockSignals(True)
        boton.setChecked(True)
        boton.blockSignals(False)

    def permitir_distancia(self, posible: bool) -> None:
        b = self._botones_eje["distancia"]
        b.setEnabled(posible)
        b.setToolTip("" if posible else "La distancia se calcula a partir del canal SPEED, y ninguna sesión visible lo tiene")

    def poner_medida(self, lineas: list[str]) -> None:
        """Texto de la medida actual (una línea por renglón; vacío si no hay marcas)."""
        self._medida.setText("<br>".join(lineas))
        self._borrar.setEnabled(bool(lineas))


class PanelEstadisticas(QtWidgets.QWidget):
    """Mínimo, media y máximo de cada canal mostrado y de cada sesión visible, en el tramo que se elija."""

    VISIBLE, MEDIDA, COMPLETA = range(3)
    opcionesCambiadas = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self.setFixedHeight(estilo.ALTO_ESTADISTICAS)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._combo = QtWidgets.QComboBox()
        self._combo.addItems(["Tramo visible (zoom)", "Entre las marcas A y B", "Sesión completa"])
        self._combo.setStyleSheet(f"background: white; color: {estilo.TEXTO}; padding: 1px 6px;")  # La barra es oscura: sin esto, texto oscuro sobre oscuro
        self._combo.currentIndexChanged.connect(self.opcionesCambiadas.emit)
        lay.addWidget(barra_titulo("Estadísticas:  mínimo · media · máximo", self._combo))
        self._tabla = QtWidgets.QTableWidget(0, 5)
        self._tabla.setHorizontalHeaderLabels(["Canal", "Sesión", "Mínimo", "Media", "Máximo"])
        self._tabla.verticalHeader().setVisible(False)
        self._tabla.verticalHeader().setDefaultSectionSize(22)
        self._tabla.setAlternatingRowColors(True)
        self._tabla.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tabla.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self._tabla.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        cab = self._tabla.horizontalHeader()
        cab.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        cab.setSectionResizeMode(1, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for c in (2, 3, 4):
            cab.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self._tabla, 1)

    @property
    def modo(self) -> int:
        return self._combo.currentIndex()

    def poner_modo(self, modo: int) -> None:
        self._combo.setCurrentIndex(modo)  # Avisa por opcionesCambiadas

    def actualizar(self, conjunto: ConjuntoSesiones, canales: list[str], abscisa: Abscisa,
                   visible: tuple[float, float] | None, medida: tuple[float, float] | None) -> None:
        self._tabla.setRowCount(0)
        tramo = {self.VISIBLE: visible, self.MEDIDA: medida, self.COMPLETA: None}[self.modo]
        if tramo is None and self.modo != self.COMPLETA:
            return  # Sin zoom todavía o sin marcas A y B: no hay tramo del que dar estadísticas
        filas = [(c, s) for c in canales for s in conjunto.visibles]
        self._tabla.setRowCount(len(filas))
        for fila, (c, s) in enumerate(filas):
            est = s.estadisticas(c, tramo, abscisa)
            celdas = [canal(c).etiqueta, s.nombre]
            celdas += [conjunto.formatear(c, est[0]), f"{est[2]:.2f}", conjunto.formatear(c, est[1])] if est else ["—"] * 3
            for col, texto in enumerate(celdas):
                item = QtWidgets.QTableWidgetItem(texto)
                item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if col < 2 else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
                if col == 1:
                    item.setForeground(QtGui.QColor(s.color))
                self._tabla.setItem(fila, col, item)


class ZonaGraficas(QtWidgets.QWidget):
    """Gráficas apiladas (cada una con uno o varios canales, eje X compartido) y tira de resumen."""

    cursorMovido = QtCore.pyqtSignal(float)
    rangoCambiado = QtCore.pyqtSignal(float, float)
    clicMedir = QtCore.pyqtSignal(float)
    marcaArrastrada = QtCore.pyqtSignal(int, float)

    def __init__(self):
        super().__init__()
        self._graficas: list[GraficaCanales] = []
        self._rango: tuple[float, float] | None = None  # Tramo visible del eje X
        self._xmax = 1.0
        self._midiendo = False
        self._marcas: tuple[float | None, float | None] = (None, None)
        self._vueltas: list[tuple[float, str]] = []  # Líneas de cambio de vuelta
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(6)
        self._lay_graficas = QtWidgets.QVBoxLayout()
        self._lay_graficas.setContentsMargins(0, 0, 0, 0)
        self._lay_graficas.setSpacing(2)
        cont = QtWidgets.QWidget()
        cont.setLayout(self._lay_graficas)
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("lista")
        scroll.setWidgetResizable(True)
        scroll.setWidget(cont)
        lay.addWidget(scroll, 1)
        self._cab_resumen = QtWidgets.QLabel("")
        self._cab_resumen.setStyleSheet(f"background: {estilo.PRIMARIO}; color: white; font-weight: 600; padding: 4px 8px;")
        lay.addWidget(self._cab_resumen)
        self._resumen = GraficaResumen()
        self._resumen.regionCambiada.connect(self._region_cambiada)
        lay.addWidget(self._resumen)

    @property
    def rango(self) -> tuple[float, float] | None:
        return self._rango

    @property
    def _vista(self):
        return self._graficas[0].vista if self._graficas else None

    def reconstruir(self, conjunto: ConjuntoSesiones, disposicion: Disposicion, escalas: Escalas, abscisa: Abscisa,
                    conservar_zoom: bool = True) -> None:
        rango = self._rango if conservar_zoom else None
        vaciar(self._lay_graficas)
        self._graficas = []
        visibles = conjunto.visibles
        dibujables = [s for s in visibles if abscisa.valores(s) is not None]  # En distancia, las sesiones sin SPEED no se dibujan
        if not dibujables or not len(disposicion):
            msg = ("Abre un archivo de telemetría para empezar." if not len(conjunto) else
                   "No hay ninguna sesión visible." if not visibles else
                   "Ninguna sesión visible tiene datos de distancia (hace falta el canal SPEED)." if not dibujables else
                   "Haz doble clic en un canal de «Todos los canales» para mostrarlo.")
            lbl = QtWidgets.QLabel(msg)
            lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            lbl.setStyleSheet(f"color: {estilo.TENUE}; font-size: 15px; padding: 40px; background: white;")
            self._lay_graficas.addWidget(lbl)
            self._cab_resumen.setText("")
            self._resumen.preparar([], None, 1.0)
            self._rango = None
            return
        self._xmax = conjunto.extension_visible(abscisa)
        grupos = disposicion.graficas
        ranuras = max(len(g) for g in grupos) - 1  # Ejes de la derecha que reservan todas, para que queden alineadas
        for i, canales in enumerate(grupos):
            g = GraficaCanales(canales, escalas, i == len(grupos) - 1, self._xmax, abscisa, ranuras)
            g.dibujar_canales(visibles)
            g.cursorMovido.connect(self.cursorMovido.emit)
            g.dobleClic.connect(self.ver_todo)
            g.clicMedir.connect(self.clicMedir.emit)
            g.marcaArrastrada.connect(self.marcaArrastrada.emit)
            g.modo_medir(self._midiendo)
            g.poner_marcas(*self._marcas)
            g.poner_vueltas(self._vueltas)
            if self._graficas:
                g.getPlotItem().setXLink(self._graficas[0].getPlotItem())  # Todas comparten el eje X
            self._graficas.append(g)
            self._lay_graficas.addWidget(g, 1)
        primero = grupos[0][0]
        self._resumen.preparar(dibujables, primero, self._xmax, abscisa)
        ref = dibujables[0]
        self._cab_resumen.setText(f"{ref.nombre}  —  {abscisa.formatear(ref.extension(abscisa))}   ·   resumen de {primero}")
        self._vista.sigXRangeChanged.connect(self._zoom_cambiado)
        if rango is not None and rango[1] > rango[0]:  # Se conserva el zoom que había; si no, se ve todo
            a, b = max(0.0, rango[0]), min(self._xmax, rango[1])
            self._vista.setXRange(a, b if b > a else self._xmax, padding=0)
        else:
            self._vista.setXRange(0, self._xmax, padding=0.01)
        self._zoom_cambiado(self._vista, self._vista.viewRange()[0])

    def poner_sobre_resumen(self, widget: QtWidgets.QWidget) -> None:
        """Coloca un widget entre las gráficas y la tira de resumen (el selector de vueltas)."""
        self.layout().insertWidget(1, widget)

    def capturas(self) -> list[QtGui.QImage]:
        """Una imagen de cada gráfica tal como se ve ahora (con su zoom, marcas y leyenda), para el informe en PDF."""
        return [g.grab().toImage() for g in self._graficas]

    def poner_cursor(self, conjunto: ConjuntoSesiones, x: float, abscisa: Abscisa = TIEMPO) -> None:
        dibujadas = [s for s in conjunto.visibles if abscisa.valores(s) is not None]  # Las que no se dibujan, tampoco salen en la leyenda
        for g in self._graficas:
            g.poner_cursor(x, {c: [(s.gama.tono(i), conjunto.formatear(c, s.valor_en(c, x, abscisa))) for s in dibujadas]
                               for i, c in enumerate(g.canales)})

    def poner_vueltas(self, lineas: list[tuple[float, str]]) -> None:
        """Líneas de cambio de vuelta (posición X, rótulo) en todas las gráficas; se conservan al reconstruirlas."""
        self._vueltas = list(lineas)
        for g in self._graficas:
            g.poner_vueltas(self._vueltas)

    # ----- Medida entre dos puntos -----
    def modo_medir(self, activo: bool) -> None:
        self._midiendo = activo
        for g in self._graficas:
            g.modo_medir(activo)

    def poner_marcas(self, a: float | None, b: float | None) -> None:
        self._marcas = (a, b)
        for g in self._graficas:
            g.poner_marcas(a, b)

    # ----- Zoom -----
    def ver_todo(self) -> None:
        if self._vista:
            self._vista.setXRange(0, self._xmax, padding=0.01)

    def fijar_rango(self, a: float, b: float) -> None:
        """Pone el tramo visible del eje X (recortado a lo que existe)."""
        if self._vista and b > a:
            self._vista.setXRange(max(0.0, a), min(self._xmax, b), padding=0)

    def zoom(self, factor: float) -> None:
        """Acerca (0.5) o aleja (2.0) el eje X visible, centrado en lo que se ve."""
        if self._vista:
            a, b = self._vista.viewRange()[0]
            centro, mitad = (a + b) / 2, (b - a) / 2 * factor
            self._vista.setXRange(centro - mitad, centro + mitad, padding=0)

    def _zoom_cambiado(self, _vista, rango) -> None:
        self._rango = (float(rango[0]), float(rango[1]))
        self._resumen.marcar(*self._rango)
        self.rangoCambiado.emit(*self._rango)

    def _region_cambiada(self, a: float, b: float) -> None:
        if self._vista:
            self._vista.setXRange(a, b, padding=0)


class PestanaHistograma(QtWidgets.QWidget):
    """Pestaña «Histograma»: cómo se reparten los valores de un canal (qué parte del tiempo pasa en cada rango), sesión por sesión."""

    opcionesCambiadas = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self._resultado = None
        self._conjunto: ConjuntoSesiones | None = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        fila = QtWidgets.QHBoxLayout()
        fila.setSpacing(8)
        self._canal = QtWidgets.QComboBox()
        self._canal.setMinimumWidth(200)
        self._intervalos = QtWidgets.QSpinBox()
        self._intervalos.setRange(0, 200)
        self._intervalos.setSpecialValueText("Auto")
        self._intervalos.setValue(0)
        self._modo = QtWidgets.QComboBox()
        for clave, texto in Histograma.MODOS.items():
            self._modo.addItem(texto, clave)
        self._tramo = QtWidgets.QComboBox()
        for clave, texto in (("completa", "Sesión completa"), ("visible", "Tramo visible (zoom)"), ("medida", "Entre las marcas A y B")):
            self._tramo.addItem(texto, clave)
        for texto, w in (("Canal:", self._canal), ("Intervalos:", self._intervalos), ("Mostrar:", self._modo), ("Tramo:", self._tramo)):
            fila.addWidget(QtWidgets.QLabel(texto))
            fila.addWidget(w)
        fila.addStretch(1)
        lay.addLayout(fila)
        self._pie = QtWidgets.QLabel("")
        self._pie.setTextFormat(Qt.TextFormat.RichText)
        self._pie.setMinimumHeight(22)
        lay.addWidget(self._pie)
        self._grafica = GraficaHistograma()
        self._grafica.valorBajoRaton.connect(self._raton)
        lay.addWidget(self._grafica, 1)
        self._tabla = QtWidgets.QTableWidget(0, 8)
        self._tabla.setHorizontalHeaderLabels(["Sesión", "Muestras", "Tiempo", "Media", "Mediana", "Desv. típica", "Mínimo", "Máximo"])
        self._tabla.verticalHeader().setVisible(False)
        self._tabla.verticalHeader().setDefaultSectionSize(22)
        self._tabla.setAlternatingRowColors(True)
        self._tabla.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tabla.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self._tabla.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._tabla.setFixedHeight(estilo.ALTO_ESTADISTICAS)
        cab = self._tabla.horizontalHeader()
        cab.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for c in range(1, 8):
            cab.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self._tabla)
        self._canal.currentIndexChanged.connect(self.opcionesCambiadas.emit)
        self._intervalos.valueChanged.connect(self.opcionesCambiadas.emit)
        self._modo.currentIndexChanged.connect(self.opcionesCambiadas.emit)
        self._tramo.currentIndexChanged.connect(self.opcionesCambiadas.emit)

    def actualizar(self, conjunto: ConjuntoSesiones, mostrados: list[str], abscisa: Abscisa,
                   visible: tuple[float, float] | None, medida: tuple[float, float] | None) -> None:
        self._conjunto = conjunto
        _rellenar_selector(self._canal, conjunto.canales, mostrados[0] if mostrados else None)  # La primera vez, el primero de las gráficas
        self._tabla.setRowCount(0)
        self._resultado = None
        self._grafica.limpiar()
        nombre = self._canal.currentData()
        if nombre is None:
            self._pie.setText("Abre un archivo de telemetría para ver el histograma de un canal.")
            return
        clave = self._tramo.currentData()
        tramo = {"completa": None, "visible": visible, "medida": medida}[clave]
        if clave != "completa" and tramo is None:
            self._pie.setText("Marca dos puntos con «Medir» en la pestaña de gráficas." if clave == "medida" else "No hay tramo visible todavía.")
            return
        res = Histograma.calcular(conjunto.visibles, nombre, tramo, abscisa, self._intervalos.value(), self._modo.currentData())
        if res is None:
            self._pie.setText("Ninguna sesión visible tiene datos de ese canal en ese tramo.")
            return
        self._resultado = res
        self._grafica.dibujar_histograma(res, canal(nombre).etiqueta, Histograma.MODOS[res.modo])
        self._pie.setText("Pasa el ratón sobre el histograma para ver cada intervalo. Raya discontinua = media. Doble clic: ver todo.")
        self._rellenar_tabla(conjunto, nombre, res)

    def _rellenar_tabla(self, conjunto: ConjuntoSesiones, nombre: str, res) -> None:
        self._tabla.setRowCount(len(res.series))
        for fila, s in enumerate(res.series):
            celdas = [s.sesion.nombre, str(s.muestras), f"{s.tiempo:.1f} s", f"{s.media:.2f}", conjunto.formatear(nombre, s.mediana),
                      f"{s.desviacion:.2f}", conjunto.formatear(nombre, s.minimo), conjunto.formatear(nombre, s.maximo)]
            for col, texto in enumerate(celdas):
                item = QtWidgets.QTableWidgetItem(texto)
                item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if col == 0 else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
                if col == 0:
                    item.setForeground(QtGui.QColor(s.sesion.color))
                self._tabla.setItem(fila, col, item)

    def _raton(self, x: float) -> None:
        """Escribe, para el intervalo bajo el ratón, qué valor tiene cada sesión."""
        res = self._resultado
        i = res.intervalo_en(x) if res else None
        if i is None:
            return
        info = canal(res.canal)
        texto = f"<b>{res.canal}</b>  {res.bordes[i]:.4g} – {res.bordes[i + 1]:.4g} {info.unidad}:   "
        formato = {"porcentaje": "{:.2f} %", "tiempo": "{:.2f} s", "muestras": "{:.0f}"}[res.modo]
        texto += "   ".join(f"<span style='color:{s.sesion.color}; font-size:14px;'>■</span> <b>{formato.format(s.alturas[i])}</b>"
                            for s in res.series)
        self._pie.setText(texto)


class PestanaDispersion(QtWidgets.QWidget):
    """Pestaña «Dispersión (XY)»: un canal contra otro, un punto por muestra, con regresión lineal y/o cuadrática de cada sesión."""

    opcionesCambiadas = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        self._resultado = None
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        fila = QtWidgets.QHBoxLayout()
        fila.setSpacing(8)
        self._canal_x, self._canal_y = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        for c in (self._canal_x, self._canal_y):
            c.setMinimumWidth(170)
        intercambiar = QtWidgets.QPushButton("⇄")
        intercambiar.setToolTip("Intercambiar los ejes")
        intercambiar.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        intercambiar.clicked.connect(self._intercambiar)
        self._tramo = QtWidgets.QComboBox()
        for clave, texto in (("completa", "Sesión completa"), ("visible", "Tramo visible (zoom)"), ("medida", "Entre las marcas A y B")):
            self._tramo.addItem(texto, clave)
        self._regresion = QtWidgets.QComboBox()
        for clave, texto in (("ninguna", "Sin regresión"), ("lineal", "Lineal"), ("cuadratica", "Cuadrática"), ("ambas", "Lineal y cuadrática")):
            self._regresion.addItem(texto, clave)
        self._regresion.setCurrentIndex(self._regresion.findData("lineal"))
        for w in (QtWidgets.QLabel("Eje X:"), self._canal_x, intercambiar, QtWidgets.QLabel("Eje Y:"), self._canal_y,
                  QtWidgets.QLabel("Tramo:"), self._tramo, QtWidgets.QLabel("Regresión:"), self._regresion):
            fila.addWidget(w)
        fila.addStretch(1)
        lay.addLayout(fila)
        self._pie = QtWidgets.QLabel("")
        self._pie.setMinimumHeight(22)
        lay.addWidget(self._pie)
        self._grafica = GraficaDispersion()
        self._grafica.puntoBajoRaton.connect(self._raton)
        lay.addWidget(self._grafica, 1)
        self._tabla = QtWidgets.QTableWidget(0, 6)
        self._tabla.setHorizontalHeaderLabels(["Sesión", "Regresión", "Ecuación", "R²", "Error típico", "Puntos"])
        self._tabla.verticalHeader().setVisible(False)
        self._tabla.verticalHeader().setDefaultSectionSize(22)
        self._tabla.setAlternatingRowColors(True)
        self._tabla.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tabla.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self._tabla.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._tabla.setFixedHeight(estilo.ALTO_ESTADISTICAS)
        cab = self._tabla.horizontalHeader()
        cab.setSectionResizeMode(2, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for c in (0, 1, 3, 4, 5):
            cab.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self._tabla)
        for w in (self._canal_x, self._canal_y, self._tramo, self._regresion):
            w.currentIndexChanged.connect(self.opcionesCambiadas.emit)

    def _intercambiar(self) -> None:
        x, y = self._canal_x.currentIndex(), self._canal_y.currentIndex()
        self._canal_y.blockSignals(True)
        self._canal_y.setCurrentIndex(x)
        self._canal_y.blockSignals(False)
        self._canal_x.setCurrentIndex(y)  # Este sí avisa: se actualiza una sola vez

    def actualizar(self, conjunto: ConjuntoSesiones, mostrados: list[str], abscisa: Abscisa,
                   visible: tuple[float, float] | None, medida: tuple[float, float] | None) -> None:
        canales = conjunto.canales
        pref_x = mostrados[0] if mostrados else None
        pref_y = mostrados[1] if len(mostrados) > 1 else next((c for c in canales if c != pref_x), None)  # La primera vez: los dos primeros mostrados
        _rellenar_selector(self._canal_x, canales, pref_x)
        _rellenar_selector(self._canal_y, canales, pref_y)
        self._tabla.setRowCount(0)
        self._resultado = None
        self._grafica.limpiar()
        nx, ny = self._canal_x.currentData(), self._canal_y.currentData()
        if nx is None or ny is None:
            self._pie.setText("Abre un archivo de telemetría para comparar dos canales.")
            return
        clave = self._tramo.currentData()
        tramo = {"completa": None, "visible": visible, "medida": medida}[clave]
        if clave != "completa" and tramo is None:
            self._pie.setText("Marca dos puntos con «Medir» en la pestaña de gráficas." if clave == "medida" else "No hay tramo visible todavía.")
            return
        res = Dispersion.calcular(conjunto.visibles, nx, ny, tramo, abscisa, Dispersion.GRADOS[self._regresion.currentData()])
        if res is None:
            self._pie.setText("Ninguna sesión visible tiene datos de esos dos canales en ese tramo.")
            return
        self._resultado = res
        self._grafica.dibujar_dispersion(res, canal(nx).etiqueta, canal(ny).etiqueta)
        aviso = "  (se dibujan solo algunos puntos; la regresión usa todos)" if GraficaDispersion.hay_submuestreo(res) else ""
        self._pie.setText("Pasa el ratón sobre la gráfica para ver sus coordenadas. Doble clic: ver todo." + aviso)
        self._rellenar_tabla(res)

    def _rellenar_tabla(self, res) -> None:
        filas = []
        for serie in res.series:
            if not serie.ajustes:
                filas.append((serie, None))
            filas += [(serie, a) for a in serie.ajustes]
        self._tabla.setRowCount(len(filas))
        for i, (serie, a) in enumerate(filas):
            r2 = "—" if a is None or a.r2 != a.r2 else f"{a.r2:.4f}"
            celdas = [serie.sesion.nombre, a.nombre if a else "—", a.ecuacion(res.canal_x, res.canal_y) if a else "",
                      r2, f"{a.rmse:.4g} {canal(res.canal_y).unidad}".strip() if a else "—", str(len(serie.x))]
            for col, texto in enumerate(celdas):
                item = QtWidgets.QTableWidgetItem(texto)
                item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if col < 3 else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
                if col == 0:
                    item.setForeground(QtGui.QColor(serie.sesion.color))
                self._tabla.setItem(i, col, item)

    def _raton(self, x: float, y: float) -> None:
        res = self._resultado
        if res:
            self._pie.setText(f"<b>{res.canal_x}</b> = {x:.4g} {canal(res.canal_x).unidad}      <b>{res.canal_y}</b> = {y:.4g} {canal(res.canal_y).unidad}")


class PestanaInforme(QtWidgets.QWidget):
    """Pestaña «Informe de canales»: mínimo, máximo y media de cada canal de una sesión."""

    opcionesCambiadas = QtCore.pyqtSignal()

    def __init__(self):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(QtWidgets.QLabel("Sesión:"))
        self._combo = QtWidgets.QComboBox()
        self._combo.setMinimumWidth(260)
        self._combo.currentIndexChanged.connect(self.opcionesCambiadas.emit)
        fila.addWidget(self._combo)
        self._solo_mostrados = QtWidgets.QCheckBox("Solo canales mostrados")
        self._solo_tramo = QtWidgets.QCheckBox("Solo el tramo visible (zoom)")
        for chk in (self._solo_mostrados, self._solo_tramo):
            chk.toggled.connect(self.opcionesCambiadas.emit)
            fila.addWidget(chk)
        fila.addStretch(1)
        lay.addLayout(fila)
        self._tabla = QtWidgets.QTableWidget(0, 5)
        self._tabla.setHorizontalHeaderLabels(["Canal", "Unidad", "Mínimo", "Máximo", "Media"])
        self._tabla.verticalHeader().setVisible(False)
        self._tabla.setAlternatingRowColors(True)
        self._tabla.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tabla.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        cab = self._tabla.horizontalHeader()
        cab.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        for c in range(1, 5):
            cab.setSectionResizeMode(c, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        lay.addWidget(self._tabla, 1)

    def poner_sesiones(self, nombres: list[str]) -> None:
        actual = self._combo.currentIndex()
        self._combo.blockSignals(True)
        self._combo.clear()
        self._combo.addItems(nombres)
        if 0 <= actual < len(nombres):
            self._combo.setCurrentIndex(actual)
        self._combo.blockSignals(False)

    def actualizar(self, conjunto: ConjuntoSesiones, mostrados: list[str], rango: tuple[float, float] | None,
                   abscisa: Abscisa = TIEMPO) -> None:
        self._tabla.setRowCount(0)
        i = self._combo.currentIndex()
        if not 0 <= i < len(conjunto):
            return
        ses = conjunto[i]
        canales = [c for c in conjunto.canales if c in mostrados or not self._solo_mostrados.isChecked()]
        tramo = rango if self._solo_tramo.isChecked() else None
        self._tabla.setRowCount(len(canales))
        for fila, c in enumerate(canales):
            est = ses.estadisticas(c, tramo, abscisa)
            celdas = [c, canal(c).unidad]
            celdas += ([conjunto.formatear(c, est[0]), conjunto.formatear(c, est[1]), f"{est[2]:.2f}"] if est else ["—"] * 3)
            for col, texto in enumerate(celdas):
                item = QtWidgets.QTableWidgetItem(texto)
                item.setTextAlignment((Qt.AlignmentFlag.AlignLeft if col < 2 else Qt.AlignmentFlag.AlignRight) | Qt.AlignmentFlag.AlignVCenter)
                self._tabla.setItem(fila, col, item)
