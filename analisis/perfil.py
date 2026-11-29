"""Perfil de rodada (sin interfaz): quién rodó, dónde y en qué condiciones. Se guarda junto al archivo de la sesión (CSV o .xrk).

Los campos están en un catálogo único (CAMPOS): el formulario, el importador de Excel y el informe en PDF se construyen a partir de él,
así que añadir un campo nuevo es añadir una línea ahí. Además de los campos del catálogo, un perfil admite «otros datos»
(pares etiqueta / valor libres) para lo que el catálogo no cubra.
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path


def normalizar(texto: str) -> str:
    """Para comparar nombres de columna: sin mayúsculas, acentos, espacios ni signos («Temp. Ambiente» -> «tempambiente»)."""
    sin_acentos = unicodedata.normalize("NFD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", sin_acentos.lower())


@dataclass(frozen=True)
class Campo:
    """Un dato que se puede apuntar de una rodada."""

    clave: str
    etiqueta: str
    grupo: str
    tipo: str = "texto"                  # «texto», «numero», «opcion» (texto con sugerencias), «fecha» o «notas» (varias líneas)
    unidad: str = ""
    opciones: tuple[str, ...] = ()       # Sugerencias para «opcion»
    sinonimos: tuple[str, ...] = ()      # Cabeceras de Excel que se reconocen como este campo (además de su etiqueta)


GENERAL, CONDICIONES, PISTA, NEUMATICOS, MOTO, NOTAS, OTROS = (
    "General", "Condiciones ambientales", "Pista", "Neumáticos", "Moto", "Observaciones", "Otros datos")

CAMPOS: tuple[Campo, ...] = (
    Campo("titulo", "Nombre de la rodada", GENERAL, sinonimos=("nombre", "rodada", "titulo", "descripcion")),
    Campo("fecha", "Fecha", GENERAL, "fecha", sinonimos=("date", "dia")),
    Campo("hora", "Hora", GENERAL, sinonimos=("time", "horainicio")),
    Campo("circuito", "Circuito", GENERAL, sinonimos=("pista", "track", "trazado", "lugar", "localizacion", "ubicacion")),
    Campo("piloto", "Piloto", GENERAL, sinonimos=("pilot", "rider", "conductor")),
    Campo("tanda", "Tipo de tanda", GENERAL, "opcion", opciones=("Libres", "Clasificación", "Carrera", "Test", "Calibración"),
          sinonimos=("tipodesesion", "tiposesion", "sesion", "tipo")),
    Campo("moto", "Moto / configuración", GENERAL, sinonimos=("configuracion", "bike", "version", "prototipo", "vehiculo")),
    Campo("clima", "Clima", CONDICIONES, "opcion", opciones=("Soleado", "Nublado", "Lluvia", "Viento fuerte"),
          sinonimos=("weather", "meteo", "meteorologia", "tiempoatmosferico")),
    Campo("temp_ambiente", "Temperatura ambiente", CONDICIONES, "numero", "°C",
          sinonimos=("tambiente", "tempaire", "taire", "temperaturaaire", "tempamb", "temperatura", "temp")),
    Campo("temp_asfalto", "Temperatura del asfalto", CONDICIONES, "numero", "°C",
          sinonimos=("tempasfalto", "tasfalto", "temppista", "tpista", "temperaturapista", "temperaturaasfalto")),
    Campo("humedad", "Humedad", CONDICIONES, "numero", "%", sinonimos=("hr", "humidity", "humedadrelativa")),
    Campo("viento", "Viento", CONDICIONES, "numero", "km/h", sinonimos=("wind", "velocidadviento", "velocidaddelviento")),
    Campo("presion_atm", "Presión atmosférica", CONDICIONES, "numero", "hPa", sinonimos=("patm", "presionatm", "presionbarometrica")),
    Campo("asfalto", "Tipo de asfalto", PISTA, "opcion", opciones=("Liso", "Rugoso", "Abrasivo", "Nuevo", "Desgastado"),
          sinonimos=("pavimento", "firme", "superficie")),
    Campo("estado_pista", "Estado de la pista", PISTA, "opcion", opciones=("Seca", "Húmeda", "Mojada", "Secándose"),
          sinonimos=("estado", "pistaestado", "condicionpista", "condicionesdepista")),
    Campo("neumatico", "Neumático (marca / compuesto)", NEUMATICOS, sinonimos=("neumaticos", "compuesto", "gomas", "tyre", "tire", "ruedas")),
    Campo("pres_del", "Presión delantera", NEUMATICOS, "numero", "bar",
          sinonimos=("presiondelantera", "presdel", "pdelantera", "pdel", "presiondel")),
    Campo("pres_tras", "Presión trasera", NEUMATICOS, "numero", "bar",
          sinonimos=("presiontrasera", "prestras", "ptrasera", "ptras", "presiontras")),
    Campo("combustible", "Combustible", MOTO, "numero", "L", sinonimos=("gasolina", "fuel", "carburante")),
    Campo("mapa_motor", "Mapa de motor", MOTO, sinonimos=("mapa", "enginemap", "mapamotor")),
    Campo("susp_del", "Suspensión delantera", MOTO, sinonimos=("suspdel", "horquilla", "fork", "suspensiondel")),
    Campo("susp_tras", "Suspensión trasera", MOTO, sinonimos=("susptras", "amortiguador", "shock", "suspensiontras")),
    Campo("transmision", "Relación de transmisión", MOTO, sinonimos=("relacionfinal", "relacion", "pinoncorona", "gearing", "transmision")),
    Campo("notas", "Observaciones", NOTAS, "notas", sinonimos=("notas", "comentarios", "comentario", "notes", "observacion")),
)
GRUPOS: tuple[str, ...] = (GENERAL, CONDICIONES, PISTA, NEUMATICOS, MOTO, NOTAS)
_POR_CLAVE = {c.clave: c for c in CAMPOS}
_POR_CABECERA: dict[str, str] = {}  # Cabecera normalizada -> clave del campo (la etiqueta y la clave también valen)
for _c in CAMPOS:
    for _nombre in (_c.clave, _c.etiqueta, *_c.sinonimos):
        _POR_CABECERA.setdefault(normalizar(_nombre), _c.clave)


def campo(clave: str) -> Campo:
    return _POR_CLAVE[clave]


def campo_de_cabecera(cabecera: str) -> Campo | None:
    """El campo que corresponde a una cabecera de Excel («Temp. Ambiente», «PILOTO»...), o None si no se reconoce."""
    clave = _POR_CABECERA.get(normalizar(cabecera))
    return _POR_CLAVE[clave] if clave else None


# ---------- Valores: números y fechas ----------
def normalizar_numero(texto: str) -> str | None:
    """«25,5 °C» -> «25.5». None si no hay ningún número al principio."""
    m = re.match(r"^\s*([-+]?\d+(?:[.,]\d+)?)", str(texto))
    return m.group(1).replace(",", ".").lstrip("+") if m else None


def normalizar_fecha(texto: str) -> str | None:
    """Pasa una fecha escrita de varias formas a «dd/mm/aaaa». None si no se entiende."""
    partes = re.split(r"[ T]", str(texto).strip())  # Si trae hora («27/11/2026 10:30» o ISO), se queda solo con la fecha
    for formato in ("%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y", "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(partes[0], formato).strftime("%d/%m/%Y")
        except ValueError:
            continue
    return None


def texto_de(valor: object) -> str:
    """Lo que había en una celda o campo, como texto limpio (fechas como dd/mm/aaaa, números sin «.0» de más)."""
    if valor is None:
        return ""
    if isinstance(valor, datetime):
        return valor.strftime("%d/%m/%Y") if (valor.hour, valor.minute, valor.second) == (0, 0, 0) else valor.strftime("%d/%m/%Y %H:%M")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    if isinstance(valor, bool):
        return "Sí" if valor else "No"
    if isinstance(valor, float):
        return f"{valor:.10g}"
    return str(valor).strip()


class PerfilRodada:
    """Los datos de una rodada: valores de los campos del catálogo y «otros datos» libres. Un perfil vacío es un perfil sin rellenar."""

    def __init__(self, valores: dict[str, str] | None = None, extras: list[tuple[str, str]] | None = None):
        self.valores: dict[str, str] = {k: str(v).strip() for k, v in (valores or {}).items() if k in _POR_CLAVE and str(v).strip()}
        self.extras: list[tuple[str, str]] = [(str(e).strip(), str(v).strip()) for e, v in (extras or []) if str(e).strip()]

    def __bool__(self) -> bool:
        return bool(self.valores or self.extras)

    def __eq__(self, otro) -> bool:
        return isinstance(otro, PerfilRodada) and self.valores == otro.valores and self.extras == otro.extras

    def get(self, clave: str) -> str:
        return self.valores.get(clave, "")

    # ----- Edición -----
    @staticmethod
    def comprobar(c: Campo, texto: str) -> str:
        """Valor listo para guardar (números y fechas normalizados). Lanza ValueError con un texto claro si no vale."""
        texto = str(texto).strip()
        if not texto:
            return ""
        if c.tipo == "numero":
            numero = normalizar_numero(texto)
            if numero is None:
                raise ValueError(f"«{c.etiqueta}» tiene que ser un número (p. ej. 25.5).")
            return numero
        if c.tipo == "fecha":
            fecha = normalizar_fecha(texto)
            if fecha is None:
                raise ValueError(f"«{c.etiqueta}»: no entiendo la fecha (usa día/mes/año, p. ej. 27/11/2026).")
            return fecha
        return texto

    def poner(self, clave: str, texto: str) -> None:
        """Pone el valor de un campo (vacío = lo borra). Lanza ValueError si no vale."""
        valor = self.comprobar(campo(clave), texto)
        if valor:
            self.valores[clave] = valor
        else:
            self.valores.pop(clave, None)

    def poner_flexible(self, clave: str, texto: str) -> None:
        """Como poner(), pero si el valor no vale (p. ej. «n/d» en una temperatura) se guarda en «otros datos» en vez de fallar."""
        try:
            self.poner(clave, texto)
        except ValueError:
            self.poner_extra(campo(clave).etiqueta, texto)

    def poner_extra(self, etiqueta: str, valor: str) -> None:
        """Añade un dato libre, o cambia su valor si ya había uno con esa etiqueta."""
        etiqueta, valor = str(etiqueta).strip(), str(valor).strip()
        if not etiqueta:
            return
        for i, (e, _v) in enumerate(self.extras):
            if normalizar(e) == normalizar(etiqueta):
                self.extras[i] = (e, valor)
                return
        self.extras.append((etiqueta, valor))

    def mezclar(self, otro: "PerfilRodada") -> None:
        """Copia en este perfil lo que tenga relleno el otro (lo que el otro no tenga se queda como está)."""
        self.valores.update(otro.valores)
        for e, v in otro.extras:
            self.poner_extra(e, v)

    # ----- Presentación -----
    @staticmethod
    def con_unidad(c: Campo, valor: str) -> str:
        return f"{valor} {c.unidad}" if c.unidad else valor

    def filas(self) -> list[tuple[str, list[tuple[str, str]]]]:
        """Lo rellenado, por grupos: [(grupo, [(etiqueta, valor con unidad)])]. Sin grupos ni líneas vacías (para pantalla e informe)."""
        grupos = []
        for g in GRUPOS:
            lineas = [(c.etiqueta, self.con_unidad(c, self.valores[c.clave])) for c in CAMPOS if c.grupo == g and c.clave in self.valores]
            if lineas:
                grupos.append((g, lineas))
        if self.extras:
            grupos.append((OTROS, [(e, v) for e, v in self.extras]))
        return grupos

    def resumen(self) -> str:
        """Una línea para reconocer la rodada: «Piloto · Circuito · 27/11/2026»."""
        return "  ·  ".join(self.valores[k] for k in ("piloto", "circuito", "fecha") if k in self.valores)

    def texto(self) -> str:
        """Todo lo rellenado, una línea por dato (para el texto emergente de la lista de sesiones)."""
        return "\n".join(f"{e}: {v}" for _g, lineas in self.filas() for e, v in lineas)

    # ----- Guardado (junto al archivo: «rodada.csv» o «rodada.xrk» -> «rodada.perfil.json») -----
    @staticmethod
    def ruta_para(csv: Path | str) -> Path:
        return Path(csv).with_suffix(".perfil.json")

    def a_dict(self) -> dict:
        return {"version": 1, "valores": dict(self.valores), "extras": [list(par) for par in self.extras]}

    def guardar(self, csv: Path | str) -> None:
        """Guarda el perfil junto al archivo; un perfil vacío borra el archivo. Lanza OSError si no se puede escribir."""
        ruta = self.ruta_para(csv)
        if self:
            ruta.write_text(json.dumps(self.a_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            ruta.unlink(missing_ok=True)

    @classmethod
    def cargar(cls, csv: Path | str) -> "PerfilRodada":
        """Lee el perfil guardado junto al archivo; si no hay, o no se entiende, devuelve uno vacío (nunca impide abrir la sesión)."""
        try:
            datos = json.loads(cls.ruta_para(csv).read_text(encoding="utf-8"))
            return cls(datos.get("valores"), [tuple(par) for par in datos.get("extras", []) if len(par) == 2])
        except (OSError, ValueError, AttributeError, TypeError):
            return cls()
