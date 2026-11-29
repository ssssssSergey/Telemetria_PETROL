"""Cuadros de diálogo del analizador."""
from __future__ import annotations

import numpy as np
from PyQt6 import QtCore, QtWidgets
from PyQt6.QtCore import Qt

from comun.canales import canal, claves_catalogo
from .matematicos import CanalMatematico, Matematicos, nombres_prohibidos
from .operaciones import OPERACIONES
from .sesion import ConjuntoSesiones


class DialogoEscala(QtWidgets.QDialog):
    """Pide la escala del eje vertical de un canal: automática (se ajusta a lo que se ve) o un mínimo y un máximo fijos."""

    def __init__(self, parent, nombre: str, actual: tuple[float, float] | None, datos: tuple[float, float] | None):
        """«actual»: escala fijada ahora (None = automática). «datos»: (mínimo, máximo) de los datos, como ayuda."""
        super().__init__(parent)
        info = canal(nombre)
        self.setWindowTitle(f"Escala de {info.etiqueta}")
        self.setModal(True)
        lay = QtWidgets.QVBoxLayout(self)
        lay.setSpacing(8)
        self._auto = QtWidgets.QRadioButton("Automática (se ajusta a lo que se ve en pantalla)")
        self._manual = QtWidgets.QRadioButton("Fija:")
        (self._manual if actual else self._auto).setChecked(True)
        lay.addWidget(self._auto)
        fila = QtWidgets.QHBoxLayout()
        fila.addWidget(self._manual)
        base = actual or datos or (0.0, 1.0)
        decimales = info.decimales if info.decimales is not None else 2
        self._minimo, self._maximo = (self._caja(v, decimales) for v in base)
        for texto, caja in (("mínimo", self._minimo), ("máximo", self._maximo)):
            fila.addWidget(QtWidgets.QLabel(texto))
            fila.addWidget(caja)
        fila.addStretch(1)
        lay.addLayout(fila)
        if datos:
            ayuda = QtWidgets.QLabel(f"Valores en los datos: {info.formatear(datos[0])} … {info.formatear(datos[1])} {info.unidad}")
            ayuda.setStyleSheet("color: #777777;")
            lay.addWidget(ayuda)
        self._error = QtWidgets.QLabel("")
        self._error.setStyleSheet("color: #D32F2F;")
        lay.addWidget(self._error)
        botones = QtWidgets.QHBoxLayout()
        botones.addStretch(1)
        for texto, accion in (("Aceptar", self._aceptar), ("Cancelar", self.reject)):
            b = QtWidgets.QPushButton(texto)
            b.clicked.connect(accion)
            botones.addWidget(b)
        lay.addLayout(botones)
        for caja in (self._minimo, self._maximo):  # Tocar un valor selecciona «Fija»
            caja.valueChanged.connect(lambda _v: self._manual.setChecked(True))

    @staticmethod
    def _caja(valor: float, decimales: int) -> QtWidgets.QDoubleSpinBox:
        c = QtWidgets.QDoubleSpinBox()
        c.setRange(-1e9, 1e9)
        c.setDecimals(decimales)
        c.setValue(valor)
        c.setAlignment(Qt.AlignmentFlag.AlignRight)
        c.setMinimumWidth(100)
        return c

    def _aceptar(self) -> None:
        if self._manual.isChecked() and self._minimo.value() >= self._maximo.value():
            self._error.setText("El mínimo tiene que ser menor que el máximo.")
            return
        self.accept()

    def resultado(self) -> tuple[float, float] | None:
        """(mínimo, máximo) elegidos, o None si se ha dejado en automática."""
        return (self._minimo.value(), self._maximo.value()) if self._manual.isChecked() else None


