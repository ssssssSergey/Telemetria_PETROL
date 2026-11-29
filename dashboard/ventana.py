"""Ventana del dashboard: cabecera de estado, instrumentos y panel de grabación."""
from __future__ import annotations

import math
import time
from collections import deque
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from comun.estilo import ALTO_LOGO, cargar_logo, icono_ventana
from comun.rutas import carpeta_grabaciones
from . import config as C
from . import estilo
from .dibujo import PanelTitulo
from .fuente_mqtt import FuenteMQTT
from .grabador import GrabadorCSV, marca_tiempo
from .instrumentos import AvisoConexion, Cabecera, Casilla, Cuentarrevoluciones, Instrumento, LucesCambio


class BarraGrabacion(PanelTitulo):
    """Carpeta, nombre, botones GRABAR/PARAR y «Guardar datos…», y su estado. Guarda también las filas en memoria.
    Los mensajes (grabación guardada, errores...) no se escriben aquí: salen por mensajeCambiado y la ventana los pone en la barra inferior."""

    grabacionCambiada = QtCore.pyqtSignal(bool)
    mensajeCambiado = QtCore.pyqtSignal(str, bool, str)  # (texto, es error, detalle para el texto emergente)

    def __init__(self):
        super().__init__("Grabación", (12, 10, 12, 10))
        self._grabador = GrabadorCSV()
        self._memoria: deque[dict] = deque(maxlen=C.MAX_FILAS_MEMORIA)
        self._carpeta = carpeta_grabaciones()
        self._pendiente = False  # Hay filas escritas sin volcar a disco
        lay = self.cuerpo
        lay.setSpacing(8)
        rejilla = QtWidgets.QGridLayout()
        rejilla.setHorizontalSpacing(10)
        rejilla.setVerticalSpacing(8)
        rejilla.setColumnStretch(1, 1)
        rejilla.addWidget(QtWidgets.QLabel("Carpeta:"), 0, 0, Qt.AlignmentFlag.AlignRight)
        self._campo_carpeta = QtWidgets.QLineEdit(str(self._carpeta))
        self._campo_carpeta.setReadOnly(True)
        self._campo_carpeta.setToolTip("Carpeta donde se guardan las grabaciones")
        rejilla.addWidget(self._campo_carpeta, 0, 1)
        self._b_carpeta = QtWidgets.QPushButton("Examinar…")
        self._b_carpeta.setMinimumWidth(110)
        rejilla.addWidget(self._b_carpeta, 0, 2)
        rejilla.addWidget(QtWidgets.QLabel("Nombre:"), 1, 0, Qt.AlignmentFlag.AlignRight)
        self._campo_nombre = QtWidgets.QLineEdit()
        self._campo_nombre.setMaxLength(100)
        self._campo_nombre.setValidator(QtGui.QRegularExpressionValidator(
            QtCore.QRegularExpression(r'[^\\/:*?"<>|]*')))  # No deja escribir lo que Windows prohíbe en nombres
        self._campo_nombre.setPlaceholderText(f"Automático: fecha y hora al pulsar GRABAR (p. ej. {marca_tiempo()})")
        self._campo_nombre.setToolTip("Nombre del archivo CSV (sin extensión). Vacío = fecha y hora de cuando pulses GRABAR")
        rejilla.addWidget(self._campo_nombre, 1, 1)
        rejilla.addWidget(QtWidgets.QLabel(".csv"), 1, 2)
        self._b_grabar = QtWidgets.QPushButton("●  GRABAR")
        self._b_grabar.setObjectName("grabar")
        self._b_grabar.setCheckable(True)
        self._b_grabar.setMinimumWidth(150)
        self._b_guardar = QtWidgets.QPushButton("Guardar datos…")
        self._b_guardar.setMinimumWidth(150)
        self._b_guardar.setToolTip("Guarda en un CSV todo lo recibido desde que se abrió el programa (esté o no grabando)")
        for col, b in ((3, self._b_grabar), (4, self._b_guardar)):
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)  # Que la barra espaciadora no lo pulse sin querer
            b.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Expanding)
            rejilla.addWidget(b, 0, col, 2, 1)
        lay.addLayout(rejilla)
        self._lbl_info = QtWidgets.QLabel("Sin grabar")
        lay.addWidget(self._lbl_info)
        self._b_carpeta.clicked.connect(self._elegir_carpeta)
        self._b_grabar.clicked.connect(self._alternar)
        self._b_guardar.clicked.connect(self._guardar_memoria)

    @property
    def grabando(self) -> bool:
        return self._grabador.activo

    def pulsar_grabar(self) -> None:
        self._b_grabar.click()

    # ----- Datos -----
    def registrar(self, fila: dict) -> None:
        """Guarda la fila en memoria y, si se está grabando, en el CSV."""
        self._memoria.append(fila)
        if self.grabando:
            try:
                self._grabador.escribir(fila)
                self._pendiente = True
            except (OSError, ValueError) as e:  # Disco lleno, memoria USB quitada...
                self._parar(f"Error al grabar, grabación detenida: {e}")

    def refrescar(self) -> None:
        """En cada refresco: vuelca a disco lo escrito, actualiza el texto de estado y hace latir el botón."""
        if self._pendiente:
            self._grabador.volcar()
            self._pendiente = False
        if self.grabando:
            txt, css = f"●  Grabando en {self._grabador.ruta.name}  ·  {self._grabador.filas} filas", f"color: {estilo.ROJO}; font-weight: 700;"
        else:
            txt, css = "Sin grabar", f"color: {estilo.TENUE};"
        txt += f"   |   {len(self._memoria)} filas en memoria"
        if txt != self._lbl_info.text():
            self._lbl_info.setText(txt)
            self._lbl_info.setStyleSheet(css)

    def cerrar(self) -> None:
        self._grabador.parar()

    def mensaje(self, texto: str, error: bool = False, detalle: str | None = None) -> None:
        self.mensajeCambiado.emit(texto, error, detalle or texto)  # El detalle sale al pasar el ratón (p. ej. la ruta completa)

    # ----- Botones -----
    def _alternar(self, activo: bool) -> None:
        if not activo:
            self._parar()
            return
        try:
            ruta = self._grabador.iniciar(self._carpeta, self._campo_nombre.text())
        except OSError as e:
            self._b_grabar.setChecked(False)
            self.mensaje(f"No se puede usar la carpeta: {e}", True)
            return
        self._actualizar_botones()
        self.mensaje("Grabación iniciada", detalle=str(ruta))

    def _parar(self, error: str | None = None) -> None:
        ruta = self._grabador.ruta
        filas = self._grabador.parar()
        self._b_grabar.setChecked(False)
        self._actualizar_botones()
        if error:
            self.mensaje(error, True)
        elif filas == 0:
            self.mensaje("Grabación detenida: no llegó ningún dato, no se creó archivo")
        else:
            self.mensaje(f"Grabación guardada: {ruta.name} ({filas} filas)", detalle=str(ruta))

    def _actualizar_botones(self) -> None:
        g = self.grabando
        self._b_grabar.setText("■  PARAR" if g else "●  GRABAR")
        self._b_carpeta.setEnabled(not g)  # Ni carpeta ni nombre se cambian a mitad de grabación
        self._campo_nombre.setEnabled(not g)
        self.grabacionCambiada.emit(g)

    def _elegir_carpeta(self) -> None:
        nueva = QtWidgets.QFileDialog.getExistingDirectory(self, "Elegir carpeta de grabaciones", str(self._carpeta))
        if nueva:
            self._carpeta = Path(nueva)
            self._campo_carpeta.setText(str(self._carpeta))
            self.mensaje("Carpeta cambiada", detalle=str(self._carpeta))

    def _guardar_memoria(self) -> None:
        if not self._memoria:
            self.mensaje("Todavía no hay datos que guardar", True)
            return
        sugerido = self._carpeta / f"datos_{marca_tiempo()}.csv"
        destino, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar datos recogidos", str(sugerido), "Archivos CSV (*.csv)")
        if not destino:
            return
        destino = Path(destino if destino.lower().endswith(".csv") else destino + ".csv")
        filas = list(self._memoria)
        try:
            GrabadorCSV.guardar(destino, filas)
        except OSError as e:  # Archivo abierto en Excel, sin permisos...
            self.mensaje(f"Error al guardar: {e}", True)
            return
        self.mensaje(f"Guardado: {destino.name} ({len(filas)} filas)", detalle=str(destino))


