"""Cuadros de diálogo de los perfiles de rodada: el formulario, la elección de fila al importar de Excel y las opciones del informe PDF."""
from __future__ import annotations

from pathlib import Path

from PyQt6 import QtWidgets
from PyQt6.QtCore import Qt

from . import estilo
from .importar import ErrorImportacion, FilaImportada, leer_filas
from .perfil import CAMPOS, GRUPOS, OTROS, PerfilRodada, campo, normalizar
from .sesion import Sesion


class DialogoPerfil(QtWidgets.QDialog):
    """Formulario con los datos de una rodada (piloto, condiciones, asfalto...). Se construye solo a partir del catálogo de campos.

    Cada campo se rellena a mano, o se traen de un Excel / CSV del equipo con «Importar». Nada se guarda hasta pulsar «Guardar».
    """

    def __init__(self, parent, ses: Sesion):
        super().__init__(parent)
        self._ses = ses
        self.setWindowTitle(f"Perfil de rodada — {ses.nombre}")
        self.setModal(True)
        self.resize(600, 700)
        self._campos: dict[str, QtWidgets.QWidget] = {}
        lay = QtWidgets.QVBoxLayout(self)
        cuerpo = QtWidgets.QWidget()
        col = QtWidgets.QVBoxLayout(cuerpo)
        col.setSpacing(6)
        for grupo in GRUPOS:
            col.addWidget(self._titulo(grupo))
            form = QtWidgets.QFormLayout()
            form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
            for c in (x for x in CAMPOS if x.grupo == grupo):
                form.addRow(c.etiqueta + ":", self._crear_campo(c))
            col.addLayout(form)
        col.addWidget(self._titulo(OTROS))
        col.addLayout(self._zona_extras())
        col.addStretch(1)
        scroll = QtWidgets.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(cuerpo)
        lay.addWidget(scroll, 1)
        self._mensaje = QtWidgets.QLabel("")
        self._mensaje.setWordWrap(True)
        lay.addWidget(self._mensaje)
        botones = QtWidgets.QHBoxLayout()
        importar = QtWidgets.QPushButton("Importar de Excel / CSV…")
        importar.setToolTip("Trae los datos de una rodada de un Excel (.xlsx) o CSV del equipo")
        importar.clicked.connect(self._importar)
        botones.addWidget(importar)
        botones.addStretch(1)
        for texto, accion in (("Guardar", self._guardar), ("Cancelar", self.reject)):
            b = QtWidgets.QPushButton(texto)
            b.clicked.connect(accion)
            botones.addWidget(b)
        lay.addLayout(botones)
        self._rellenar(ses.perfil)
        if not ses.perfil and ses.inicio:  # Sin perfil todavía: se propone la fecha y hora a las que empezó la sesión
            self._poner("fecha", ses.inicio.strftime("%d/%m/%Y"))
            self._poner("hora", ses.inicio.strftime("%H:%M"))

    # ----- Construcción -----
    @staticmethod
    def _titulo(texto: str) -> QtWidgets.QLabel:
        t = QtWidgets.QLabel(texto)
        t.setStyleSheet(f"background: {estilo.OSCURO}; color: white; font-weight: 700; padding: 3px 8px;")
        return t

    def _crear_campo(self, c) -> QtWidgets.QWidget:
        if c.tipo == "notas":
            w = QtWidgets.QPlainTextEdit()
            w.setFixedHeight(80)
            self._campos[c.clave] = w
            return w
        if c.tipo == "opcion":
            w = QtWidgets.QComboBox()
            w.setEditable(True)  # Se puede elegir una sugerencia o escribir otra cosa
            w.addItems(["", *c.opciones])
            self._campos[c.clave] = w
            return w
        w = QtWidgets.QLineEdit()
        w.setPlaceholderText("dd/mm/aaaa" if c.tipo == "fecha" else "hh:mm" if c.clave == "hora" else "")
        self._campos[c.clave] = w
        if c.tipo == "numero":  # Número con su unidad al lado
            w.setMaximumWidth(120)
            fila = QtWidgets.QWidget()
            h = QtWidgets.QHBoxLayout(fila)
            h.setContentsMargins(0, 0, 0, 0)
            h.addWidget(w)
            h.addWidget(QtWidgets.QLabel(c.unidad))
            h.addStretch(1)
            return fila
        return w

    def _zona_extras(self) -> QtWidgets.QVBoxLayout:
        lay = QtWidgets.QVBoxLayout()
        self._extras = QtWidgets.QTableWidget(0, 2)
        self._extras.setHorizontalHeaderLabels(["Dato", "Valor"])
        self._extras.horizontalHeader().setStretchLastSection(True)
        self._extras.verticalHeader().setVisible(False)
        self._extras.setMinimumHeight(110)
        lay.addWidget(self._extras)
        fila = QtWidgets.QHBoxLayout()
        for texto, accion in (("Añadir dato", lambda: self._anadir_extra("", "")), ("Quitar el seleccionado", self._quitar_extra)):
            b = QtWidgets.QPushButton(texto)
            b.clicked.connect(accion)
            fila.addWidget(b)
        fila.addStretch(1)
        lay.addLayout(fila)
        return lay

    def _anadir_extra(self, etiqueta: str, valor: str) -> None:
        i = self._extras.rowCount()
        self._extras.insertRow(i)
        self._extras.setItem(i, 0, QtWidgets.QTableWidgetItem(etiqueta))
        self._extras.setItem(i, 1, QtWidgets.QTableWidgetItem(valor))

    def _quitar_extra(self) -> None:
        fila = self._extras.currentRow()
        if fila >= 0:
            self._extras.removeRow(fila)

    # ----- Lectura y escritura de los campos -----
    def _leer(self, clave: str) -> str:
        w = self._campos[clave]
        if isinstance(w, QtWidgets.QPlainTextEdit):
            return w.toPlainText().strip()
        return (w.currentText() if isinstance(w, QtWidgets.QComboBox) else w.text()).strip()

    def _poner(self, clave: str, texto: str) -> None:
        w = self._campos[clave]
        if isinstance(w, QtWidgets.QPlainTextEdit):
            w.setPlainText(texto)
        elif isinstance(w, QtWidgets.QComboBox):
            w.setCurrentText(texto)
        else:
            w.setText(texto)

    def _rellenar(self, perfil: PerfilRodada) -> None:
        """Pone en el formulario lo que tenga el perfil (lo que el perfil no tenga se deja como está)."""
        for clave, valor in perfil.valores.items():
            self._poner(clave, valor)
        for etiqueta, valor in perfil.extras:
            for i in range(self._extras.rowCount()):  # Si ya había un dato con esa etiqueta, se actualiza
                if normalizar(self._extras.item(i, 0).text()) == normalizar(etiqueta):
                    self._extras.item(i, 1).setText(valor)
                    break
            else:
                self._anadir_extra(etiqueta, valor)

    def perfil(self) -> PerfilRodada:
        """El perfil que describe el formulario. Lanza ValueError si algún campo no vale (el texto dice cuál)."""
        p = PerfilRodada()
        for c in CAMPOS:
            p.poner(c.clave, self._leer(c.clave))
        for i in range(self._extras.rowCount()):
            p.poner_extra(self._extras.item(i, 0).text(), self._extras.item(i, 1).text())
        return p

    def _guardar(self) -> None:
        try:
            self._resultado = self.perfil()
        except ValueError as e:
            self._mensaje.setStyleSheet("color: #D32F2F;")
            self._mensaje.setText(str(e))
            return
        self.accept()

    def resultado(self) -> PerfilRodada:
        return self._resultado

    # ----- Importar de Excel / CSV -----
    def _importar(self) -> None:
        carpeta = str(self._ses.ruta.parent)
        ruta, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Importar datos de rodada", carpeta,
                                                        "Excel o CSV (*.xlsx *.xlsm *.csv *.txt);;Todos los archivos (*)")
        if ruta:
            self.importar_archivo(ruta)

    def importar_archivo(self, ruta: str | Path) -> bool:
        """Trae al formulario una rodada del archivo (si hay varias, pregunta cuál; propone la de la fecha de esta sesión)."""
        try:
            filas = leer_filas(ruta)
        except ErrorImportacion as e:
            QtWidgets.QMessageBox.warning(self, "No se pudo importar", str(e))
            return False
        fila = filas[0]
        if len(filas) > 1:
            elegir = DialogoElegirFila(self, filas, self._ses.inicio.strftime("%d/%m/%Y") if self._ses.inicio else None)
            if elegir.exec() != QtWidgets.QDialog.DialogCode.Accepted:
                return False
            fila = elegir.fila_elegida()
        perfil = fila.a_perfil()
        self._rellenar(perfil)
        self._mensaje.setStyleSheet(f"color: {estilo.PRIMARIO};")
        self._mensaje.setText(f"Importados {len(perfil.valores)} campos y {len(perfil.extras)} datos de «{fila.origen}». Revísalos y pulsa Guardar.")
        return True


