"""Configuración visual del dashboard: textos y colores de estado propios. La paleta y la hoja de estilos son comunes con el analizador (comun/estilo.py)."""
from comun.estilo import (BORDE, CABECERA, CELDA, CLARO, FONDO, HOJA as HOJA_COMUN, MEDIO, NOMBRE_EQUIPO, OSCURO, PRIMARIO,  # noqa: F401 (se reexportan)
                          RESALTE, ROJO, ROJO_CLARO, TENUE, TEXTO, TEXTO_CABECERA, VERDE_CLARO)

SUBTITULO = "Telemetría en vivo"

# Indicadores de la cabecera (sobre fondo morado oscuro): texto, color
ESTADOS = {"conexion": ("●  SIN CONEXIÓN", ROJO_CLARO),
           "vivo": ("●  EN VIVO", VERDE_CLARO),
           "sin_datos": ("●  SIN DATOS", TEXTO_CABECERA)}
TEXTO_REC = ("●  GRABANDO", ROJO_CLARO)

HOJA = HOJA_COMUN + f"""
QToolTip {{ background: white; color: {TEXTO}; border: 1px solid {PRIMARIO}; padding: 4px; }}
QFrame#panel {{ background: white; border: 1px solid {BORDE}; }}
QWidget#contenedor {{ background: white; }}
QFrame#casilla {{ background: white; border: 1px solid {BORDE}; border-top: 3px solid {PRIMARIO}; }}
QFrame#casilla QLabel {{ background: transparent; border: none; }}
QFrame#aviso {{ background: #FDECEA; border: 1px solid {ROJO}; border-left: 6px solid {ROJO}; }}
QFrame#aviso QLabel {{ background: transparent; border: none; }}
QLineEdit:read-only {{ background: {FONDO}; }}
QLineEdit:disabled {{ background: {CELDA}; color: {TENUE}; }}
QPushButton:disabled {{ background: {CELDA}; color: {TENUE}; border-color: {BORDE}; }}
QPushButton#grabar {{ font-weight: 700; font-size: 13px; padding: 8px 20px; }}
QPushButton#grabar:checked {{ background: {ROJO}; border-color: {ROJO}; color: white; }}
QPushButton#grabar:checked:hover {{ background: #B71C1C; border-color: #B71C1C; }}
"""
