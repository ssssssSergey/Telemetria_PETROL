"""Configuración del dashboard: conexión MQTT, comportamiento y aspecto. Es lo único que normalmente hay que tocar."""

# ---------------- MQTT ----------------
BROKER = "broker.hivemq.com"
PUERTO = 1883                      # 1883 sin cifrar, 8883 con TLS
TOPIC = "UPM_MotostudentPetrol/#"  # "#" = todos los subtopics
USUARIO = None                     # None = sin usuario
PASSWORD = None
USAR_TLS = False

# ---------------- Grabación ----------------
GRABAR_AL_INICIAR = False     # True = empieza a grabar solo al arrancar
MAX_FILAS_MEMORIA = 200_000   # Filas en memoria para «Guardar datos…» (unas 11 h a 5 Hz); las más antiguas se descartan

# ---------------- Instrumentos ----------------
VAR_RPM = "RPM"           # Variable del cuentarrevoluciones
VAR_MARCHA = "GEAR"       # Variable de la marcha (el 0 se muestra como "N")
RPM_MAX = 14000           # Fondo de escala
RPM_ZONA_ROJA = 12000     # Desde aquí zona rosa y luces parpadeando (menor que RPM_MAX)
RPM_LUCES_INICIO = 9000   # Desde aquí se encienden las luces de cambio (menor que RPM_ZONA_ROJA)
N_LUCES = 15
MINIGRAFICA = set()       # Variables con mini gráfica de evolución, p. ej. {"TPS", "SPEED"}
VENTANA_MINI_S = 30       # Segundos de histórico de las mini gráficas
COLUMNAS_CASILLAS = 3
ALTURA_CASILLA = 100
REFRESCO_MS = 33          # Refresco de la animación (33 ms ≈ 30 fps)
EFECTO_CRT = False         # Líneas de escaneo y viñeta tipo monitor antiguo
# Unidades, nombres y decimales de cada variable: comun/canales.py (compartido con el analizador)

# ---------------- Paleta cyberpunk (morado Petrol + neones) ----------------
FONDO = "#07030f"
PANEL = "#0e0722"
BORDE = "#3a1a78"
ACENTO = "#b026ff"
CLARO = "#d58bff"
TEXTO = "#eafcff"
TENUE = "#8274b0"
ROJO = "#ff2d95"
CIAN = "#00f0ff"
AMARILLO = "#fcee0a"
FUENTES = ["Bahnschrift", "Segoe UI", "Arial"]  # Para un look más cyberpunk instala "Orbitron" y ponla la primera
FUENTES_MONO = ["Consolas", "Courier New"]

HOJA = f"""
QToolTip {{ background: {PANEL}; color: {CIAN}; border: 1px solid {CIAN}; padding: 4px; }}
QWidget#contenedor {{ background: transparent; }}
QScrollArea {{ background: transparent; border: none; }}
QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {ACENTO}; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: {CIAN}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: rgba(75, 29, 143, 70); }}
QLineEdit {{ background: rgba(8, 3, 20, 235); color: {CIAN}; border: 1px solid {BORDE}; border-left: 3px solid {CIAN};
            border-radius: 0px; padding: 6px 10px; placeholder-text-color: {TENUE}; selection-background-color: {ACENTO}; }}
QLineEdit:disabled {{ color: {TENUE}; border-left: 3px solid {BORDE}; }}
"""
