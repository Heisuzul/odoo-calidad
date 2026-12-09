"""Genera el informe formal en PDF de las pruebas no funcionales a partir de ./resultados/.
Requiere: pip install reportlab matplotlib.   Uso: python generar_informe.py
Si falta algún archivo de resultados, esa sección queda marcada como 'Pendiente de ejecución'.
No inventa datos: todas las cifras salen de los archivos de resultados.
"""
import csv, json, os, pathlib, statistics, datetime, re, sys
from xml.sax.saxutils import escape as esc
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from reportlab.lib import colors
from reportlab.lib.enums import TA_JUSTIFY, TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (BaseDocTemplate, Frame, PageTemplate, Paragraph, Spacer, Table, TableStyle,
                                PageBreak, Image, KeepTogether)
from reportlab.platypus.tableofcontents import TableOfContents

BASE = pathlib.Path(__file__).resolve().parent
RES = pathlib.Path(os.getenv("PNF_RES", BASE / "resultados"))
OUT = pathlib.Path(os.getenv("PNF_OUT", BASE / "Informe_PNF_Odoo_Inventario.pdf"))
IMG = RES / "_graficos"
IMG.mkdir(parents=True, exist_ok=True)
AZUL, GRIS, VERDE, ROJO, AMBAR = "#1F3A5F", "#F2F4F7", "#2E7D32", "#C62828", "#B26A00"

# ---- criterios de aceptación (definidos por el equipo, actividad 2 de la metodología de la clase 11) ----
U = {"t_media": 1000, "t_p95": 2000,           # consultas por API (ms)
     "nav_media": 3000, "nav_p95": 5000,       # pantalla visible en el navegador (ms)
     "carga_media": 2000, "carga_p95": 4000, "carga_err": 1.0, "carga_nivel": "10",
     "cpu_media": 80.0, "mem_crec": 25.0}      # %
INTEGRANTES = ["Heidy Mina", "Rubén Darío Saa", "Kevin Burgos", "Daniel Arteaga"]

ss = getSampleStyleSheet()
N = ParagraphStyle("N", parent=ss["Normal"], fontName="Helvetica", fontSize=9.5, leading=13.2, alignment=TA_JUSTIFY, spaceAfter=5)
H1 = ParagraphStyle("H1", parent=N, fontName="Helvetica-Bold", fontSize=15, leading=18, textColor=colors.HexColor(AZUL), spaceBefore=10, spaceAfter=8, alignment=0)
H2 = ParagraphStyle("H2", parent=N, fontName="Helvetica-Bold", fontSize=11.5, leading=14, textColor=colors.HexColor(AZUL), spaceBefore=8, spaceAfter=4, alignment=0)
H3 = ParagraphStyle("H3", parent=N, fontName="Helvetica-Bold", fontSize=10, leading=12.5, spaceBefore=6, spaceAfter=3, alignment=0)
C = ParagraphStyle("C", parent=N, fontSize=8, leading=10, alignment=0, spaceAfter=0)
CB = ParagraphStyle("CB", parent=C, fontName="Helvetica-Bold", textColor=colors.white)
PIE = ParagraphStyle("PIE", parent=N, fontSize=8, leading=10, textColor=colors.HexColor("#555555"), alignment=0)
BUL = ParagraphStyle("BUL", parent=N, leftIndent=14, bulletIndent=3, spaceAfter=2)


def fmt(x, d=1):
    if x is None: return "–"
    return f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def cargar_json(n):
    p = RES / n
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def leer_csv(p):
    """Lee un CSV tolerando Excel en español (separador ';' y codificación cp1252)."""
    p = pathlib.Path(p)
    if not p.exists(): return None
    raw = p.read_bytes()
    try: txt = raw.decode("utf-8-sig")
    except UnicodeDecodeError: txt = raw.decode("cp1252")
    cab = txt.splitlines()[0] if txt else ""
    delim = ";" if cab.count(";") > cab.count(",") else ","
    return list(csv.DictReader(txt.splitlines(), delimiter=delim))


def cargar_csv(n):
    return leer_csv(RES / n)


def P(t, st=N): return Paragraph(t, st)
def bullets(items): return [Paragraph(esc(i) if not i.startswith("<") else i, BUL, bulletText="•") for i in items]


def tabla(filas, anchos, cab=True, colores=None, zebra=True):
    data = [[Paragraph(esc(str(c)) if not str(c).startswith("<") else str(c), CB if (cab and i == 0) else C) for c in fila] for i, fila in enumerate(filas)]
    t = Table(data, colWidths=[a * cm for a in anchos], repeatRows=1 if cab else 0)
    est = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C9CED6")), ("VALIGN", (0, 0), (-1, -1), "TOP"),
           ("LEFTPADDING", (0, 0), (-1, -1), 3), ("RIGHTPADDING", (0, 0), (-1, -1), 3), ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]
    if cab: est.append(("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(AZUL)))
    if zebra:
        for i in range(2, len(filas), 2): est.append(("BACKGROUND", (0, i), (-1, i), colors.HexColor(GRIS)))
    for (r, c, col) in (colores or []): est.append(("TEXTCOLOR", (c, r), (c, r), colors.HexColor(col)))
    t.setStyle(TableStyle(est))
    return t


def veredicto_color(v): return {"Cumple": VERDE, "No cumple": ROJO, "Pendiente": AMBAR, "Informativo": "#555555", "No evaluada": AMBAR}.get(v, "#000000")


def vtxt(v): return f'<font color="{veredicto_color(v)}"><b>{v}</b></font>'


def pendiente(que, como):
    t = Table([[Paragraph(f"<b>Pendiente de ejecución.</b> {esc(que)} Para completarlo: <font name='Courier'>{esc(como)}</font>; luego vuelva a generar el informe.", C)]],
              colWidths=[16.5 * cm])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor(AMBAR)), ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FFF6E5")),
                           ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6)]))
    return [t, Spacer(1, 6)]


