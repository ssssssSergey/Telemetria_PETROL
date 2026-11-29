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
RPM_ZONA_ROJA = 12000     # Desde aquí zona roja y luces parpadeando (menor que RPM_MAX)
RPM_LUCES_INICIO = 9000   # Desde aquí se encienden las luces de cambio (menor que RPM_ZONA_ROJA)
N_LUCES = 15
MINIGRAFICA = set()       # Variables con mini gráfica de evolución, p. ej. {"TPS", "SPEED"}
VENTANA_MINI_S = 30       # Segundos de histórico de las mini gráficas
COLUMNAS_CASILLAS = 3
ALTURA_CASILLA = 100
REFRESCO_MS = 33          # Refresco de la animación (33 ms ≈ 30 fps)
# Unidades, nombres y decimales de cada variable: comun/canales.py (compartido con el analizador)

# Colores, tipografía y estilo: comun/estilo.py (compartido con el analizador) y dashboard/estilo.py (lo propio del dashboard)
