"""Modelo de datos del analizador (sin interfaz gráfica): las sesiones (de un CSV de la STM32 o de un .xrk de RaceStudio3) y el conjunto de sesiones cargadas."""
from __future__ import annotations

import copy
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from comun.canales import CANAL_VELOCIDAD, Canal, canal, registrar_externo
from .colores import Gama, como_gama
from .circuito import BaseCircuitos, Circuito, Trayectoria, Vuelta  # noqa: F401 (Vuelta se reexporta: antes estaba aquí)
from .lector_xrk import leer_xrk
from .perfil import PerfilRodada
from .vueltas import AnalisisVueltas, SeleccionVueltas

COLUMNAS_TIEMPO = ("t_rx", "t")  # Columnas del CSV que son tiempo y no canales


def formato_tiempo(seg: float | None) -> str:
    """Segundos -> texto m:ss.mmm (como RaceStudio: 0:17.341)."""
    if seg is None or not np.isfinite(seg):
        return "—"
    m, resto = divmod(int(round(max(0.0, float(seg)) * 1000)), 60000)
    s, ms = divmod(resto, 1000)
    return f"{m}:{s:02d}.{ms:03d}"


def _fecha(texto: str) -> datetime | None:
    try:
        return datetime.fromisoformat(texto)
    except ValueError:
        return None


def formato_duracion(seg: float | None) -> str:
    """Diferencia de tiempo como texto corto: 2.760 s (o m:ss.mmm si pasa del minuto)."""
    if seg is None or not np.isfinite(seg):
        return "—"
    return f"{seg:.3f} s" if abs(seg) < 60 else formato_tiempo(seg)


def formato_distancia(m: float | None) -> str:
    """Metros como texto: 154.2 m (o 1.234 km si pasa del kilómetro)."""
    if m is None or not np.isfinite(m):
        return "—"
    return f"{m:.1f} m" if abs(m) < 1000 else f"{m / 1000:.3f} km"


class Abscisa:
    """Qué va en el eje horizontal de las gráficas. Cada tipo sabe sacar sus valores de una sesión y escribirlos.

    Es la clase base: TIEMPO y DISTANCIA (abajo) son sus dos versiones. Añadir otro eje = otra subclase.
    """

    clave = ""
    nombre = ""
    unidad = ""
    tolerancia = 0.0  # Cuánto se sigue dando dato por fuera del primer/último valor de una sesión
    zoom_minimo = 1.0  # Lo más que se puede acercar el zoom (ancho mínimo visible del eje)

    @property
    def etiqueta(self) -> str:
        return f"{self.nombre} [{self.unidad}]"

    def valores(self, ses: Sesion) -> np.ndarray | None:
        """Eje X de la sesión (creciente), o None si esta sesión no tiene datos para este eje."""
        raise NotImplementedError

    def formatear(self, x: float | None) -> str:
        """Posición como texto (cursor y marcas)."""
        raise NotImplementedError

    def formatear_incremento(self, dx: float | None) -> str:
        """Diferencia entre dos posiciones como texto."""
        raise NotImplementedError

    def marcas_eje(self, valores, espaciado: float) -> list[str]:
        """Textos de las marcas del eje horizontal (por defecto, la posición completa)."""
        return [self.formatear(v) for v in valores]


class AbscisaTiempo(Abscisa):
    clave, nombre, unidad, tolerancia, zoom_minimo = "tiempo", "Tiempo", "s", 0.5, 0.5

    def valores(self, ses):
        return ses.t

    def formatear(self, x):
        return formato_tiempo(x)

    def formatear_incremento(self, dx):
        return formato_duracion(dx)


class AbscisaDistancia(Abscisa):
    clave, nombre, unidad, tolerancia, zoom_minimo = "distancia", "Distancia", "m", 5.0, 5.0

    def valores(self, ses):
        return ses.distancia

    def formatear(self, x):
        return formato_distancia(x)

    def formatear_incremento(self, dx):
        return formato_distancia(dx)

    def marcas_eje(self, valores, espaciado):
        decimales = 0 if espaciado >= 1 else min(4, int(np.ceil(-np.log10(max(espaciado, 1e-4)))))
        return [f"{v:.{decimales}f}" for v in valores]


TIEMPO = AbscisaTiempo()
DISTANCIA = AbscisaDistancia()
ABSCISAS = (TIEMPO, DISTANCIA)