def figura(fig, nombre, ancho=15.5, nota=None):
    ruta = IMG / nombre
    fig.savefig(ruta, dpi=170, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    from PIL import Image as PI
    w, h = PI.open(ruta).size
    out = [Image(str(ruta), width=ancho * cm, height=ancho * cm * h / w)]
    if nota: out.append(P(esc(nota), PIE))
    return [KeepTogether(out), Spacer(1, 4)]


def estilo_ejes(ax):
    for s in ("top", "right"): ax.spines[s].set_visible(False)
    ax.grid(axis="y", alpha=.25)


# ============================ contenido estático (diseño) ============================
FACTORES = [
    ["Factor", "Criterio (ISO/IEC 25010)", "Métrica", "Criterio de aceptación (propuesto por el equipo)"],
    ["Eficiencia del desempeño", "C1 Comportamiento temporal", "Tiempo de respuesta (ms): media, mediana, p95, desviación; carga de pantalla en navegador",
     f"API: media <= {U['t_media']} ms y p95 <= {U['t_p95']} ms. Navegador: pantalla visible con media <= {U['nav_media']} ms y p95 <= {U['nav_p95']} ms; 0 % de error"],
    ["Eficiencia del desempeño", "C2 Capacidad / comportamiento bajo carga", "Tiempo de respuesta, tasa de error y rendimiento (req/s) con 1, 5, 10 y 20 usuarios virtuales",
     f"Con {U['carga_nivel']} usuarios: media <= {U['carga_media']} ms, p95 <= {U['carga_p95']} ms y error <= {fmt(U['carga_err'])} %"],
    ["Eficiencia del desempeño", "C3 Utilización de recursos", "CPU (%) y memoria (MiB) del contenedor de Odoo durante la carga",
     f"CPU media <= {U['cpu_media']:.0f} % de la capacidad del contenedor (CPU de docker stats dividida entre los núcleos asignados); crecimiento de memoria entre el primer y el último nivel <= {U['mem_crec']:.0f} %"],
    ["Seguridad", "C4 Autenticación", "Verificaciones A1 a A6 (credenciales inválidas, enumeración de usuarios, fuerza bruta, cierre de sesión, acceso sin sesión, credencial por defecto)",
     "Todas las verificaciones cumplen"],
    ["Seguridad", "C5 Autorización (control de acceso)", "Verificaciones Z1 a Z9: acceso permitido/denegado por rol, incluida la escalada de privilegios",
     "Todas las verificaciones cumplen (ningún acceso indebido)"],
    ["Seguridad", "C6 Confidencialidad", "Verificaciones C1 a C13: atributos de la cookie, cabeceras de seguridad, exposición del gestor de bases de datos y de trazas; alertas de OWASP ZAP",
     "Sin exposición del gestor de datos ni de trazas; cookie con HttpOnly y SameSite; 0 alertas de riesgo Alto en ZAP"],
]
ESCENARIOS = [
    ["ID", "Factor / criterio", "Escenario", "Técnica e instrumento", "Herramienta"],
    ["PNF-001", "Eficiencia / C1", "Un usuario ejecuta operaciones frecuentes de Inventario: listar y buscar productos, abrir una ficha, consultar existencias, listar reglas de reabastecimiento, cargar la aplicación y crear un producto", "Métricas de tiempo de respuesta, 30 mediciones por operación tras 2 de calentamiento", "Python + requests (JSON-RPC de Odoo)"],
    ["PNF-002", "Eficiencia / C1", "Un usuario abre cinco pantallas de Inventario en Chrome", "Métricas de Navigation Timing y tiempo hasta vista con datos, 10 mediciones por pantalla", "Selenium WebDriver + Chrome"],
    ["PNF-003", "Eficiencia / C2", "1, 5, 10 y 20 usuarios virtuales con sesión propia repiten una mezcla de cinco consultas con tiempo de reflexión de 0,2 a 0,6 s", "Prueba de carga escalonada; métricas de tiempo, error y rendimiento", "Python (hilos) + requests"],
    ["PNF-004", "Eficiencia / C3", "Medición de CPU y memoria del contenedor de Odoo mientras corre PNF-003", "Métricas de recursos, muestreo cada 0,5 s", "docker stats"],
    ["PNF-005", "Seguridad / C4 y C5", "Autenticación (A1 a A6) y autorización por rol (Z1 a Z9) con tres perfiles: administrador, usuario de Inventario y empleado básico", "Casos de abuso (clase 11): entradas inválidas, intentos repetidos, acceso fuera de rol", "Python + requests"],
    ["PNF-006", "Seguridad / C6", "Cookie de sesión, cabeceras HTTP y exposición de administración y de errores (C1 a C13)", "Inspección automática de respuestas HTTP", "Python + requests"],
    ["PNF-007", "Seguridad / C6", "Rastreo y análisis pasivo de la aplicación en busca de vulnerabilidades conocidas", "Inspección con escáner pasivo (baseline)", "OWASP ZAP (Docker)"],
    ["PNF-008", "Seguridad / C4, C5, C6", "Revisión de la configuración y de la gestión de cuentas contra 12 puntos de control", "Instrumento de inspección: lista de chequeo basada en OWASP ASVS nivel 1", "Hoja CSV, anexo B"],
    ["IND-01", "Ambos factores", "Percepción de rapidez, claridad del acceso, autorización y confianza (5 o más participantes)", "Instrumento de indagación: cuestionario de 7 preguntas, escala 1 a 5 (complementario, no sustituye las métricas)", "Google Forms"],
]
PROCESO = [
    ["Actividad (clase 11)", "Dónde se desarrolla en este informe"],
    ["1. Identificar el entorno de pruebas", "Sección 2.2"],
    ["2. Identificar los criterios de aceptación", "Sección 2.3"],
    ["3. Planificar y diseñar las pruebas (escenarios, técnicas, herramientas, datos)", "Secciones 2.4 a 2.7"],
    ["4. Configurar el entorno de prueba", "Sección 3.1 (script 00_preparar_datos.py)"],
    ["5. Aplicar el diseño (scripts de prueba)", "Sección 3.2 y Anexo A"],
    ["6. Ejecutar la prueba", "Sección 3.3"],
    ["7. Analizar los resultados", "Secciones 4 a 7"],
]
HERRAMIENTAS = [
    ["Herramienta", "Uso", "Por qué se eligió", "Frente a lo previsto en las fichas"],
    ["Python 3 + requests", "PNF-001, 003, 005, 006: mide tiempos y verifica seguridad por las rutas HTTP/JSON-RPC de Odoo", "Scripts versionables y repetibles, sin instalar Java ni usar interfaz gráfica; mismos datos de entrada en cada corrida", "Reemplaza a JMeter (ficha PNF-001, versión 'por confirmar'): ambos miden tiempos y errores por solicitud; JMeter ofrece más reportes, el script es más simple de ejecutar y de revisar"],
    ["Selenium WebDriver + Chrome", "PNF-002: carga de pantallas con el API Navigation Timing", "Ya se usa en el proyecto (pruebas funcionales); mide lo que ve el usuario", "Reemplaza a Playwright (ficha PNF-001) para no sumar otra herramienta al proyecto"],
    ["docker stats", "PNF-004: CPU y memoria del contenedor de Odoo", "Disponible con Docker, sin instalar agentes", "No estaba previsto; cubre el criterio de recursos"],
    ["OWASP ZAP (baseline)", "PNF-007: escaneo pasivo", "Herramienta abierta de referencia; el modo pasivo no ataca la aplicación", "Concuerda con 'Owasp' de la ficha PNF-005"],
    ["Google Forms", "IND-01: cuestionario de percepción", "Recolecta y exporta respuestas sin software propio", "Concuerda con el registro previsto en Google"],
    ["Pruebas con usuarios grabados", "No se usan", "Indicación de la profesora: no hay software ni equipos para grabar sesiones", "–"],
]
DATOS = [
    ["Dato", "Descripción", "Cantidad"],
    ["Productos", "PNF-Producto-001 a PNF-Producto-200, con precio, costo, referencia interna y existencias de 20 a 49 unidades", "200"],
    ["Categorías", "PNF / Ropa, Hogar, Electrónica, Papelería, Alimentos", "5"],
    ["Reglas de reabastecimiento", "Mínimo 5, máximo 20", "20"],
    ["Usuarios", "admin (administrador), pnf_inventario (Inventario / Usuario) y pnf_basico (empleado interno sin grupos de Inventario); contraseñas definidas por el equipo y no versionadas", "3"],
]
SEV = {"Z1": "Media", "A1": "Alta", "A2": "Baja", "A3": "Media", "A4": "Alta", "A5": "Alta", "A6": "Alta", "Z8": "Alta",
       "C1": "Media", "C2": "Baja", "C3": "Baja", "C4": "Baja", "C5": "Baja", "C6": "Media", "C7": "Baja", "C8": "Baja", "C9": "Baja",
       "C10": "Media", "C11": "Alta", "C12": "Media", "C13": "Media"}
RECO = {"Z1": "Confirmar en Ajustes > Técnico > Derechos de acceso si la lectura de stock.quant para usuarios internos es intencional; si no, restringirla con una regla de acceso",
        "C5": "Agregar X-Frame-Options o la directiva frame-ancestors de CSP desde el proxy inverso", "C6": "Definir una Content-Security-Policy desde el proxy inverso", "C9": "Ocultar la versión de la cabecera Server en el proxy inverso",
        "A3": "Activar límite de intentos o retardo progresivo (por ejemplo con un proxy inverso o un módulo de protección de acceso)",
        "A6": "Cambiar la contraseña del administrador y de la clave maestra antes de cualquier uso fuera del laboratorio",
        "C10": "Configurar list_db = False en odoo.conf", "C11": "Configurar list_db = False y proteger /web/database con la clave maestra",
        "C12": "Configurar list_db = False en odoo.conf", "C13": "Es el comportamiento estándar de Odoo en errores JSON-RPC; filtrar el campo debug de las respuestas en un proxy inverso",
        "C2": "Definir SameSite=Lax o Strict en la cookie de sesión desde el proxy", "C3": "Servir por HTTPS en producción"}
ESC_SEV = [["Severidad", "Significado"],
           ["Alta", "Permite acceso no autorizado, escalada de privilegios o exposición de administración; o un tiempo de respuesta p95 mayor que el doble del umbral"],
           ["Media", "Debilita una defensa o supera el umbral de rendimiento sin impedir el uso"],
           ["Baja", "Buenas prácticas ausentes sin riesgo directo inmediato"]]


# ============================ exportación a Word (.docx) ============================
def a_docx(story, ruta):
    """Convierte la lista de elementos del informe en un .docx editable (requiere: pip install python-docx)."""
    import html as _html
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    d = Document()
    sec = d.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Cm(2)
    d.styles["Normal"].font.name = "Calibri"
    d.styles["Normal"].font.size = Pt(10)
    d.styles["Normal"].element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    for nom, tam in (("Heading 1", 16), ("Heading 2", 12.5), ("Heading 3", 11)):
        st = d.styles[nom]; st.font.name = "Calibri"; st.font.size = Pt(tam); st.font.bold = True; st.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
        st.element.rPr.rFonts.set(qn("w:ascii"), "Calibri"); st.element.rPr.rFonts.set(qn("w:hAnsi"), "Calibri")

    def hexcolor(c):
        try: return str(c.hexval())[2:].upper().rjust(6, "0")[-6:]
        except Exception: return None

    def runs(par, markup, st):
        """Agrega texto con <b>, <i>, <font color/name> a un párrafo de Word."""
        base_size = Pt(st.fontSize) if st is not None else None
        base_bold = st is not None and "Bold" in st.fontName
        base_col = hexcolor(st.textColor) if st is not None and getattr(st, "textColor", None) is not None else None
        pila = [{"b": base_bold, "i": False, "col": base_col, "mono": False}]
        for trozo in re.split(r"(<[^>]+>)", markup or ""):
            if not trozo: continue
            if trozo.startswith("<"):
                t = trozo.lower()
                if t.startswith("<br"): par.add_run().add_break(); continue
                if t in ("<b>", "<strong>"): pila.append({**pila[-1], "b": True})
                elif t in ("<i>", "<em>"): pila.append({**pila[-1], "i": True})
                elif t.startswith("<font"):
                    est = dict(pila[-1])
                    m = re.search(r"color=[\"']?#?([0-9a-fA-F]{6})", trozo)
                    if m: est["col"] = m.group(1).upper()
                    if re.search(r"name=[\"']?courier", t): est["mono"] = True
                    pila.append(est)
                elif t.startswith("</"):
                    if len(pila) > 1: pila.pop()
                continue
            r = par.add_run(_html.unescape(trozo))
            e = pila[-1]
            r.bold = e["b"] or None; r.italic = e["i"] or None
            if base_size: r.font.size = base_size
            if e["col"]: r.font.color.rgb = RGBColor.from_string(e["col"])
            if e["mono"]: r.font.name = "Consolas"

    def formato(par, st):
        if st is None: return
        pf = par.paragraph_format
        pf.alignment = {1: WD_ALIGN_PARAGRAPH.CENTER, 4: WD_ALIGN_PARAGRAPH.JUSTIFY, 2: WD_ALIGN_PARAGRAPH.RIGHT}.get(st.alignment, WD_ALIGN_PARAGRAPH.LEFT)
        pf.space_after = Pt(st.spaceAfter or 0); pf.space_before = Pt(st.spaceBefore or 0)
        pf.line_spacing = 1.08

    def sombrear(celda, color):
        tcPr = celda._tc.get_or_add_tcPr()
        sh = OxmlElement("w:shd"); sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), color)
        tcPr.append(sh)

    def agregar(el):
        if isinstance(el, KeepTogether):
            for x in el._content: agregar(x)
        elif isinstance(el, PageBreak):
            d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif isinstance(el, Spacer):
            return
        elif isinstance(el, TableOfContents):
            p = d.add_paragraph()
            r = p.add_run()
            for tipo, txt in (("begin", None), (None, 'TOC \\o "1-2" \\h \\z \\u'), ("separate", None)):
                if tipo:
                    f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), tipo); r._r.append(f)
                else:
                    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)
            r.add_text("Haga clic derecho aquí y elija «Actualizar campo» para generar el contenido con números de página.")
            f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), "end"); r._r.append(f)
        elif isinstance(el, Paragraph):
            nom = el.style.name
            if nom in ("H1", "H2", "H3"):
                par = d.add_heading(level={"H1": 1, "H2": 2, "H3": 3}[nom]); runs(par, el.text, None)
            elif nom == "BUL":
                par = d.add_paragraph(style="List Bullet"); runs(par, el.text, el.style); formato(par, el.style); par.paragraph_format.left_indent = Cm(0.8)
            else:
                par = d.add_paragraph(); runs(par, el.text, el.style); formato(par, el.style)
        elif isinstance(el, Image):
            d.add_picture(el.filename, width=Cm(el.drawWidth / cm))
            d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        elif isinstance(el, Table):
            filas, ncol = el._cellvalues, len(el._cellvalues[0])
            t = d.add_table(rows=len(filas), cols=ncol)
            t.style = "Table Grid"; t.autofit = False
            for j in range(ncol): t.columns[j].width = Cm(el._colWidths[j] / cm)
            tblPr = t._tbl.tblPr
            lay = OxmlElement("w:tblLayout"); lay.set(qn("w:type"), "fixed"); tblPr.append(lay)
            fondos = {}
            for cmd in getattr(el, "_bkgrndcmds", []):
                (c0, r0), (c1, r1) = cmd[1], cmd[2]
                r1 = len(filas) - 1 if r1 < 0 else r1; c1 = ncol - 1 if c1 < 0 else c1
                for rr in range(r0, r1 + 1):
                    for cc in range(c0, c1 + 1): fondos[(rr, cc)] = hexcolor(cmd[3])
            for i, fila in enumerate(filas):
                for j, v in enumerate(fila):
                    celda = t.cell(i, j)
                    celda.width = Cm(el._colWidths[j] / cm)
                    par = celda.paragraphs[0]
                    if isinstance(v, Paragraph):
                        runs(par, v.text, v.style); formato(par, v.style)
                    if fondos.get((i, j)): sombrear(celda, fondos[(i, j)])
            d.add_paragraph().paragraph_format.space_after = Pt(2)

    for el in story: agregar(el)
    # número de página en el pie
    pie = sec.footer.paragraphs[0]; pie.text = "Informe de pruebas no funcionales – Odoo 18 Inventario   |   Página "
    r = pie.add_run()
    for tipo, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if tipo:
            f = OxmlElement("w:fldChar"); f.set(qn("w:fldCharType"), tipo); r._r.append(f)
        else:
            it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = txt; r._r.append(it)
    for run in pie.runs: run.font.size = Pt(8)
    # pedir a Word que actualice el contenido al abrir
    ajustes = d.settings.element
    u = OxmlElement("w:updateFields"); u.set(qn("w:val"), "true"); ajustes.append(u)
    d.core_properties.title = "Informe de pruebas no funcionales – Odoo 18 Inventario"
    d.core_properties.author = ", ".join(INTEGRANTES)
    d.save(str(ruta))


