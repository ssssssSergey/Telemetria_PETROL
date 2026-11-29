"""Operaciones de los canales matemáticos (sin interfaz).

Cada operación es una clase que sabe: cuántos canales de entrada necesita, qué parámetros pide, cómo se escribe su fórmula,
en qué unidad queda el resultado y cómo calcularlo. El cuadro de canales matemáticos se construye solo a partir de esos datos,
así que añadir una operación nueva = añadir una subclase de Operacion y ponerla en OPERACIONES.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class Parametro:
    """Un número (o una opción) que pide una operación."""

    clave: str
    etiqueta: str
    tipo: str = "numero"                  # «numero», «numero_opcional» (puede quedar vacío) u «opcion»
    defecto: float | str | None = 0.0
    opciones: tuple[str, ...] = ()        # Solo para «opcion»


def _sin_huecos(t: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Copia de y con los huecos (NaN) rellenos uniendo los datos vecinos; si no hay ningún dato, todo NaN."""
    bien = np.isfinite(y)
    if bien.all():
        return y.astype(float)
    if not bien.any():
        return np.full(len(y), np.nan)
    return np.interp(t, t[bien], y[bien])


def _unidad_comun(unidades: list[str]) -> str:
    return unidades[0] if unidades[0] == unidades[1] else ""  # Sumar rpm y % no tiene unidad: que la ponga el usuario si quiere


def _numero(x: float) -> str:
    return f"{x:g}"


class Operacion:
    """Base de las operaciones. Las subclases rellenan los datos de clase y redefinen formula() y calcular()."""

    clave = ""
    nombre = ""                           # Como sale en el cuadro de canales matemáticos
    entradas = 1                          # Cuántos canales necesita
    parametros: tuple[Parametro, ...] = ()

    def formula(self, nombres: list[str], p: dict) -> str:
        """Texto legible: «d(SPEED)/dt»."""
        raise NotImplementedError

    def unidad(self, unidades: list[str], p: dict) -> str:
        """Unidad del resultado a partir de las de las entradas (por defecto, la de la primera)."""
        return unidades[0]

    def validar(self, p: dict) -> None:
        """Lanza ValueError si los parámetros no valen (por defecto, todo vale)."""

    def calcular(self, t: np.ndarray, y: list[np.ndarray], p: dict) -> np.ndarray:
        """Resultado muestra a muestra; t es el tiempo en segundos e y las entradas."""
        raise NotImplementedError

    def parametros_por_defecto(self) -> dict:
        return {q.clave: q.defecto for q in self.parametros}


class Suma(Operacion):
    clave, nombre, entradas = "suma", "Suma  (A + B)", 2

    def formula(self, n, p):
        return f"{n[0]} + {n[1]}"

    def unidad(self, u, p):
        return _unidad_comun(u)

    def calcular(self, t, y, p):
        return y[0] + y[1]


class Resta(Operacion):
    clave, nombre, entradas = "resta", "Resta  (A − B)", 2

    def formula(self, n, p):
        return f"{n[0]} − {n[1]}"

    def unidad(self, u, p):
        return _unidad_comun(u)

    def calcular(self, t, y, p):
        return y[0] - y[1]


class Producto(Operacion):
    clave, nombre, entradas = "producto", "Producto  (A × B)", 2

    def formula(self, n, p):
        return f"{n[0]} × {n[1]}"

    def unidad(self, u, p):
        return f"{u[0]}·{u[1]}" if u[0] and u[1] else u[0] or u[1]

    def calcular(self, t, y, p):
        return y[0] * y[1]


class Cociente(Operacion):
    clave, nombre, entradas = "cociente", "Cociente  (A ÷ B)", 2

    def formula(self, n, p):
        return f"{n[0]} ÷ {n[1]}"

    def unidad(self, u, p):
        if u[0] and u[1]:
            return "" if u[0] == u[1] else f"{u[0]}/{u[1]}"
        return u[0] or (f"1/{u[1]}" if u[1] else "")

    def calcular(self, t, y, p):
        divisor = np.where(y[1] == 0, np.nan, y[1])  # Dividir entre 0 no da dato
        return y[0] / divisor


class Derivada(Operacion):
    clave, nombre = "derivada", "Derivada respecto al tiempo  (dA/dt)"

    def formula(self, n, p):
        return f"d({n[0]})/dt"

    def unidad(self, u, p):
        return f"{u[0]}/s" if u[0] else "1/s"

    def calcular(self, t, y, p):
        if len(t) < 2:
            return np.full(len(t), np.nan)
        derivada = np.gradient(_sin_huecos(t, y[0]), t)
        derivada[~np.isfinite(y[0])] = np.nan  # Donde no había dato, tampoco hay derivada
        return derivada