@dataclass(frozen=True)
class Tramo:
    """Lo que ha tardado y recorrido una sesión entre dos puntos del eje X (None = el tramo cae fuera de la sesión o falta dato)."""

    dt: float | None  # segundos
    dd: float | None  # metros


class Sesion:
    """Una sesión = un archivo de telemetría ya leído, con su eje de tiempo en segundos y todos sus canales con la misma longitud.

    Es la clase base: cada tipo de archivo es una subclase (SesionCSV, SesionXRK) que solo sabe rellenar t y canales en _cargar().
    Todo lo demás (distancia, estadísticas, canales matemáticos, perfil de rodada) es común y no se entera de dónde vienen los datos.
    """

    origen = ""        # De dónde vienen los datos (para rotular la lista de canales)
    descripcion = ""   # Cómo se llama el tipo de archivo en el cuadro de abrir
    sufijos: tuple[str, ...] = ()

    def __init__(self, ruta: str | Path, gama: Gama | str):
        self.ruta = Path(ruta).resolve()
        self.nombre = self.ruta.stem
        self.gama = como_gama(gama)  # Familia de colores: un tono por canal de cada gráfica (ver colores.py)
        self.visible = True
        self.aviso: str | None = None     # Texto si ha habido algo raro con el tiempo
        self.inicio: datetime | None = None
        self.t: np.ndarray = np.empty(0)
        self.canales: dict[str, np.ndarray] = {}
        self.vueltas: list[Vuelta] = []   # Las trae el registrador (.xrk) o salen de cruzar la meta del circuito
        self.origen_vueltas = ""          # De dónde salen las vueltas (texto para el usuario)
        self.circuito: Circuito | None = None  # Meta y sectores (ver circuito.py)
        self.padre: Sesion | None = None  # Si esta sesión es el recorte de una vuelta de otra, cuál; y qué vuelta
        self.numero_vuelta: int | None = None
        self._trayectoria: Trayectoria | None = None
        self._trayectoria_calculada = False
        self._analisis: AnalisisVueltas | None = None
        self._tiempo_real = True          # False si el eje de tiempo es solo el número de muestra
        self.derivados: set[str] = set()  # Nombres de los canales de «canales» que no vienen del archivo sino que están calculados
        self._pesos: np.ndarray | None = None
        self.perfil = PerfilRodada.cargar(ruta)  # Datos de la rodada (piloto, condiciones...), guardados junto al archivo
        self._distancia: np.ndarray | None = None
        self._distancia_calculada = False
        self._cargar()
        self._vueltas_archivo = (list(self.vueltas), self.origen_vueltas)  # Las del archivo, por si se sustituyen por las de una meta puesta a mano
        if self.trayectoria and self.vueltas:  # Con las vueltas del registrador se deduce dónde está la meta
            self.circuito = Circuito.deducir(self.trayectoria, self.vueltas, self.perfil.get("circuito") or "")

    def _cargar(self) -> None:
        """Lee el archivo y rellena t, canales (y, si los hay, inicio y vueltas). Lanza OSError o ValueError si no se puede."""
        raise NotImplementedError

    def detalle(self) -> str:
        """Texto emergente de la lista de sesiones: dónde está el archivo y qué contiene."""
        lineas = [str(self.ruta), f"{len(self.t)} muestras"]
        if self.vueltas:
            lineas.append(f"{len(self.vueltas)} vueltas" + (f" ({self.origen_vueltas})" if self.origen_vueltas else ""))
        if self.trayectoria:
            lineas.append(f"Con posición GPS ({self.trayectoria.n_validas} puntos)")
        return "\n".join(lineas)

    def guardar_perfil(self) -> None:
        """Guarda el perfil de rodada junto al archivo (lanza OSError si no se puede escribir)."""
        self.perfil.guardar(self.ruta)

    # ----- Circuito y vueltas -----
    @property
    def trayectoria(self) -> Trayectoria | None:
        """Recorrido GPS de la sesión (para el mapa y las vueltas), o None si no tiene canales de posición o no hay tiempo real."""
        if not self._trayectoria_calculada:
            self._trayectoria = Trayectoria.desde_canales(self.t, self.canales) if self._tiempo_real else None
            self._trayectoria_calculada = True
        return self._trayectoria

    @property
    def analisis_vueltas(self) -> AnalisisVueltas:
        """Las vueltas medidas (tiempos, válidas, mejor, sectores...). Se recalcula si cambian las vueltas o el circuito."""
        if self._analisis is None:
            self._analisis = AnalisisVueltas(self)
        return self._analisis

    def poner_circuito(self, circuito: Circuito | None, recalcular_vueltas: bool = False) -> None:
        """Cambia el circuito (meta y sectores). Con «recalcular_vueltas», las vueltas se vuelven a sacar de cruzar la meta
        (si no sale ninguna, se dejan las que había)."""
        self.circuito = circuito
        self._analisis = None
        if recalcular_vueltas and circuito and self.trayectoria:
            nuevas = circuito.detectar_vueltas(self.trayectoria)
            if nuevas:
                self.vueltas, self.origen_vueltas = nuevas, "al cruzar la meta del circuito"

    def restaurar_vueltas(self) -> None:
        """Vuelve a las vueltas que traía el archivo (p. ej. las del registrador, si se habían sustituido por las de una meta puesta a mano).
        La meta vuelve a donde se cortaban esas vueltas; los sectores se conservan."""
        self.vueltas, self.origen_vueltas = list(self._vueltas_archivo[0]), self._vueltas_archivo[1]
        if self.circuito is not None and self.trayectoria is not None:
            original = Circuito.deducir(self.trayectoria, self.vueltas)
            if original is not None:
                self.circuito = self.circuito.copia()
                self.circuito.meta, self.circuito.origen = original.meta, original.origen
        self._analisis = None

    @property
    def vueltas_sustituidas(self) -> bool:
        """True si las vueltas ya no son las del archivo (se han vuelto a calcular con otra meta)."""
        return self.vueltas != self._vueltas_archivo[0]

    @property
    def vueltas_restaurables(self) -> bool:
        """True si se puede volver a las vueltas del archivo: se han sustituido y el archivo traía alguna (un CSV con GPS no las trae)."""
        return self.vueltas_sustituidas and bool(self._vueltas_archivo[0])

    def distancia_en(self, instante: float) -> float | None:
        """Distancia recorrida (m) en un instante de la sesión; None si no hay distancia o el instante cae más de medio segundo fuera
        (la última vuelta de un .xrk puede acabar unos milisegundos después de la última muestra)."""
        d = self.distancia
        if d is None or not len(self.t) or instante < self.t[0] - 0.5 or instante > self.t[-1] + 0.5:
            return None
        return float(np.interp(instante, self.t, d))

    @property
    def color(self) -> str:
        """Color base de la sesión (el primer tono de su gama): el de su cuadradito, el mapa, el histograma, la dispersión..."""
        return self.gama.base

    def recorte(self, vuelta: Vuelta, nombre: str, gama: Gama) -> "Sesion | None":
        """Una sesión nueva con solo una vuelta, para compararla con otras: su tiempo y su distancia cuentan desde el inicio de la vuelta
        (los datos no se copian, son un tramo de los de esta sesión). None si la vuelta tiene menos de dos muestras."""
        i, j = int(np.searchsorted(self.t, vuelta.inicio, "left")), int(np.searchsorted(self.t, vuelta.fin, "right"))
        if j - i < 2:
            return None
        r = copy.copy(self)
        r.nombre, r.gama, r.visible = nombre, gama, True
        r.t = self.t[i:j] - vuelta.inicio
        r.canales = {n: v[i:j] for n, v in self.canales.items()}
        r.vueltas, r.origen_vueltas = [Vuelta(vuelta.numero, 0.0, vuelta.duracion, vuelta.tipo)], ""
        r.padre, r.numero_vuelta = self, vuelta.numero
        r.inicio = self.inicio + timedelta(seconds=vuelta.inicio) if self.inicio else None
        r.derivados = set(self.derivados)
        r._distancia, r._distancia_calculada, r._pesos, r._analisis = None, False, None, None
        r._trayectoria, r._trayectoria_calculada = (self.trayectoria.recortar(i, j, vuelta.inicio) if self.trayectoria else None), True
        return r

    # ----- Canales calculados (matemáticos) -----
    def poner_derivado(self, nombre: str, valores: np.ndarray) -> bool:
        """Añade (o actualiza) un canal calculado. False si ese nombre es un canal del archivo: no se pisan los datos reales."""
        if nombre in self.canales and nombre not in self.derivados:
            return False
        self.canales[nombre] = valores
        self.derivados.add(nombre)
        return True

    def quitar_derivado(self, nombre: str) -> None:
        if nombre in self.derivados:
            self.canales.pop(nombre, None)
            self.derivados.discard(nombre)

    # ----- Consultas -----
    @property
    def duracion(self) -> float:
        return float(self.t[-1]) if len(self.t) else 0.0

    @property
    def distancia(self) -> np.ndarray | None:
        """Distancia recorrida (m) en cada muestra: integral de SPEED en el tiempo. None si no se puede calcular."""
        if not self._distancia_calculada:
            self._distancia = self._integrar_velocidad()
            self._distancia_calculada = True
        return self._distancia

    def _integrar_velocidad(self) -> np.ndarray | None:
        v = self.canales.get(CANAL_VELOCIDAD)
        if v is None or not self._tiempo_real:  # Sin velocidad, o sin tiempo real (el número de muestra no es tiempo)
            return None
        validos = np.isfinite(v)
        if not validos.any():
            return None
        v = np.interp(self.t, self.t[validos], v[validos])  # Los huecos (NaN) se rellenan uniendo los datos vecinos
        v = np.clip(v, 0.0, None) / 3.6                     # km/h -> m/s; sin negativos, para que la distancia nunca retroceda
        return np.concatenate(([0.0], np.cumsum(0.5 * (v[1:] + v[:-1]) * np.diff(self.t))))  # Regla del trapecio

    def extension(self, abscisa: Abscisa = TIEMPO) -> float:
        """Último valor del eje X de la sesión (su duración en tiempo, su longitud en distancia); 0 si no hay eje."""
        xs = abscisa.valores(self)
        return float(xs[-1]) if xs is not None and len(xs) else 0.0

    def indice_en(self, x: float, abscisa: Abscisa = TIEMPO) -> int | None:
        """Índice de la muestra más cercana a la posición x del eje (None si x cae fuera de la sesión o no hay eje)."""
        xs = abscisa.valores(self)
        if xs is None or not len(xs) or x < xs[0] - abscisa.tolerancia or x > xs[-1] + abscisa.tolerancia:
            return None
        i = min(int(np.searchsorted(xs, x)), len(xs) - 1)
        if i > 0 and abs(xs[i - 1] - x) <= abs(xs[i] - x):
            i -= 1
        return i

    def valor_en(self, nombre: str, x: float, abscisa: Abscisa = TIEMPO) -> float | None:
        """Valor del canal en la muestra más cercana a la posición x del eje (None si no hay dato)."""
        y, i = self.canales.get(nombre), self.indice_en(x, abscisa)
        return None if y is None or i is None or np.isnan(y[i]) else float(y[i])

    def estadisticas(self, nombre: str, rango: tuple[float, float] | None = None,
                     abscisa: Abscisa = TIEMPO) -> tuple[float, float, float] | None:
        """(mínimo, máximo, media) del canal, en toda la sesión o solo en el tramo «rango» (en unidades del eje X)."""
        y, xs = self.canales.get(nombre), abscisa.valores(self)
        if y is None or xs is None:
            return None
        if rango is not None:  # El eje X es creciente: basta cortar entre dos posiciones (más rápido que una máscara)
            y = y[int(np.searchsorted(xs, rango[0], "left")):int(np.searchsorted(xs, rango[1], "right"))]
        y = y[np.isfinite(y)]
        return (float(y.min()), float(y.max()), float(y.mean())) if len(y) else None

    @property
    def pesos_tiempo(self) -> np.ndarray:
        """Segundos que representa cada muestra (la mitad del hueco con cada vecina). Un hueco enorme (el registro se paró) cuenta como mucho 5 veces lo normal."""
        if self._pesos is None:
            n = len(self.t)
            dt = np.gradient(self.t) if n > 1 else np.ones(n)
            normal = float(np.median(dt[dt > 0])) if np.any(dt > 0) else 1.0
            self._pesos = np.clip(dt, 0.0, 5.0 * normal)
        return self._pesos

    def muestras(self, nombre: str, rango: tuple[float, float] | None = None,
                 abscisa: Abscisa = TIEMPO) -> tuple[np.ndarray, np.ndarray] | None:
        """(valores, segundos que representa cada uno) del canal, solo las muestras con dato y, si se indica, dentro del tramo «rango»."""
        y, xs = self.canales.get(nombre), abscisa.valores(self)
        if y is None or xs is None:
            return None
        peso = self.pesos_tiempo
        if rango is not None:
            a, b = int(np.searchsorted(xs, rango[0], "left")), int(np.searchsorted(xs, rango[1], "right"))
            y, peso = y[a:b], peso[a:b]
        bien = np.isfinite(y)
        return y[bien], peso[bien]

    def pares(self, canal_x: str, canal_y: str, rango: tuple[float, float] | None = None,
              abscisa: Abscisa = TIEMPO) -> tuple[np.ndarray, np.ndarray] | None:
        """(x, y) de las muestras en las que hay dato de los dos canales y, si se indica, dentro del tramo «rango»."""
        x, y, xs = self.canales.get(canal_x), self.canales.get(canal_y), abscisa.valores(self)
        if x is None or y is None or xs is None:
            return None
        if rango is not None:
            a, b = int(np.searchsorted(xs, rango[0], "left")), int(np.searchsorted(xs, rango[1], "right"))
            x, y = x[a:b], y[a:b]
        bien = np.isfinite(x) & np.isfinite(y)
        return x[bien], y[bien]

    def convertir(self, x: float, de: Abscisa, a: Abscisa) -> float | None:
        """Pasa una posición de un eje a otro (p. ej. de metros a segundos). None si cae fuera de la sesión o falta el eje."""
        origen, destino = de.valores(self), a.valores(self)
        if origen is None or destino is None or not len(origen) or x < origen[0] or x > origen[-1]:
            return None
        return float(np.interp(x, origen, destino))

    def tramo(self, desde: float, hasta: float, abscisa: Abscisa) -> Tramo:
        """Tiempo y distancia que recorre la sesión entre dos posiciones del eje X (desde <= hasta)."""
        def diferencia(destino: Abscisa) -> float | None:
            a, b = self.convertir(desde, abscisa, destino), self.convertir(hasta, abscisa, destino)
            return None if a is None or b is None else b - a
        return Tramo(diferencia(TIEMPO), diferencia(DISTANCIA))


