"""Lanzador común: comprueba las dependencias de un programa, instala las que falten y lo arranca.

Uso:  python lanzador.py analisis [archivo.csv | archivo.xrk ...]
      python lanzador.py dashboard
"""
import importlib.metadata
import importlib.util
import runpy
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent

# Programa -> dependencias: (módulo que se importa, paquete de pip, versión mayor mínima o None)
DEPENDENCIAS = {
    "analisis": [("PyQt6", "PyQt6", None), ("pyqtgraph", "pyqtgraph", None), ("numpy", "numpy", None)],
    "dashboard": [("PyQt6", "PyQt6", None), ("paho.mqtt", "paho-mqtt", 2)],
}

# Programa -> dependencias opcionales: (módulo, paquete de pip, versión mayor mínima o None, lo que se pierde sin ella).
# Si no se pueden instalar, el programa arranca igualmente.
OPCIONALES = {
    "analisis": [("libxrk", "libxrk", None, "abrir archivos .xrk de RaceStudio3")],
}


def falta(modulo: str, paquete: str, version_min) -> bool:
    try:
        if importlib.util.find_spec(modulo) is None:
            return True
    except ModuleNotFoundError:  # p. ej. «paho.mqtt» cuando no está «paho»
        return True
    if version_min is None:
        return False
    try:
        return int(importlib.metadata.version(paquete).split(".")[0]) < version_min
    except (importlib.metadata.PackageNotFoundError, ValueError):
        return True


def instalar(paquetes: list[str], opciones: tuple[str, ...] = ()) -> None:
    print(f"Instalando dependencias: {', '.join(paquetes)} (solo la primera vez)...")
    if importlib.util.find_spec("pip") is None:
        subprocess.check_call([sys.executable, "-m", "ensurepip", "--upgrade"])
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--upgrade", *opciones, *paquetes])
    importlib.invalidate_caches()


def instalar_opcionales(programa: str) -> None:
    """Instala las librerías opcionales que falten. Sin internet o sin versión compilada para este Python, avisa y sigue."""
    pendientes = [(paq, v, perdida) for mod, paq, v, perdida in OPCIONALES.get(programa, []) if falta(mod, paq, v)]
    if not pendientes:
        return
    paquetes = [f"{paq}>={v}" if v else paq for paq, v, _perdida in pendientes]
    try:  # Solo versiones ya compiladas y poca espera: si no hay internet no se retrasa el arranque
        instalar(paquetes, ("--only-binary=:all:", "--retries", "1", "--timeout", "8"))
    except (subprocess.CalledProcessError, OSError):
        for paq, _v, perdida in pendientes:
            print(f"\nAviso: no se ha podido instalar «{paq}», así que no podrás {perdida}. El programa arranca igualmente.\n"
                  f"Para instalarlo a mano:  {sys.executable} -m pip install {paq}\n")


def main() -> int:
    if sys.version_info < (3, 9):
        print("Hace falta Python 3.9 o superior: https://www.python.org/downloads/")
        return 1
    if len(sys.argv) < 2 or sys.argv[1] not in DEPENDENCIAS:
        print(__doc__)
        return 1
    programa, argumentos = sys.argv[1], sys.argv[2:]
    pendientes = [f"{paq}>={v}" if v else paq for mod, paq, v in DEPENDENCIAS[programa] if falta(mod, paq, v)]
    if pendientes:
        try:
            instalar(pendientes)
        except (subprocess.CalledProcessError, OSError) as e:
            comando = " ".join(f'"{x}"' for x in pendientes)
            print(f"\nNo se han podido instalar las dependencias ({e}).\n"
                  f"Comprueba la conexión a internet o instálalas a mano:\n  {sys.executable} -m pip install {comando}")
            return 1
    instalar_opcionales(programa)
    sys.path.insert(0, str(RAIZ))
    sys.argv = [programa, *argumentos]
    runpy.run_module(programa, run_name="__main__", alter_sys=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
