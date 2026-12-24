"""Gerador de documentos do GART para Windows (PPTX, PDF, DOCX, XLSX, CSV, HTML, MD, TXT)."""

import csv
import html as html_lib
import json
import os
import re
import unicodedata
from datetime import datetime

try:
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Inches, Pt
    PPTX_OK = True
except ImportError:
    PPTX_OK = False

try:
    from reportlab.lib import colors as rl_colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    PDF_OK = True
except ImportError:
    PDF_OK = False

try:
    from docx import Document as DocxDocument
    from docx.shared import Pt as DocxPt, RGBColor as DocxRGB
    DOCX_OK = True
except ImportError:
    DOCX_OK = False

try:
    import openpyxl
    from openpyxl.styles import Alignment, Font, PatternFill
    XLSX_OK = True
except ImportError:
    XLSX_OK = False


FORMATOS_SUPORTADOS = [
    ("pptx", "Slides PowerPoint (.pptx)"),
    ("pdf", "Documento PDF (.pdf)"),
    ("docx", "Documento Word (.docx)"),
    ("xlsx", "Planilha Excel (.xlsx)"),
    ("csv", "Planilha CSV (.csv)"),
    ("html", "Slides Web Interativos (.html)"),
    ("md", "Notas Markdown (.md)"),
    ("txt", "Texto Simples (.txt)"),
]


def pasta_saida_padrao():
    downloads = os.path.join(os.path.expanduser("~"), "Downloads", "GART")
    os.makedirs(downloads, exist_ok=True)
    return downloads


def _slug(texto):
    norm = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode("ascii")
    limpo = re.sub(r"[^a-zA-Z0-9]+", "_", norm.lower()).strip("_")
    return (limpo or "documento_gart")[:36]


def _extrair_json(raw):
    limpo = (raw or "").strip()
    if limpo.startswith("```"):
        partes = limpo.split("```")
        if len(partes) >= 2:
            limpo = partes[1]
            if limpo.lstrip().startswith("json"):
                limpo = limpo.lstrip()[4:]
    inicio = limpo.find("{")
    fim = limpo.rfind("}")
    if inicio < 0 or fim <= inicio:
        return None
    try:
        return json.loads(limpo[inicio : fim + 1])
    except Exception:
        return None


def _parse_slides(raw, titulo_padrao):
    dados = _extrair_json(raw)
    if dados and isinstance(dados.get("slides"), list):
        slides = []
        for idx, item in enumerate(dados["slides"]):
            if not isinstance(item, dict):
                continue
            t = str(item.get("title", "")).strip() or f"Slide {idx + 1}"
            bullets = [str(b).strip() for b in item.get("bullets", []) if str(b).strip()]
            note = str(item.get("note", "")).strip()
            slides.append({"title": t, "bullets": bullets, "note": note})
        if slides:
            return slides

    blocos = raw.split("---SLIDE---") if "---SLIDE---" in raw else re.split(r"\n{2,}", raw)
    slides = []
    for bloco in blocos:
        linhas = [l.strip().lstrip("#*-•0123456789. ").strip() for l in bloco.splitlines()]
        linhas = [l for l in linhas if l]
        if linhas:
            slides.append({"title": linhas[0][:120], "bullets": linhas[1:6], "note": ""})
    return slides or [{"title": titulo_padrao, "bullets": [raw.strip()[:250]], "note": ""}]


def _parse_sections(raw, titulo_padrao):
    dados = _extrair_json(raw)
    if dados and isinstance(dados.get("sections"), list):
        secoes = []
        for item in dados["sections"]:
            if not isinstance(item, dict):
                continue
            secoes.append(
                {
                    "heading": str(item.get("heading", "")).strip(),
                    "body": str(item.get("body", "")).strip(),
                    "bullets": [str(b).strip() for b in item.get("bullets", []) if str(b).strip()],
                }
            )
        if secoes:
            return secoes

    secoes = []
    heading = titulo_padrao
    paragrafos = []
    bullets = []

    def _flush():
        if paragrafos or bullets:
            secoes.append(
                {
                    "heading": heading,
                    "body": "\n\n".join(paragrafos),
                    "bullets": list(bullets),
                }
            )
            paragrafos.clear()
            bullets.clear()

    for linha in (raw or "").splitlines():
        s = linha.strip()
        if s.startswith("#"):
            _flush()
            heading = s.lstrip("#").strip()
        elif s.startswith(("- ", "* ", "• ")):
            bullets.append(s[2:].strip())
        elif s:
            paragrafos.append(s)
    _flush()
    return secoes or [{"heading": titulo_padrao, "body": (raw or "").strip(), "bullets": []}]