class SesionCSV(Sesion):
    """Sesión de un CSV grabado con la STM32 (columnas t y t_rx, y un canal por columna)."""

    origen, descripcion, sufijos = "STM32F407", "CSV de la STM32", (".csv",)

    def _cargar(self) -> None:
        cabecera, filas = self._leer_csv(self.ruta)
        numericas, textos = self._separar_columnas(cabecera, filas)
        trx = textos.get("t_rx")
        if trx is not None:
            self.inicio = _fecha(trx[0])
        self.t = self._eje_tiempo(numericas.get("t"), trx, len(filas))
        self.canales = {n: v for n, v in numericas.items()
                        if n and n not in COLUMNAS_TIEMPO and not np.isnan(v).all()}
        if not self.canales:
            raise ValueError("no se ha encontrado ningún canal con datos numéricos (¿es un CSV de telemetría?)")

    # ----- Lectura -----
    @staticmethod
    def _leer_csv(ruta: Path) -> tuple[list[str], list[list[str]]]:
        with ruta.open(newline="", encoding="utf-8-sig") as f:
            lector = csv.reader(f)
            cabecera = [c.strip() for c in next(lector, [])]
            filas = [r for r in lector if r]  # Se saltan las líneas vacías
        if not cabecera:
            raise ValueError("el archivo está vacío")
        if not filas:
            raise ValueError("el archivo no contiene datos")
        return cabecera, filas

    @staticmethod
    def _separar_columnas(cabecera, filas) -> tuple[dict[str, np.ndarray], dict[str, np.ndarray]]:
        """Columnas numéricas (celdas vacías = NaN) y columnas de texto (como t_rx)."""
        numericas, textos = {}, {}
        for j, nombre in enumerate(cabecera):
            col = np.array([r[j].strip() if j < len(r) else "" for r in filas], dtype=str)
            try:
                numericas[nombre] = np.where(col == "", "nan", col).astype(float)
            except ValueError:
                textos[nombre] = col
        return numericas, textos

    # Unidad de la columna t: el firmware la envía en décimas de segundo; los CSV anteriores a diciembre de 2026, en milisegundos.
    # Se distingue por el paso entre muestras: a 5 Hz son 2 décimas o 200 ms (se cambia de unidad a partir de PASO_MINIMO_MS).
    PASO_MINIMO_MS = 20

    def _eje_tiempo(self, t, trx, n) -> np.ndarray:
        """Usa t (décimas de segundo de la STM32, o ms en los CSV antiguos); si no sirve, t_rx; si tampoco, el número de muestra (y deja un aviso)."""
        if t is not None and len(t) > 1 and not np.isnan(t).any() and np.all(np.diff(t) >= 0):
            pasos = np.diff(t)
            paso = float(np.median(pasos[pasos > 0])) if (pasos > 0).any() else 0.0
            divisor = 1000.0 if paso >= self.PASO_MINIMO_MS else 10.0
            return (t - t[0]) / divisor
        motivo = "no hay columna t" if t is None else "t no es creciente (¿se reinició la STM32?) o tiene huecos"
        segundos = self._segundos_desde_trx(trx)
        if segundos is not None:
            self.aviso = f"{self.nombre}: {motivo}; se usa t_rx como eje de tiempo"
            return segundos
        self.aviso = f"{self.nombre}: {motivo} y t_rx no es válido; se usa el número de muestra como tiempo"
        self._tiempo_real = False
        return np.arange(n, dtype=float)

    @staticmethod
    def _segundos_desde_trx(trx) -> np.ndarray | None:
        if trx is None:
            return None
        fechas = [_fecha(s) for s in trx]
        if None in fechas:
            return None
        seg = np.array([f.timestamp() for f in fechas])
        return None if np.any(np.diff(seg) < 0) else seg - seg[0]


