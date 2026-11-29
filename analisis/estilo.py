"""Configuración visual del analizador: textos, tamaños, paleta y hoja de estilos."""

NOMBRE_EQUIPO = "UPM MOTOSTUDENT PETROL"
SUBTITULO = "Análisis de telemetría"
ALTO_LOGO = 52             # Altura del logo en la cabecera (px)
ALTURA_GRAFICA = 120       # Altura mínima de cada gráfica (si no caben, aparece scroll)
MAX_CANALES_POR_GRAFICA = 4  # Cuántos canales caben en una misma gráfica (cada uno con su eje y su escala)
ANCHO_EJE = 80             # Ancho de cada eje vertical, izquierdo o derecho (igual en todas para que las gráficas queden alineadas)
ALTO_ESTADISTICAS = 150    # Altura del panel de mínimos / medias / máximos
ANCHO_PANEL = 360          # Ancho del panel izquierdo
VENTANA_ANCHO_MAX = 1400   # Tamaño máximo de la ventana al abrir
VENTANA_ALTO_MAX = 820
VENTANA_FRACCION = 0.92    # La ventana nunca ocupa más de esta fracción de la pantalla

# Paleta: morado de Petrol sobre fondo claro, como RaceStudio3
PRIMARIO = "#7B2CBF"
OSCURO = "#4A1D7A"
CABECERA = "#2E1156"
MEDIO = "#9D4EDD"
CLARO = "#EFE6FA"
RESALTE = "#E3D3F7"
BORDE = "#CDBBE6"
FONDO = "#F7F3FC"
CELDA = "#ECE7F3"
TEXTO = "#222222"
TENUE = "#777777"
ROJO = "#D32F2F"
COLOR_MARCA_A = "#0D47A1"  # Marcas de medida entre dos puntos
COLOR_MARCA_B = "#E65100"
COLORES_SESION = ["#7B2CBF", "#E8710A", "#0097A7", "#D81B60", "#2E7D32", "#1565C0", "#6D4C41", "#455A64"]

HOJA = f"""
QMainWindow, QWidget#fondo {{ background: {FONDO}; }}
QWidget {{ font-family: "Segoe UI", Arial; font-size: 12px; color: {TEXTO}; }}
QFrame#cab {{ background: {CABECERA}; border-bottom: 3px solid {MEDIO}; }}
QFrame#cab QPushButton {{ background: rgba(255, 255, 255, 26); color: white; border: 1px solid rgba(255, 255, 255, 90); border-radius: 4px; padding: 6px 14px; }}
QFrame#cab QPushButton:hover {{ background: rgba(255, 255, 255, 55); border-color: white; }}
QFrame#cab QPushButton:checked {{ background: {MEDIO}; border-color: #D9B8F5; }}
QFrame#barra {{ background: {CLARO}; border: 1px solid {BORDE}; }}
QFrame#barra QLabel {{ background: transparent; border: none; }}
QFrame#barra QPushButton {{ padding: 4px 12px; }}
QFrame#fila {{ background: white; border-bottom: 1px solid {BORDE}; }}
QFrame#fila QLabel, QFrame#fila QCheckBox {{ background: transparent; border: none; }}
QToolButton#quitar {{ border: none; color: {ROJO}; font-size: 18px; font-weight: bold; background: transparent; }}
QTabWidget::pane {{ border: 1px solid {BORDE}; top: -1px; background: white; }}
QTabBar::tab {{ background: {CLARO}; border: 1px solid {BORDE}; border-bottom: none; padding: 9px 22px;
               margin-right: 2px; font-size: 13px; font-weight: 600; color: {OSCURO}; }}
QTabBar::tab:selected {{ background: white; color: {PRIMARIO}; border-top: 3px solid {PRIMARIO}; }}
QTabBar::tab:hover:!selected {{ background: {RESALTE}; }}
QPushButton {{ background: white; border: 1px solid {BORDE}; border-radius: 4px; padding: 6px 14px; }}
QPushButton:hover {{ background: {CLARO}; border-color: {PRIMARIO}; }}
QPushButton:checked {{ background: {PRIMARIO}; color: white; border-color: {PRIMARIO}; }}
QLineEdit, QComboBox {{ border: 1px solid {BORDE}; border-radius: 3px; padding: 4px 6px; background: white; }}
QTableWidget {{ background: white; gridline-color: #E6E0EE; border: 1px solid {BORDE}; alternate-background-color: #FAF7FD; }}
QHeaderView::section {{ background: {OSCURO}; color: white; padding: 5px; border: none; font-weight: 600; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea#lista {{ background: white; border: 1px solid {BORDE}; }}
QScrollBar:vertical {{ background: {FONDO}; width: 11px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {BORDE}; min-height: 30px; border-radius: 5px; }}
QScrollBar::handle:vertical:hover {{ background: {MEDIO}; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QStatusBar {{ background: {OSCURO}; color: white; }}
QStatusBar QLabel {{ color: white; }}
"""