class DialogoCanalMatematico(QtWidgets.QDialog):
    """Crear o editar un canal matemático: nombre, operación, canales de entrada, parámetros, unidad y decimales.

    Los campos de parámetros se construyen solos a partir de lo que pide cada Operacion. Al aceptar, el canal ya queda dado de alta
    en el registro (Matematicos); si algo no vale, se avisa dentro del cuadro y no se cierra.
    """

    def __init__(self, parent, registro: Matematicos, conjunto: ConjuntoSesiones, existente: CanalMatematico | None = None):
        super().__init__(parent)
        self._registro, self._conjunto, self._existente = registro, conjunto, existente
        self._prohibidos = nombres_prohibidos(conjunto)
        self._reales = conjunto.reales or claves_catalogo()  # Sin archivos abiertos se ofrece el catálogo de canales
        self._campos: dict[str, QtWidgets.QWidget] = {}
        self.setWindowTitle("Editar canal matemático" if existente else "Nuevo canal matemático")
        self.setModal(True)
        self.setMinimumWidth(480)
        lay = QtWidgets.QVBoxLayout(self)
        self._form = QtWidgets.QFormLayout()
        self._form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)
        self._nombre = QtWidgets.QLineEdit(existente.nombre if existente else "")
        self._nombre.setPlaceholderText("p. ej. ACEL, SLIP, RPM_SUAVE")
        self._nombre.setEnabled(existente is None)  # Para cambiar el nombre: borrar y crear otro
        self._form.addRow("Nombre:", self._nombre)
        self._operacion = QtWidgets.QComboBox()
        for clave, op in OPERACIONES.items():
            self._operacion.addItem(op.nombre, clave)
        self._form.addRow("Operación:", self._operacion)
        self._entradas = [QtWidgets.QComboBox(), QtWidgets.QComboBox()]
        self._etiquetas_entrada = [QtWidgets.QLabel(), QtWidgets.QLabel()]
        for lbl, combo in zip(self._etiquetas_entrada, self._entradas):
            self._form.addRow(lbl, combo)
        self._zona_parametros = QtWidgets.QFormLayout()
        self._form.addRow(self._zona_parametros)
        self._unidad = QtWidgets.QLineEdit()
        self._form.addRow("Unidad:", self._unidad)
        self._decimales = QtWidgets.QSpinBox()
        self._decimales.setRange(-1, 6)
        self._decimales.setSpecialValueText("Automático")
        self._decimales.setValue(-1)  # El mínimo, que se muestra como «Automático»
        self._form.addRow("Decimales:", self._decimales)
        lay.addLayout(self._form)
        self._formula = QtWidgets.QLabel()
        self._formula.setStyleSheet("font-weight: 700; padding-top: 6px;")
        self._formula.setWordWrap(True)
        self._vista_previa = QtWidgets.QLabel()
        self._vista_previa.setStyleSheet("color: #777777;")
        self._vista_previa.setWordWrap(True)
        self._error = QtWidgets.QLabel()
        self._error.setStyleSheet("color: #D32F2F;")
        self._error.setWordWrap(True)
        for w in (self._formula, self._vista_previa, self._error):
            lay.addWidget(w)
        botones = QtWidgets.QHBoxLayout()
        botones.addStretch(1)
        for texto, accion in (("Aceptar", self._aceptar), ("Cancelar", self.reject)):
            b = QtWidgets.QPushButton(texto)
            b.clicked.connect(accion)
            botones.addWidget(b)
        lay.addLayout(botones)
        self._rellenar_entradas()
        if existente:
            self._operacion.setCurrentIndex(self._operacion.findData(existente.operacion))
            for combo, e in zip(self._entradas, existente.entradas):
                combo.setCurrentIndex(max(0, combo.findData(e)))
            self._unidad.setText(existente.unidad or "")
            self._decimales.setValue(-1 if existente.decimales is None else existente.decimales)
        self._cambio_operacion(existente.parametros if existente else None)
        self._operacion.currentIndexChanged.connect(lambda _i: self._cambio_operacion(None))
        for combo in self._entradas:
            combo.currentIndexChanged.connect(lambda _i: self._actualizar_vista_previa())
        self._nombre.textChanged.connect(lambda _t: self._actualizar_vista_previa())
        self._unidad.textChanged.connect(lambda _t: self._actualizar_vista_previa())

    # ----- Construcción de los campos -----
    def _rellenar_entradas(self) -> None:
        """Los canales de entrada que se pueden elegir: los de los datos y los matemáticos anteriores a este."""
        nombre = self._existente.nombre if self._existente else None
        for combo in self._entradas:
            for c in list(self._reales) + self._registro.anteriores(nombre):
                combo.addItem(canal(c).etiqueta, c)

    def _cambio_operacion(self, valores: dict | None) -> None:
        op = OPERACIONES[self._operacion.currentData()]
        for i, (lbl, combo) in enumerate(zip(self._etiquetas_entrada, self._entradas)):
            visible = i < op.entradas
            lbl.setText(("Canal:" if op.entradas == 1 else f"Canal {'AB'[i]}:") if visible else "")
            lbl.setVisible(visible)
            combo.setVisible(visible)
        while self._zona_parametros.rowCount():
            self._zona_parametros.removeRow(0)
        self._campos = {}
        valores = {**op.parametros_por_defecto(), **(valores or {})}
        for q in op.parametros:
            if q.tipo == "opcion":
                campo = QtWidgets.QComboBox()
                campo.addItems(q.opciones)
                campo.setCurrentText(str(valores[q.clave]))
                campo.currentIndexChanged.connect(lambda _i: self._actualizar_vista_previa())
            elif q.tipo == "numero_opcional":
                campo = QtWidgets.QLineEdit("" if valores[q.clave] is None else f"{valores[q.clave]:g}")
                campo.setPlaceholderText("sin límite")
                campo.textChanged.connect(lambda _t: self._actualizar_vista_previa())
            else:
                campo = QtWidgets.QDoubleSpinBox()
                campo.setRange(-1e9, 1e9)
                campo.setDecimals(4)
                campo.setValue(float(valores[q.clave]))
                campo.valueChanged.connect(lambda _v: self._actualizar_vista_previa())
            self._campos[q.clave] = campo
            self._zona_parametros.addRow(q.etiqueta + ":", campo)
        self._actualizar_vista_previa()

    # ----- Lectura del formulario -----
    def _leer_parametros(self) -> dict:
        op = OPERACIONES[self._operacion.currentData()]
        valores = {}
        for q in op.parametros:
            campo = self._campos[q.clave]
            if q.tipo == "opcion":
                valores[q.clave] = campo.currentText()
            elif q.tipo == "numero_opcional":
                texto = campo.text().strip().replace(",", ".")
                try:
                    valores[q.clave] = float(texto) if texto else None
                except ValueError:
                    raise ValueError(f"«{q.etiqueta}»: tiene que ser un número (o dejarlo vacío).") from None
            else:
                valores[q.clave] = campo.value()
        return valores

    def _construir(self) -> CanalMatematico:
        op = OPERACIONES[self._operacion.currentData()]
        return CanalMatematico(self._nombre.text().strip(), op.clave, [c.currentData() for c in self._entradas[:op.entradas]],
                               self._leer_parametros(), self._unidad.text().strip() or None,
                               None if self._decimales.value() < 0 else self._decimales.value())

    def _actualizar_vista_previa(self) -> None:
        """La fórmula y, para la primera sesión visible, entre qué valores quedaría el canal."""
        self._error.setText("")
        self._vista_previa.setText("")
        try:
            c = self._construir()
            sin_nombre = CanalMatematico(c.nombre or "NUEVO", c.operacion, c.entradas, c.parametros, c.unidad, c.decimales)
            sin_nombre.validar_forma()
        except ValueError as e:
            self._formula.setText("")
            self._error.setText(str(e) if self._nombre.text().strip() else "")
            return
        self._formula.setText(sin_nombre.formula())
        self._unidad.setPlaceholderText(sin_nombre.unidad_resultante() or "(sin unidad)")
        ses = next(iter(self._conjunto.visibles), None)
        if ses is None:
            return
        y = sin_nombre.calcular(ses)
        if y is None:
            self._vista_previa.setText(f"«{ses.nombre}» no tiene alguno de esos canales.")
        elif not (y == y).any():  # Todo NaN
            self._vista_previa.setText(f"En «{ses.nombre}» no resulta ningún dato.")
        else:
            self._vista_previa.setText(f"En «{ses.nombre}»: de {np.nanmin(y):.4g} a {np.nanmax(y):.4g}  (media {np.nanmean(y):.4g}) {sin_nombre.unidad_resultante()}")

    def _aceptar(self) -> None:
        try:
            c = self._construir()
            disponibles = set(self._reales)
            if self._existente:
                self._registro.reemplazar(c, self._prohibidos, disponibles)
            else:
                self._registro.anadir(c, self._prohibidos, disponibles)
        except ValueError as e:
            self._error.setText(str(e))
            return
        self.accept()