class DialogoElegirFila(QtWidgets.QDialog):
    """Lista de las rodadas que trae un Excel o CSV, para elegir la que corresponde a la sesión."""

    def __init__(self, parent, filas: list[FilaImportada], fecha_sesion: str | None):
        super().__init__(parent)
        self.setWindowTitle("¿Qué rodada es?")
        self.setModal(True)
        self.resize(640, 360)
        self._filas = filas
        lay = QtWidgets.QVBoxLayout(self)
        aviso = "Elige la rodada de esta sesión" + (f" (se ha marcado la del {fecha_sesion})." if fecha_sesion else ".")
        lay.addWidget(QtWidgets.QLabel(aviso))
        self._tabla = QtWidgets.QTableWidget(len(filas), 5)
        self._tabla.setHorizontalHeaderLabels(["Origen", "Fecha", "Piloto", "Circuito", "Datos"])
        self._tabla.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self._tabla.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self._tabla.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self._tabla.verticalHeader().setVisible(False)
        self._tabla.horizontalHeader().setStretchLastSection(True)
        self._tabla.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.ResizeToContents)
        elegida = next((i for i, f in enumerate(filas) if fecha_sesion and f.fecha == fecha_sesion), 0)
        for i, f in enumerate(filas):
            for col, texto in enumerate([f.origen, f.fecha or f.valores.get("fecha", ""), f.valores.get("piloto", ""), f.valores.get("circuito", ""),
                                         str(len(f.valores) + len(f.extras))]):
                self._tabla.setItem(i, col, QtWidgets.QTableWidgetItem(texto))
        self._tabla.selectRow(elegida)
        self._tabla.doubleClicked.connect(lambda _i: self.accept())
        lay.addWidget(self._tabla, 1)
        botones = QtWidgets.QHBoxLayout()
        botones.addStretch(1)
        for texto, accion in (("Importar", self.accept), ("Cancelar", self.reject)):
            b = QtWidgets.QPushButton(texto)
            b.clicked.connect(accion)
            botones.addWidget(b)
        lay.addLayout(botones)

    def fila_elegida(self) -> FilaImportada:
        return self._filas[max(0, self._tabla.currentRow())]