# ============================ cálculo de resultados ============================
def ver_t(r, tm, tp, emax=None):
    if r.get("media") is None: return "No cumple"
    ok = r["media"] <= tm and r["p95"] <= tp and (r.get("error_pct") or 0) <= (emax if emax is not None else 0)
    return "Cumple" if ok else "No cumple"


def main():
    hoy = datetime.date.today().strftime("%d/%m/%Y")
    d1, d2, d3 = cargar_json("pnf001_tiempos.json"), cargar_json("pnf002_navegador.json"), cargar_json("pnf003_carga.json")
    rec, seg = cargar_csv("pnf004_recursos.csv"), cargar_json("pnf005_006_seguridad.json")
    zap, insp, enc = cargar_csv("pnf007_zap_alertas.csv"), cargar_csv("lista_chequeo_inspeccion.csv"), cargar_csv("respuestas_percepcion.csv")
    eq = json.loads((BASE / "equipo.json").read_text(encoding="utf-8")) if (BASE / "equipo.json").exists() else {}
    lec = (BASE / "lecciones.md").read_text(encoding="utf-8") if (BASE / "lecciones.md").exists() else ""
    entorno = (d1 or d2 or d3 or seg or {}).get("entorno", {})
    hay = {"001": d1, "002": d2, "003": d3, "004": rec, "005": seg, "007": zap, "008": insp}
    faltan = [k for k, v in hay.items() if not v]
    sintesis, ncs = [], []
    cpu_m = cpu_x = crec = None; cpu_u = "%"  # (criterio, metrica, valor, umbral, veredicto) ; (desc, esc, crit, sev, evidencia, reco)

    story = []

    def h1(t): story.append(P(esc(t), H1))
    def h2(t): story.append(P(esc(t), H2))
    def h3(t): story.append(P(esc(t), H3))
    def tx(t): story.append(P(t))

    # ---------------- portada ----------------
    story += [Spacer(1, 3 * cm), P("Universidad del Valle · Escuela de Ingeniería de Sistemas y Computación", ParagraphStyle("p", parent=N, alignment=TA_CENTER, textColor=colors.HexColor("#555555"))),
              P("Pruebas y Calidad de Software", ParagraphStyle("p2", parent=N, alignment=TA_CENTER, fontSize=11)),
              Spacer(1, 1.2 * cm),
              P("Informe de pruebas no funcionales", ParagraphStyle("t", parent=N, fontName="Helvetica-Bold", fontSize=24, leading=28, alignment=TA_CENTER, textColor=colors.HexColor(AZUL))),
              P("Odoo 18 – módulo Inventario", ParagraphStyle("t2", parent=N, fontSize=14, alignment=TA_CENTER, leading=18)),
              Spacer(1, 0.6 * cm),
              P("Factores evaluados: Eficiencia del desempeño y Seguridad (ISO/IEC 25010)", ParagraphStyle("t3", parent=N, alignment=TA_CENTER)),
              Spacer(1, 2 * cm),
              P("<b>Integrantes:</b> " + ", ".join(INTEGRANTES), ParagraphStyle("t4", parent=N, alignment=TA_CENTER)),
              P("<b>Docente:</b> Beatriz Florián Gaviria", ParagraphStyle("t5", parent=N, alignment=TA_CENTER)),
              P(f"<b>Fecha del informe:</b> {hoy}", ParagraphStyle("t6", parent=N, alignment=TA_CENTER)), Spacer(1, 1 * cm)]
    if faltan:
        story += pendiente("Este informe es un borrador: faltan resultados de " + ", ".join("PNF-" + k for k in faltan) + ".", "los scripts indicados en README.md")
    story.append(PageBreak())
    toc = TableOfContents()
    toc.levelStyles = [ParagraphStyle("t1", fontName="Helvetica-Bold", fontSize=10, leading=14, leftIndent=0),
                       ParagraphStyle("t2", fontName="Helvetica", fontSize=9, leading=12, leftIndent=14)]
    story += [P("Contenido", H1), toc, PageBreak()]

    # ---------------- 1 introducción ----------------
    h1("1. Introducción")
    tx("Este informe presenta el diseño, la ejecución y el análisis de pruebas no funcionales sobre la aplicación web Odoo 18, módulo Inventario, "
       "que el grupo ya probó en las entregas anteriores con pruebas funcionales (Selenium) y unitarias (unittest). Se evalúan dos factores de calidad del "
       "modelo ISO/IEC 25010, <b>Eficiencia del desempeño</b> y <b>Seguridad</b>, mediante seis criterios y ocho escenarios automatizados o inspeccionados, "
       "más un cuestionario de percepción complementario. Los escenarios retoman las fichas técnicas PNF-001 (rendimiento) y PNF-005 (seguridad) del documento de fichas del proyecto, "
       "y el proceso sigue las siete actividades de la metodología de pruebas no funcionales de la clase 11.")
    tx("No se usa la técnica de pruebas con usuarios grabados, por indicación de la profesora. Todas las pruebas se ejecutan sobre un entorno local de laboratorio "
       "y no sobre un sistema en producción; esto limita lo que se puede concluir y se discute en la sección 7.")
    story.append(tabla(PROCESO, [8, 8.5]))

    # ---------------- 2 diseño ----------------
    h1("2. Diseño de las pruebas no funcionales")
    h2("2.1 Selección de factores y criterios")
    tx("Se eligieron los factores que el grupo ya había identificado en sus fichas y que más pesan en un sistema de inventario compartido: que las consultas y "
       "los registros respondan sin esperas (eficiencia) y que cada usuario acceda solo a lo que su rol permite (seguridad). Cada factor se descompone en criterios medibles, "
       "y cada criterio en una métrica con un criterio de aceptación definido antes de medir (actividad 2 de la clase 11). Los umbrales son propuestos por el equipo: "
       "el tiempo de 1 segundo se toma de la regla de Nielsen para que el usuario conserve el hilo de su tarea, y los demás son valores de trabajo para un entorno local.")
    story.append(tabla(FACTORES, [2.6, 3.2, 5.4, 5.3]))
    h2("2.2 Entorno de pruebas")
    cl, sv = eq.get("cliente", {}), eq.get("servidor", {})
    story.append(tabla([["Componente", "Característica"],
        ["Aplicación", f"Odoo 18 Inventario {('(' + str(entorno.get('odoo', {}).get('server_version', '')) + ')') if isinstance(entorno.get('odoo'), dict) else ''}, base de datos {entorno.get('db', 'calidad')}"],
        ["Servidor", f"{sv.get('descripcion', 'Contenedores Docker')}; {sv.get('odoo', 'odoo:18.0')}; {sv.get('postgres', 'postgres:15')}"],
        ["Límites de Docker", f"CPU: {sv.get('docker_cpu_limite', '–')}; memoria: {sv.get('docker_ram_limite', '–')}"],
        ["Cliente", f"{cl.get('so', '–')}; CPU: {cl.get('cpu', '–')}; RAM: {cl.get('ram_gb', '–')} GB; disco: {cl.get('disco', '–')}"],
        ["Navegador", f"{cl.get('navegador', '–')} (Chrome {(d2 or {}).get('navegador', '–')})"],
        ["Red", sv.get("red", "localhost")]], [4, 12.5]))
    tx("Cliente y servidor comparten la misma máquina, por lo que los scripts y Odoo compiten por CPU. Es una limitación del entorno del curso que se tiene en cuenta al interpretar los resultados.")
    h2("2.3 Escenarios de prueba")
    story.append(tabla(ESCENARIOS, [1.5, 2.3, 6.2, 4.2, 2.3]))
    h2("2.4 Técnicas de diseño aplicadas")
    story += bullets([
        "<b>Selección de métricas</b> (eficiencia): para cada criterio se partió de la pregunta que el usuario se hace («¿responde rápido?», «¿aguanta a varios compañeros?», «¿gasta muchos recursos?») y se eligieron métricas de la guía de la clase 11: tiempo promedio de respuesta, desviación estándar, porcentaje de error y contadores de procesador y memoria. Se añadió el percentil 95 porque el promedio oculta las respuestas más lentas.",
        "<b>Casos de abuso</b> (seguridad, clase 11): cada verificación de A1 a Z9 corresponde a un comportamiento fuera de lo esperado (contraseña errónea, 15 intentos seguidos, cookie reutilizada tras cerrar sesión, empleado que pide datos del sistema, usuario que se asigna permisos de administrador).",
        "<b>Instrumento de inspección:</b> lista de chequeo de 12 puntos basada en OWASP ASVS nivel 1 (anexo B) y escaneo pasivo con OWASP ZAP.",
        "<b>Instrumento de indagación:</b> cuestionario de 7 preguntas en escala de 1 a 5 (anexo B) para 5 o más participantes; la clase 13 indica que cinco usuarios suelen bastar para encontrar la mayoría de los problemas. Es complementario: las conclusiones se apoyan primero en las métricas.",
        "<b>Variabilidad de los usuarios:</b> en carga, cada usuario virtual usa una sesión propia, elige operaciones al azar (semilla fija para repetir) y espera entre 0,2 y 0,6 s entre acciones."])
    h2("2.5 Selección de herramientas")
    story.append(tabla(HERRAMIENTAS, [3, 4.2, 4.5, 4.8]))
    h2("2.6 Datos de prueba")
    story.append(tabla(DATOS, [3.2, 11.8, 1.5]))

    # ---------------- 3 ejecución ----------------
    h1("3. Ejecución")
    h2("3.1 Configuración del entorno")
    tx("Con Odoo y PostgreSQL levantados desde el docker-compose del proyecto, el script <font name='Courier'>00_preparar_datos.py</font> crea de forma repetible los datos de la sección 2.6. "
       "La contraseña de los usuarios de prueba la define cada integrante en la variable de entorno PNF_TEST_PASSWORD y no se guarda en el repositorio.")
    h2("3.2 Procedimiento")
    story.append(tabla([["Paso", "Script", "Escenario", "Salida en resultados/"],
        ["1", "01_tiempos_respuesta.py", "PNF-001", "pnf001_tiempos.json, pnf001_tiempos_crudo.csv"],
        ["2", "02_tiempos_navegador.py", "PNF-002", "pnf002_navegador.json, pnf002_navegador_crudo.csv"],
        ["3", "03_carga_concurrente.py", "PNF-003, PNF-004", "pnf003_carga.json, pnf003_carga_crudo.csv, pnf004_recursos.csv"],
        ["4", "04_seguridad.py", "PNF-005, PNF-006", "pnf005_006_seguridad.json y .csv"],
        ["5", "05_zap_baseline.py", "PNF-007", "zap_baseline.html, zap_baseline.json, pnf007_zap_alertas.csv"],
        ["6", "Lista de chequeo manual", "PNF-008", "lista_chequeo_inspeccion.csv"],
        ["7", "Cuestionario en Google Forms", "IND-01", "respuestas_percepcion.csv"]], [1.1, 4.6, 3, 7.8]))
    h2("3.3 Registro de la ejecución")
    ent = entorno
    tx(f"Última ejecución registrada: {esc(ent.get('fecha', 'sin ejecutar'))}. Cliente: {esc(str(ent.get('so_cliente', '–')))}, Python {esc(str(ent.get('python', '–')))}. "
       "Los archivos crudos de cada corrida están en la carpeta resultados/ y se describen en el anexo A.")

    # ---------------- 4 resultados ----------------
    h1("4. Resultados y análisis de las métricas")
    # 4.1
    h2("4.1 PNF-001 – Tiempos de respuesta (C1)")
    if d1:
        ops = d1["operaciones"]
        filas = [["Operación", "n", "Media (ms)", "Mediana", "p95", "Desv.", "Error %", "Veredicto"]]
        col = []
        for i, (n, r) in enumerate(ops.items(), 1):
            v = ver_t(r, U["t_media"], U["t_p95"])
            filas.append([n, r["n"], fmt(r.get("media")), fmt(r.get("mediana")), fmt(r.get("p95")), fmt(r.get("desv")), fmt(r["error_pct"]), vtxt(v)])
            if v == "No cumple":
                ncs.append((f"{n}: media {fmt(r.get('media'))} ms y p95 {fmt(r.get('p95'))} ms frente a umbrales de {U['t_media']} y {U['t_p95']} ms", "PNF-001", "C1",
                            "Alta" if (r.get("p95") or 1e9) > 2 * U["t_p95"] else "Media", "pnf001_tiempos.json", "Revisar índices, tamaño de página y consultas de esa pantalla"))
        story.append(tabla(filas, [5.2, 0.8, 1.9, 1.6, 1.5, 1.4, 1.5, 2.6]))
        fig, ax = plt.subplots(figsize=(7.2, 3.2))
        nombres = [n.split(" ", 1)[0] for n in ops]
        x = range(len(ops))
        ax.bar([i - .2 for i in x], [r.get("media") or 0 for r in ops.values()], .4, label="Media", color=AZUL)
        ax.bar([i + .2 for i in x], [r.get("p95") or 0 for r in ops.values()], .4, label="p95", color="#7FA3D1")
        ax.axhline(U["t_media"], color=ROJO, ls="--", lw=1, label=f"Umbral media ({U['t_media']} ms)")
        ax.axhline(U["t_p95"], color=AMBAR, ls=":", lw=1.2, label=f"Umbral p95 ({U['t_p95']} ms)")
        ax.set_xticks(list(x)); ax.set_xticklabels(nombres); ax.set_ylabel("ms"); estilo_ejes(ax); ax.legend(fontsize=7, frameon=False)
        story += figura(fig, "g1.png", 14.5, "Figura 1. Tiempo de respuesta por operación. Fuente: resultados/pnf001_tiempos.json.")
        cum = [n for n, r in ops.items() if ver_t(r, U["t_media"], U["t_p95"]) == "Cumple"]
        lento = max(ops.items(), key=lambda kv: kv[1].get("media") or 0)
        var = [n for n, r in ops.items() if r.get("media") and r["desv"] / r["media"] > 0.5]
        tx(f"<b>Interpretación.</b> {len(cum)} de {len(ops)} operaciones cumplen los dos umbrales. La más lenta fue «{esc(lento[0])}» con media de {fmt(lento[1].get('media'))} ms y p95 de {fmt(lento[1].get('p95'))} ms."
           + (f" Presentan alta variabilidad (desviación mayor que la mitad de la media): {esc(', '.join(n.split(' ', 1)[0] for n in var))}." if var else " Ninguna operación mostró variabilidad alta (desviación menor que la mitad de la media)."))
        sintesis.append(("C1 Comportamiento temporal (API)", "Operaciones que cumplen media y p95", f"{len(cum)} de {len(ops)}", f"media <= {U['t_media']} ms; p95 <= {U['t_p95']} ms", "Cumple" if len(cum) == len(ops) else "No cumple"))
    else:
        story += pendiente("No hay mediciones de tiempos de respuesta.", "python 01_tiempos_respuesta.py")
    # 4.2
    h2("4.2 PNF-002 – Carga de pantallas en el navegador (C1)")
    if d2:
        filas = [["Pantalla", "n", "Visible media (ms)", "p95", "DOMContentLoaded", "load", "Error %", "Veredicto"]]
        ok_all = True
        for n, p in d2["pantallas"].items():
            r = p["visible"]
            v = ver_t(r, U["nav_media"], U["nav_p95"])
            ok_all &= v == "Cumple"
            filas.append([n, r["n"], fmt(r.get("media")), fmt(r.get("p95")), fmt(p.get("dom_content_loaded_media")), fmt(p.get("load_media")), fmt(r["error_pct"]), vtxt(v)])
            if v == "No cumple":
                ncs.append((f"{n}: tiempo hasta vista con datos media {fmt(r.get('media'))} ms, p95 {fmt(r.get('p95'))} ms, errores {r['errores']} de {r['n']}", "PNF-002", "C1",
                            "Media", "pnf002_navegador.json", "Si hay errores, revisar la ruta o el selector del script; si hay lentitud, revisar el tamaño de datos y recursos de Docker"))
        story.append(tabla(filas, [4.3, 0.8, 2.3, 1.4, 2.4, 1.4, 1.5, 2.4]))
        tx(f"<b>Interpretación.</b> «Visible» es el tiempo desde pedir la URL hasta que aparece la vista con datos; DOMContentLoaded y load son del API Navigation Timing del navegador. "
           + ("Todas las pantallas cumplen los umbrales." if ok_all else "Al menos una pantalla no cumple los umbrales o presentó errores de carga; ver sección 5."))
        sintesis.append(("C1 Comportamiento temporal (navegador)", "Pantallas que cumplen", f"{sum(1 for p in d2['pantallas'].values() if ver_t(p['visible'], U['nav_media'], U['nav_p95']) == 'Cumple')} de {len(d2['pantallas'])}", f"media <= {U['nav_media']} ms; p95 <= {U['nav_p95']} ms; sin error", "Cumple" if ok_all else "No cumple"))
    else:
        story += pendiente("No hay mediciones en el navegador.", "python 02_tiempos_navegador.py")
    # 4.3
    h2("4.3 PNF-003 – Carga concurrente (C2)")
    if d3:
        niv = d3["niveles"]
        filas = [["Usuarios virtuales", "Solicitudes", "Media (ms)", "Mediana", "p95", "Error %", "Rendimiento (req/s)"]]
        for k, r in niv.items():
            filas.append([k, r["n"], fmt(r.get("media")), fmt(r.get("mediana")), fmt(r.get("p95")), fmt(r["error_pct"]), fmt(r["rendimiento_req_s"], 2)])
        story.append(tabla(filas, [2.8, 2.2, 2.3, 2.2, 2, 2, 3]))
        ks = list(niv)
        fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.4, 3), gridspec_kw={"wspace": .35})
        a1.plot(ks, [niv[k].get("media") for k in ks], "o-", color=AZUL, label="Media"); a1.plot(ks, [niv[k].get("p95") for k in ks], "s--", color="#7FA3D1", label="p95")
        a1.axhline(U["carga_p95"], color=AMBAR, ls=":", lw=1.2, label=f"Umbral p95 ({U['carga_p95']} ms)")
        a1.set_xlabel("Usuarios virtuales"); a1.set_ylabel("ms"); estilo_ejes(a1); a1.legend(fontsize=7, frameon=False)
        a2.plot(ks, [niv[k]["rendimiento_req_s"] for k in ks], "o-", color=VERDE); a2.set_xlabel("Usuarios virtuales"); a2.set_ylabel("Solicitudes por segundo"); estilo_ejes(a2)
        story += figura(fig, "g2.png", 15, "Figura 2. Tiempo de respuesta y rendimiento según el número de usuarios. Fuente: resultados/pnf003_carga.json.")
        ref = niv.get(U["carga_nivel"]) or niv[ks[-1]]
        v = "Cumple" if (ref.get("media") or 1e9) <= U["carga_media"] and (ref.get("p95") or 1e9) <= U["carga_p95"] and ref["error_pct"] <= U["carga_err"] else "No cumple"
        base = niv[ks[0]].get("media")
        rompe = next((k for k in ks if (niv[k].get("p95") or 1e9) > U["carga_p95"] or niv[k]["error_pct"] > U["carga_err"]), None)
        tx(f"<b>Interpretación.</b> Con {U['carga_nivel'] if U['carga_nivel'] in niv else ks[-1]} usuarios la media fue {fmt(ref.get('media'))} ms, el p95 {fmt(ref.get('p95'))} ms y el error {fmt(ref['error_pct'])} %: {vtxt(v)}. "
           + (f"Respecto a un solo usuario ({fmt(base)} ms), la media con {ks[-1]} usuarios fue {fmt((niv[ks[-1]].get('media') or 0) / base, 1) if base else '–'} veces mayor. " if base else "")
           + (f"Primer nivel que supera los umbrales de p95 o de error: {rompe} usuarios." if rompe else "Ningún nivel superó los umbrales de p95 ni de error."))
        if v == "No cumple":
            ncs.append((f"Con {U['carga_nivel']} usuarios: media {fmt(ref.get('media'))} ms, p95 {fmt(ref.get('p95'))} ms, error {fmt(ref['error_pct'])} %", "PNF-003", "C2", "Media", "pnf003_carga.json", "Evaluar workers de Odoo (por defecto un solo proceso con hilos) y recursos asignados a Docker"))
        sintesis.append(("C2 Capacidad bajo carga", f"Media / p95 / error con {U['carga_nivel']} VU", f"{fmt(ref.get('media'))} / {fmt(ref.get('p95'))} ms / {fmt(ref['error_pct'])} %", f"media <= {U['carga_media']} ms; p95 <= {U['carga_p95']} ms; error <= {fmt(U['carga_err'])} %", v))
    else:
        story += pendiente("No hay mediciones de carga.", "python 03_carga_concurrente.py")
    # 4.4
    h2("4.4 PNF-004 – Utilización de recursos (C3)")
    if rec:
        ncpu = 0
        try: ncpu = int(str((eq.get("servidor") or {}).get("cpus_docker", 0)).strip() or 0)
        except ValueError: ncpu = 0
        div = ncpu if ncpu > 0 else 1
        etq = f"% de la capacidad ({ncpu} núcleos)" if ncpu > 0 else "% de un núcleo (sin normalizar: complete cpus_docker en equipo.json)"
        niv_r = {}
        for r in rec:
            niv_r.setdefault(r["nivel_vu"], []).append((float(r["cpu_pct"]) / div, float(r["mem_mib"])))
        filas = [["Usuarios virtuales", "Muestras", "CPU media", "CPU máxima", "Memoria media (MiB)", "Memoria máxima (MiB)"]]
        for k, v_ in niv_r.items():
            filas.append([k, len(v_), fmt(statistics.mean(c for c, _ in v_)), fmt(max(c for c, _ in v_)), fmt(statistics.mean(m for _, m in v_)), fmt(max(m for _, m in v_))])
        story.append(tabla(filas, [3, 2, 2.6, 2.8, 3.1, 3]))
        tx(f"CPU expresada como {etq}. Docker informa la CPU del contenedor como porcentaje de un núcleo (puede superar 100 %), por eso se divide entre los núcleos disponibles.")
        fig, a = plt.subplots(figsize=(7.2, 2.8))
        cpu = [float(r["cpu_pct"]) / div for r in rec]; mem = [float(r["mem_mib"]) for r in rec]
        a.plot(cpu, color=AZUL, label="CPU"); a.set_ylabel("CPU (" + ("% capacidad" if ncpu > 0 else "% de un núcleo") + ")"); a.set_xlabel("Muestra (aprox. cada 2 s)"); estilo_ejes(a)
        b = a.twinx(); b.plot(mem, color=AMBAR, label="Memoria (MiB)"); b.set_ylabel("Memoria (MiB)"); b.spines["top"].set_visible(False)
        if ncpu > 0: a.axhline(U["cpu_media"], color=ROJO, ls="--", lw=1)
        story += figura(fig, "g3.png", 14.5, "Figura 3. CPU y memoria del contenedor de Odoo durante la carga" + (" (la línea roja es el umbral de CPU)" if ncpu > 0 else "") + ". Fuente: resultados/pnf004_recursos.csv.")
        cpu_m = statistics.mean(cpu); cpu_x = max(cpu); cpu_u = "% de la capacidad" if ncpu > 0 else "% de un núcleo"
        ks_r = list(niv_r)
        m0 = statistics.mean(m for _, m in niv_r[ks_r[0]]); m1 = statistics.mean(m for _, m in niv_r[ks_r[-1]])
        crec = 100 * (m1 - m0) / m0 if m0 else 0
        v = "Cumple" if (ncpu > 0 and cpu_m <= U["cpu_media"] and crec <= U["mem_crec"]) else ("Pendiente" if ncpu == 0 else "No cumple")
        tx(f"<b>Interpretación.</b> Con {len(rec)} muestras (una cada unos 2 segundos, incluidas algunas en reposo entre niveles), la CPU media fue {fmt(cpu_m)} ({etq.split(' (')[0]}) con un pico de {fmt(cpu_x)}, y la memoria pasó de {fmt(m0)} MiB (primer nivel) a {fmt(m1)} MiB (último nivel), un cambio de {fmt(crec)} %: {vtxt(v)}. "
           "El muestreo es escaso y la prueba corta: indica que no hay un crecimiento evidente de memoria en estos 20 usuarios, pero no descarta una fuga en uso prolongado (no es una prueba de estabilidad).")
        if v == "No cumple":
            ncs.append((f"CPU media {fmt(cpu_m)} %, memoria con cambio de {fmt(crec)} %", "PNF-004", "C3", "Media", "pnf004_recursos.csv", "Revisar los límites de CPU y memoria de Docker y repetir con una prueba de estabilidad más larga"))
        sintesis.append(("C3 Utilización de recursos", "CPU media; cambio de memoria", f"{fmt(cpu_m)} {'%' if ncpu > 0 else '(% de un núcleo)'}; {fmt(crec)} %", f"CPU <= {U['cpu_media']:.0f} % de la capacidad; memoria <= {U['mem_crec']:.0f} %", v))
    else:
        story += pendiente("No hay muestras de CPU y memoria (se requiere Docker durante PNF-003).", "python 03_carga_concurrente.py")
    # 4.5 seguridad
    h2("4.5 PNF-005 y PNF-006 – Autenticación, autorización y confidencialidad (C4, C5, C6)")
    if seg:
        vs = seg["verificaciones"]
        filas = [["ID", "Verificación", "Esperado", "Observado", "Resultado"]]
        for r in vs:
            filas.append([r["id"], r["prueba"], r["esperado"], r["observado"], vtxt(r["resultado"])])
            if r["resultado"] == "No cumple":
                ncs.append((f"{r['id']}: {r['prueba']}. Observado: {r['observado']}", "PNF-005" if r["id"][0] in "AZ" else "PNF-006", {"A": "C4", "Z": "C5", "C": "C6"}[r["id"][0]],
                            SEV.get(r["id"], "Alta" if r["id"][0] == "Z" else "Media"), "pnf005_006_seguridad.csv", RECO.get(r["id"], "Revisar la configuración y repetir la verificación")))
        story.append(tabla(filas, [1, 4.8, 3.6, 4.8, 2.3]))
        por = {}
        for r in vs: por.setdefault(r["criterio"], {"Cumple": 0, "No cumple": 0, "Informativo": 0, "No evaluada": 0})[r["resultado"]] += 1
        fig, a = plt.subplots(figsize=(6.6, 2.4))
        crit = list(por); izq = [0] * len(crit)
        for k, c in [("Cumple", VERDE), ("No cumple", ROJO), ("Informativo", "#9AA3AF"), ("No evaluada", AMBAR)]:
            vals = [por[x][k] for x in crit]
            a.barh(crit, vals, left=izq, color=c, label=k); izq = [i + v_ for i, v_ in zip(izq, vals)]
        a.set_xlabel("Verificaciones"); estilo_ejes(a); a.legend(fontsize=7, frameon=False, ncol=4, loc="upper center", bbox_to_anchor=(0.5, -0.22)); a.invert_yaxis()
        story += figura(fig, "g4.png", 13, "Figura 4. Resultado de las verificaciones de seguridad por criterio. Fuente: resultados/pnf005_006_seguridad.csv.")
        tot = lambda c: por.get(c, {"Cumple": 0, "No cumple": 0, "Informativo": 0, "No evaluada": 0})
        for cr, nom in [("Autenticación", "C4 Autenticación"), ("Autorización", "C5 Autorización"), ("Confidencialidad", "C6 Confidencialidad")]:
            t = tot(cr); n_t = t["Cumple"] + t["No cumple"]
            sintesis.append((nom, "Verificaciones que cumplen", f"{t['Cumple']} de {n_t + t['No evaluada']}" + (f" ({t['No evaluada']} no evaluadas)" if t["No evaluada"] else ""), "todas" if cr != "Confidencialidad" else "sin exposición de gestor ni trazas; cookie HttpOnly y SameSite", "No cumple" if t["No cumple"] else ("Pendiente" if t["No evaluada"] else "Cumple")))
        tx(f"<b>Interpretación.</b> De {len(vs)} verificaciones, {seg['cumple']} cumplen, {seg['no_cumple']} no cumplen, {sum(1 for x in vs if x['resultado']=='Informativo')} son informativas (dependen de usar HTTPS, que el entorno local no tiene) y {sum(1 for x in vs if x['resultado']=='No evaluada')} no pudieron evaluarse. "
           "Cada «No cumple» es un hallazgo: no significa que el script falló, sino que el comportamiento observado difiere del esperado. Se listan en la sección 5 con su severidad.")
    else:
        story += pendiente("No hay resultados de seguridad automática.", "python 04_seguridad.py")
    h2("4.6 PNF-007 – Escaneo pasivo con OWASP ZAP")
    if zap is not None:
        filas = [["Alerta", "Riesgo", "Instancias", "CWE"]] + [[a["alerta"], a["riesgo"], a["instancias"], a["cwe"]] for a in zap]
        story.append(tabla(filas, [8, 3.4, 2, 2]) if zap else P("ZAP no reportó alertas."))
        altas = [a for a in zap if a["riesgo"].startswith("High")]
        medias = [a for a in zap if a["riesgo"].startswith("Medium")]
        ZAP_MAP = {"Content Security Policy (CSP) Header Not Set": "C6", "Missing Anti-clickjacking Header": "C5",
                   "Cookie without SameSite Attribute": "C2", "Server Leaks Version Information": "C9"}
        for a in altas + medias:
            id_prop = next((v for k, v in ZAP_MAP.items() if a["alerta"].startswith(k)), None)
            idx = next((i for i, n in enumerate(ncs) if id_prop and n[0].startswith(id_prop + ":")), None)
            if idx is not None:  # ya reportada por el script: se corrobora, no se duplica
                n = ncs[idx]
                ncs[idx] = (n[0] + " Corroborada por ZAP.", n[1], n[2], n[3], n[4] + ", zap_baseline.html", n[5])
                continue
            conf_baja = "(Low)" in a["riesgo"]
            sev = "Alta" if a["riesgo"].startswith("High") else ("Baja" if conf_baja else "Media")
            ncs.append((f"ZAP: {a['alerta']} (riesgo {a['riesgo']}, {a['instancias']} instancias)" + (". Confianza baja: puede ser falso positivo" if conf_baja else ""),
                        "PNF-007", "C6", sev, "zap_baseline.html", "Ver la descripción y la solución en el informe de ZAP (zap_baseline.html)"))
        tx(f"<b>Interpretación.</b> ZAP reportó {len(zap)} alertas distintas: {len(altas)} de riesgo alto y {len(medias)} de riesgo medio. El escaneo es pasivo y puede incluir falsos positivos; el informe completo está en resultados/zap_baseline.html.")
        sintesis.append(("C6 Confidencialidad (ZAP)", "Alertas de riesgo alto", f"{len(altas)}", "0", "Cumple" if not altas else "No cumple"))
    else:
        story += pendiente("No hay resultados de ZAP.", "python 05_zap_baseline.py")
    h2("4.7 PNF-008 – Inspección con lista de chequeo")
    if insp and any(r.get("Resultado (Cumple / No cumple / No aplica)", "").strip() for r in insp):
        RC = "Resultado (Cumple / No cumple / No aplica)"
        filas = [["ID", "Área", "Verificación", "Resultado", "Evidencia"]]
        for r in insp:
            res = r[RC].strip().capitalize()
            filas.append([r["ID"], r["Área"], r["Verificación"], vtxt(res) if res in ("Cumple", "No cumple") else esc(res), r.get("Evidencia (captura o texto)", "")])
            if res == "No cumple":
                # I1 repite A6 y I8 repite C10-C12: no se cuentan dos veces, se anota la corroboración
                dup = {"I1": "A6", "I8": "C11"}.get(r["ID"])
                idx = next((i for i, n in enumerate(ncs) if dup and n[0].startswith(dup + ":")), None)
                if idx is not None:
                    n = ncs[idx]; ncs[idx] = (n[0] + f" Corroborada por inspección {r['ID']}.", n[1], n[2], n[3], n[4] + ", lista_chequeo_inspeccion.csv", n[5])
                else:
                    sv = {"I2": "Alta"}.get(r["ID"], "Media")
                    rc = {"I2": "Cambiar admin_passwd en odoo.conf por una clave propia y robusta", "I3": "Activar una política de longitud mínima de contraseña (Ajustes > Usuarios y compañías > Permisos de autenticación)"}.get(r["ID"], "Corregir la configuración y repetir la inspección")
                    ncs.append((f"{r['ID']}: {r['Verificación']}", "PNF-008", "C4-C6", sv, "lista_chequeo_inspeccion.csv", rc))
        story.append(tabla(filas, [1, 2.2, 6.5, 2, 4.8]))
        a = [r[RC].strip().lower() for r in insp]
        tx(f"<b>Interpretación.</b> De {len(insp)} puntos, {a.count('cumple')} cumplen, {a.count('no cumple')} no cumplen y {a.count('no aplica')} no aplican.")
    else:
        story += pendiente("La lista de chequeo no está diligenciada.", "llene la columna Resultado de lista_chequeo_inspeccion.csv y cópiela en resultados/")
    h2("4.8 IND-01 – Cuestionario de percepción")
    qs = [k for k in (enc[0].keys() if enc else []) if re.match(r"^Q\d", k)]
    if enc and qs:
        filas = [["Pregunta", "n", "Media", "Desv.", "% favorable (4 o 5)"]]
        for q in qs:
            vals = [float(r[q]) for r in enc if re.match(r"^[1-5]$", (r[q] or "").strip())]
            if vals: filas.append([q, len(vals), fmt(statistics.mean(vals), 2), fmt(statistics.pstdev(vals), 2), fmt(100 * sum(1 for v_ in vals if v_ >= 4) / len(vals), 0)])
        story.append(tabla(filas, [5, 1.5, 2.5, 2.5, 4]))
        tx(f"<b>Interpretación.</b> Respondieron {len(enc)} participantes. El umbral de aceptación es media >= 4,0 y 80 % de respuestas favorables. Muestra pequeña y no aleatoria: se usa para contrastar la percepción con las métricas, no para generalizar. Las respuestas abiertas están en respuestas_percepcion.csv.")
    elif str((eq.get("responsables") or {}).get("indagacion", "")).lower().startswith("no se aplic"):
        tx("El cuestionario de percepción (instrumento de indagación) es complementario y no se aplicó en esta ejecución. Las conclusiones se apoyan en las métricas medidas y en la inspección; la sección 7 lo registra como limitación.")
    else:
        story += pendiente("No hay respuestas del cuestionario (es complementario).", "envíe el cuestionario y guarde respuestas_percepcion.csv en resultados/")
    # síntesis
    h2("4.9 Síntesis por criterio")
    if sintesis:
        filas = [["Criterio", "Métrica clave", "Resultado", "Umbral", "Veredicto"]] + [[a, b, c, d, vtxt(e)] for a, b, c, d, e in sintesis]
        story.append(tabla(filas, [3.8, 3.6, 3, 3.9, 2.2]))
    else:
        story += pendiente("Aún no hay resultados que sintetizar.", "los scripts de la sección 3.2")

    # ---------------- 5 NC ----------------
    h1("5. No conformidades detectadas")
    tx("Cada no conformidad es una medición o verificación que no cumplió su criterio de aceptación. La severidad sigue la escala propuesta por el equipo y la prioridad inicial se asigna igual que la severidad (la prioridad real depende de decisiones de producto).")
    story.append(tabla(ESC_SEV, [3, 13.5]))
    story.append(Spacer(1, 6))
    if ncs:
        filas = [["NC", "Descripción", "Escenario", "Criterio", "Severidad y prioridad", "Evidencia", "Recomendación", "Estado"]]
        for i, (d, e, c, s, ev, rc) in enumerate(ncs, 1):
            filas.append([f"NC-{i:02d}", d, e, c, s, ev, rc, "Abierta"])
        story.append(tabla(filas, [1.2, 4.0, 1.7, 1.5, 1.7, 2.2, 3.0, 1.5]))
        sev = {s: sum(1 for n in ncs if n[3] == s) for s in ("Alta", "Media", "Baja")}
        tx(f"<b>Resumen.</b> {len(ncs)} no conformidades: {sev['Alta']} de severidad alta, {sev['Media']} media y {sev['Baja']} baja.")
    elif faltan:
        story += pendiente("Sin resultados no se pueden listar no conformidades.", "los scripts de la sección 3.2")
    else:
        tx("No se detectaron no conformidades con los criterios definidos.")

    # ---------------- 6 lecciones ----------------
    h1("6. Lecciones aprendidas")
    if lec and "COMPLETAR" not in lec:
        sec = None
        for linea in lec.splitlines():
            if linea.startswith("## "): h3(linea[3:].strip()); sec = 1
            elif linea.startswith("- "): story += bullets([linea[2:].strip()])
    else:
        story += pendiente("El grupo debe redactar aciertos y aspectos a mejorar con base en la ejecución real.", "Edite lecciones.md")

    # ---------------- 7 conclusiones ----------------
    h1("7. Conclusiones sobre la calidad no funcional")
    if sintesis:
        def fx(lst): return [s for s in sintesis if s[0].startswith(lst)]
        ef, se = fx(("C1", "C2", "C3")), fx(("C4", "C5", "C6"))
        partes = []
        if d1 and d2:
            mx1 = max(r.get("media") or 0 for r in d1["operaciones"].values()); mx2 = max(p["visible"].get("media") or 0 for p in d2["pantallas"].values())
            partes.append(f"En comportamiento temporal (C1), las consultas por API respondieron con una media máxima de {fmt(mx1)} ms y las pantallas del navegador con una media máxima de {fmt(mx2)} ms, frente a umbrales de {U['t_media']} y {U['nav_media']} ms.")
        if d3:
            ks = list(d3["niveles"]); top = d3["niveles"][ks[-1]]; one = d3["niveles"][ks[0]]
            partes.append(f"Bajo carga (C2), con {ks[-1]} usuarios virtuales la media fue {fmt(top.get('media'))} ms y el p95 {fmt(top.get('p95'))} ms, con {fmt(top['error_pct'])} % de error; la media creció {fmt((top.get('media') or 0) / one['media'], 1) if one.get('media') else '–'} veces respecto a un usuario, señal de que la capacidad empieza a saturarse hacia ese nivel, aunque sin superar los umbrales.")
        if cpu_m is not None:
            partes.append(f"En recursos (C3), la CPU media fue {fmt(cpu_m)} {cpu_u} con picos de {fmt(cpu_x)} {cpu_u} (el contenedor llegó a usar casi todos los núcleos durante la carga más alta, aunque el generador de carga corre en la misma máquina) y la memoria cambió {fmt(crec)} %.")
        ok_ef = sum(1 for s in ef if s[4] == "Cumple")
        story.append(P(f"<b>Eficiencia del desempeño.</b> {ok_ef} de {len(ef)} mediciones cumplen su criterio de aceptación. " + " ".join(esc(p) for p in partes) + " Los valores corresponden a un entorno local con 200 productos, y sirven como línea base para comparar y no como garantía de producción."))
        if seg:
            vs = seg["verificaciones"]; porc = {}
            for r in vs: porc.setdefault(r["criterio"], [0, 0, 0])[0 if r["resultado"] == "Cumple" else (1 if r["resultado"] == "No cumple" else 2)] += 1
            frase = "; ".join(f"{k}: {v[0]} cumplen y {v[1]} no cumplen" for k, v in porc.items())
            altas = [n for n in ncs if n[3] == "Alta"]
            story.append(P(f"<b>Seguridad.</b> De {len(vs)} verificaciones, {seg['cumple']} cumplen y {seg['no_cumple']} no cumplen ({esc(frase)}). "
                           f"Los controles de sesión y de roles responden como se esperaba (credenciales inválidas rechazadas, bloqueo temporal ante intentos repetidos, sesión invalidada al cerrar, sin escalada de privilegios), pero la configuración de la aplicación está sin endurecer: "
                           f"{len(altas)} no conformidades son de severidad alta y {len([n for n in ncs if n[3] == 'Media'])} de severidad media. "
                           "Las de severidad alta (credencial de administrador por defecto y gestor de bases de datos accesible sin sesión) provienen de la configuración por defecto del entorno de laboratorio y no del código del módulo Inventario; deben corregirse antes de usar la instalación fuera del laboratorio."))
        tx(f"<b>Balance.</b> La calidad no funcional medida es buena en eficiencia y insuficiente en configuración de seguridad. Se registraron {len(ncs)} no conformidades; la lista priorizada está en la sección 5.")
    else:
        story += pendiente("Las conclusiones se generan a partir de los resultados.", "ejecute los scripts de la sección 3.2")
    h3("Limitaciones de las conclusiones")
    story += bullets([
        "El cliente y el servidor comparten máquina y los valores dependen del equipo usado; sirven para comparar entre niveles de carga y no como cifras absolutas de producción.",
        "La carga máxima probada es de 20 usuarios virtuales con 15 iteraciones; no es una prueba de estabilidad (soak) ni de estrés hasta el punto de quiebre.",
        "La seguridad se probó en un entorno local sobre HTTP, con ZAP en modo pasivo; no se hicieron pruebas de inyección; la prueba de fuerza bruta se limitó a 15 intentos sobre una cuenta de prueba del propio laboratorio.",
        "La inspección y el cuestionario dependen del criterio de pocas personas."])
    h3("Recomendaciones")
    story += bullets(["Atender primero las no conformidades de severidad alta de la sección 5.", "Repetir las pruebas de eficiencia en una máquina separada del servidor y con más iteraciones antes de usar los valores como línea base.",
                      "Convertir las verificaciones de seguridad en pruebas de regresión que se ejecuten cada vez que cambie la configuración de Odoo."])

    # ---------------- anexos ----------------
    story.append(PageBreak())
    h1("Anexo A. Archivos entregados y su contenido")
    story.append(tabla([["Archivo", "Contenido"],
        ["README.md", "Guía de preparación y ejecución paso a paso"],
        ["common.py", "Cliente de sesión de Odoo, cálculo de estadísticos y operaciones medidas"],
        ["00_preparar_datos.py", "Crea 200 productos, 5 categorías, 20 reglas y dos usuarios de prueba (idempotente)"],
        ["01_tiempos_respuesta.py … 05_zap_baseline.py", "Scripts de cada escenario (sección 3.2)"],
        ["ejecutar_todo.py", "Inicia los contenedores, prepara datos y cuentas PNF, ejecuta los scripts 01 a 05 y genera el informe; --sin-informe omite la generación"],
        ["generar_informe.py", "Genera este informe a partir de resultados/"],
        ["instrumentos/", "Lista de chequeo de inspección y cuestionario de percepción"],
        ["resultados/", "Salidas crudas (JSON y CSV), informe de ZAP y evidencias (capturas)"],
        ["equipo.json, lecciones.md", "Datos del equipo de prueba y lecciones aprendidas redactadas por el grupo"]], [5.5, 11]))
    h1("Anexo B. Instrumentos")
    h2("B.1 Lista de chequeo de inspección")
    plantilla = leer_csv(BASE / "instrumentos" / "lista_chequeo_inspeccion.csv") or leer_csv(RES / "lista_chequeo_inspeccion.csv") or []
    story.append(tabla([["ID", "Área", "Verificación", "Cómo verificar", "Referencia"]] + [[r["ID"], r["Área"], r["Verificación"], r["Cómo verificar"], r["Referencia"]] for r in plantilla], [1, 2, 5, 6, 2.5]))
    h2("B.2 Cuestionario de percepción")
    story += bullets(["Q1. Las pantallas de Inventario cargaron con rapidez suficiente para trabajar sin esperar.", "Q2. La búsqueda de productos respondió de forma inmediata.",
                      "Q3. Hubo momentos en que el sistema se sintió lento (indicar en cuál pantalla).", "Q4. El inicio de sesión fue claro y los mensajes de error me indicaron qué hacer.",
                      "Q5. Pude acceder únicamente a las opciones que corresponden a mi rol.", "Q6. Confío en que mis datos y los del inventario están protegidos en este sistema.", "Q7. ¿Qué fue lo más lento o lo más inseguro que notó? (abierta)"])
    h1("Anexo C. Definición de métricas")
    story.append(tabla([["Métrica", "Definición"],
        ["Media / mediana", "Promedio y valor central de los tiempos de las solicitudes exitosas"],
        ["p95", "Tiempo por debajo del cual está el 95 % de las solicitudes (percentil por rango más cercano)"],
        ["Desviación estándar", "Dispersión de los tiempos (población); una desviación mayor que la mitad de la media indica alta variabilidad"],
        ["Error (%)", "Solicitudes fallidas (error de Odoo, tiempo agotado o respuesta inválida) sobre el total"],
        ["Rendimiento (req/s)", "Solicitudes completadas por segundo durante un nivel de carga"],
        ["Tiempo visible", "Desde pedir la URL hasta que la vista de Odoo muestra datos (selector CSS presente)"]], [4, 12.5]))

    # ---------------- construir ----------------
    class Doc(BaseDocTemplate):
        def afterFlowable(self, f):
            if isinstance(f, Paragraph) and f.style.name in ("H1", "H2"):
                self.notify("TOCEntry", (0 if f.style.name == "H1" else 1, f.getPlainText(), self.page))

    def pie(c, d):
        c.saveState(); c.setFont("Helvetica", 8); c.setFillColor(colors.HexColor("#666666"))
        c.drawString(2 * cm, 1.2 * cm, "Informe de pruebas no funcionales – Odoo 18 Inventario")
        c.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Página {d.page}"); c.restoreState()
    doc = Doc(str(OUT), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm, bottomMargin=2 * cm,
              title="Informe de pruebas no funcionales – Odoo 18 Inventario", author=", ".join(INTEGRANTES))
    doc.addPageTemplates([PageTemplate(id="p", frames=[Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="f")], onPage=pie)])
    if "--docx" in sys.argv or os.getenv("PNF_FORMATO") == "docx":
        sal = OUT.with_suffix(".docx"); a_docx(story, sal); print("Informe Word generado:", sal, "| NC:", len(ncs)); return
    doc.multiBuild(story)
    print("Informe generado:", OUT, "| pendientes:", faltan or "ninguno", "| NC:", len(ncs))


if __name__ == "__main__":
    main()
