"""Ventana del dashboard: cabecera de estado, instrumentos y barra de grabación."""
from __future__ import annotations

import math
import time
from collections import deque
from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from comun.rutas import carpeta_grabaciones
from . import config as C
from .fuente_mqtt import FuenteMQTT
from .grabador import GrabadorCSV, marca_tiempo
from .instrumentos import AvisoConexion, Casilla, Cuentarrevoluciones, Indicador, Instrumento, LineaNeon, LucesCambio, TituloGlitch
from .neon import BotonNeon, CapaCRT, PanelNeon, Pintable, color, etiqueta, fuente

ESTADOS = {"conexion": ("[ ●  SIN CONEXIÓN ]", C.ROJO, True),
           "vivo": ("[ ●  EN VIVO ]", C.CIAN, True),
           "sin_datos": ("[ ●  SIN DATOS ]", C.TENUE, False)}


class BarraGrabacion(PanelNeon):
    """Carpeta, nombre, botones GRABAR/PARAR y «Guardar datos…», y su estado. Guarda también las filas en memoria."""

    grabacionCambiada = QtCore.pyqtSignal(bool)

    def __init__(self):
        super().__init__(C.ACENTO, 18)
        self._grabador = GrabadorCSV()
        self._memoria: deque[dict] = deque(maxlen=C.MAX_FILAS_MEMORIA)
        self._carpeta = carpeta_grabaciones()
        self._pendiente = False  # Hay filas escritas sin volcar a disco
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(20, 12, 20, 12)
        lay.setSpacing(8)
        rejilla = QtWidgets.QGridLayout()
        rejilla.setHorizontalSpacing(10)
        rejilla.setVerticalSpacing(8)
        rejilla.setColumnStretch(1, 1)
        rejilla.addWidget(etiqueta("CARPETA", 12, C.CIAN, True, 1.5, True), 0, 0)
        self._campo_carpeta = QtWidgets.QLineEdit(str(self._carpeta))
        self._campo_carpeta.setReadOnly(True)
        self._campo_carpeta.setFont(fuente(13, False, True))
        self._campo_carpeta.setToolTip("Carpeta donde se guardan las grabaciones")
        rejilla.addWidget(self._campo_carpeta, 0, 1)
        self._b_carpeta = BotonNeon("Examinar…")
        self._b_carpeta.setMinimumWidth(130)
        rejilla.addWidget(self._b_carpeta, 0, 2)
        rejilla.addWidget(etiqueta("NOMBRE", 12, C.CIAN, True, 1.5, True), 1, 0)
        self._campo_nombre = QtWidgets.QLineEdit()
        self._campo_nombre.setFont(fuente(13, False, True))
        self._campo_nombre.setMaxLength(100)
        self._campo_nombre.setValidator(QtGui.QRegularExpressionValidator(
            QtCore.QRegularExpression(r'[^\\/:*?"<>|]*')))  # No deja escribir lo que Windows prohíbe en nombres
        self._campo_nombre.setPlaceholderText(f"Automático: fecha y hora al pulsar GRABAR (p. ej. {marca_tiempo()})")
        self._campo_nombre.setToolTip("Nombre del archivo CSV (sin extensión). Vacío = fecha y hora de cuando pulses GRABAR")
        rejilla.addWidget(self._campo_nombre, 1, 1)
        rejilla.addWidget(etiqueta(".csv", 14, C.CIAN, True, 0.0, True), 1, 2)
        self._b_grabar = BotonNeon("●  GRABAR", C.ACENTO, peligro=True)
        self._b_grabar.setCheckable(True)
        self._b_grabar.setMinimumWidth(150)
        self._b_guardar = BotonNeon("Guardar datos…")
        self._b_guardar.setMinimumWidth(175)
        for col, b in ((3, self._b_grabar), (4, self._b_guardar)):
            b.setSizePolicy(QtWidgets.QSizePolicy.Policy.Preferred, QtWidgets.QSizePolicy.Policy.Expanding)
            rejilla.addWidget(b, 0, col, 2, 1)
        lay.addLayout(rejilla)
        info = QtWidgets.QHBoxLayout()
        self._lbl_info = etiqueta("Sin grabar", 13, C.TENUE, True, 0.0, True)
        info.addWidget(self._lbl_info)
        self._lbl_msg = etiqueta("", 13, C.CIAN, False, 0.0, True)
        self._lbl_msg.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self._lbl_msg.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored, QtWidgets.QSizePolicy.Policy.Preferred)
        info.addWidget(self._lbl_msg, 1)
        lay.addLayout(info)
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
            txt, col = f"●  Grabando en {self._grabador.ruta.name}  ·  {self._grabador.filas} filas", C.ROJO
            self._b_grabar.update()
        else:
            txt, col = "Sin grabar", C.TENUE
        txt += f"   |   {len(self._memoria)} filas en memoria"
        if txt != self._lbl_info.text():
            self._lbl_info.setText(txt)
            self._lbl_info.setStyleSheet(f"color: {col}; background: transparent;")

    def cerrar(self) -> None:
        self._grabador.parar()

    def mensaje(self, texto: str, error: bool = False, detalle: str | None = None) -> None:
        self._lbl_msg.setText(texto)
        self._lbl_msg.setToolTip(detalle or texto)  # Al pasar el ratón se ve completo (p. ej. la ruta)
        self._lbl_msg.setStyleSheet(f"color: {C.ROJO if error else C.CIAN}; background: transparent;")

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


