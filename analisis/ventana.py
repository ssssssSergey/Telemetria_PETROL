"""Ventana principal del analizador: coordina el modelo (ConjuntoSesiones) con los paneles."""
from __future__ import annotations

from pathlib import Path

from PyQt6 import QtCore, QtGui, QtWidgets

from comun.rutas import archivo_canales_matematicos, archivo_circuitos, carpeta_grabaciones
from . import estilo
from comun.canales import canal
from comun.estilo import cargar_logo, icono_ventana
from .barra_vueltas import BarraVueltas
from .circuito import BaseCircuitos, Circuito, LineaCruce
from .dialogos import DialogoEscala, DialogoMatematicos
from .dialogos_perfil import DialogoInforme, DialogoPerfil
from .informe import DatosSesion, Informe
from .disposicion import Disposicion, Escalas
from .matematicos import Matematicos
from .medicion import Medicion
from .pestana_circuito import PestanaCircuito
from .paneles import (BarraGraficas, Cabecera, PanelEstadisticas, PanelLateral, PestanaDispersion, PestanaHistograma,
                      PestanaInforme, ZonaGraficas)
from .sesion import (ABSCISAS, Abscisa, ConjuntoSesiones, DISTANCIA, TIEMPO, filtro_archivos, formato_distancia, formato_duracion,
                     sufijos_admitidos)