def _parse_table(raw):
    dados = _extrair_json(raw)
    if dados:
        rows = []
        if isinstance(dados.get("headers"), list):
            rows.append([str(c) for c in dados["headers"]])
        if isinstance(dados.get("rows"), list):
            for r in dados["rows"]:
                if isinstance(r, list):
                    rows.append([str(c) for c in r])
        if rows:
            return rows

    linhas = [l.strip() for l in (raw or "").splitlines() if l.strip()]
    if not linhas:
        return [["Item", "Descrição"]]
    delim = ";" if linhas[0].count(";") >= linhas[0].count(",") else ","
    return [[c.strip().strip('"') for c in l.split(delim)] for l in linhas]


def prompt_estruturado_para_formato(formato, tema, detalhes="", extensao="Padrão"):
    qtd = {"Curto": "4 a 5", "Completo": "9 a 12"}.get(extensao, "6 a 8")
    fmt = formato.lower().lstrip(".")
    if fmt in ("pptx", "html", "slides", "slide"):
        sistema = (
            "Responda APENAS com JSON válido (sem markdown, sem comentários): "
            '{"slides":[{"title":"Título curto","bullets":["Ponto 1","Ponto 2","Ponto 3"],"note":"Nota opcional"}]}. '
            f"Crie {qtd} slides claros, modernos e objetivos em português."
        )
    elif fmt in ("xlsx", "csv", "planilha"):
        sistema = (
            "Responda APENAS com JSON válido (sem markdown): "
            '{"headers":["Coluna 1","Coluna 2","Coluna 3"],"rows":[["val","val","val"]]}. '
            "Crie uma tabela completa, útil e bem organizada em português."
        )
    elif fmt in ("pdf", "docx", "md"):
        sistema = (
            "Responda APENAS com JSON válido (sem markdown): "
            '{"sections":[{"heading":"Título da seção","body":"Parágrafo bem escrito.","bullets":["Item opcional"]}]}. '
            f"Crie {qtd} seções bem estruturadas em português."
        )
    else:
        sistema = "Escreva um texto claro, completo e bem organizado em português sobre o tema solicitado."

    usuario = f"Tema: {tema}"
    if detalhes:
        usuario += f"\nInstruções extras: {detalhes}"
    usuario += f"\nExtensão desejada: {extensao}"
    return [
        {"role": "system", "content": sistema},
        {"role": "user", "content": usuario},
    ]


def gerar_documento(formato, titulo, conteudo_bruto, subtitulo=None, diretorio=None):
    fmt = formato.lower().lstrip(".")
    titulo_limpo = (titulo or "Documento GART").strip()[:100]
    sub = subtitulo or f"Gerado pelo GART em {datetime.now().strftime('%d/%m/%Y às %H:%M')}"
    pasta = diretorio or pasta_saida_padrao()
    os.makedirs(pasta, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    nome_base = f"{_slug(titulo_limpo)}_{stamp}"

    if fmt in ("pptx", "slide", "slides"):
        if not PPTX_OK:
            raise RuntimeError("Biblioteca 'python-pptx' não está instalada.")
        caminho = os.path.join(pasta, f"{nome_base}.pptx")
        _gerar_pptx(caminho, titulo_limpo, sub, _parse_slides(conteudo_bruto, titulo_limpo))
        return caminho

    if fmt == "pdf":
        if not PDF_OK:
            raise RuntimeError("Biblioteca 'reportlab' não está instalada.")
        caminho = os.path.join(pasta, f"{nome_base}.pdf")
        _gerar_pdf(caminho, titulo_limpo, sub, _parse_sections(conteudo_bruto, titulo_limpo))
        return caminho

    if fmt in ("docx", "doc", "word"):
        if not DOCX_OK:
            raise RuntimeError("Biblioteca 'python-docx' não está instalada.")
        caminho = os.path.join(pasta, f"{nome_base}.docx")
        _gerar_docx(caminho, titulo_limpo, sub, _parse_sections(conteudo_bruto, titulo_limpo))
        return caminho

    if fmt == "xlsx":
        if not XLSX_OK:
            raise RuntimeError("Biblioteca 'openpyxl' não está instalada.")
        caminho = os.path.join(pasta, f"{nome_base}.xlsx")
        _gerar_xlsx(caminho, titulo_limpo, _parse_table(conteudo_bruto))
        return caminho

    if fmt == "csv":
        caminho = os.path.join(pasta, f"{nome_base}.csv")
        rows = _parse_table(conteudo_bruto)
        with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerows(rows)
        return caminho

    if fmt == "html":
        caminho = os.path.join(pasta, f"{nome_base}.html")
        _gerar_html_slides(caminho, titulo_limpo, sub, _parse_slides(conteudo_bruto, titulo_limpo))
        return caminho

    if fmt in ("md", "markdown"):
        caminho = os.path.join(pasta, f"{nome_base}.md")
        secoes = _parse_sections(conteudo_bruto, titulo_limpo)
        linhas = [f"# {titulo_limpo}", "", f"*{sub}*", "", "---", ""]
        for sec in secoes:
            if sec["heading"]:
                linhas += [f"## {sec['heading']}", ""]
            if sec["body"]:
                linhas += [sec["body"], ""]
            for b in sec["bullets"]:
                linhas.append(f"- {b}")
            if sec["bullets"]:
                linhas.append("")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas))
        return caminho

    caminho = os.path.join(pasta, f"{nome_base}.txt")
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(f"{titulo_limpo}\n{sub}\n\n{conteudo_bruto.strip()}\n")
    return caminho