class Integral(Operacion):
    clave, nombre = "integral", "Integral respecto al tiempo  (∫A dt)"

    def formula(self, n, p):
        return f"∫ {n[0]} dt"

    def unidad(self, u, p):
        return f"{u[0]}·s" if u[0] else "s"

    def calcular(self, t, y, p):
        v = _sin_huecos(t, y[0])
        return np.concatenate(([0.0], np.cumsum(0.5 * (v[1:] + v[:-1]) * np.diff(t))))  # Regla del trapecio desde el inicio


class Recortar(Operacion):
    clave, nombre = "recortar", "Recortar por encima / por debajo de un valor"
    parametros = (
        Parametro("minimo", "Valor mínimo (nada por debajo)", "numero_opcional", None),
        Parametro("maximo", "Valor máximo (nada por encima)", "numero_opcional", None),
        Parametro("fuera", "Lo que se sale del rango", "opcion", "limitar", ("limitar", "descartar")),
    )

    def formula(self, n, p):
        lo, hi = p.get("minimo"), p.get("maximo")
        rango = f"{'−∞' if lo is None else _numero(lo)} … {'+∞' if hi is None else _numero(hi)}"
        return f"{'limitar' if p.get('fuera') != 'descartar' else 'descartar fuera de'}({n[0]}; {rango})"

    def validar(self, p):
        lo, hi = p.get("minimo"), p.get("maximo")
        if lo is None and hi is None:
            raise ValueError("Indica al menos un valor mínimo o un máximo.")
        if lo is not None and hi is not None and lo >= hi:
            raise ValueError("El mínimo tiene que ser menor que el máximo.")

    def calcular(self, t, y, p):
        lo, hi = p.get("minimo"), p.get("maximo")
        if p.get("fuera") == "descartar":  # Lo que se sale no tiene dato (la línea se corta)
            fuera = np.zeros(len(y[0]), dtype=bool)
            if lo is not None:
                fuera |= y[0] < lo
            if hi is not None:
                fuera |= y[0] > hi
            return np.where(fuera, np.nan, y[0])
        return np.clip(y[0], lo, hi)       # Limitar: lo que se sale se queda en el borde


class MediaMovil(Operacion):
    clave, nombre = "media_movil", "Suavizar  (media móvil)"
    parametros = (Parametro("ventana", "Ventana (s)", "numero", 0.5),)

    def formula(self, n, p):
        return f"media móvil({n[0]}; {_numero(p['ventana'])} s)"

    def validar(self, p):
        if not p["ventana"] > 0:
            raise ValueError("La ventana tiene que ser mayor que 0 segundos.")

    def calcular(self, t, y, p):
        bien = np.isfinite(y[0])
        suma = np.concatenate(([0.0], np.cumsum(np.where(bien, y[0], 0.0))))
        cuenta = np.concatenate(([0], np.cumsum(bien)))
        desde = np.searchsorted(t, t - p["ventana"] / 2, "left")   # Las muestras a menos de media ventana a cada lado
        hasta = np.searchsorted(t, t + p["ventana"] / 2, "right")
        n = cuenta[hasta] - cuenta[desde]
        media = (suma[hasta] - suma[desde]) / np.where(n == 0, np.nan, n)
        media[~bien] = np.nan
        return media


class Lineal(Operacion):
    clave, nombre = "lineal", "Escala y desplazamiento  (a·A + b)"
    parametros = (Parametro("a", "Factor  a", "numero", 1.0), Parametro("b", "Suma  b", "numero", 0.0))

    def formula(self, n, p):
        return f"{_numero(p['a'])}·{n[0]} + {_numero(p['b'])}"

    def calcular(self, t, y, p):
        return p["a"] * y[0] + p["b"]


class Absoluto(Operacion):
    clave, nombre = "absoluto", "Valor absoluto  (|A|)"

    def formula(self, n, p):
        return f"|{n[0]}|"

    def calcular(self, t, y, p):
        return np.abs(y[0])


OPERACIONES: dict[str, Operacion] = {o.clave: o for o in (
    Suma(), Resta(), Producto(), Cociente(), Derivada(), Integral(), Recortar(), MediaMovil(), Lineal(), Absoluto(),
)}