class DialogoInforme(QtWidgets.QDialog):
    """Qué lleva el informe en PDF: perfil, estadísticas, medida entre A y B y/o gráficas."""

    def __init__(self, parent, sesiones: list[Sesion], hay_medida: bool):
        super().__init__(parent)
        self.setWindowTitle("Informe en PDF")
        self.setModal(True)
        self.setMinimumWidth(460)
        lay = QtWidgets.QVBoxLayout(self)
        nombres = ", ".join(s.nombre for s in sesiones)
        info = QtWidgets.QLabel(f"Sesiones visibles que entran en el informe: {nombres}")
        info.setWordWrap(True)
        info.setStyleSheet("color: #777777;")
        lay.addWidget(info)
        form = QtWidgets.QFormLayout()
        self._titulo = QtWidgets.QLineEdit("Informe de rodada")
        form.addRow("Título:", self._titulo)
        lay.addLayout(form)
        self._perfil = QtWidgets.QCheckBox("Perfil de rodada de cada sesión (piloto, condiciones, asfalto...)")
        self._estadisticas = QtWidgets.QCheckBox("Estadísticas (mínimo / media / máximo) de los canales mostrados")
        self._medida = QtWidgets.QCheckBox("Medida entre las marcas A y B (tiempo y distancia)")
        self._graficas = QtWidgets.QCheckBox("Gráficas mostradas, tal como están ahora en pantalla")
        for caja in (self._perfil, self._estadisticas, self._medida, self._graficas):
            caja.setChecked(True)
            lay.addWidget(caja)
        self._medida.setEnabled(hay_medida)
        self._medida.setChecked(hay_medida)
        if not hay_medida:
            self._medida.setToolTip("Marca dos puntos con «Medir» para poder incluir la medida")
        botones = QtWidgets.QHBoxLayout()
        botones.addStretch(1)
        for texto, accion in (("Crear PDF…", self.accept), ("Cancelar", self.reject)):
            b = QtWidgets.QPushButton(texto)
            b.clicked.connect(accion)
            botones.addWidget(b)
        lay.addLayout(botones)

    def opciones(self) -> dict:
        return {"titulo": self._titulo.text().strip() or "Informe de rodada", "perfil": self._perfil.isChecked(),
                "estadisticas": self._estadisticas.isChecked(), "medida": self._medida.isChecked(), "graficas": self._graficas.isChecked()}