def _gerar_pptx(caminho, titulo, subtitulo, slides):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # Capa escura índigo
    capa = prs.slides.add_slide(blank)
    bg = capa.background.fill
    bg.solid()
    bg.fore_color.rgb = RGBColor(0x1E, 0x1B, 0x4B)

    barra = capa.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(0.28), Inches(7.5))
    barra.fill.solid()
    barra.fill.fore_color.rgb = RGBColor(0x63, 0x66, 0xF1)
    barra.line.fill.background()

    linha = capa.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(1.0), Inches(5.1), Inches(2.6), Inches(0.08))
    linha.fill.solid()
    linha.fill.fore_color.rgb = RGBColor(0x38, 0xBD, 0xF8)
    linha.line.fill.background()

    tb = capa.shapes.add_textbox(Inches(1.0), Inches(1.9), Inches(11.3), Inches(2.1))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = titulo
    p.font.size = Pt(42)
    p.font.bold = True
    p.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)

    sb = capa.shapes.add_textbox(Inches(1.0), Inches(4.15), Inches(10.5), Inches(0.8))
    stf = sb.text_frame
    stf.word_wrap = True
    sp = stf.paragraphs[0]
    sp.text = subtitulo
    sp.font.size = Pt(19)
    sp.font.color.rgb = RGBColor(0xC7, 0xD2, 0xFE)

    fb = capa.shapes.add_textbox(Inches(1.0), Inches(6.55), Inches(6), Inches(0.4))
    fp = fb.text_frame.paragraphs[0]
    fp.text = "G.A.R.T. · Apresentação gerada por IA"
    fp.font.size = Pt(12)
    fp.font.bold = True
    fp.font.color.rgb = RGBColor(0x81, 0x8C, 0xF8)

    total = len(slides) + 1
    for idx, item in enumerate(slides, start=2):
        s = prs.slides.add_slide(blank)
        sbg = s.background.fill
        sbg.solid()
        sbg.fore_color.rgb = RGBColor(0xF8, 0xFA, 0xFC)

        topo = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, Inches(13.333), Inches(0.14))
        topo.fill.solid()
        topo.fill.fore_color.rgb = RGBColor(0x4F, 0x46, 0xE5)
        topo.line.fill.background()

        title_box = s.shapes.add_textbox(Inches(0.8), Inches(0.55), Inches(11.7), Inches(0.95))
        ttf = title_box.text_frame
        ttf.word_wrap = True
        tp = ttf.paragraphs[0]
        tp.text = item["title"]
        tp.font.size = Pt(28)
        tp.font.bold = True
        tp.font.color.rgb = RGBColor(0x0F, 0x17, 0x2A)

        div = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.8), Inches(1.62), Inches(11.7), Inches(0.03))
        div.fill.solid()
        div.fill.fore_color.rgb = RGBColor(0xCB, 0xD5, 0xE1)
        div.line.fill.background()

        body_box = s.shapes.add_textbox(Inches(0.9), Inches(2.0), Inches(11.5), Inches(4.5))
        btf = body_box.text_frame
        btf.word_wrap = True
        bullets = item.get("bullets") or ["Conteúdo gerado pelo GART"]
        for i, b in enumerate(bullets):
            bp = btf.paragraphs[0] if i == 0 else btf.add_paragraph()
            bp.text = f"•  {b}"
            bp.font.size = Pt(19)
            bp.font.color.rgb = RGBColor(0x33, 0x41, 0x55)
            bp.space_after = Pt(12)

        foot = s.shapes.add_textbox(Inches(0.8), Inches(6.9), Inches(6), Inches(0.35))
        ft = foot.text_frame.paragraphs[0]
        ft.text = "GART"
        ft.font.size = Pt(11)
        ft.font.bold = True
        ft.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

        num_box = s.shapes.add_textbox(Inches(10.5), Inches(6.9), Inches(2.0), Inches(0.35))
        np = num_box.text_frame.paragraphs[0]
        np.text = f"{idx} / {total}"
        np.alignment = PP_ALIGN.RIGHT
        np.font.size = Pt(11)
        np.font.color.rgb = RGBColor(0x64, 0x74, 0x8B)

        if item.get("note"):
            s.notes_slide.notes_text_frame.text = item["note"]

    prs.save(caminho)