class SesionXRK(Sesion):
    """Sesión de un .xrk de RaceStudio3 / AiM: todos sus canales pasados a un eje de tiempo común (ver lector_xrk).

    Para la distancia, el canal SPEED (km/h) se saca de la velocidad GPS, o de la de rueda si no hay GPS.
    Los datos del registro (piloto, moto, circuito, fecha...) rellenan el perfil de rodada si no hay uno guardado.
    """

    origen, descripcion, sufijos = "RaceStudio3", "RaceStudio3 / AiM", (".xrk",)
    FUENTES_VELOCIDAD = (("GPS Speed", 3.6), ("Speed1", 1.0))  # (canal del .xrk, factor para pasarlo a km/h), por orden de preferencia
    DATOS_DEL_PERFIL = (("piloto", "Driver"), ("moto", "Vehicle"), ("titulo", "Session"), ("circuito", "Venue"))  # Campo del perfil <- dato del registro
    EXTRAS_DEL_PERFIL = (("Campeonato", "Series"), ("Dispositivo", "Device Name"), ("ID del registrador", "Logger ID"),
                         ("Comentario", "Long Comment"))

    def _cargar(self) -> None:
        datos = leer_xrk(self.ruta)
        self.t, self.canales, self.inicio = datos.t, datos.canales, datos.inicio
        self.vueltas = [Vuelta(v.numero, v.inicio, v.fin, v.tipo) for v in datos.vueltas]
        self.origen_vueltas = "del registrador"
        self.origen_velocidad = self._poner_velocidad()
        for nombre in self.canales:  # Cada canal con la unidad y los decimales que trae el archivo (si el catálogo no los tiene ya)
            registrar_externo(Canal(nombre, nombre, datos.unidades.get(nombre, ""), datos.decimales.get(nombre)))
        if not self.perfil:  # Un perfil guardado por el usuario manda; si no hay, se usan los datos del registro (y no se guarda nada hasta que él lo pida)
            self.perfil = self._perfil_del_registro(datos.metadatos)

    def detalle(self) -> str:
        fuente = f"\nDistancia calculada con: {self.origen_velocidad}" if self.origen_velocidad else "\nSin velocidad: no hay eje de distancia"
        return super().detalle() + fuente

    def _poner_velocidad(self) -> str | None:
        """Crea el canal SPEED (km/h) a partir de la primera fuente de velocidad que tenga datos. Devuelve cuál ha usado."""
        for nombre, factor in self.FUENTES_VELOCIDAD:
            v = self.canales.get(nombre)
            if v is not None and np.nanmax(v) > 0:
                velocidad = v * factor
                con_dato = np.flatnonzero(np.isfinite(velocidad))
                velocidad[:con_dato[0]] = 0.0  # Antes de que haya dato (p. ej. el GPS aún sin fix) se da la moto por parada: así la distancia no arranca con metros inventados
                self.canales[CANAL_VELOCIDAD] = velocidad
                return nombre
        return None

    def _perfil_del_registro(self, meta: dict) -> PerfilRodada:
        perfil = PerfilRodada()
        for clave, dato in self.DATOS_DEL_PERFIL:
            perfil.poner_flexible(clave, str(meta.get(dato) or ""))
        if self.inicio:
            perfil.poner("fecha", self.inicio.strftime("%d/%m/%Y"))
            perfil.poner("hora", self.inicio.strftime("%H:%M"))
        for etiqueta, dato in self.EXTRAS_DEL_PERFIL:
            if meta.get(dato) not in (None, ""):
                perfil.poner_extra(etiqueta, str(meta[dato]))
        return perfil


