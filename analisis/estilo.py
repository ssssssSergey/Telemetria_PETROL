"""Configuración visual del analizador: textos y tamaños propios. La paleta y la hoja de estilos son comunes con el dashboard (comun/estilo.py)."""
from comun.estilo import (ALTO_LOGO, BORDE, CABECERA, CELDA, CLARO, FONDO, HOJA, MEDIO, NOMBRE_EQUIPO, OSCURO,  # noqa: F401 (se reexportan)
                          PRIMARIO, RESALTE, ROJO, TENUE, TEXTO, TEXTO_CABECERA)
from .colores import AZULES, CALIDA, FRIA, ROSAS, TIERRA, VERDES

SUBTITULO = "Análisis de telemetría"
ALTURA_GRAFICA = 120       # Altura mínima de cada gráfica (si no caben, aparece scroll)
MAX_CANALES_POR_GRAFICA = 4  # Cuántos canales caben en una misma gráfica (cada uno con su eje y su escala)
ANCHO_EJE = 80             # Ancho de cada eje vertical, izquierdo o derecho (igual en todas para que las gráficas queden alineadas)
ALTO_ESTADISTICAS = 150    # Altura del panel de mínimos / medias / máximos
ANCHO_PANEL = 360          # Ancho del panel izquierdo
VENTANA_ANCHO_MAX = 1400   # Tamaño máximo de la ventana al abrir
VENTANA_ALTO_MAX = 820
VENTANA_FRACCION = 0.92    # La ventana nunca ocupa más de esta fracción de la pantalla

COLOR_MARCA_A = "#0D47A1"  # Marcas de medida entre dos puntos
COLOR_MARCA_B = "#E65100"
# Gama de color de cada sesión / vuelta comparada, en el orden en que se reparten (ver analisis/colores.py).
# Las sesiones empiezan por la fría (morado, el color del equipo); las vueltas, por la cálida y la fría, que son las más distintas.
GAMAS_SESION = [FRIA, CALIDA, VERDES, ROSAS, AZULES, TIERRA]
GAMAS_VUELTA = [CALIDA, FRIA, VERDES, ROSAS, AZULES, TIERRA]
COLOR_LINEA_VUELTA = "#8A8296"  # Líneas de cambio de vuelta en las gráficas de tiempo
COLOR_META = "#111111"      # Línea de meta en el mapa
COLOR_SECTOR = "#E65100"    # Líneas de sector en el mapa
COLOR_FONDO_MAPA = "#FFFFFF"
