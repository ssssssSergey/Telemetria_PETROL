"""Configuración visual del analizador: textos y tamaños propios. La paleta y la hoja de estilos son comunes con el dashboard (comun/estilo.py)."""
from comun.estilo import (ALTO_LOGO, BORDE, CABECERA, CELDA, CLARO, FONDO, HOJA, MEDIO, NOMBRE_EQUIPO, OSCURO,  # noqa: F401 (se reexportan)
                          PRIMARIO, RESALTE, ROJO, TENUE, TEXTO, TEXTO_CABECERA)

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
COLORES_SESION = ["#7B2CBF", "#E8710A", "#0097A7", "#D81B60", "#2E7D32", "#1565C0", "#6D4C41", "#455A64"]
COLORES_VUELTA = ["#E53935", "#1E88E5", "#43A047", "#FB8C00", "#8E24AA", "#00ACC1", "#F4511E", "#5E35B1", "#7CB342", "#D81B60", "#3949AB", "#00897B"]  # Una por vuelta comparada
COLOR_LINEA_VUELTA = "#8A8296"  # Líneas de cambio de vuelta en las gráficas de tiempo
COLOR_META = "#111111"      # Línea de meta en el mapa
COLOR_SECTOR = "#E65100"    # Líneas de sector en el mapa
COLOR_FONDO_MAPA = "#FFFFFF"
