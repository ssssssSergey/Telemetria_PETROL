"""Selector de vueltas de la pestaña «Tiempo / Distancia» (como la tira de vueltas de RaceStudio3, bajo las gráficas).

Una fila por sesión visible con vueltas; cada vuelta es una casilla de anchura proporcional a lo que dura, con su número y su
tiempo. Clic = marcar o desmarcar la vuelta para compararla; doble clic = solo esa vuelta; clic derecho = sus colores.
Solo muestra y avisa con señales: quien cambia la selección es la ventana (los mismos métodos que la pestaña «Circuito»).
"""
from __future__ import annotations

from PyQt6 import QtCore, QtGui, QtWidgets
from PyQt6.QtCore import Qt

from comun.estilo import barra_titulo
from . import estilo
from .sesion import ConjuntoSesiones, formato_tiempo
from .widgets import menu_gamas

ALTO_FILA = 26
ANCHO_NOMBRE = 120      # Columna con el nombre de la sesión (si hay varias)
ANCHO_CON_TIEMPO = 78   # Por debajo de este ancho, la casilla solo lleva el número de vuelta
COLOR_NO_VALIDA = "#9E9E9E"


class TiraVueltas(QtWidgets.QWidget):
    """Las casillas de las vueltas, dibujadas a mano (caben muchas vueltas en poco sitio)."""

    vueltaAlternada = QtCore.pyqtSignal(object, int)
    vueltaSola = QtCore.pyqtSignal(object, int)
    gamaVuelta = QtCore.pyqtSignal(object, int, object)

    def __init__(self):
        super().__init__()
        self._conjunto: ConjuntoSesiones | None = None
        self._sesiones: list = []
        self._casillas: list[tuple[QtCore.QRectF, object, object]] = []  # (rectángulo, sesión, DatosVuelta)
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def actualizar(self, conjunto: ConjuntoSesiones, sesiones: list) -> None:
        self._conjunto, self._sesiones = conjunto, sesiones
        self.setFixedHeight(max(1, len(sesiones)) * ALTO_FILA + 4)
        self.update()

    # ----- Dibujo -----
    def paintEvent(self, _ev):
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing)
        self._casillas = []
        varias = len(self._sesiones) > 1
        x0 = ANCHO_NOMBRE if varias else 0
        ancho = max(1.0, self.width() - x0 - 2)
        for fila, ses in enumerate(self._sesiones):
            y = 2 + fila * ALTO_FILA
            if varias:
                p.fillRect(QtCore.QRectF(4, y + 8, 10, 10), QtGui.QColor(ses.color))
                p.setPen(QtGui.QColor(estilo.TEXTO))
                p.drawText(QtCore.QRectF(18, y, ANCHO_NOMBRE - 22, ALTO_FILA - 2), Qt.AlignmentFlag.AlignVCenter,
                           p.fontMetrics().elidedText(ses.nombre, Qt.TextElideMode.ElideRight, ANCHO_NOMBRE - 24))
            a = ses.analisis_vueltas
            if not a.filas:
                continue
            inicio, fin = a.filas[0].vuelta.inicio, a.filas[-1].vuelta.fin
            escala = ancho / max(1e-9, fin - inicio)
            for datos in a.filas:
                v = datos.vuelta
                r = QtCore.QRectF(x0 + (v.inicio - inicio) * escala + 1, y, max(6.0, (v.fin - v.inicio) * escala - 2), ALTO_FILA - 3)
                self._pintar_casilla(p, r, ses, a, datos)
                self._casillas.append((r, ses, datos))
        p.end()

    def _pintar_casilla(self, p: QtGui.QPainter, r: QtCore.QRectF, ses, a, datos) -> None:
        gama = self._conjunto.seleccion.gama(ses, datos.numero) if self._conjunto else None
        mejor = a.mejor is not None and datos is a.mejor
        if gama is not None:                       # Elegida: con el color de su gama
            fondo, texto, borde = QtGui.QColor(gama.base), QtGui.QColor("white"), QtGui.QColor(gama.base).darker(130)
        else:
            fondo = QtGui.QColor(estilo.RESALTE if mejor else "white")
            texto = QtGui.QColor(estilo.TEXTO if datos.valida else COLOR_NO_VALIDA)
            borde = QtGui.QColor(estilo.BORDE)
        p.setPen(QtGui.QPen(borde, 1))
        p.setBrush(fondo)
        p.drawRoundedRect(r, 3, 3)
        f = p.font()
        f.setBold(gama is not None or mejor)
        p.setFont(f)
        p.setPen(texto)
        numero = f"{'★ ' if mejor else ''}{datos.numero}"
        rotulo = f"{numero}   {formato_tiempo(datos.tiempo)}" if r.width() >= ANCHO_CON_TIEMPO else numero
        if p.fontMetrics().horizontalAdvance(rotulo) > r.width() - 2:
            rotulo = str(datos.numero) if p.fontMetrics().horizontalAdvance(str(datos.numero)) <= r.width() - 2 else ""
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, rotulo)

    # ----- Ratón -----
    def _en(self, pos: QtCore.QPointF):
        return next(((s, d) for r, s, d in self._casillas if r.contains(pos)), (None, None))

    def mousePressEvent(self, ev):
        ses, datos = self._en(ev.position())
        if ses is None:
            return
        if ev.button() == Qt.MouseButton.LeftButton:
            QtCore.QTimer.singleShot(0, lambda: self.vueltaAlternada.emit(ses, datos.numero))
        elif ev.button() == Qt.MouseButton.RightButton:
            self._menu(ses, datos.numero, ev.globalPosition().toPoint())

    def mouseDoubleClickEvent(self, ev):
        ses, datos = self._en(ev.position())
        if ses is not None and ev.button() == Qt.MouseButton.LeftButton:
            QtCore.QTimer.singleShot(0, lambda: self.vueltaSola.emit(ses, datos.numero))

    def mouseMoveEvent(self, ev):
        ses, datos = self._en(ev.position())
        if ses is None:
            QtWidgets.QToolTip.hideText()
            return
        a = ses.analisis_vueltas
        lineas = [f"{ses.nombre} · vuelta {datos.numero}:  {formato_tiempo(datos.tiempo)}"]
        dif = a.diferencia(datos)
        if a.mejor is not None and datos is a.mejor:
            lineas.append("Mejor vuelta")
        elif dif is not None:
            lineas.append(f"+{dif:.3f} s respecto a la mejor")
        if not datos.valida:
            lineas.append(f"No cuenta para la mejor vuelta: {datos.motivo}")
        if datos.vel_max is not None:
            lineas.append(f"Velocidad máxima {datos.vel_max:.0f} km/h · media {datos.vel_media:.0f} km/h")
        gama = self._conjunto.seleccion.gama(ses, datos.numero) if self._conjunto else None
        if gama is not None:
            lineas.append(f"Colores: {gama.nombre}")
        lineas.append("Clic: comparar / quitar  ·  Doble clic: solo esta  ·  Clic derecho: colores")
        QtWidgets.QToolTip.showText(ev.globalPosition().toPoint(), "\n".join(lineas), self)

    def _menu(self, ses, numero: int, donde: QtCore.QPoint) -> None:
        gama = self._conjunto.seleccion.gama(ses, numero) if self._conjunto else None
        if gama is None:
            menu = QtWidgets.QMenu(self)
            menu.addAction("Marca la vuelta (clic) para compararla y elegir sus colores").setEnabled(False)
            menu.exec(donde)
            return
        menu_gamas(self, gama, lambda g: QtCore.QTimer.singleShot(0, lambda: self.gamaVuelta.emit(ses, numero, g))).exec(donde)


