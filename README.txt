=====================================================================
 TELEMETRÍA UPM MOTOSTUDENT PETROL
 Analizador de telemetría  +  Dashboard en vivo / Grabador CSV
=====================================================================

---------------------------------------------------------------------
1. CÓMO SE ARRANCA
---------------------------------------------------------------------
Requisito único: Python 3.9 o superior (https://www.python.org/downloads/).
En Windows, al instalarlo marca "Add python.exe to PATH".

  Windows (doble clic):
    Analisis_Telemetria.bat   -> abre el analizador
    Grabador_Dashboard.bat    -> abre el dashboard en vivo

  Linux / macOS:
    ./Analisis_Telemetria.sh
    ./Grabador_Dashboard.sh

La primera vez, el lanzador comprueba qué librerías faltan, las instala con
pip (hace falta internet) y arranca el programa. Las siguientes veces ya no
instala nada y abre directamente.

Truco: arrastra uno o varios archivos (CSV o .xrk de RaceStudio3) encima de
Analisis_Telemetria.bat para abrirlos directamente.

Si la instalación falla, el lanzador muestra el comando exacto para hacerlo a
mano, p. ej.:   python -m pip install PyQt6 pyqtgraph numpy

Para abrir archivos .xrk el analizador usa además la librería "libxrk" (con
pyarrow, unos 30 MB), que el lanzador instala solo si falta. Es opcional: si no
hay internet, o tu versión de Python no tiene versión compilada de libxrk
(hay para Python 3.10 a 3.13 en Windows), el analizador arranca igualmente y
solo avisa al intentar abrir un .xrk. A mano:   python -m pip install libxrk

---------------------------------------------------------------------
2. LOS DOS PROGRAMAS
---------------------------------------------------------------------
GRABADOR / DASHBOARD  (paquete dashboard/)
  - Se conecta al broker MQTT (por defecto broker.hivemq.com:1883, topic
    UPM_MotostudentPetrol/#) y recibe mensajes JSON de la STM32.
  - Tiene el mismo aspecto que el analizador (fondo claro, morado de Petrol,
    cabecera con el logo, paneles con barra de título morada y botones
    iguales): los colores, la hoja de estilos, el logo y la cabecera salen de
    comun/estilo.py, así que un cambio ahí vale para los dos programas.
  - Muestra en vivo: panel "Revoluciones y marcha" (cuentarrevoluciones con
    aguja, marcha, luces de cambio) y panel "Variables recibidas" con una
    casilla por cada variable que llegue (se crean solas, con su mini gráfica
    si así se configura).
  - Latencia total (LAT_TOTAL, en ms): si el mensaje trae HORA (hora del día en
    la moto, en ms; 0 = sin sincronizar), se resta de la hora de llegada al PC.
    El PC debe tener el reloj en hora y en la misma zona horaria que la moto;
    si sale negativa, alguno de los dos relojes está mal.
  - Estado en la cabecera, en forma de etiquetas: EN VIVO / SIN DATOS / SIN
    CONEXIÓN, más GRABANDO mientras se graba. Si se cae internet, aparece una
    barra roja de aviso debajo de la cabecera (reintenta solo).
  - Barra de estado (abajo, morada como la del analizador): dice a qué broker
    y topic está escuchando y, después, el último aviso: grabación iniciada,
    guardada o detenida, carpeta cambiada, conexión recuperada, y los errores
    (carpeta no válida, fallo al guardar) en rojo claro. Al pasar el ratón
    por encima sale la ruta completa del archivo.
  - Panel "Grabación": GRABAR / PARAR (el botón se pone rojo mientras graba)
    escribe un CSV en la carpeta elegida (por defecto Escritorio\grabaciones).
    Nombre vacío = fecha y hora. Nunca machaca un archivo existente (añade
    _2, _3...).
  - "Guardar datos…": vuelca a un CSV todo lo recibido desde que se abrió
    el programa (hasta 200 000 filas en memoria).
  - F11: pantalla completa.  Ctrl+C en la consola: cierra limpiamente.
  - Dependencias: PyQt6, paho-mqtt (versión 2 o superior).

ANALIZADOR  (paquete analisis/)
  - Abre uno o varios archivos de telemetría y los superpone, cada sesión con
    su color, al estilo RaceStudio. Admite CSV (los que graba el dashboard con
    los datos de la STM32) y .xrk (los de RaceStudio3 / el registrador AiM), y
    se pueden mezclar: p. ej. el CSV de la STM32 junto al .xrk de la misma
    rodada, para comparar canal a canal (cada archivo tiene su propio origen
    del tiempo, el principio de su registro: no se alinean solos).
  - Pestaña "Tiempo / Distancia": gráficas apiladas con el mismo eje X.
    Rueda = zoom, arrastrar = desplazar, doble clic = ver todo. Tira de
    resumen abajo para moverse por la sesión. Barra espaciadora = fijar
    cursor. Los valores bajo el cursor salen en la leyenda y en el panel.
    * Eje X: botones "Tiempo" / "Distancia". La distancia se calcula
      integrando el canal SPEED (km/h) en el tiempo (regla del trapecio); si
      una sesión no tiene SPEED, no se dibuja en distancia. Al cambiar de eje
      se conservan el cursor, el zoom y las marcas de medida.
    * Medir entre dos puntos: botón "Medir", clic = marca A, otro clic =
      marca B (otro más empieza de nuevo). Las marcas son arrastrables y salen
      en todas las gráficas. Arriba a la derecha aparece, por cada sesión
      visible, el tiempo (Δt) y la distancia (Δd) del tramo, sea cual sea el
      eje X elegido. "Borrar medida" quita las marcas.
    * Estadísticas: panel inferior con mínimo, media y máximo de cada canal y
      sesión, en el tramo visible (zoom), entre las marcas A y B, o en la
      sesión completa. Al colocar A y B pasa solo a "entre A y B".
    * Qué canal va en qué gráfica: en "Canales mostrados", cada canal tiene un
      selector "Gráfica" (1, 2... o "Nueva"). Hasta 4 canales por gráfica; el
      primero usa el eje izquierdo y los demás ejes a la derecha, cada uno con
      su escala. Cada canal de una gráfica lleva un tono de la gama de la
      sesión (o vuelta) y además su tipo de línea (continua, rayas, puntos...).
    * Colores (gamas): cada sesión, y cada vuelta comparada, tiene una gama
      de colores, una familia de tonos parecidos. En una gráfica, el primer
      canal va con el primer tono, el segundo canal con el segundo, etc. Así,
      con TPS y freno en la misma gráfica y dos vueltas, una vuelta se ve en
      rojo y naranja (gama cálida) y la otra en morado y azul (gama fría).
      Gamas predefinidas: cálida, fría, verdes, rosas, azules y tierra; o un
      color único (todos los canales igual, se distinguen por la línea).
      Se cambian con un clic en la muestra de colores de la sesión (Sesiones
      cargadas) o con clic derecho en una vuelta marcada de la pestaña
      "Circuito". El mapa, el histograma, la dispersión y las tablas usan el
      primer tono (el color base). Las gamas están en analisis/colores.py y el
      orden en que se reparten en GAMAS_SESION / GAMAS_VUELTA de
      analisis/estilo.py.
    * Vueltas (como la tira de vueltas de RaceStudio3): bajo las gráficas,
      una fila por sesión visible con vueltas; cada vuelta es una casilla
      de anchura proporcional a lo que dura, con su número y su tiempo (la
      mejor con estrella; las que no cuentan, en gris). Clic = marcar o
      desmarcar la vuelta para compararla, doble clic = solo esa vuelta,
      clic derecho = sus colores; botones "Mejor", "Todas las válidas" y
      "Ninguna". Es la misma selección que la tabla de la pestaña
      "Circuito" (lo que se marca en un sitio sale marcado en el otro). Al
      pasar el ratón: tiempo, diferencia con la mejor y velocidades. Solo
      aparece si alguna sesión visible tiene vueltas
      (analisis/barra_vueltas.py).
    * Escala vertical: botón "Escala" de cada canal -> automática (se ajusta
      a lo que se ve) o mínimo y máximo fijos.
  - Perfil de rodada: cada sesión tiene un botón "Perfil" (pasa a "Perfil ✓"
    cuando está rellenado). Abre un formulario con los datos de la rodada:
      General (nombre, fecha, hora, circuito, piloto, tipo de tanda, moto),
      condiciones ambientales (clima, temperatura ambiente y del asfalto,
      humedad, viento, presión), pista (tipo de asfalto, estado), neumáticos
      (marca/compuesto, presiones), moto (combustible, mapa, suspensiones,
      transmisión), observaciones y "otros datos" libres (pares dato / valor
      para lo que no esté en la lista). Los números y fechas se comprueban. Se
      guarda junto al archivo de la sesión, con su mismo nombre: rodada.csv (o .xrk) -> rodada.perfil.json
      (copia los dos juntos para llevarte el perfil con los datos).
    "Importar de Excel / CSV..." (dentro del formulario) trae los datos de los
    Excel internos del equipo. Entiende dos formas de hoja: una TABLA (primera
    fila = cabeceras, una rodada por fila) y una FICHA (nombre del dato en una
    columna y su valor en la de al lado, una rodada por hoja). Las cabeceras se
    reconocen por su nombre o por sinónimos (Piloto/Rider, Temp. ambiente,
    Presión delantera...); las que no se reconocen pasan a "otros datos", y un
    valor que no cuadre (p. ej. "n/d" en una temperatura) también, para no
    perder nada. Si el archivo trae varias rodadas, pregunta cuál y propone la
    de la fecha de la sesión. Lee .xlsx y .csv (con , ; tabulador o |); no
    necesita instalar nada. Nada se guarda hasta pulsar "Guardar".
  - Informe PDF: botón "Informe PDF..." de la cabecera. Crea un PDF (A4) de
    las sesiones visibles con lo que elijas: perfil de rodada de cada sesión,
    estadísticas (mínimo/media/máximo) de los canales mostrados en el mismo
    tramo que el panel de estadísticas, la medida entre A y B y las gráficas
    tal como están en pantalla. No necesita instalar nada. Con vueltas
    marcadas en la pestaña "Circuito", cada vuelta entra como una "sesión"
    (V3, V5...) y el perfil de rodada se escribe una sola vez por archivo.
  - Canales matemáticos: botón "ƒx Matemáticos" (encima de la lista de todos
    los canales). Crean canales calculados a partir de otros, que se comportan
    como cualquier canal (se muestran en las gráficas, se miden, salen en las
    estadísticas, en el informe y en el histograma, y se les puede fijar la
    escala). Salen en la lista en su propio grupo "Matemáticos". Operaciones:
      suma, resta, producto, cociente (A y B);
      derivada e integral respecto al tiempo;
      recortar por encima y/o por debajo de un valor ("limitar" deja el valor
      en el borde; "descartar" lo deja sin dato y la línea se corta);
      suavizar (media móvil, ventana en segundos);
      escala y desplazamiento (a·A + b, p. ej. para cambiar de unidades);
      valor absoluto.
    Un matemático puede usar otro creado antes (p. ej. suavizar una derivada).
    Se calculan en todas las sesiones (si a una sesión le falta un canal de
    entrada, ese matemático no sale en ella) y se guardan en un JSON
    (Telemetria_PETROL/canales_matematicos.json en tu carpeta de usuario) para
    que estén la próxima vez. No pueden llamarse como un canal de los datos.
  - Pestaña "Circuito" (como el mapa y la lista de vueltas de RaceStudio3):
    la posición GPS, las vueltas y los sectores. Funciona con las sesiones
    que tengan posición GPS: los .xrk la traen (canales "GPS Latitude" y
    "GPS Longitude") y los CSV la tendrán cuando tu sistema grabe el GPS (ver
    "CSV con GPS" más abajo). Un divisor entre la tabla y el mapa permite
    cambiar el reparto de anchura.
    * Mapa: la traza de cada sesión en metros sobre un plano local (norte
      arriba), con zoom con la rueda, arrastrar para desplazar y doble clic
      (o "Ver todo") para ver el circuito entero. "Colorear por" pinta la
      traza con la escala azul -> rojo de cualquier canal (por defecto
      SPEED, como RaceStudio) con una leyenda de mínimo y máximo, o con el
      color de la sesión / vuelta. Si hay sesiones grabadas en sitios muy
      distintos (a más de 20 km de la primera), solo se dibuja la primera y
      se avisa abajo cuáles se han dejado fuera.
    * Cursor: un clic sobre la traza mueve el cursor a ese punto (también
      si estaba fijado con la barra espaciadora; se actualizan el
      tiempo/distancia de la cabecera y los valores del panel). Un punto de
      color marca en el mapa dónde está el cursor de cada sesión o vuelta,
      y debajo se leen los canales que haya en las gráficas (hasta 8).
    * Tabla de vueltas: por cada sesión, número, tiempo, diferencia con la
      mejor ("Δ mejor"), tiempo de cada sector (S1, S2...), velocidad máxima
      y media y distancia. La mejor vuelta va con estrella y resaltada; las
      que no cuentan para la mejor, la media ni la vuelta ideal salen en gris
      con el motivo al pasar el ratón (vuelta de salida o de entrada, mucho
      más corta o más larga que las demás: parada, corte, bandera roja...).
      Debajo: la mejor, la media (± desviación), cuántas son válidas y, con
      sectores, la vuelta ideal (suma de los mejores sectores; en verde el
      mejor tiempo de cada sector).
    * Comparar vueltas: marca la casilla de las vueltas (o pulsa su punto en
      la gráfica "Tiempo por vuelta"); doble clic en una fila = solo esa
      vuelta; botones "Mejor", "Todas las válidas" y "Ninguna". Con vueltas
      marcadas, TODAS las pestañas (gráficas, medidas, estadísticas,
      histograma, dispersión, informe PDF) pasan a trabajar con esas vueltas
      en vez de con las sesiones enteras: cada vuelta con su color y con el
      tiempo y la distancia contados desde su inicio, para superponerlas
      (como el "Local time" de RaceStudio). En el mapa, la sesión entera
      queda de fondo, en gris claro. Al cambiar entre sesiones enteras y
      vueltas, el cursor, las marcas de medida y el zoom vuelven al
      principio (el eje X empieza en otro sitio).
    * Meta y sectores: "Meta" + clic sobre la traza coloca la línea de meta
      (perpendicular al sentido de marcha) y las vueltas se recalculan al
      cruzarla; "+ Sector" + clics añade líneas de sector (se pueden poner
      varias; vuelve a pulsar "+ Sector" para terminar); "Quitar sectores".
      Los sectores se numeran en el orden en que se cruzan en la vuelta. Las
      líneas se aplican a todas las sesiones visibles cuyo recorrido pasa por
      ahí. En un .xrk la meta se deduce sola de donde el registrador corta
      las vueltas, y "Vueltas del archivo" vuelve a las vueltas del
      registrador si las has recalculado con otra meta.
    * Base de circuitos: "Guardar circuito" guarda la meta y los sectores con
      un nombre en circuitos.json (ver punto 4). Al abrir cualquier sesión
      con GPS (.xrk o CSV) cuyo recorrido cruce la meta de un circuito
      guardado, se reconoce solo: usa su meta y sus sectores y, si el archivo
      no traía vueltas, las calcula.
    * Cómo se detectan los cruces de meta: se busca cuándo el recorrido
      corta el segmento de la línea (con interpolación entre muestras, así
      el tiempo sale con precisión de milisegundos: en vuestro .xrk coincide
      con el del registrador a menos de 20 ms), solo si la moto va a más de
      2 m/s (el ruido del GPS parada sobre la línea no cuenta) y con al menos
      10 s entre cruces. Los parámetros están al principio de
      analisis/circuito.py.
    * En la pestaña "Tiempo / Distancia", con sesiones enteras, líneas de
      puntos verticales marcan dónde empieza cada vuelta de la primera
      sesión que las tenga (V1, V2...), en tiempo y en distancia.
  - Pestaña "Histograma": cómo se reparten los valores de un canal. Eje
    vertical: % del tiempo (por defecto), segundos o número de muestras; cada
    sesión visible con su color y una raya discontinua en su media. Se elige
    el canal (también los matemáticos), el número de intervalos ("Auto" usa un
    intervalo por valor si los datos son enteros, como la marcha) y el tramo:
    sesión completa, tramo visible (zoom) o entre las marcas A y B. Debajo,
    muestras, tiempo, media, mediana, desviación típica, mínimo y máximo.
  - Pestaña "Dispersión (XY)": un canal contra otro (cada muestra es un
    punto), un color por sesión. Se elige el canal de cada eje (con un botón
    ⇄ para intercambiarlos) y el tramo (sesión completa, zoom visible o entre
    las marcas A y B). Regresión: sin regresión, lineal, cuadrática, o ambas
    (la recta va continua y la parábola a rayas). Se ajusta por separado a
    cada sesión por mínimos cuadrados, y debajo de la gráfica salen, por
    sesión y regresión, la ecuación (en las unidades reales de los canales),
    R², el error típico y el número de puntos. Si hay más de 30000 puntos se
    dibujan solo algunos, pero el ajuste usa siempre todos.
  - Pestaña "Informe de canales": mínimo, máximo y media de cada canal, de
    toda la sesión o solo del tramo con zoom.
  - Eje de tiempo de un CSV: usa la columna t de la STM32 (en décimas de
    segundo; los CSV antiguos, en ms: se distingue sola por el paso entre
    muestras); si no es
    válida usa t_rx; si tampoco, el número de muestra (y lo avisa en la barra
    inferior).
  - CSV con GPS (para cuando tu sistema grabe la posición): si el CSV trae
    dos columnas de posición en grados decimales, con alguno de estos pares de
    nombres (mayúsculas y minúsculas da igual): GPS Latitude / GPS Longitude,
    LAT / LON, LATITUDE / LONGITUDE, LATITUD / LONGITUD, GPS_LAT / GPS_LON o
    GPS_LATITUDE / GPS_LONGITUDE, la sesión tiene mapa, vueltas y sectores
    igual que un .xrk. Un CSV no trae vueltas: coloca la meta en el mapa (o
    usa un circuito guardado) y las vueltas salen de cruzarla. Las posiciones
    (0, 0) o vacías se toman como "sin fix". Para otros nombres, añade el par
    a CANALES_POSICION en comun/canales.py. Hace falta un eje de tiempo real
    (la columna t, o t_rx): con el número de muestra no hay mapa.
  - Archivos .xrk de RaceStudio3 / AiM: se abren como una sesión más y todo lo
    anterior funciona igual (gráficas, distancia, medidas, histograma,
    dispersión, matemáticos, perfil, informe PDF). Cómo se interpretan:
      * Cada canal del .xrk va a su frecuencia (acelerómetro 50 Hz, GPS 10 Hz,
        temperaturas 1 Hz...), pero el analizador usa un solo eje de tiempo,
        así que todos se pasan a una rejilla común con el paso del canal más
        rápido (50 Hz en vuestros archivos). Los canales continuos (RPM,
        velocidad, temperaturas...) se unen con rectas; los discretos (marcha,
        estados, contadores) mantienen el último valor, para que no salgan
        marchas "2.4". Donde un canal no tiene dato (p. ej. el GPS antes de
        tener posición) se queda sin dato, sin inventar rectas.
      * El tiempo es el del registrador: 0 = principio del registro, igual que
        en RaceStudio3.
      * Cada canal sale con la unidad y los decimales del archivo (p. ej.
        SuspD [mm], InlineAcc [g]). Si el canal ya está en el catálogo común
        (RPM, TPS, ECT...), se respeta el del catálogo.
      * Distancia: se crea un canal SPEED (km/h) a partir de la velocidad GPS
        ("GPS Speed", en m/s); si no hay GPS, de la velocidad de rueda
        ("Speed1"). Antes del primer fix del GPS la moto se da por parada. Se
        integra como en los CSV. El texto emergente de la sesión dice cuál se
        ha usado.
      * Perfil de rodada: si no hay uno guardado, se rellena con los datos
        del registro (piloto, moto, circuito, nombre de la sesión, fecha,
        hora, campeonato, registrador). No se guarda nada hasta pulsar
        "Guardar" en el perfil; si hay uno guardado, manda ese.
      * Vueltas: se leen (número, inicio, fin y tipo, en la lista Sesion.vueltas)
        y alimentan la pestaña "Circuito" (tabla de vueltas, comparación,
        mejor vuelta). Una peculiaridad de vuestro registro: las vueltas 0 y 1
        (de ~13,4 s) no empiezan en la línea de meta, por eso salen como "no
        válidas" (mucho más cortas que las demás). Se pueden recalcular con
        una meta puesta a mano.
      * Posición: los canales GPS Latitude / GPS Longitude dan el recorrido
        del mapa (las muestras sin fix, o en 0,0, no se dibujan).
        Tampoco se usan las muestras del GPS con fix 2D o con una precisión
        peor que 100 m (GPS_Position_Accuracy): al coger señal el receptor
        puede dar una posición a casi 1 km y 190 km/h estando parado, que
        dibujaba una línea en el mapa y falseaba la velocidad máxima.
        Umbrales en FIX_MINIMO y PRECISION_MAX_M de analisis/lector_xrk.py.
      * El perfil se guarda junto al .xrk: rodada.xrk -> rodada.perfil.json.
  - Dependencias: PyQt6, pyqtgraph, numpy; opcional libxrk (para los .xrk).

---------------------------------------------------------------------
3. ESTRUCTURA DE ARCHIVOS
---------------------------------------------------------------------
  Analisis_Telemetria.bat/.sh  Ejecutables (llaman a lanzador.py)
  Grabador_Dashboard.bat/.sh
  lanzador.py                  Comprueba e instala dependencias y arranca

  comun/                       Compartido por los dos programas
    canales.py                 Catálogo ÚNICO de canales: nombre, unidad, decimales, y
                               los nombres de las columnas de posición GPS
    estilo.py                  Aspecto ÚNICO: paleta de colores, hoja de estilos de Qt,
                               logo, icono de ventana, barra de título y cabecera
                               base (CabeceraBase)
    rutas.py                   Carpeta de grabaciones (Escritorio\grabaciones) y
                               archivos de canales matemáticos y circuitos

  analisis/
    __main__.py                Arranque
    estilo.py                  Lo propio del analizador: textos, tamaños de
                               gráficas y paneles, colores de las sesiones
    sesion.py                  Modelo sin interfaz: Sesion (base) con SesionCSV y
                               SesionXRK, ConjuntoSesiones y los ejes X (Abscisa:
                               AbscisaTiempo, AbscisaDistancia)
    circuito.py                Modelo sin interfaz: Trayectoria (recorrido GPS en
                               metros), LineaCruce (meta o sector: detecta cuándo
                               se cruza), Circuito (meta + sectores, detección de
                               vueltas) y BaseCircuitos (circuitos.json)
    vueltas.py                 Modelo sin interfaz: AnalisisVueltas (tiempos, vueltas
                               válidas, mejor, sectores, vuelta ideal) y
                               SeleccionVueltas (qué vueltas se comparan)
    lector_xrk.py              Modelo sin interfaz: lectura de .xrk (libxrk) y paso
                               de todos los canales a un eje de tiempo común
    disposicion.py             Modelo sin interfaz: Disposicion (qué canal va en
                               qué gráfica) y Escalas (escala vertical por canal)
    medicion.py                Modelo sin interfaz: Medicion (marcas A y B)
    operaciones.py             Modelo sin interfaz: las operaciones de los canales
                               matemáticos (una clase por operación)
    matematicos.py             Modelo sin interfaz: CanalMatematico, Matematicos
                               (definiciones, cálculo y guardado en JSON)
    perfil.py                  Modelo sin interfaz: PerfilRodada y el catálogo de
                               campos de la rodada (CAMPOS)
    importar.py                Modelo sin interfaz: lectura de Excel (.xlsx) y CSV
                               con datos de rodadas
    informe.py                 Informe en PDF (Informe: arma el texto y escribe el
                               archivo con las clases de Qt)
    histograma.py              Modelo sin interfaz: Histograma (intervalos, alturas
                               y resumen de cada sesión)
    dispersion.py              Modelo sin interfaz: Dispersion (puntos de dos
                               canales) y Ajuste (regresión polinómica)
    widgets.py                 Filas de lista, gráficas, ejes
    mapa.py                    GraficaMapa (traza GPS coloreada, meta, sectores,
                               cursor) y GraficaTiemposVuelta
    pestana_circuito.py        Pestaña "Circuito": tabla de vueltas + mapa
    paneles.py                 Cabecera (sobre CabeceraBase), panel lateral, barra de herramientas de
                               gráficas, zona de gráficas, estadísticas,
                               pestañas de histograma, dispersión e informe
    dialogos.py                Escala vertical de un canal; lista y formulario de
                               canales matemáticos
    dialogos_perfil.py         Formulario del perfil de rodada, elegir fila al
                               importar de Excel y opciones del informe PDF
    ventana.py                 Ventana principal (coordina todo)
    logo.png                   Logo del equipo, también para el dashboard (ver punto 5)

  dashboard/
    __main__.py                Arranque
    config.py                  MQTT, RPM, luces, refresco, mini gráficas  <- lo que se suele tocar
    estilo.py                  Lo propio del dashboard: subtítulo, textos de los
                               estados y las pocas reglas de estilo que añade a
                               la hoja común (casillas, aviso, botón GRABAR)
    fuente_mqtt.py             Conexión MQTT (paho) con señales de Qt
    grabador.py                Escritura de CSV, sin interfaz
    dibujo.py                  Utilidades de dibujo (Pintable, WidgetPintado) y
                               PanelTitulo (panel con barra de título morada)
    instrumentos.py            Cabecera con indicadores, aviso de conexión, luces
                               de cambio, cuentarrevoluciones, casillas
    ventana.py                 Ventana principal y panel de grabación

---------------------------------------------------------------------
4. CONFIGURACIÓN RÁPIDA
---------------------------------------------------------------------
  - Broker, topic, usuario, TLS, RPM de zona roja, mini gráficas...:
      dashboard/config.py
  - Añadir o cambiar la unidad/decimales/nombre de una variable (cambia en
    los DOS programas a la vez):  comun/canales.py
  - Otra carpeta de grabaciones fija:  comun/rutas.py
  - Colores, tipografía, estilo de botones y pestañas, logo y cabecera de LOS
    DOS programas (se ven igual):  comun/estilo.py
  - Tamaños del analizador (canales máximos por gráfica, ancho de los ejes,
    altura del panel de estadísticas) y colores de las sesiones:
    analisis/estilo.py
  - Textos de los estados del dashboard y reglas de estilo que solo usa él:
    dashboard/estilo.py
  - Qué canal se usa para calcular la distancia:  CANAL_VELOCIDAD en
    comun/canales.py (debe estar en km/h)
  - Dónde se guardan los canales matemáticos y los circuitos:  comun/rutas.py
    (circuitos.json está en Telemetria_PETROL de tu carpeta de usuario, junto a
    canales_matematicos.json; es un JSON legible que se puede compartir)
  - Nombres de las columnas de GPS de un CSV:  CANALES_POSICION en
    comun/canales.py
  - Detección de vueltas (ancho de la línea, velocidad mínima para contar un
    cruce, separación mínima entre cruces, qué vuelta se considera "mucho más
    corta o larga"): constantes al principio de analisis/circuito.py y de
    analisis/vueltas.py
  - Colores de las vueltas comparadas, de la meta y de los sectores:
    analisis/estilo.py
  - Añadir o cambiar un campo del perfil de rodada (formulario, importación de
    Excel e informe PDF salen de ahí):  CAMPOS en analisis/perfil.py
  - Añadir una operación matemática nueva: una subclase de Operacion en
    analisis/operaciones.py y ponerla en OPERACIONES

---------------------------------------------------------------------
5. LOGO
---------------------------------------------------------------------
El logo no va incrustado en el código: es un archivo PNG, y lo usan los dos
programas (cabecera e icono de la ventana). Se busca, por este orden, en
    comun/logo.png        <- el sitio normal
    analisis/logo.png     <- donde lo pedía la versión anterior (sigue valiendo)
Para usar tu logo, copia el PNG como comun/logo.png (mejor con letras blancas
y fondo transparente, porque va sobre la cabecera morada oscura). Mientras no
exista ninguno de los dos, se dibuja el logo provisional "UPM PETROL" en los
dos programas.

---------------------------------------------------------------------
6. QUÉ HA CAMBIADO RESPECTO A LOS PROGRAMAS ANTERIORES
---------------------------------------------------------------------
El dashboard cambia de aspecto: antes era oscuro, con efecto neón y rayas de
monitor antiguo (CRT); ahora usa el mismo estilo claro y morado que el
analizador. Se usa igual (mismos controles, mismos datos y mismo CSV). Por
dentro, el aspecto de los dos programas sale de una sola tabla (comun/estilo.py).

Los cuatro pilares de la programación orientada a objetos
  - Abstracción: FuenteMQTT esconde paho-mqtt detrás de dos señales
    (datoRecibido, estadoConexion); GrabadorCSV esconde los archivos;
    Sesion esconde la lectura del archivo (CSV o .xrk) y el eje de tiempo;
    Canal describe cada variable.
  - Encapsulación: se acabaron las ~20 variables globales del dashboard;
    cada clase guarda su estado en atributos privados (_atributo) y lo
    expone con propiedades y métodos (grabando, rango, cursor_fijo...).
  - Herencia: Pintable -> WidgetPintado -> LucesCambio, Cuentarrevoluciones,
    MiniGrafica; PanelTitulo -> BarraGrabacion;
    CabeceraBase -> Cabecera (analizador) y Cabecera (dashboard);
    FilaLista -> FilaSesion, FilaCanalMostrado;
    GraficaBase -> GraficaCanales, GraficaResumen, GraficaHistograma,
    GraficaDispersion, GraficaMapa, GraficaTiemposVuelta;
    Abscisa -> AbscisaTiempo, AbscisaDistancia;
    Sesion -> SesionCSV, SesionXRK;
    Operacion -> Suma, Resta, Producto, Cociente, Derivada, Integral,
    Recortar, MediaMovil, Lineal, Absoluto.
  - Polimorfismo: cada widget pintado redefine pintar(); los instrumentos
    (Cuentarrevoluciones, Casilla) comparten recibir()/animar() y la ventana
    les pasa los datos sin saber de qué tipo son; las gráficas redefinen
    _preparar_curva(); las abscisas redefinen valores() y formatear(), y el
    resto del programa trata igual al tiempo y a la distancia; cada tipo de
    Sesion redefine _cargar() y el resto del programa no sabe de qué archivo
    vienen los datos; cada Operacion
    matemática redefine formula(), unidad() y calcular(), y el formulario de
    canales matemáticos se construye solo con los parámetros que declara.

Circuitos y GPS (nuevo)
  - El analizador copia de RaceStudio3 el mapa GPS, la tabla de vueltas, la
    comparación de vueltas, los sectores y la vuelta ideal (pestaña
    "Circuito"). Funciona con .xrk y, cuando haya columnas de GPS, también con
    los CSV de tu sistema: el modelo (circuito.py, vueltas.py) no sabe de qué
    archivo viene la posición.
  - Pendiente: la vuelta de referencia superpuesta de fondo (la comparación
    de vueltas de la pestaña "Circuito" es la base) y teselas de mapa
    (satélite): el mapa dibuja solo la traza.

Simplificación
  - Librerías eliminadas: queue (sustituida por señales de Qt), os (pathlib),
    base64 (el logo es un archivo). Ninguna dependencia nueva.
  - Una sola tabla de canales para los dos programas (antes había dos) y una
    sola tabla de aspecto (colores, hoja de estilos, logo y cabecera).
  - El analizador separa modelo (sesion.py, sin interfaz y probado) de vista.

Errores corregidos
  - Grabador: si llegaba una variable nueva después del primer mensaje
    (p. ej. de otro subtopic), se perdía. Ahora se añade la columna al CSV.
  - Grabador: un JSON válido que no fuese un objeto (p. ej. "42") cerraba
    el procesamiento con error; ahora se ignora con aviso.
  - Dashboard: los valores true/false ya no crean casillas como si fueran 1/0.
  - Analizador: al abrir sesiones nuevas ahora se ve la sesión completa (antes
    se quedaba el zoom anterior aunque el código pretendía reiniciarlo).
  - Analizador: la zona de la tira de resumen ya no se puede sacar fuera de
    la sesión; el mismo CSV abierto con rutas distintas ya no se duplica;
    al quitar una sesión no se queda la pantalla sin ningún canal.
  - Analizador: algunos canales (ROLL, P_FRENOS, MAP, SPEED, Latencia) usan
    ahora los mismos decimales que en el dashboard (catálogo común).
