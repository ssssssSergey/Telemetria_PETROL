"""Lectura de los Excel (.xlsx) y CSV internos del equipo con datos de rodadas (sin interfaz).

Se entienden dos formas de hoja: una TABLA (primera fila = cabeceras, cada fila siguiente = una rodada) y una FICHA (una columna con
el nombre del dato y otra con su valor, una rodada por hoja). Las cabeceras que coinciden con un campo del perfil (por su nombre o
por sinónimos) rellenan ese campo; las demás pasan a «otros datos». Los .xlsx se leen con la biblioteca estándar: no hace falta nada más.
"""
from __future__ import annotations

import csv
import re
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from xml.etree import ElementTree

from .perfil import PerfilRodada, campo_de_cabecera, normalizar, normalizar_fecha, texto_de


class ErrorImportacion(Exception):
    """El archivo no se ha podido leer; el texto explica por qué."""


@dataclass
class FilaImportada:
    """Una rodada leída de un Excel o CSV."""

    origen: str                                              # De dónde sale: «Hoja1, fila 5»
    valores: dict[str, str] = field(default_factory=dict)    # Campos del catálogo (clave -> texto)
    extras: list[tuple[str, str]] = field(default_factory=list)

    @property
    def fecha(self) -> str | None:
        """La fecha como dd/mm/aaaa (None si no hay o no se entiende), para buscar la rodada que corresponde a una sesión."""
        return normalizar_fecha(self.valores["fecha"]) if "fecha" in self.valores else None

    def a_perfil(self) -> PerfilRodada:
        """El perfil con estos datos. Un valor que no cuadre con su campo (p. ej. «n/d» en una temperatura) va a «otros datos»."""
        perfil = PerfilRodada()
        for clave, texto in self.valores.items():
            perfil.poner_flexible(clave, texto)
        for etiqueta, valor in self.extras:
            perfil.poner_extra(etiqueta, valor)
        return perfil


def leer_filas(ruta: Path | str) -> list[FilaImportada]:
    """Todas las rodadas del archivo (de todas las hojas). Lanza ErrorImportacion si no se puede leer o no hay datos."""
    ruta = Path(ruta)
    sufijo = ruta.suffix.lower()
    try:
        if sufijo in (".xlsx", ".xlsm"):
            hojas = leer_xlsx(ruta)
        elif sufijo in (".csv", ".txt", ".tsv"):
            hojas = [(ruta.stem, leer_csv(ruta))]
        elif sufijo == ".xls":
            raise ErrorImportacion("Los .xls antiguos no se pueden leer: en Excel, «Guardar como» .xlsx (o .csv) y vuelve a probar.")
        else:
            raise ErrorImportacion(f"Formato no admitido ({sufijo or 'sin extensión'}): usa .xlsx o .csv.")
    except (OSError, zipfile.BadZipFile, KeyError, ElementTree.ParseError, UnicodeError, csv.Error) as e:
        raise ErrorImportacion(f"No se ha podido leer «{ruta.name}»: {e}") from e
    filas = [f for nombre, celdas in hojas for f in _filas_de_hoja(nombre, celdas)]
    if not filas:
        raise ErrorImportacion(f"No he encontrado datos de rodadas en «{ruta.name}».")
    return filas


# ---------- De una hoja (lista de filas de celdas) a rodadas ----------
def _filas_de_hoja(nombre: str, celdas: list[list[object]]) -> list[FilaImportada]:
    """Cada elemento de «celdas» es una fila (lista de valores; None = vacío). Decide si es tabla o ficha y la convierte."""
    util = [(n, [texto_de(c) for c in fila]) for n, fila in enumerate(celdas, start=1)]
    util = [(n, fila) for n, fila in util if any(fila)]
    if not util:
        return []
    con_dato = [[c for c in fila if c] for _n, fila in util]
    if max(len(f) for f in con_dato) <= 2 and len(util) >= 2:   # ¿Dos columnas? Ficha (nombre, valor) o tabla de solo dos columnas
        en_ficha = sum(1 for f in con_dato if f and campo_de_cabecera(f[0]))
        en_tabla = sum(1 for c in con_dato[0] if campo_de_cabecera(c))
        if en_ficha >= 1 and en_ficha >= en_tabla:
            return [_ficha(nombre, con_dato)]
    return _tabla(nombre, util)


def _ficha(nombre: str, pares: list[list[str]]) -> FilaImportada:
    fila = FilaImportada(nombre)
    for par in pares:
        if len(par) == 2:                                    # Una celda sola es un título de apartado: se ignora
            _guardar(fila, par[0], par[1])
    return fila


def _tabla(nombre: str, util: list[tuple[int, list[str]]]) -> list[FilaImportada]:
    cabeceras = util[0][1]
    filas = []
    for n, celdas in util[1:]:
        fila = FilaImportada(f"{nombre}, fila {n}")
        for cabecera, valor in zip(cabeceras, celdas):
            if cabecera and valor:
                _guardar(fila, cabecera, valor)
        if fila.valores or fila.extras:
            filas.append(fila)
    return filas


def _guardar(fila: FilaImportada, cabecera: str, valor: str) -> None:
    c = campo_de_cabecera(cabecera)
    if c and c.clave not in fila.valores:
        fila.valores[c.clave] = valor
    else:
        fila.extras.append((cabecera.strip(), valor))