class BarraVueltas(QtWidgets.QWidget):
    """Título con los botones «Mejor», «Todas las válidas» y «Ninguna», y la tira de vueltas. Se oculta si ninguna sesión visible tiene vueltas."""

    seleccionPedida = QtCore.pyqtSignal(str)  # «mejor», «validas» o «ninguna»

    def __init__(self):
        super().__init__()
        lay = QtWidgets.QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        botones = QtWidgets.QWidget()
        botones.setStyleSheet("background: transparent;")
        fila = QtWidgets.QHBoxLayout(botones)
        fila.setContentsMargins(0, 0, 0, 0)
        fila.setSpacing(4)
        for texto, clave, ayuda in (("Mejor", "mejor", "Comparar solo la mejor vuelta de cada sesión"),
                                    ("Todas las válidas", "validas", "Comparar todas las vueltas válidas"),
                                    ("Ninguna", "ninguna", "Quitar la comparación: las gráficas vuelven a mostrar las sesiones enteras")):
            b = QtWidgets.QPushButton(texto)
            b.setToolTip(ayuda)
            b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            b.setStyleSheet(f"QPushButton {{ background: {estilo.MEDIO}; color: white; border: none; font-size: 11px; font-weight: 600; padding: 2px 8px; }}"
                            f"QPushButton:hover {{ background: {estilo.PRIMARIO}; }}")
            b.clicked.connect(lambda _=False, c=clave: self.seleccionPedida.emit(c))
            fila.addWidget(b)
        lay.addWidget(barra_titulo("Vueltas:  clic = comparar  ·  doble clic = solo esa  ·  clic derecho = colores", botones))
        self.tira = TiraVueltas()
        lay.addWidget(self.tira)

    def actualizar(self, conjunto: ConjuntoSesiones) -> None:
        sesiones = [s for s in conjunto.sesiones_visibles if s.vueltas]
        self.setVisible(bool(sesiones))
        self.tira.actualizar(conjunto, sesiones)
