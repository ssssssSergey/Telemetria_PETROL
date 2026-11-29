"""Canales matemáticos (sin interfaz): definiciones, comprobaciones, cálculo sobre las sesiones y guardado en JSON."""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from comun.canales import Canal, canal, claves_catalogo, olvidar_derivado, registrar_derivado
from .operaciones import OPERACIONES, Operacion
from .sesion import COLUMNAS_TIEMPO, ConjuntoSesiones, Sesion

_NOMBRE_VALIDO = re.compile(r"^[\w.\-]+$")  # Sin espacios ni comas: el buscador del panel separa las palabras por espacios


@dataclass
class CanalMatematico:
    """Un canal calculado a partir de otros: «nombre = operación(entradas; parámetros)»."""

    nombre: str
    operacion: str                                   # Clave de la operación (ver OPERACIONES)
    entradas: list[str]
    parametros: dict = field(default_factory=dict)
    unidad: str | None = None                        # None = la que resulta de la operación
    decimales: int | None = None                     # None = automático

    @property
    def op(self) -> Operacion:
        return OPERACIONES[self.operacion]

    def formula(self) -> str:
        return f"{self.nombre} = {self.op.formula(self.entradas, self.parametros)}"

    def unidad_resultante(self) -> str:
        if self.unidad is not None:
            return self.unidad
        return self.op.unidad([canal(e).unidad for e in self.entradas], self.parametros)

    def a_canal(self) -> Canal:
        """Su descripción para el catálogo (unidad y decimales con los que se escribe)."""
        return Canal(self.nombre, self.nombre, self.unidad_resultante(), self.decimales)

    def validar_forma(self) -> None:
        """Comprueba que el canal está bien definido (nombre, operación, entradas y parámetros). Lanza ValueError con un texto claro."""
        if not _NOMBRE_VALIDO.match(self.nombre or ""):
            raise ValueError("El nombre no puede estar vacío ni llevar espacios (usa letras, números, «_», «-» o «.»).")
        if self.operacion not in OPERACIONES:
            raise ValueError(f"Operación desconocida: {self.operacion}")
        op = self.op
        if len(self.entradas) != op.entradas or not all(self.entradas):
            raise ValueError("Falta elegir algún canal de entrada.")
        for q in op.parametros:
            v = self.parametros.get(q.clave, q.defecto)
            if q.tipo == "opcion":
                if v not in q.opciones:
                    raise ValueError(f"«{q.etiqueta}»: opción no válida.")
            elif v is None:
                if q.tipo != "numero_opcional":
                    raise ValueError(f"«{q.etiqueta}»: falta el valor.")
            elif not isinstance(v, (int, float)) or not math.isfinite(v):
                raise ValueError(f"«{q.etiqueta}»: tiene que ser un número.")
        op.validar({**op.parametros_por_defecto(), **self.parametros})

    def calcular(self, ses: Sesion) -> np.ndarray | None:
        """Valores del canal en una sesión; None si a la sesión le falta algún canal de entrada."""
        entradas = [ses.canales.get(e) for e in self.entradas]
        if any(e is None for e in entradas):
            return None
        with np.errstate(all="ignore"):
            y = np.asarray(self.op.calcular(ses.t, entradas, {**self.op.parametros_por_defecto(), **self.parametros}), dtype=float)
        return np.where(np.isfinite(y), y, np.nan)  # Infinitos y errores numéricos = sin dato

    def a_dict(self) -> dict:
        return {"nombre": self.nombre, "operacion": self.operacion, "entradas": list(self.entradas),
                "parametros": dict(self.parametros), "unidad": self.unidad, "decimales": self.decimales}

    @classmethod
    def desde_dict(cls, d: dict) -> "CanalMatematico":
        c = cls(str(d["nombre"]), str(d["operacion"]), [str(e) for e in d["entradas"]], dict(d.get("parametros") or {}),
                d.get("unidad"), d.get("decimales"))
        c.validar_forma()
        return c


def nombres_prohibidos(conjunto: ConjuntoSesiones) -> set[str]:
    """Nombres que un canal matemático no puede usar: los de los datos (de los archivos abiertos y del catálogo) y las columnas de tiempo."""
    return set(conjunto.reales) | set(claves_catalogo()) | set(COLUMNAS_TIEMPO)