FORMATOS: tuple[type[Sesion], ...] = (SesionCSV, SesionXRK)  # Tipos de archivo que sabe abrir el analizador (añadir uno = otra subclase aquí)


def sufijos_admitidos() -> tuple[str, ...]:
    return tuple(suf for f in FORMATOS for suf in f.sufijos)


def filtro_archivos() -> str:
    """Texto de filtro para el cuadro de abrir archivos: todos los tipos juntos, cada uno por separado y «todos»."""
    todos = " ".join(f"*{suf}" for suf in sufijos_admitidos())
    cada_uno = ";;".join(f"{f.descripcion} ({' '.join('*' + suf for suf in f.sufijos)})" for f in FORMATOS)
    return f"Telemetría ({todos});;{cada_uno};;Todos los archivos (*)"


def abrir_sesion(ruta: str | Path, gama: Gama | str) -> Sesion:
    """Lee un archivo con la clase que corresponde a su extensión. Lanza OSError/ValueError si no se puede."""
    sufijo = Path(ruta).suffix.lower()
    for formato in FORMATOS:
        if sufijo in formato.sufijos:
            return formato(ruta, gama)
    raise ValueError(f"formato no admitido ({sufijo or 'sin extensión'}): usa {' o '.join(sufijos_admitidos())}.")


