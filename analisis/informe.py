"""Informe de rodada en PDF: perfil de cada sesión, estadísticas de los canales y las gráficas tal como se ven.

Se escribe con las propias clases de Qt (QTextDocument + QPdfWriter), así que no hace falta instalar nada más.
El texto del informe se construye aparte (html()) de la escritura del archivo (guardar()), para poder revisarlo sin abrir un PDF.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from html import escape
from pathlib import Path

from PyQt6 import QtCore, QtGui

from . import estilo
from .perfil import PerfilRodada
from .sesion import formato_tiempo


@dataclass
class DatosSesion:
    """Lo que el informe cuenta de una sesión."""

    nombre: str
    color: str
    archivo: str
    inicio: datetime | None
    duracion: float
    muestras: int
    perfil: PerfilRodada
    estadisticas: list[tuple[str, str, str, str]] = field(default_factory=list)  # (canal, mínimo, media, máximo) ya escritos
    sufijo: str = ""          # Se añade al título: « · V3» cuando es una vuelta de una sesión
    con_perfil: bool = True   # Si se escribe su perfil (de varias vueltas de la misma sesión, solo la primera lo lleva)


@dataclass
class Informe:
    """Un informe de rodada. Cada parte se incluye o no según lo que se haya pedido (perfil=False, estadisticas=None, graficas=[]...)."""

    titulo: str
    sesiones: list[DatosSesion]
    perfil: bool = True
    tramo_estadisticas: str | None = None   # Si no es None se incluyen las estadísticas, de ese tramo (texto)
    medida: list[str] = field(default_factory=list)   # Líneas (HTML) de la medida entre A y B
    graficas: list[QtGui.QImage] = field(default_factory=list)
    logo: QtGui.QPixmap | None = None
    ancho_imagen: int = 680             # Ancho de las gráficas en la página (en píxeles del documento; caben 688)

    # ----- Texto -----
    def html(self) -> str:
        partes = [f"<body style=\"font-family: 'Segoe UI', Arial, sans-serif; font-size: 9pt; color: #222222;\">", self._cabecera()]
        for i, s in enumerate(self.sesiones):
            salto = ' style="page-break-before: always;"' if i else ""
            partes.append(f"<div{salto}>{self._sesion(s)}</div>")
        if self.graficas:
            partes.append(f'<div style="page-break-before: always;">{self._graficas()}</div>')
        partes.append("</body>")
        return "".join(partes)

    def _cabecera(self) -> str:
        logo = '<img src="logo" width="48" height="48">' if self.logo is not None else ""
        return (f'<table width="100%" cellspacing="0" cellpadding="6" bgcolor="{estilo.OSCURO}"><tr>'
                f'<td width="60">{logo}</td>'
                f'<td><span style="font-size: 15pt; font-weight: bold; color: white;">{escape(self.titulo)}</span><br>'
                f'<span style="color: {estilo.TEXTO_CABECERA};">{escape(estilo.NOMBRE_EQUIPO)}  ·  {escape(estilo.SUBTITULO)}  ·  '
                f'{datetime.now().strftime("%d/%m/%Y")}</span></td></tr></table><p></p>')

    def _sesion(self, s: DatosSesion) -> str:
        titulo = (s.perfil.get("titulo") or s.nombre) + s.sufijo
        cuando = (s.inicio.strftime("%d/%m/%Y %H:%M:%S") + "  ·  ") if s.inicio else ""
        trozos = [f'<h2 style="color: {estilo.PRIMARIO};"><span style="color: {s.color};">■</span> {escape(titulo)}</h2>',
                  f'<p style="color: #777777;">Archivo {escape(s.archivo)}  ·  {escape(cuando)}duración {formato_tiempo(s.duracion)}  ·  {s.muestras} muestras</p>']
        if self.perfil and s.con_perfil:
            trozos.append(self._perfil(s.perfil))
        if self.tramo_estadisticas is not None:
            trozos.append(self._estadisticas(s))
        if self.medida and s is self.sesiones[0]:
            trozos.append("<h3>Medida entre las marcas A y B</h3><p>" + "<br>".join(self.medida) + "</p>")
        return "".join(trozos)

    @staticmethod
    def _perfil(perfil: PerfilRodada) -> str:
        if not perfil:
            return '<p style="color: #777777;"><i>Esta sesión no tiene perfil de rodada.</i></p>'
        filas = ["<h3>Perfil de rodada</h3>", '<table width="100%" cellspacing="0" cellpadding="3" border="0">']
        for grupo, lineas in perfil.filas():
            filas.append(f'<tr><td colspan="2" bgcolor="{estilo.RESALTE}" style="color: {estilo.OSCURO}; font-weight: bold;">{escape(grupo)}</td></tr>')
            for etiqueta, valor in lineas:
                valor_html = escape(valor).replace("\n", "<br>")
                filas.append(f'<tr><td width="32%" style="color: #555555;">{escape(etiqueta)}</td><td>{valor_html}</td></tr>')
        filas.append("</table>")
        return "".join(filas)

    def _estadisticas(self, s: DatosSesion) -> str:
        if not s.estadisticas:
            return "<h3>Estadísticas</h3><p><i>Sin datos de los canales mostrados.</i></p>"
        filas = [f"<h3>Estadísticas de los canales mostrados</h3><p style=\"color: #777777;\">Tramo: {escape(self.tramo_estadisticas)}</p>",
                 '<table width="100%" cellspacing="0" cellpadding="3" border="0">',
                 f'<tr bgcolor="{estilo.OSCURO}" style="color: white; font-weight: bold;"><td>Canal</td>'
                 '<td align="right">Mínimo</td><td align="right">Media</td><td align="right">Máximo</td></tr>']
        for i, (canal, minimo, media, maximo) in enumerate(s.estadisticas):
            fondo = f' bgcolor="{estilo.CELDA}"' if i % 2 else ""
            filas.append(f'<tr{fondo}><td>{escape(canal)}</td><td align="right">{minimo}</td><td align="right">{media}</td><td align="right">{maximo}</td></tr>')
        filas.append("</table>")
        return "".join(filas)

    def _graficas(self) -> str:
        leyenda = "  ".join(f'<span style="color: {s.color};">■</span> {escape(s.nombre)}' for s in self.sesiones)
        imagenes = "".join(f'<p><img src="grafica{i}" width="{self.ancho_imagen}"></p>' for i in range(len(self.graficas)))
        return f"<h2 style=\"color: {estilo.PRIMARIO};\">Gráficas</h2><p>{leyenda}</p>{imagenes}"

    # ----- Archivo -----
    MARGEN_MM = 14

    def guardar(self, ruta: Path | str) -> None:
        """Escribe el PDF (A4 vertical, con «Página n de m» abajo). Lanza OSError si no se puede crear el archivo.

        Las páginas se dibujan una a una con QPainter y los márgenes se ponen aquí (no con los del QPdfWriter): así el resultado
        no depende de cómo cada versión de Qt reparta los márgenes al imprimir un QTextDocument.
        """
        escritor = QtGui.QPdfWriter(str(ruta))
        escritor.setPageSize(QtGui.QPageSize(QtGui.QPageSize.PageSizeId.A4))
        escritor.setPageMargins(QtCore.QMarginsF(0, 0, 0, 0), QtGui.QPageLayout.Unit.Millimeter)
        escritor.setResolution(96)  # Con 96 puntos por pulgada, un píxel del documento = un píxel de pantalla
        escritor.setTitle(self.titulo)
        margen = round(self.MARGEN_MM / 25.4 * 96)
        ancho, alto = escritor.width() - 2 * margen, escritor.height() - 2 * margen
        doc = QtGui.QTextDocument()
        recursos = QtGui.QTextDocument.ResourceType.ImageResource
        if self.logo is not None:
            doc.addResource(recursos, QtCore.QUrl("logo"), self.logo)
        for i, imagen in enumerate(self.graficas):
            doc.addResource(recursos, QtCore.QUrl(f"grafica{i}"), imagen)
        doc.setPageSize(QtCore.QSizeF(ancho, alto - 24))  # 24 px libres abajo para el número de página
        doc.setHtml(self.html())
        paginas = doc.pageCount()
        pintor = QtGui.QPainter(escritor)
        if not pintor.isActive():
            raise OSError(f"No se ha podido crear {ruta}")
        letra = QtGui.QFont(doc.defaultFont())
        letra.setPointSizeF(8)
        for n in range(paginas):
            if n:
                escritor.newPage()
            pintor.save()
            pintor.translate(margen, margen - n * (alto - 24))
            doc.drawContents(pintor, QtCore.QRectF(0, n * (alto - 24), ancho, alto - 24))
            pintor.restore()
            pintor.setFont(letra)
            pintor.setPen(QtGui.QColor("#777777"))
            pintor.drawText(QtCore.QRectF(margen, margen + alto - 20, ancho, 20), QtCore.Qt.AlignmentFlag.AlignRight,
                            f"{self.titulo}  ·  Página {n + 1} de {paginas}")
        pintor.end()