class Matematicos:
    """Los canales matemáticos definidos, en orden: cada uno solo puede usar canales de los datos o matemáticos anteriores."""

    def __init__(self, canales: list[CanalMatematico] | None = None):
        self._canales: list[CanalMatematico] = list(canales or [])
        self._registrados: set[str] = set()  # Nombres dados de alta en el catálogo de canales

    def __iter__(self):
        return iter(self._canales)

    def __len__(self):
        return len(self._canales)

    def __contains__(self, nombre: str) -> bool:
        return any(c.nombre == nombre for c in self._canales)

    def __getitem__(self, nombre: str) -> CanalMatematico:
        return next(c for c in self._canales if c.nombre == nombre)

    @property
    def nombres(self) -> list[str]:
        return [c.nombre for c in self._canales]

    def anteriores(self, nombre: str | None = None) -> list[str]:
        """Nombres de los canales matemáticos que se pueden usar como entrada de «nombre» (los definidos antes; todos si es nuevo)."""
        nombres = self.nombres
        return nombres[:nombres.index(nombre)] if nombre in nombres else nombres

    # ----- Edición -----
    def _comprobar(self, c: CanalMatematico, prohibidos: set[str], disponibles: set[str] | None, editando: bool) -> None:
        c.validar_forma()
        if not editando and c.nombre in self:
            raise ValueError(f"Ya existe un canal matemático llamado «{c.nombre}».")
        if c.nombre in prohibidos:
            raise ValueError(f"«{c.nombre}» es el nombre de un canal de los datos; elige otro.")
        previos = self.anteriores(c.nombre)
        for e in c.entradas:
            if e == c.nombre:
                raise ValueError("Un canal no puede usarse a sí mismo como entrada.")
            if e in self and e not in previos:
                raise ValueError(f"«{e}» está definido después de «{c.nombre}», así que no se puede usar como entrada.")
            if e not in previos and disponibles is not None and e not in disponibles:
                raise ValueError(f"No existe el canal «{e}».")

    def anadir(self, c: CanalMatematico, prohibidos: set[str], disponibles: set[str] | None = None) -> None:
        self._comprobar(c, prohibidos, disponibles, editando=False)
        self._canales.append(c)

    def reemplazar(self, c: CanalMatematico, prohibidos: set[str], disponibles: set[str] | None = None) -> None:
        """Cambia la definición de un canal existente (mismo nombre, misma posición en la lista)."""
        self._comprobar(c, prohibidos, disponibles, editando=True)
        self._canales[self.nombres.index(c.nombre)] = c

    def dependientes(self, nombre: str) -> list[str]:
        return [c.nombre for c in self._canales if nombre in c.entradas]

    def quitar(self, nombre: str) -> None:
        usado_por = self.dependientes(nombre)
        if usado_por:
            raise ValueError(f"No se puede borrar «{nombre}»: lo usa {', '.join(usado_por)}.")
        self._canales = [c for c in self._canales if c.nombre != nombre]

    # ----- Aplicación a las sesiones -----
    def aplicar(self, ses: Sesion) -> list[str]:
        """Calcula todos los canales en la sesión (y quita los que ya no están definidos). Devuelve los que no se han puesto
        porque su nombre coincide con un canal de los datos de esa sesión."""
        omitidos = []
        for c in self._canales:
            y = c.calcular(ses)
            if y is None:
                ses.quitar_derivado(c.nombre)
            elif not ses.poner_derivado(c.nombre, y):
                omitidos.append(c.nombre)
        for sobrante in set(ses.derivados) - set(self.nombres):
            ses.quitar_derivado(sobrante)
        return omitidos

    def sincronizar_catalogo(self) -> None:
        """Da de alta (o de baja) en el catálogo de canales la unidad y los decimales de cada canal matemático."""
        for nombre in self._registrados - set(self.nombres):
            olvidar_derivado(nombre)
        for c in self._canales:  # En orden: la unidad de uno puede salir de la de otro anterior
            registrar_derivado(c.a_canal())
        self._registrados = set(self.nombres)

    # ----- Guardado -----
    def guardar(self, ruta: Path) -> None:
        ruta.parent.mkdir(parents=True, exist_ok=True)
        ruta.write_text(json.dumps({"version": 1, "canales": [c.a_dict() for c in self._canales]}, ensure_ascii=False, indent=2),
                        encoding="utf-8")

    @classmethod
    def cargar(cls, ruta: Path) -> "Matematicos":
        """Lee el JSON; lo que no se entienda se ignora (nunca impide arrancar el programa)."""
        try:
            datos = json.loads(Path(ruta).read_text(encoding="utf-8"))
            crudos = datos["canales"]
        except (OSError, ValueError, KeyError, TypeError):
            return cls()
        canales = []
        for d in crudos if isinstance(crudos, list) else []:
            try:
                c = CanalMatematico.desde_dict(d)
            except (ValueError, KeyError, TypeError):
                continue
            if c.nombre not in {x.nombre for x in canales}:
                canales.append(c)
        return cls(canales)