class DialogoMatematicos(QtWidgets.QDialog):
    """Lista de canales matemáticos con Nuevo / Editar / Eliminar. Avisa con «cambiado» cada vez que se modifica algo."""

    cambiado = QtCore.pyqtSignal()

    def __init__(self, parent, registro: Matematicos, conjunto: ConjuntoSesiones):
        super().__init__(parent)
        self._registro, self._conjunto = registro, conjunto
        self.setWindowTitle("Canales matemáticos")
        self.setModal(True)
        self.setMinimumSize(560, 340)
        lay = QtWidgets.QVBoxLayout(self)
        ayuda = QtWidgets.QLabel("Un canal matemático se calcula a partir de otros y se comporta como cualquier canal: se puede mostrar en las "
                                 "gráficas, medir, ver su histograma... Se calcula en todas las sesiones y se guarda para la próxima vez.")
        ayuda.setWordWrap(True)
        ayuda.setStyleSheet("color: #777777;")
        lay.addWidget(ayuda)
        fila = QtWidgets.QHBoxLayout()
        self._lista = QtWidgets.QListWidget()
        self._lista.itemDoubleClicked.connect(lambda _i: self._editar())
        fila.addWidget(self._lista, 1)
        columna = QtWidgets.QVBoxLayout()
        for texto, accion in (("Nuevo…", self._nuevo), ("Editar…", self._editar), ("Eliminar", self._eliminar)):
            b = QtWidgets.QPushButton(texto)
            b.clicked.connect(accion)
            columna.addWidget(b)
        columna.addStretch(1)
        cerrar = QtWidgets.QPushButton("Cerrar")
        cerrar.clicked.connect(self.accept)
        columna.addWidget(cerrar)
        fila.addLayout(columna)
        lay.addLayout(fila, 1)
        self._aviso = QtWidgets.QLabel("")
        self._aviso.setStyleSheet("color: #D32F2F;")
        self._aviso.setWordWrap(True)
        lay.addWidget(self._aviso)
        self._rellenar()

    def _rellenar(self) -> None:
        self._lista.clear()
        for c in self._registro:
            unidad = c.unidad_resultante()
            item = QtWidgets.QListWidgetItem(f"{c.formula()}" + (f"    [{unidad}]" if unidad else ""))
            item.setData(Qt.ItemDataRole.UserRole, c.nombre)
            self._lista.addItem(item)

    def _elegido(self) -> CanalMatematico | None:
        item = self._lista.currentItem()
        return self._registro[item.data(Qt.ItemDataRole.UserRole)] if item else None

    def _tras_cambio(self) -> None:
        self._aviso.setText("")
        self._rellenar()
        self.cambiado.emit()

    def _nuevo(self) -> None:
        if DialogoCanalMatematico(self, self._registro, self._conjunto).exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._tras_cambio()

    def _editar(self) -> None:
        c = self._elegido()
        if c and DialogoCanalMatematico(self, self._registro, self._conjunto, c).exec() == QtWidgets.QDialog.DialogCode.Accepted:
            self._tras_cambio()

    def _eliminar(self) -> None:
        c = self._elegido()
        if c is None:
            return
        if QtWidgets.QMessageBox.question(self, "Eliminar canal", f"¿Eliminar el canal matemático «{c.nombre}»?") \
                != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            self._registro.quitar(c.nombre)
        except ValueError as e:
            self._aviso.setText(str(e))
            return
        self._tras_cambio()
