"""Escritura de CSV (sin interfaz gráfica): grabación en vivo fila a fila y volcado de lo que hay en memoria."""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path

PROHIBIDOS = '\\/:*?"<>|'  # Caracteres que Windows no admite en nombres de archivo


def columnas(filas) -> list[str]:
    """t_rx primero y luego todas las claves que aparezcan, en orden de aparición."""
    return list(dict.fromkeys(["t_rx", *(k for f in filas for k in f)]))


def marca_tiempo() -> str:
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")


class GrabadorCSV:
    """Graba en disco los mensajes que llegan mientras está activo.

    El archivo se crea con el primer mensaje. Si más tarde llega una variable nueva (por ejemplo de otro
    subtopic), el archivo se reescribe con la columna añadida en vez de perder ese dato.
    """

    def __init__(self):
        self._ruta: Path | None = None
        self._archivo = None
        self._escritor: csv.DictWriter | None = None
        self._campos: list[str] = []
        self.filas = 0

    @property
    def activo(self) -> bool:
        return self._ruta is not None

    @property
    def ruta(self) -> Path | None:
        return self._ruta

    @staticmethod
    def ruta_libre(carpeta: Path, nombre: str) -> Path:
        """carpeta/nombre.csv; si ya existe, añade _2, _3... para no machacarlo. Nombre vacío = fecha y hora."""
        base = nombre.strip().rstrip(". ")
        if base.lower().endswith(".csv"):
            base = base[:-4].rstrip(". ")
        base = "".join(c for c in base if c not in PROHIBIDOS) or marca_tiempo()
        ruta, n = carpeta / f"{base}.csv", 2
        while ruta.exists():
            ruta, n = carpeta / f"{base}_{n}.csv", n + 1
        return ruta

    def iniciar(self, carpeta: Path, nombre: str = "") -> Path:
        """Prepara una grabación nueva (lanza OSError si no se puede usar la carpeta)."""
        carpeta.mkdir(parents=True, exist_ok=True)
        self._ruta = self.ruta_libre(carpeta, nombre)
        self.filas = 0
        return self._ruta

    def escribir(self, fila: dict) -> None:
        if self._escritor is None:
            self._campos = columnas([fila])
            self._abrir([])
        elif any(k not in self._campos for k in fila):
            self._ampliar(fila)
        self._escritor.writerow(fila)
        self.filas += 1

    def _abrir(self, previas: list[dict]) -> None:
        self._archivo = self._ruta.open("w", newline="", encoding="utf-8")
        self._escritor = csv.DictWriter(self._archivo, fieldnames=self._campos, restval="")
        self._escritor.writeheader()
        self._escritor.writerows(previas)

    def _ampliar(self, fila: dict) -> None:
        """Reescribe el archivo con las columnas nuevas de «fila» (pasa pocas veces: solo cuando aparece una variable)."""
        self._archivo.close()
        with self._ruta.open(newline="", encoding="utf-8") as f:
            previas = list(csv.DictReader(f))
        self._campos = columnas([dict.fromkeys(self._campos), fila])
        self._abrir(previas)

    def volcar(self) -> None:
        """Fuerza la escritura en disco (para no perder datos si se corta la luz)."""
        if self._archivo is not None:
            self._archivo.flush()

    def parar(self) -> int:
        """Cierra la grabación y devuelve las filas escritas."""
        if self._archivo is not None:
            self._archivo.close()
        self._archivo = self._escritor = self._ruta = None
        return self.filas

    @staticmethod
    def guardar(destino: Path, filas: list[dict]) -> None:
        """Escribe de una vez todas las filas en un CSV (columnas = todas las que hayan aparecido)."""
        with destino.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=columnas(filas), restval="")
            w.writeheader()
            w.writerows(filas)