class VentanaDashboard(QtWidgets.QMainWindow):
    """Ventana principal, con el mismo aspecto que la del analizador: cabecera, paneles con barra de título y barra de estado.
    Reparte los datos recibidos a los instrumentos."""

    def __init__(self, fuente_datos: FuenteMQTT):
        super().__init__()
        self._fuente = fuente_datos
        self._ultima_rx: float | None = None
        self._estado: str | None = None
        self._error = None
        self._hubo_fallo = False
        logo = cargar_logo(ALTO_LOGO)
        self.setWindowTitle(f"{estilo.NOMBRE_EQUIPO} - {estilo.SUBTITULO}")
        self.setWindowIcon(icono_ventana(logo))
        self.resize(1320, 900)
        self.setStyleSheet(estilo.HOJA)
        self._construir(logo)
        self._instrumentos: dict[str, Instrumento] = {C.VAR_RPM: self._taco, C.VAR_MARCHA: self._taco}
        fuente_datos.datoRecibido.connect(self._al_recibir, Qt.ConnectionType.QueuedConnection)
        fuente_datos.estadoConexion.connect(self._al_cambiar_conexion, Qt.ConnectionType.QueuedConnection)
        self._barra.grabacionCambiada.connect(self._cabecera.poner_grabando)
        self._barra.mensajeCambiado.connect(self._poner_mensaje)
        self._poner_mensaje(f"Escuchando {C.BROKER}:{C.PUERTO}  ·  topic {C.TOPIC}", False, "Servidor MQTT al que se conecta (se cambia en dashboard/config.py)")
        QtGui.QShortcut(QtGui.QKeySequence("F11"), self).activated.connect(
            lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())
        self._temporizador = QtCore.QTimer(self)
        self._temporizador.timeout.connect(self._refrescar)
        self._temporizador.start(C.REFRESCO_MS)

    def _construir(self, logo) -> None:
        self._cabecera = Cabecera(logo)
        self._aviso = AvisoConexion()
        self._taco = Cuentarrevoluciones()
        self._luces = LucesCambio()
        self._barra = BarraGrabacion()
        centro = QtWidgets.QWidget()
        centro.setObjectName("fondo")
        raiz = QtWidgets.QVBoxLayout(centro)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(self._cabecera)
        cont = QtWidgets.QVBoxLayout()
        cont.setContentsMargins(10, 10, 10, 8)
        cont.setSpacing(8)
        cont.addWidget(self._aviso)
        cont.addLayout(self._zona_central(), 1)
        cont.addWidget(self._barra)
        raiz.addLayout(cont, 1)
        self.setCentralWidget(centro)
        self._msg = QtWidgets.QLabel()  # Mensajes en la barra inferior, como en el analizador
        self._msg.setContentsMargins(6, 0, 0, 0)
        self.statusBar().addWidget(self._msg, 1)

    def _zona_central(self) -> QtWidgets.QHBoxLayout:
        """A la izquierda el reloj con sus luces de cambio; a la derecha las variables que van llegando."""
        reloj = PanelTitulo("Revoluciones y marcha", (10, 8, 10, 8))
        barra_luces = QtWidgets.QFrame()  # Misma franja clara que las barras de herramientas del analizador
        barra_luces.setObjectName("barra")
        lay = QtWidgets.QVBoxLayout(barra_luces)
        lay.setContentsMargins(8, 6, 8, 6)
        lay.addWidget(self._luces)
        reloj.cuerpo.addWidget(barra_luces)
        reloj.cuerpo.addWidget(self._taco, 1)
        self._panel_variables = PanelTitulo("Variables recibidas", (0, 0, 0, 0))
        self._panel_variables.cuerpo.addWidget(self._zona_casillas(), 1)
        centro = QtWidgets.QHBoxLayout()
        centro.setSpacing(8)
        centro.addWidget(reloj, 5)
        centro.addWidget(self._panel_variables, 6)
        return centro

    def _zona_casillas(self) -> QtWidgets.QScrollArea:
        scroll = QtWidgets.QScrollArea()
        scroll.setObjectName("lista")
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        contenedor = QtWidgets.QWidget()
        contenedor.setObjectName("contenedor")
        caja = QtWidgets.QVBoxLayout(contenedor)
        caja.setContentsMargins(10, 10, 10, 10)
        self._espera = QtWidgets.QLabel("Esperando datos del servidor MQTT…")
        self._espera.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._espera.setStyleSheet(f"color: {estilo.TENUE}; font-size: 13px; padding: 30px;")
        caja.addWidget(self._espera)
        self._cuadricula = QtWidgets.QGridLayout()
        self._cuadricula.setSpacing(10)
        for c in range(C.COLUMNAS_CASILLAS):
            self._cuadricula.setColumnStretch(c, 1)
        caja.addLayout(self._cuadricula)
        caja.addStretch(1)
        scroll.setWidget(contenedor)
        return scroll

    def iniciar(self) -> None:
        self.show()
        if C.GRABAR_AL_INICIAR:
            self._barra.pulsar_grabar()

    def cerrar(self) -> None:
        """Al salir: oculta la ventana ya (desconectar puede tardar sin internet), para MQTT y cierra el CSV."""
        self._temporizador.stop()
        self.hide()
        self._fuente.detener()
        QtCore.QCoreApplication.sendPostedEvents()  # Procesa los mensajes que quedaran en camino
        self._barra.cerrar()
        print("\nGrabación finalizada.")

    # ----- Mensajes -----
    def _poner_mensaje(self, texto: str, error: bool, detalle: str) -> None:
        self._msg.setText(texto)
        self._msg.setToolTip(detalle)
        self._msg.setStyleSheet(f"color: {estilo.ROJO_CLARO}; font-weight: 600;" if error else "")  # Normal: blanco, de la hoja común

    # ----- Datos -----
    def _al_recibir(self, t: float, fila: dict) -> None:
        self._ultima_rx = time.monotonic()
        self._barra.registrar(fila)
        for k, v in fila.items():
            if k == "t_rx" or isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
                continue  # Ignora la hora, textos, booleanos y NaN/inf
            instrumento = self._instrumentos.get(k) or self._crear_casilla(k)
            instrumento.recibir(k, t, v)

    def _crear_casilla(self, clave: str) -> Casilla:
        fila, col = divmod(len(self._instrumentos) - 2, C.COLUMNAS_CASILLAS)  # -2: RPM y marcha van al reloj
        casilla = Casilla(clave)
        self._cuadricula.addWidget(casilla, fila, col)
        self._instrumentos[clave] = casilla
        self._espera.setVisible(False)
        self._panel_variables.barra.poner_texto(f"Variables recibidas:  {len(self._instrumentos) - 2}")
        return casilla

    def _al_cambiar_conexion(self, error) -> None:
        self._error = error
        if error is None:
            if self._hubo_fallo:
                self._barra.mensaje("Conexión con el servidor MQTT recuperada")
        else:
            self._hubo_fallo = True
        self._aviso.mostrar(error)

    def _refrescar(self) -> None:
        self._taco.animar()
        self._luces.set_rpm(self._taco.rpm_visibles)
        self._barra.refrescar()
        if self._error is not None:
            estado = "conexion"
        elif self._ultima_rx is not None and time.monotonic() - self._ultima_rx < 2.0:
            estado = "vivo"
        else:
            estado = "sin_datos"
        if estado != self._estado:
            self._estado = estado
            self._cabecera.poner_estado(estado)