def _gerar_pdf(caminho, titulo, subtitulo, secoes):
    doc = SimpleDocTemplate(
        caminho,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title=titulo,
    )
    styles = getSampleStyleSheet()
    st_title = ParagraphStyle("GartTitle", parent=styles["Title"], textColor=rl_colors.white, fontSize=20, leading=25, alignment=0)
    st_sub = ParagraphStyle("GartSub", parent=styles["Normal"], textColor=rl_colors.HexColor("#E0E7FF"), fontSize=10, leading=14)
    st_h = ParagraphStyle("GartH", parent=styles["Heading2"], textColor=rl_colors.HexColor("#1E1B4B"), fontSize=13.5, spaceBefore=12, spaceAfter=4)
    st_body = ParagraphStyle("GartBody", parent=styles["Normal"], textColor=rl_colors.HexColor("#334155"), fontSize=10.5, leading=15, spaceAfter=6)
    st_bul = ParagraphStyle("GartBul", parent=st_body, leftIndent=14, firstLineIndent=-8, spaceAfter=4)

    story = []
    capa = Table(
        [[Paragraph(html_lib.escape(titulo), st_title)], [Paragraph(html_lib.escape(subtitulo), st_sub)]],
        colWidths=[174 * mm],
    )
    capa.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), rl_colors.HexColor("#4F46E5")),
                ("LEFTPADDING", (0, 0), (-1, -1), 16),
                ("RIGHTPADDING", (0, 0), (-1, -1), 16),
                ("TOPPADDING", (0, 0), (0, 0), 18),
                ("BOTTOMPADDING", (0, -1), (0, -1), 16),
                ("LINEBELOW", (0, -1), (-1, -1), 4, rl_colors.HexColor("#7C3AED")),
            ]
        )
    )
    story += [capa, Spacer(1, 14)]

    for sec in secoes:
        if sec["heading"]:
            story.append(Paragraph(html_lib.escape(sec["heading"]), st_h))
            story.append(HRFlowable(width="100%", thickness=0.7, color=rl_colors.HexColor("#CBD5E1"), spaceAfter=6))
        if sec["body"]:
            for para in sec["body"].splitlines():
                if para.strip():
                    story.append(Paragraph(html_lib.escape(para.strip()), st_body))
        for b in sec["bullets"]:
            story.append(Paragraph(f"• {html_lib.escape(b)}", st_bul))
        story.append(Spacer(1, 6))

    def _footer(canvas, d):
        canvas.saveState()
        canvas.setStrokeColor(rl_colors.HexColor("#E2E8F0"))
        canvas.line(18 * mm, 13 * mm, A4[0] - 18 * mm, 13 * mm)
        canvas.setFillColor(rl_colors.HexColor("#64748B"))
        canvas.setFont("Helvetica", 8.5)
        canvas.drawString(18 * mm, 8.5 * mm, f"Gerado pelo GART · Página {d.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)


def _gerar_docx(caminho, titulo, subtitulo, secoes):
    d = DocxDocument()
    p_title = d.add_paragraph()
    r = p_title.add_run(titulo)
    r.bold = True
    r.font.size = DocxPt(24)
    r.font.color.rgb = DocxRGB(0x1E, 0x1B, 0x4B)

    p_sub = d.add_paragraph()
    rs = p_sub.add_run(subtitulo)
    rs.font.size = DocxPt(11)
    rs.font.color.rgb = DocxRGB(0x64, 0x74, 0x8B)

    for sec in secoes:
        if sec["heading"]:
            h = d.add_heading(sec["heading"], level=2)
            for run in h.runs:
                run.font.color.rgb = DocxRGB(0x4F, 0x46, 0xE5)
        if sec["body"]:
            for para in sec["body"].splitlines():
                if para.strip():
                    d.add_paragraph(para.strip())
        for b in sec["bullets"]:
            d.add_paragraph(b, style="List Bullet")

    d.save(caminho)


def _gerar_xlsx(caminho, titulo, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]:*?/\\]", "", titulo)[:30] or "Planilha"

    header_fill = PatternFill(start_color="4F46E5", end_color="4F46E5", fill_type="solid")
    zebra_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF", size=11)

    for r_idx, row in enumerate(rows, start=1):
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            if r_idx == 1:
                cell.fill = header_fill
                cell.font = header_font
            elif r_idx % 2 == 0:
                cell.fill = zebra_fill

    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 12), 48)

    ws.freeze_panes = "A2"
    wb.save(caminho)