class Analizador(QtWidgets.QMainWindow):

    def __init__(self):
        super().__init__()
        self._circuitos = BaseCircuitos.cargar(archivo_circuitos())  # Circuitos guardados (meta y sectores): se reconocen al abrir una sesión con GPS
        self._conjunto = ConjuntoSesiones(estilo.GAMAS_SESION, estilo.GAMAS_VUELTA, self._circuitos)
        self._disposicion = Disposicion(estilo.MAX_CANALES_POR_GRAFICA)  # Qué canal va en qué gráfica
        self._escalas = Escalas()          # Escala vertical de cada canal
        self._medicion = Medicion()        # Marcas A y B
        self._matematicos = Matematicos.cargar(archivo_canales_matematicos())  # Canales calculados (se guardan entre una vez y otra)
        self._matematicos.sincronizar_catalogo()
        self._abscisa: Abscisa = TIEMPO    # Eje X: tiempo o distancia
        self._cursor_x = 0.0               # Posición del cursor, en las unidades del eje X
        logo = cargar_logo(estilo.ALTO_LOGO)
        self.setWindowTitle(f"{estilo.NOMBRE_EQUIPO} - {estilo.SUBTITULO}")
        self.setWindowIcon(icono_ventana(logo))
        self.setStyleSheet(estilo.HOJA)
        self.setAcceptDrops(True)  # Se pueden arrastrar archivos de telemetría a la ventana
        self._construir(logo)
        self._conectar()
        self._tamano_inicial()
        self._refrescar()
        self.statusBar().showMessage("Abre uno o varios archivos de telemetría (CSV de la STM32 o .xrk de RaceStudio3) con «Abrir archivo…» o arrástralos a esta ventana.")

    # ----- Construcción -----
    def _construir(self, logo) -> None:
        self._cabecera = Cabecera(logo)
        self._panel = PanelLateral()
        self._barra = BarraGraficas()
        self._zona = ZonaGraficas()
        self._vueltas = BarraVueltas()  # Elegir vueltas sin salir de la pestaña de gráficas (como RaceStudio3)
        self._zona.poner_sobre_resumen(self._vueltas)
        self._estadisticas = PanelEstadisticas()
        self._informe = PestanaInforme()
        self._histograma = PestanaHistograma()
        self._dispersion = PestanaDispersion()
        self._circuito = PestanaCircuito()
        derecha = QtWidgets.QVBoxLayout()
        derecha.setContentsMargins(0, 0, 0, 0)
        derecha.setSpacing(6)
        derecha.addWidget(self._barra)
        derecha.addWidget(self._zona, 1)
        derecha.addWidget(self._estadisticas)
        tiempo = QtWidgets.QWidget()
        lay_t = QtWidgets.QHBoxLayout(tiempo)
        lay_t.setContentsMargins(6, 6, 6, 6)
        lay_t.setSpacing(8)
        lay_t.addWidget(self._panel)
        lay_t.addLayout(derecha, 1)
        self._pestana_tiempo = tiempo
        self._pestanas = QtWidgets.QTabWidget()
        self._pestanas.addTab(tiempo, "Tiempo / Distancia")
        self._pestanas.addTab(self._circuito, "Circuito")
        self._pestanas.addTab(self._histograma, "Histograma")
        self._pestanas.addTab(self._dispersion, "Dispersión (XY)")
        self._pestanas.addTab(self._informe, "Informe de canales")
        centro = QtWidgets.QWidget()
        centro.setObjectName("fondo")
        raiz = QtWidgets.QVBoxLayout(centro)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)
        raiz.addWidget(self._cabecera)
        cont = QtWidgets.QVBoxLayout()
        cont.setContentsMargins(10, 10, 10, 6)
        cont.addWidget(self._pestanas)
        raiz.addLayout(cont, 1)
        self.setCentralWidget(centro)

    def _conectar(self) -> None:
        c, p, z, b = self._cabecera, self._panel, self._zona, self._barra
        c.abrir.connect(self.abrir_dialogo)
        c.informe.connect(self.exportar_pdf)
        c.verTodo.connect(z.ver_todo)
        c.zoom.connect(z.zoom)
        p.abrir.connect(self.abrir_dialogo)
        p.sesionQuitada.connect(self.quitar_sesion)
        p.sesionVisible.connect(self.cambiar_visible)
        p.canalAlternado.connect(self.alternar_canal)
        p.canalQuitado.connect(self.quitar_canal)
        p.canalMovido.connect(self.mover_canal)
        p.escalaPedida.connect(self.pedir_escala)
        p.matematicosPedidos.connect(self.abrir_matematicos)
        p.perfilPedido.connect(self.abrir_perfil)
        p.gamaElegida.connect(self.poner_gama_sesion)
        z.cursorMovido.connect(self._mover_cursor)
        z.rangoCambiado.connect(lambda _a, _b: self._actualizar_estadisticas())
        z.clicMedir.connect(self.poner_marca)
        z.marcaArrastrada.connect(self.mover_marca)
        b.abscisaCambiada.connect(self.cambiar_abscisa)
        b.medir.connect(self.alternar_medir)
        b.borrarMedida.connect(self.borrar_medida)
        b.estadisticas.connect(self._estadisticas.setVisible)
        self._estadisticas.opcionesCambiadas.connect(self._actualizar_estadisticas)
        self._informe.opcionesCambiadas.connect(self._actualizar_informe)
        self._histograma.opcionesCambiadas.connect(self._actualizar_histograma)
        self._dispersion.opcionesCambiadas.connect(self._actualizar_dispersion)
        ci = self._circuito
        ci.vueltaAlternada.connect(self.alternar_vuelta)
        ci.vueltaSola.connect(self.vuelta_sola)
        ci.seleccionPedida.connect(self.elegir_vueltas)
        ci.muestraElegida.connect(self.cursor_desde_mapa)
        ci.lineaColocada.connect(self.colocar_linea)
        ci.sectoresQuitados.connect(self.quitar_sectores)
        ci.circuitoGuardado.connect(self.guardar_circuito)
        ci.vueltasRestauradas.connect(self.restaurar_vueltas)
        ci.gamaVuelta.connect(self.poner_gama_vuelta)
        tv = self._vueltas.tira
        tv.vueltaAlternada.connect(self.alternar_vuelta)
        tv.vueltaSola.connect(self.vuelta_sola)
        tv.gamaVuelta.connect(self.poner_gama_vuelta)
        self._vueltas.seleccionPedida.connect(self.elegir_vueltas)
        ci.aviso.connect(lambda texto: self.statusBar().showMessage(texto, 8000))
        self._pestanas.currentChanged.connect(self._cambio_pestana)
        QtGui.QShortcut(QtGui.QKeySequence("Space"), self).activated.connect(c.alternar_fijar)

    def _tamano_inicial(self) -> None:
        """El tamaño configurado, pero nunca mayor que la pantalla; y centrada."""
        pantalla = self.screen() or QtGui.QGuiApplication.primaryScreen()
        geo = pantalla.availableGeometry() if pantalla else QtCore.QRect(0, 0, 1366, 768)
        ancho = min(estilo.VENTANA_ANCHO_MAX, int(geo.width() * estilo.VENTANA_FRACCION))
        alto = min(estilo.VENTANA_ALTO_MAX, int(geo.height() * estilo.VENTANA_FRACCION))
        self._cabecera.ajustar_a_ancho(ancho)
        self.resize(ancho, alto)
        self.move(geo.center() - QtCore.QPoint(ancho // 2, alto // 2))

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._cabecera.ajustar_a_ancho(self.width())

    # ----- Sesiones -----
    def abrir_dialogo(self) -> None:
        inicial = carpeta_grabaciones()  # La misma carpeta que usa el dashboard
        if not inicial.is_dir():
            inicial = inicial.parent
        rutas, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Abrir archivos de telemetría", str(inicial),
                                                          filtro_archivos())
        self.abrir_archivos(rutas)

    def abrir_archivos(self, rutas) -> None:
        nuevas = []
        for ruta in rutas:
            try:
                ses = self._conjunto.cargar(ruta)
            except (OSError, ValueError, UnicodeDecodeError) as e:
                QtWidgets.QMessageBox.warning(self, "No se pudo abrir", f"{Path(ruta).name}\n\n{e}")
                continue
            if ses is not None:
                nuevas.append(ses)
        if not nuevas:
            return
        omitidos = self._aplicar_matematicos()
        avisos = [s.aviso for s in nuevas if s.aviso]
        if omitidos:
            avisos.append(f"No se calcula {', '.join(omitidos)}: ya hay un canal de los datos con ese nombre.")
        self.statusBar().showMessage("   ".join(avisos) or f"{len(self._conjunto)} sesión(es) cargada(s)", 15000)
        if not len(self._disposicion):
            self._mostrar_canal_inicial()
        self._refrescar(conservar_zoom=False)

    def quitar_sesion(self, ses) -> None:
        elegidas = len(self._conjunto.seleccion)
        self._conjunto.quitar(ses)
        if len(self._conjunto.seleccion) != elegidas:  # Se iban a comparar vueltas de esa sesión: el eje X cambia
            self._reiniciar_eje()
        self._disposicion.conservar(self._conjunto.canales)
        if not len(self._disposicion):
            self._mostrar_canal_inicial()
        self._refrescar(conservar_zoom=False)

    def _mostrar_canal_inicial(self) -> None:
        for c in self._conjunto.canal_inicial():
            self._disposicion.anadir(c)

    def poner_gama_sesion(self, ses, gama) -> None:
        """Colores de una sesión: su gama (un tono por canal de cada gráfica) o un color único."""
        ses.gama = gama
        QtCore.QTimer.singleShot(0, self._refrescar)  # Tras cerrarse el menú, que cuelga de la fila que se va a rehacer

    def poner_gama_vuelta(self, ses, numero: int, gama) -> None:
        """Colores de una vuelta comparada."""
        if self._conjunto.seleccion.poner_gama(ses, numero, gama):
            self._refrescar(sesiones=False)

    def cambiar_visible(self, ses, visible: bool) -> None:
        ses.visible = visible
        self._refrescar(sesiones=False)

    def dragEnterEvent(self, ev):
        if ev.mimeData().hasUrls():
            ev.acceptProposedAction()

    def dropEvent(self, ev):
        self.abrir_archivos([u.toLocalFile() for u in ev.mimeData().urls() if u.toLocalFile().lower().endswith(sufijos_admitidos())])

    # ----- Canales -----
    def alternar_canal(self, nombre: str) -> None:
        if nombre in self._disposicion:
            self.quitar_canal(nombre)
        else:
            self._disposicion.anadir(nombre)  # En una gráfica nueva; luego se puede pasar a otra desde «Canales mostrados»
            self._refrescar(sesiones=False)

    def quitar_canal(self, nombre: str) -> None:
        self._disposicion.quitar(nombre)
        self._refrescar(sesiones=False)

    def mover_canal(self, nombre: str, destino) -> None:
        """Pasa un canal a otra gráfica (destino: número de gráfica, o None = gráfica nueva)."""
        if not self._disposicion.mover(nombre, destino):
            self.statusBar().showMessage(f"Esa gráfica ya tiene {estilo.MAX_CANALES_POR_GRAFICA} canales, que es el máximo.", 6000)
        self._refrescar(sesiones=False)  # También cuando falla: así el selector vuelve a su valor

    def pedir_escala(self, nombre: str) -> None:
        dlg = DialogoEscala(self, nombre, self._escalas.de(nombre), self._conjunto.rango_datos(nombre))
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        elegida = dlg.resultado()
        if elegida is None:
            self._escalas.automatica(nombre)
        else:
            self._escalas.fijar(nombre, *elegida)
        self._refrescar(sesiones=False)

    # ----- Perfil de rodada e informe PDF -----
    def abrir_perfil(self, ses) -> None:
        dlg = DialogoPerfil(self, ses)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        ses.perfil = dlg.resultado()
        try:
            ses.guardar_perfil()
            self.statusBar().showMessage(f"Perfil de rodada de «{ses.nombre}» guardado junto al archivo.", 8000)
        except OSError as e:
            self.statusBar().showMessage(f"El perfil está en el programa pero no se ha podido guardar junto al archivo: {e}", 15000)
        self._panel.mostrar_sesiones(self._conjunto)

    def _tramo_estadisticas(self) -> tuple[tuple[float, float] | None, str]:
        """El tramo de las estadísticas del panel (y cómo contarlo en el informe); sesión completa si no hay tramo."""
        ab, modo = self._abscisa, self._estadisticas.modo
        tramo = self._zona.rango if modo == PanelEstadisticas.VISIBLE else self._medicion.tramo if modo == PanelEstadisticas.MEDIDA else None
        if tramo is None:
            return None, "sesión completa"
        etiqueta = "tramo visible" if modo == PanelEstadisticas.VISIBLE else "entre las marcas A y B"
        return tramo, f"{etiqueta}, de {ab.formatear(tramo[0])} a {ab.formatear(tramo[1])}"

    def construir_informe(self, op: dict) -> Informe:
        """El informe con lo que se haya pedido en «op» (ver DialogoInforme.opciones), a partir de lo que hay en pantalla."""
        tramo, texto_tramo = self._tramo_estadisticas()
        datos, ya_con_perfil = [], set()
        for s in self._conjunto.visibles:
            estadisticas = []
            for c in self._disposicion.canales if op["estadisticas"] else []:
                e = s.estadisticas(c, tramo, self._abscisa)
                if e:
                    estadisticas.append((canal(c).etiqueta, self._conjunto.formatear(c, e[0]), f"{e[2]:.2f}", self._conjunto.formatear(c, e[1])))
            origen = id(s.padre or s)  # De varias vueltas de la misma sesión, solo la primera lleva el perfil
            sufijo = f" · V{s.numero_vuelta}" if s.padre and s.perfil.get("titulo") else ""
            datos.append(DatosSesion(s.nombre, s.color, s.ruta.name, s.inicio, s.duracion, len(s.t), s.perfil, estadisticas, sufijo,
                                     origen not in ya_con_perfil))
            ya_con_perfil.add(origen)
        return Informe(op["titulo"], datos, op["perfil"], texto_tramo if op["estadisticas"] else None,
                       self._lineas_medida() if op["medida"] and self._medicion.completa else [],
                       self._zona.capturas() if op["graficas"] else [], icono_ventana(cargar_logo(64)).pixmap(96, 96))

    def exportar_pdf(self) -> None:
        visibles = self._conjunto.visibles
        if not visibles:
            self.statusBar().showMessage("Abre una sesión (y déjala visible) para crear el informe.", 8000)
            return
        dlg = DialogoInforme(self, visibles, self._medicion.completa)
        if dlg.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        perfil = visibles[0].perfil
        nombre = "_".join(x.replace("/", "-").replace(" ", "_") for x in (perfil.get("piloto"), perfil.get("fecha")) if x) or visibles[0].nombre
        ruta, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar informe", str(visibles[0].ruta.parent / f"Informe_{nombre}.pdf"), "PDF (*.pdf)")
        if not ruta:
            return
        ruta = ruta if ruta.lower().endswith(".pdf") else ruta + ".pdf"
        try:
            self.construir_informe(dlg.opciones()).guardar(ruta)
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "No se pudo guardar", f"{ruta}\n\n{e}")
            return
        self.statusBar().showMessage(f"Informe guardado en {ruta}", 15000)

    # ----- Canales matemáticos -----
    def abrir_matematicos(self) -> None:
        dlg = DialogoMatematicos(self, self._matematicos, self._conjunto)
        dlg.cambiado.connect(self._matematicos_cambiados)
        dlg.exec()

    def _aplicar_matematicos(self) -> list[str]:
        """Calcula los canales matemáticos en todas las sesiones y deja al día lo que dependa de la lista de canales."""
        antes = set(self._conjunto.canales)
        self._matematicos.sincronizar_catalogo()
        omitidos = sorted({n for s in self._conjunto for n in self._matematicos.aplicar(s)})
        self._conjunto.recalcular()
        for c in antes - set(self._conjunto.canales):  # Canales que han desaparecido (borrados, o ya sin datos)
            self._escalas.automatica(c)
        self._disposicion.conservar(self._conjunto.canales)
        if not len(self._disposicion):
            self._mostrar_canal_inicial()
        return omitidos

    def _matematicos_cambiados(self) -> None:
        omitidos = self._aplicar_matematicos()
        try:
            self._matematicos.guardar(archivo_canales_matematicos())
        except OSError as e:
            self.statusBar().showMessage(f"No se han podido guardar los canales matemáticos: {e}", 10000)
        if omitidos:
            self.statusBar().showMessage(f"No se calcula {', '.join(omitidos)}: ya hay un canal de los datos con ese nombre.", 10000)
        self._refrescar(sesiones=False)

    # ----- Eje X -----
    def cambiar_abscisa(self, clave: str) -> None:
        nueva = next(a for a in ABSCISAS if a.clave == clave)
        if nueva is self._abscisa:
            return
        if not self._conjunto.disponible(nueva):
            self.statusBar().showMessage("La distancia necesita el canal SPEED, y ninguna sesión visible lo tiene.", 8000)
            self._barra.poner_abscisa(self._abscisa.clave)
            return
        vieja, rango = self._abscisa, self._zona.rango
        pasar = lambda x: self._conjunto.convertir(x, vieja, nueva)  # El cursor, las marcas y el zoom se llevan al otro eje
        self._cursor_x = pasar(self._cursor_x) or 0.0
        self._medicion.transformar(pasar)
        extremos = [pasar(x) for x in rango] if rango else [None, None]
        self._abscisa = nueva
        self._refrescar(conservar_zoom=False)
        if None not in extremos:
            self._zona.fijar_rango(*extremos)

    def _comprobar_abscisa(self) -> None:
        """Si se estaba en distancia y ya no hay ninguna sesión con SPEED, se vuelve al tiempo."""
        if self._abscisa is not TIEMPO and not self._conjunto.disponible(self._abscisa):
            self._abscisa = TIEMPO
            self._cursor_x = 0.0
            self._medicion.limpiar()
            self.statusBar().showMessage("Sin datos de distancia en las sesiones visibles: se vuelve al eje de tiempo.", 8000)
        self._barra.poner_abscisa(self._abscisa.clave)

    # ----- Medida entre dos puntos -----
    def alternar_medir(self, activo: bool) -> None:
        self._zona.modo_medir(activo)
        if activo:
            self.statusBar().showMessage("Medir: clic en una gráfica para la marca A y otro clic para la B (se pueden arrastrar).", 10000)

    def poner_marca(self, x: float) -> None:
        self._medicion.marcar(x)
        self._actualizar_marcas()
        if self._medicion.completa:
            self._estadisticas.poner_modo(PanelEstadisticas.MEDIDA)  # Las estadísticas pasan a ser las del tramo medido

    def mover_marca(self, i: int, x: float) -> None:
        self._medicion.mover(i, x)
        self._actualizar_marcas()

    def borrar_medida(self) -> None:
        self._medicion.limpiar()
        self._actualizar_marcas()
        if self._estadisticas.modo == PanelEstadisticas.MEDIDA:
            self._estadisticas.poner_modo(PanelEstadisticas.VISIBLE)

    def _actualizar_marcas(self) -> None:
        self._zona.poner_marcas(self._medicion.a, self._medicion.b)
        self._barra.poner_medida(self._lineas_medida())
        self._actualizar_estadisticas()
        self._actualizar_histograma()  # Por si están en «Entre las marcas A y B»
        self._actualizar_dispersion()

    def _lineas_medida(self) -> list[str]:
        """Texto de la medida: posiciones A y B y, por cada sesión visible, tiempo y distancia del tramo."""
        m, ab = self._medicion, self._abscisa
        if m.vacia:
            return []
        if not m.completa:
            return [f"<b>A</b> {ab.formatear(m.a)}  ·  haz clic para colocar B"]
        desde, hasta = m.tramo
        lineas = [f"<b>A</b> {ab.formatear(m.a)}  →  <b>B</b> {ab.formatear(m.b)}  ({ab.formatear_incremento(hasta - desde)})"]
        for s in self._conjunto.visibles:
            t = s.tramo(desde, hasta, ab)
            lineas.append(f"<span style='color:{s.color}; font-size:14px;'>■</span> {s.nombre}:  "
                          f"<b>Δt {formato_duracion(t.dt)}</b>  ·  <b>Δd {formato_distancia(t.dd)}</b>")
        return lineas

    # ----- Circuito y vueltas -----
    def alternar_vuelta(self, ses, numero: int) -> None:
        """Marca o desmarca una vuelta en la tabla: las gráficas pasan a comparar las vueltas marcadas (sin ninguna, las sesiones enteras)."""
        self._conjunto.seleccion.alternar(ses, numero)
        self._reiniciar_eje()
        self._refrescar(sesiones=False, conservar_zoom=False)

    def vuelta_sola(self, ses, numero: int) -> None:
        self._conjunto.seleccion.solo(ses, numero)
        self._reiniciar_eje()
        self._refrescar(sesiones=False, conservar_zoom=False)

    def elegir_vueltas(self, que: str) -> None:
        """Botones «Mejor», «Todas las válidas» y «Ninguna» de la tabla de vueltas."""
        seleccion = self._conjunto.seleccion
        if que == "ninguna":
            seleccion.limpiar()
        else:
            for s in self._conjunto.sesiones_visibles:
                a = s.analisis_vueltas
                seleccion.elegir(s, ([a.mejor.numero] if a.mejor else []) if que == "mejor" else [f.numero for f in a.validas])
        self._reiniciar_eje()
        self._refrescar(sesiones=False, conservar_zoom=False)

    def _reiniciar_eje(self) -> None:
        """Las gráficas han pasado de sesiones enteras a vueltas (o al revés, o a otras vueltas): el eje X cuenta desde otro origen,
        así que el cursor y las marcas de medida (que estaban en el eje anterior) vuelven al principio."""
        self._cursor_x = 0.0
        self._medicion.limpiar()
        if self._estadisticas.modo == PanelEstadisticas.MEDIDA:
            self._estadisticas.poner_modo(PanelEstadisticas.VISIBLE)

    def _vueltas_cambiadas(self, sesiones: list) -> None:
        """Las vueltas (o el circuito) de estas sesiones han cambiado: lo elegido en ellas ya no vale y se rehace todo lo que las usa."""
        for s in sesiones:
            self._conjunto.seleccion.quitar_sesion(s)
        self._conjunto.vueltas_cambiadas()
        self._reiniciar_eje()
        self._refrescar(sesiones=False, conservar_zoom=False)

    def cursor_desde_mapa(self, objeto, i: int) -> None:
        """Clic en el mapa: el cursor va a ese punto del recorrido (también si estaba fijado, porque el clic es una orden explícita)."""
        xs = self._abscisa.valores(objeto)
        if xs is None or not 0 <= i < len(xs):
            self.statusBar().showMessage(f"«{objeto.nombre}» no tiene datos de {self._abscisa.nombre.lower()} (necesita el canal SPEED).", 6000)
            return
        self._cursor_x = float(xs[i])
        self._actualizar_cursor()

    def colocar_linea(self, modo: str, linea: LineaCruce) -> None:
        """Pone la meta (y recalcula las vueltas al cruzarla) o añade un sector, en las sesiones visibles cuyo recorrido pasa por ahí."""
        afectadas = [s for s in self._conjunto.sesiones_visibles if s.trayectoria and s.trayectoria.pasa_cerca(linea.lat, linea.lon)]
        if not afectadas:
            self.statusBar().showMessage("Esa línea no cae sobre el recorrido de ninguna sesión visible.", 8000)
            return
        sin_cruces = []
        for s in afectadas:
            c = s.circuito.copia() if s.circuito else Circuito()
            if modo == "meta":
                c.meta, c.origen = linea, "colocada a mano"
                s.poner_circuito(c, recalcular_vueltas=True)
                if s.origen_vueltas != "al cruzar la meta del circuito":
                    sin_cruces.append(s.nombre)
            else:
                c.sectores.append(linea)
                s.poner_circuito(c)
        if modo == "meta":
            self._vueltas_cambiadas(afectadas)
            self.statusBar().showMessage(("La meta no se cruza en: " + ", ".join(sin_cruces) + " (se dejan sus vueltas anteriores)." if sin_cruces
                                          else "Meta colocada: las vueltas se han vuelto a calcular al cruzarla."), 10000)
        else:
            self._actualizar_circuito()  # Los tiempos de sector cambian, pero las vueltas (y las elegidas) siguen siendo las mismas
            self.statusBar().showMessage(f"Sector añadido ({len(afectadas[0].circuito.sectores)} en total). Sigue haciendo clic para añadir más, o pulsa «+ Sector» para terminar.", 10000)

    def quitar_sectores(self) -> None:
        for s in self._conjunto.sesiones_visibles:
            if s.circuito and s.circuito.sectores:
                c = s.circuito.copia()
                c.sectores = []
                s.poner_circuito(c)
        self._actualizar_circuito()

    def restaurar_vueltas(self) -> None:
        cambiadas = [s for s in self._conjunto.sesiones_visibles if s.vueltas_restaurables]
        for s in cambiadas:
            s.restaurar_vueltas()
        self._vueltas_cambiadas(cambiadas)

    def guardar_circuito(self) -> None:
        """Guarda la meta y los sectores con un nombre en la base de circuitos (se reconocen al abrir otras sesiones por el mismo sitio)."""
        ses = next((s for s in self._conjunto.sesiones_visibles if s.circuito and s.circuito.meta is not None), None)
        if ses is None:
            self.statusBar().showMessage("Coloca primero la meta del circuito (botón «Meta»).", 8000)
            return
        inicial = ses.circuito.nombre or str(ses.perfil.get("circuito") or "")
        nombre, aceptado = QtWidgets.QInputDialog.getText(self, "Guardar circuito", "Nombre del circuito:", text=inicial)
        nombre = nombre.strip()
        if not aceptado or not nombre:
            return
        if nombre in self._circuitos and QtWidgets.QMessageBox.question(
                self, "Guardar circuito", f"Ya hay un circuito guardado con el nombre «{nombre}». ¿Sustituirlo?") != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        circuito = ses.circuito.copia()
        circuito.nombre = nombre
        self._circuitos.poner(circuito)
        for s in self._conjunto.sesiones_visibles:  # Las sesiones de este mismo circuito pasan a llamarse igual
            if s.circuito and s.circuito.meta is not None and s.trayectoria and s.trayectoria.pasa_cerca(circuito.meta.lat, circuito.meta.lon):
                s.circuito.nombre = nombre
        try:
            self._circuitos.guardar(archivo_circuitos())
            self.statusBar().showMessage(f"Circuito «{nombre}» guardado: se reconocerá al abrir sesiones por el mismo sitio.", 10000)
        except OSError as e:
            self.statusBar().showMessage(f"El circuito está en el programa pero no se ha podido guardar en disco: {e}", 15000)

    def _actualizar_lineas_vuelta(self) -> None:
        """Con sesiones enteras en las gráficas, marca donde empieza cada vuelta de la primera sesión visible que las tenga
        (comparando vueltas no hace falta: cada gráfica ya es una vuelta)."""
        lineas = []
        ref = next((s for s in self._conjunto.visibles if s.vueltas), None) if not self._conjunto.seleccion else None
        for v in (ref.vueltas[1:] if ref else []):  # La primera vuelta empieza donde empieza la sesión: no lleva línea
            x = v.inicio if self._abscisa is TIEMPO else ref.distancia_en(v.inicio)
            if x is not None:
                lineas.append((x, f"V{v.numero}"))
        self._zona.poner_vueltas(lineas)

    def _actualizar_circuito(self) -> None:
        if self._pestanas.currentWidget() is self._circuito:  # Solo se dibuja si se está viendo
            self._circuito.actualizar(self._conjunto)
            self._circuito.poner_cursor(self._conjunto, self._cursor_x, self._abscisa, self._disposicion.canales)

    # ----- Pantalla -----
    def _refrescar(self, sesiones: bool = True, conservar_zoom: bool = True) -> None:
        if sesiones:
            self._panel.mostrar_sesiones(self._conjunto)
        self._comprobar_abscisa()
        self._barra.permitir_distancia(self._conjunto.disponible(DISTANCIA))
        self._panel.mostrar_canales(self._conjunto, self._disposicion, self._escalas)
        self._zona.reconstruir(self._conjunto, self._disposicion, self._escalas, self._abscisa, conservar_zoom)
        self._cursor_x = min(self._cursor_x, self._conjunto.extension_visible(self._abscisa))
        self._actualizar_cursor()
        self._avisar_sin_distancia()
        self._informe.poner_sesiones([s.nombre for s in self._conjunto])
        self._actualizar_informe()
        self._actualizar_marcas()  # También redibuja las estadísticas y el histograma
        self._actualizar_lineas_vuelta()
        self._vueltas.actualizar(self._conjunto)
        self._actualizar_circuito()

    def _avisar_sin_distancia(self) -> None:
        if self._abscisa is DISTANCIA:
            sin = [s.nombre for s in self._conjunto.visibles if s.distancia is None]
            if sin:
                self.statusBar().showMessage(f"No se dibuja en distancia (sin canal SPEED): {', '.join(sin)}", 10000)

    def _mover_cursor(self, x: float) -> None:
        if not self._cabecera.cursor_fijo:
            self._cursor_x = max(0.0, x)
            self._actualizar_cursor()

    def _actualizar_cursor(self) -> None:
        self._cabecera.poner_posicion(self._abscisa.formatear(self._cursor_x))
        self._zona.poner_cursor(self._conjunto, self._cursor_x, self._abscisa)
        self._panel.actualizar_valores(self._conjunto, self._cursor_x, self._abscisa)
        if self._pestanas.currentWidget() is self._circuito:
            self._circuito.poner_cursor(self._conjunto, self._cursor_x, self._abscisa, self._disposicion.canales)

    def _cambio_pestana(self, i: int) -> None:
        pestana = self._pestanas.widget(i)
        self._cabecera.modo_tiempo(pestana is self._pestana_tiempo)  # Zoom y cursor solo tienen sentido en la pestaña de gráficas
        if pestana is self._informe:
            self._actualizar_informe()
        elif pestana is self._histograma:
            self._actualizar_histograma()
        elif pestana is self._dispersion:
            self._actualizar_dispersion()
        elif pestana is self._circuito:
            self._actualizar_circuito()

    def _actualizar_informe(self) -> None:
        self._informe.actualizar(self._conjunto, self._disposicion.canales, self._zona.rango, self._abscisa)

    def _actualizar_histograma(self) -> None:
        if self._pestanas.currentWidget() is self._histograma:  # Solo se calcula si se está viendo
            self._histograma.actualizar(self._conjunto, self._disposicion.canales, self._abscisa, self._zona.rango, self._medicion.tramo)

    def _actualizar_dispersion(self) -> None:
        if self._pestanas.currentWidget() is self._dispersion:
            self._dispersion.actualizar(self._conjunto, self._disposicion.canales, self._abscisa, self._zona.rango, self._medicion.tramo)

    def _actualizar_estadisticas(self) -> None:
        self._estadisticas.actualizar(self._conjunto, self._disposicion.canales, self._abscisa, self._zona.rango, self._medicion.tramo)