# ---------- CSV ----------
def leer_csv(ruta: Path) -> list[list[object]]:
    """Filas de un CSV (separador «,» «;» tabulador o «|», que es lo que suele salir de Excel en español)."""
    for codificacion in ("utf-8-sig", "cp1252"):
        try:
            texto = ruta.read_text(encoding=codificacion)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ErrorImportacion("no entiendo la codificación del archivo")
    try:
        separador = csv.Sniffer().sniff(texto[:4096], delimiters=",;\t|").delimiter
    except csv.Error:
        separador = ";" if texto.count(";") > texto.count(",") else ","
    return [list(fila) for fila in csv.reader(texto.splitlines(), delimiter=separador)]


# ---------- XLSX (zip de XML) ----------
_NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "p": "http://schemas.openxmlformats.org/package/2006/relationships"}
_FORMATOS_FECHA = set(range(14, 23)) | set(range(27, 37)) | set(range(45, 48)) | set(range(50, 59))  # Los de fecha/hora que trae Excel de serie


def _es_formato_fecha(codigo: str) -> bool:
    limpio = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", codigo)      # Sin textos entre comillas, escapes ni [colores]
    return bool(re.search(r"[dmyhs]", limpio, re.I)) and "General" not in codigo


def _celda_a_valor(serie: float, solo_hora: bool) -> object:
    momento = datetime(1899, 12, 30) + timedelta(days=serie)
    return momento.replace(microsecond=0) if not solo_hora else momento.strftime("%H:%M")


def leer_xlsx(ruta: Path) -> list[tuple[str, list[list[object]]]]:
    """[(nombre de la hoja, filas)] de todas las hojas de un .xlsx. Las fechas salen como datetime."""
    with zipfile.ZipFile(ruta) as z:
        compartidas = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ElementTree.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", _NS):
                compartidas.append("".join(t.text or "" for t in si.iter(f"{{{_NS['m']}}}t")))
        formatos_xf = _formatos_de_estilos(z)
        libro = ElementTree.fromstring(z.read("xl/workbook.xml"))
        destinos = {r.get("Id"): r.get("Target") for r in ElementTree.fromstring(z.read("xl/_rels/workbook.xml.rels")).findall("p:Relationship", _NS)}
        hojas = []
        for hoja in libro.find("m:sheets", _NS):
            destino = destinos[hoja.get(f"{{{_NS['r']}}}id")].lstrip("/")
            destino = destino if destino.startswith("xl/") else f"xl/{destino}"
            hojas.append((hoja.get("name"), _leer_hoja(ElementTree.fromstring(z.read(destino)), compartidas, formatos_xf)))
    return hojas


def _formatos_de_estilos(z: zipfile.ZipFile) -> list[tuple[bool, bool]]:
    """Por cada estilo de celda: (es fecha, es solo hora)."""
    if "xl/styles.xml" not in z.namelist():
        return []
    estilos = ElementTree.fromstring(z.read("xl/styles.xml"))
    personalizados = {int(n.get("numFmtId")): n.get("formatCode", "") for n in estilos.iterfind(".//m:numFmts/m:numFmt", _NS)}
    resultado = []
    for xf in estilos.iterfind(".//m:cellXfs/m:xf", _NS):
        numero = int(xf.get("numFmtId", 0))
        codigo = personalizados.get(numero, "")
        es_fecha = numero in _FORMATOS_FECHA or (numero in personalizados and _es_formato_fecha(codigo))
        solo_hora = numero in (18, 19, 20, 21, 45, 46, 47) or (numero in personalizados and es_fecha and not re.search(r"[dy]", codigo, re.I))
        resultado.append((es_fecha, solo_hora))
    return resultado


def _leer_hoja(raiz: ElementTree.Element, compartidas: list[str], formatos: list[tuple[bool, bool]]) -> list[list[object]]:
    filas: dict[int, dict[int, object]] = {}
    for c in raiz.iterfind(".//m:sheetData/m:row/m:c", _NS):
        columna_letras, numero_fila = re.match(r"([A-Z]+)(\d+)", c.get("r")).groups()
        columna = 0
        for letra in columna_letras:
            columna = columna * 26 + ord(letra) - 64
        tipo, v = c.get("t", "n"), c.find("m:v", _NS)
        if tipo == "inlineStr":
            valor: object = "".join(t.text or "" for t in c.iter(f"{{{_NS['m']}}}t"))
        elif v is None or v.text is None:
            continue
        elif tipo == "s":
            valor = compartidas[int(v.text)]
        elif tipo in ("str", "e"):
            valor = v.text if tipo == "str" else ""            # Los errores de fórmula (#N/A...) cuentan como vacío
        elif tipo == "b":
            valor = v.text == "1"
        elif tipo == "d":
            valor = datetime.fromisoformat(v.text)
        else:
            numero = float(v.text)
            estilo = int(c.get("s", 0))
            es_fecha, solo_hora = formatos[estilo] if estilo < len(formatos) else (False, False)
            valor = _celda_a_valor(numero, solo_hora) if es_fecha else numero
        filas.setdefault(int(numero_fila), {})[columna] = valor
    if not filas:
        return []
    ancho = max(max(f) for f in filas.values())
    return [[filas.get(n, {}).get(c) for c in range(1, ancho + 1)] for n in range(1, max(filas) + 1)]