class VentanaDashboard(Pintable, QtWidgets.QWidget):
    """Ventana principal: pinta el fondo (degradado, rejilla, esquinas HUD) y reparte los datos a los instrumentos."""

    SUAVIZADO = False

    def __init__(self, fuente_datos: FuenteMQTT):
        super().__init__()
        self._fuente = fuente_datos
        self._ultima_rx: float | None = None
        self._estado: str | None = None
        self._error = None
        self._hubo_fallo = False
        self.setWindowTitle("UPM Motostudent Petrol - Telemetría")
        self.resize(1320, 900)
        self.setStyleSheet(C.HOJA)
        self._construir()
        self._capa = CapaCRT(self) if C.EFECTO_CRT else None
        self._instrumentos: dict[str, Instrumento] = {C.VAR_RPM: self._taco, C.VAR_MARCHA: self._taco}
        fuente_datos.datoRecibido.connect(self._al_recibir, Qt.ConnectionType.QueuedConnection)
        fuente_datos.estadoConexion.connect(self._al_cambiar_conexion, Qt.ConnectionType.QueuedConnection)
        self._barra.grabacionCambiada.connect(self._rec.setVisible)
        QtGui.QShortcut(QtGui.QKeySequence("F11"), self).activated.connect(
            lambda: self.showNormal() if self.isFullScreen() else self.showFullScreen())
        self._temporizador = QtCore.QTimer(self)
        self._temporizador.timeout.connect(self._refrescar)
        self._temporizador.start(C.REFRESCO_MS)

    def _construir(self) -> None:
        principal = QtWidgets.QVBoxLayout(self)
        principal.setContentsMargins(22, 16, 22, 18)
        principal.setSpacing(10)
        cabecera = QtWidgets.QHBoxLayout()
        cabecera.addWidget(TituloGlitch("UPM MOTOSTUDENT PETROL", "// TELEMETRÍA EN VIVO"))
        cabecera.addStretch(1)
        self._rec = Indicador("[ ●  REC ]", C.ROJO)
        self._rec.setVisible(False)
        cabecera.addWidget(self._rec)
        cabecera.addSpacing(18)
        self._lbl_estado = Indicador(*ESTADOS["sin_datos"])
        cabecera.addWidget(self._lbl_estado)
        principal.addLayout(cabecera)
        principal.addWidget(LineaNeon())
        self._aviso = AvisoConexion()
        principal.addWidget(self._aviso)
        self._luces = LucesCambio()
        principal.addWidget(self._luces)
        centro = QtWidgets.QHBoxLayout()
        centro.setSpacing(16)
        self._taco = Cuentarrevoluciones()
        centro.addWidget(self._taco, 5)
        centro.addWidget(self._zona_casillas(), 6)
        principal.addLayout(centro, 1)
        self._barra = BarraGrabacion()
        principal.addWidget(self._barra)

    def _zona_casillas(self) -> QtWidgets.QScrollArea:
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)  # Se ve el fondo de la ventana a través
        contenedor = QtWidgets.QWidget()
        contenedor.setObjectName("contenedor")
        caja = QtWidgets.QVBoxLayout(contenedor)
        caja.setContentsMargins(0, 0, 8, 0)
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
            self._lbl_estado.poner(*ESTADOS[estado])

    # ----- Dibujo -----
    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if self._capa is not None:
            self._capa.setGeometry(self.rect())
            self._capa.raise_()

    def pintar(self, p, w, h):
        fondo = QtGui.QLinearGradient(0, 0, 0, h)
        fondo.setColorAt(0, QtGui.QColor("#0d0522"))
        fondo.setColorAt(1, QtGui.QColor(C.FONDO))
        p.fillRect(self.rect(), QtGui.QBrush(fondo))
        p.setPen(QtGui.QPen(color(C.ACENTO, 16), 1))  # Rejilla tenue
        for x in range(0, w, 44):
            p.drawLine(x, 0, x, h)
        for y in range(0, h, 44):
            p.drawLine(0, y, w, y)
        p.setPen(QtGui.QPen(color(C.CIAN, 170), 2))  # Esquinas de visor (HUD)
        m, L = 6, 26
        for x0, y0, sx, sy in ((m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
            p.drawLine(x0, y0, x0 + sx * L, y0)
            p.drawLine(x0, y0, x0, y0 + sy * L)