class ConjuntoSesiones:
    """Las sesiones cargadas, la lista unida de sus canales y cómo se escribe cada valor."""

    def __init__(self, gamas: list[Gama | str], gamas_vuelta: list[Gama | str] | None = None, circuitos: BaseCircuitos | None = None):
        self._gamas = [como_gama(g) for g in gamas]
        self._sesiones: list[Sesion] = []
        self._canales: list[str] = []
        self._entero: dict[str, bool] = {}  # canal -> True si todos sus datos son enteros
        self.seleccion = SeleccionVueltas([como_gama(g) for g in gamas_vuelta] if gamas_vuelta else self._gamas)  # Vueltas que se comparan en las gráficas
        self.circuitos = circuitos if circuitos is not None else BaseCircuitos()  # Circuitos guardados (se reconocen al abrir una sesión con GPS)
        self._recortes: dict[tuple[int, int], Sesion | None] = {}  # (sesión, vuelta) -> su recorte, para no rehacerlo en cada consulta

    def __iter__(self):
        return iter(self._sesiones)

    def __len__(self):
        return len(self._sesiones)

    def __getitem__(self, i) -> Sesion:
        return self._sesiones[i]

    @property
    def canales(self) -> list[str]:
        return list(self._canales)

    @property
    def derivados(self) -> list[str]:
        """Canales calculados (matemáticos) presentes en alguna sesión."""
        return [c for c in self._canales if any(c in s.derivados for s in self._sesiones)]

    @property
    def origen(self) -> str:
        """De dónde vienen los datos de las sesiones cargadas («STM32F407», «RaceStudio3» o las dos)."""
        return " + ".join(dict.fromkeys(s.origen for s in self._sesiones))

    @property
    def reales(self) -> list[str]:
        """Canales que vienen de los archivos."""
        calculados = set(self.derivados)
        return [c for c in self._canales if c not in calculados]

    @property
    def visibles(self) -> list[Sesion]:
        """Lo que se dibuja: las sesiones visibles enteras o, si se han elegido vueltas, esas vueltas de las sesiones visibles
        (cada una como una sesión que empieza en 0, con el color de la vuelta)."""
        if not self.seleccion:
            return [s for s in self._sesiones if s.visible]
        vistas = [self._recorte(s, n) for s, n in self.seleccion if s.visible]
        return [v for v in vistas if v is not None]

    @property
    def sesiones_visibles(self) -> list[Sesion]:
        """Las sesiones visibles enteras (aunque haya vueltas elegidas)."""
        return [s for s in self._sesiones if s.visible]

    def _recorte(self, ses: Sesion, numero: int) -> Sesion | None:
        clave = (id(ses), numero)
        if clave not in self._recortes:
            vuelta = next((v for v in ses.vueltas if v.numero == numero), None)
            gama = self.seleccion.gama(ses, numero)
            self._recortes[clave] = ses.recorte(vuelta, f"{ses.nombre} · V{numero}", gama) if vuelta and gama else None
        recorte = self._recortes[clave]
        gama = self.seleccion.gama(ses, numero)
        if recorte is not None and gama is not None and recorte.gama != gama:  # Su gama cambió (al quitar otras vueltas o a mano)
            recorte.gama = gama
        return recorte

    def vueltas_cambiadas(self) -> None:
        """Hay que llamarla cuando cambian las vueltas o el circuito de una sesión: se rehacen los recortes y se quita de la selección lo que ya no existe."""
        self.seleccion.conservar_existentes(self._sesiones)
        self._recortes.clear()

    def extension_visible(self, abscisa: Abscisa = TIEMPO) -> float:
        """Lo más largo que llega el eje X entre las sesiones visibles (nunca 0, para poder dibujar)."""
        return max((s.extension(abscisa) for s in self.visibles), default=0.0) or 1.0

    def disponible(self, abscisa: Abscisa) -> bool:
        """True si alguna sesión visible tiene datos para ese eje (la distancia necesita el canal SPEED)."""
        return any(abscisa.valores(s) is not None for s in self.visibles)

    def convertir(self, x: float, de: Abscisa, a: Abscisa) -> float | None:
        """Pasa una posición de un eje a otro con la primera sesión visible que lo permita."""
        return next((r for r in (s.convertir(x, de, a) for s in self.visibles) if r is not None), None)

    def cargar(self, ruta: str | Path) -> Sesion | None:
        """Carga un archivo (CSV o .xrk); devuelve None si ya estaba cargado. Lanza OSError/ValueError si no se puede leer."""
        if any(s.ruta == Path(ruta).resolve() for s in self._sesiones):
            return None
        usadas = [s.gama for s in self._sesiones]
        gama = next((g for g in self._gamas if g not in usadas), self._gamas[len(self._sesiones) % len(self._gamas)])
        ses = abrir_sesion(ruta, gama)
        self._reconocer_circuito(ses)
        self._sesiones.append(ses)
        self.recalcular()
        return ses

    def _reconocer_circuito(self, ses: Sesion) -> None:
        """Si la sesión tiene GPS y su recorrido cruza la meta de un circuito guardado, usa ese circuito (con sus sectores).
        Las vueltas del registrador se respetan; si no las trae, salen de cruzar la meta."""
        conocido = self.circuitos.reconocer(ses.trayectoria) if ses.trayectoria else None
        if conocido is not None:
            ses.poner_circuito(conocido, recalcular_vueltas=not ses.vueltas)

    def quitar(self, ses: Sesion) -> None:
        self._sesiones.remove(ses)
        self.seleccion.quitar_sesion(ses)
        self.recalcular()

    def recalcular(self) -> None:
        """Rehace la lista unida de canales (hay que llamarla si se añaden o quitan canales calculados en las sesiones)."""
        self._recortes.clear()  # Los recortes copian los canales: si cambian los canales calculados, hay que rehacerlos
        self._canales = list(dict.fromkeys(c for s in self._sesiones for c in s.canales))  # Unión conservando el orden
        self._entero = {c: all(np.all(np.nan_to_num(s.canales[c]) % 1 == 0) for s in self._sesiones if c in s.canales)
                        for c in self._canales}

    def rango_datos(self, nombre: str) -> tuple[float, float] | None:
        """(mínimo, máximo) de un canal entre todas las sesiones visibles; None si no hay dato."""
        est = [e for e in (s.estadisticas(nombre) for s in self.visibles) if e is not None]
        return (min(e[0] for e in est), max(e[1] for e in est)) if est else None

    def canal_inicial(self) -> list[str]:
        """Canal que se muestra al cargar la primera vez: RPM, o el primero que varíe."""
        if "RPM" in self._canales:
            return ["RPM"]
        variables = [c for c in self._canales if any(np.nanstd(s.canales[c]) > 0 for s in self._sesiones if c in s.canales)]
        return variables[:1] or self._canales[:1]

    def formatear(self, nombre: str, valor: float | None) -> str:
        return canal(nombre).formatear(valor, self._entero.get(nombre, False))