def _gerar_html_slides(caminho, titulo, subtitulo, slides):
    deck = [{"cover": True, "title": titulo, "subtitle": subtitulo}] + [
        {"cover": False, "title": s["title"], "bullets": s.get("bullets", [])} for s in slides
    ]
    deck_json = json.dumps(deck, ensure_ascii=False)
    doc_html = f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width,initial-scale=1"/>
<title>{html_lib.escape(titulo)}</title>
<style>
  :root{{--bg:#0f172a;--card:#1e293b;--fg:#f8fafc;--muted:#94a3b8;--accent:#6366f1;--accent2:#38bdf8}}
  body.light{{--bg:#f4f6fb;--card:#ffffff;--fg:#0f172a;--muted:#475569;--accent:#4f46e5;--accent2:#0284c7}}
  *{{box-sizing:border-box}}
  body{{margin:0;font-family:Segoe UI,system-ui,sans-serif;background:var(--bg);color:var(--fg);height:100vh;display:flex;flex-direction:column;transition:.25s}}
  .bar{{height:4px;background:rgba(148,163,184,.2)}}.bar>div{{height:100%;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:.25s}}
  main{{flex:1;display:flex;align-items:center;justify-content:center;padding:28px}}
  .slide{{width:min(1000px,100%);min-height:62vh;background:var(--card);border-radius:24px;padding:52px;box-shadow:0 24px 64px rgba(0,0,0,.3);display:flex;flex-direction:column;justify-content:center}}
  .slide.cover{{background:linear-gradient(135deg,#1e1b4b,#312e81 60%,#4f46e5);color:#fff}}
  .slide.cover p{{color:#c7d2fe;font-size:1.25rem}}
  h1{{font-size:clamp(2rem,4vw,3.1rem);margin:0 0 20px}}
  ul{{margin:0;padding-left:26px;font-size:1.3rem;line-height:1.75}}
  footer{{display:flex;align-items:center;justify-content:space-between;padding:16px 28px;color:var(--muted)}}
  button{{background:var(--accent);color:#fff;border:0;border-radius:10px;padding:10px 16px;font-weight:600;cursor:pointer}}
  button.sec{{background:transparent;border:1px solid var(--muted);color:var(--fg)}}
</style>
</head>
<body>
<div class="bar"><div id="prog"></div></div>
<main><section class="slide" id="stage"></section></main>
<footer>
  <span id="counter"></span>
  <div style="display:flex;gap:8px">
    <button class="sec" onclick="document.body.classList.toggle('light')">Tema</button>
    <button class="sec" onclick="go(-1)">← Anterior</button>
    <button onclick="go(1)">Próximo →</button>
  </div>
</footer>
<script>
const slides = {deck_json};
let idx = 0;
function render(){{
  const s = slides[idx];
  const el = document.getElementById('stage');
  el.className = 'slide' + (s.cover ? ' cover' : '');
  el.innerHTML = s.cover
    ? '<h1>'+esc(s.title)+'</h1><p>'+esc(s.subtitle)+'</p>'
    : '<h1>'+esc(s.title)+'</h1><ul>'+(s.bullets||[]).map(b=>'<li>'+esc(b)+'</li>').join('')+'</ul>';
  document.getElementById('counter').textContent = 'GART · Slide '+(idx+1)+' de '+slides.length;
  document.getElementById('prog').style.width = (((idx+1)/slides.length)*100)+'%';
}}
function go(d){{ idx = Math.max(0, Math.min(slides.length-1, idx+d)); render(); }}
function esc(t){{ const d=document.createElement('div'); d.textContent=t||''; return d.innerHTML; }}
window.addEventListener('keydown', e=>{{ if(e.key==='ArrowRight'||e.key===' ') go(1); if(e.key==='ArrowLeft') go(-1); }});
render();
</script>
</body>
</html>"""
    with open(caminho, "w", encoding="utf-8") as f:
        f.write(doc_html)
