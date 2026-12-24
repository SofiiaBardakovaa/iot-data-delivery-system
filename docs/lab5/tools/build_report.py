"""Build REPORT.txt and REPORT.pdf from REPORT.md (Laboratory work No. 5), or the user guide.

Usage (repository root):  .venv\\Scripts\\python.exe docs/lab5/tools/build_report.py
                          .venv\\Scripts\\python.exe docs/lab5/tools/build_report.py --doc USER_GUIDE
Requires reportlab (already in requirements.txt). Uses Windows Times New Roman / Consolas fonts
for Cyrillic text; pass --font-dir to use another directory with times.ttf, timesbd.ttf,
timesi.ttf, timesbi.ttf, consola.ttf and consolab.ttf.

The report repeats the layout of the submitted reports No. 2-4: 14 pt text with 1.5 spacing, 1 cm
paragraph indent, centred level-1 headings on new pages, captions "Рисунок 2.1 – ..." numbered
within a section ("Рисунок В.1" in an appendix). The user guide keeps its own denser layout.

Markdown conventions understood by this script (besides headings, lists, tables, code):
  <!-- title-page ... -->        title page lines; "|" or "|<cm>" = vertical gap, ">" prefix = right-aligned
  Таблиця: <title>              caption of the next table ("Таблиця 2.N – <title>"); "Table:" in English
  ![caption](path){landscape}   figure placed on its own landscape page
  ![caption](path){h=12}        figure not higher than 12 cm
  # Додаток А. <title>          appendix: centred "ДОДАТОК А" with the title below it
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Preformatted,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

DOC_DIR = Path(__file__).resolve().parents[1]
TITLES = {
    "REPORT": "Звіт з лабораторної роботи №5 «Розгортання програмної системи та демонстрація її роботи»",
    "USER_GUIDE": "User Guide for Laboratory Work No. 5",
}
# The report is Ukrainian, the user guide is English.
WORDS = {
    "REPORT": {"toc": "ЗМІСТ", "table": "Таблиця", "figure": "Рисунок", "file": "файл",
               "author": "Бардакова Софія Сергіївна"},
    "USER_GUIDE": {"toc": "CONTENTS", "table": "Table", "figure": "Figure", "file": "file",
                   "author": "Sofiia Bardakova"},
}
LAB = 5  # figure/table numbers of the user guide: "Figure 5.N"

LINE, INDENT = 24.1, 1 * cm  # line pitch and paragraph indent of the submitted reports No. 2-4

# Symbols missing from Times New Roman are replaced in both outputs.
REPLACEMENTS = {"📷": "[Фото]", "☐": "[ ]", "✅": "[OK]", "⏳": "[...]", "·": "*"}


def clean(text: str) -> str:
    for src, dst in REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text


def inline_markup(text: str) -> str:
    """Markdown inline (bold, code, italic) -> reportlab mini-HTML."""
    text = escape(clean(text))
    spans: list[str] = []

    def keep(match: re.Match) -> str:
        spans.append(f'<font face="Mono" size="11">{match.group(1)}</font>')
        return f"\x00{len(spans) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w/])_([^_]+)_(?!\w)", r"<i>\1</i>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)


def plain(text: str) -> str:
    text = clean(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    text = re.sub(r"(?<![\w/])_([^_]+)_(?!\w)", r"\1", text)
    return text


class Numbering:
    """Figure and table numbers: within a section in the report, through the whole user guide."""

    def __init__(self, words: dict[str, str], guide: bool) -> None:
        self.words, self.guide, self.section = words, guide, str(LAB)
        self.count = {"table": 0, "figure": 0}

    def heading(self, text: str) -> None:
        if not self.guide:
            self.section = appendix(text)[0] if appendix(text) else text.split()[0]
            self.count = dict.fromkeys(self.count, 0)

    def caption(self, kind: str, text: str) -> str:
        self.count[kind] += 1
        return f"{self.words[kind]} {self.section}.{self.count[kind]} {'-' if self.guide else '–'} {text}"


def appendix(heading: str) -> tuple[str, str] | None:
    """"Додаток А. Title" -> ("А", "Title")."""
    m = re.match(r"Додаток (\S)\. (.*)", heading)
    return (m.group(1), m.group(2)) if m else None


def wrap_code(text: str, limit: int) -> str:
    """Break long lines at a space and indent the continuation, so that no code is cut off."""
    out = []
    for line in text.splitlines():
        indent = " " * (len(line) - len(line.lstrip()) + 4)
        while len(line) > limit:
            cut = line.rfind(" ", len(indent), limit + 1)
            cut = cut if cut > len(indent) else limit
            out.append(line[:cut].rstrip())
            line = indent + line[cut:].lstrip()
        out.append(line)
    return "\n".join(out)


def title_page(md: str) -> list[str]:
    m = re.search(r"<!-- title-page\n(.*?)-->", md, re.S)
    return m.group(1).strip().splitlines() if m else []


def parse(md: str):
    """Yield (kind, payload) blocks."""
    md = re.sub(r"<!--.*?-->\n?", "", md, flags=re.S)
    lines = md.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            body = []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(lines[i])
                i += 1
            yield "code", "\n".join(body)
        elif line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                cells = [c.strip() for c in lines[i].strip().strip("|").split("|")]
                if not all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                    rows.append(cells)
                i += 1
            i -= 1
            yield "table", rows
        elif m := re.match(r"!\[(.*?)\]\((.*?)\)(?:\{(landscape|h=[\d.]+)\})?", line):
            yield "image", (m.group(1), m.group(2), m.group(3) or "")
        elif m := re.match(r"(?:Таблиця|Table): (.*)", line):
            yield "tcaption", m.group(1)
        elif m := re.match(r"(#{1,3}) (.*)", line):
            yield f"h{len(m.group(1))}", m.group(2)
        elif line.startswith("> "):
            yield "quote", line[2:]
        elif re.match(r"(\*|\d+\.) ", line):
            yield "item", line
        elif line.strip():
            yield "para", line
        i += 1


def build_txt(md: str, words: dict[str, str], guide: bool) -> str:
    out: list[str] = []
    for line in title_page(md):
        if line.startswith("|"):
            out.append("")
        else:
            out.append(line[1:].rjust(78) if line.startswith(">") else line.center(78).rstrip())
    out += ["", "", words["toc"], ""]
    blocks = list(parse(md))
    for kind, payload in blocks:
        if kind in ("h1", "h2", "h3") and in_contents(payload):
            text = plain(payload).upper() if kind == "h1" and guide else plain(payload)
            out.append("  " * (int(kind[1]) - 1) + text)
    out.append("")
    numbers = Numbering(words, guide)
    for kind, payload in blocks:
        if kind == "h1":
            numbers.heading(payload)
            out += ["", "", plain(payload).upper(), "=" * min(len(payload), 78), ""]
        elif kind == "h2":
            out += ["", plain(payload), "-" * min(len(payload), 78)]
        elif kind == "h3":
            out += ["", plain(payload)]
        elif kind == "code":
            out += [""] + ["    " + l for l in clean(payload).splitlines()] + [""]
        elif kind == "tcaption":
            out += ["", numbers.caption("table", plain(payload))]
        elif kind == "table":
            widths = [max(len(plain(r[c])) if c < len(r) else 0 for r in payload) for c in range(len(payload[0]))]
            for n, row in enumerate(payload):
                out.append("  " + " | ".join(plain(c).ljust(widths[k]) for k, c in enumerate(row)))
                if n == 0:
                    out.append("  " + "-+-".join("-" * w for w in widths))
            out.append("")
        elif kind == "image":
            out += ["", f"[{numbers.caption('figure', payload[0])}; {words['file']} docs/lab5/{payload[1]}]", ""]
        elif kind in ("quote", "item"):
            out.append("  " + plain(payload))
        else:
            out.append(plain(payload))
    return "\n".join(out).strip() + "\n"


def in_contents(heading: str) -> bool:
    """The contents list an appendix as one line, without its subsections (as in reports No. 2-4)."""
    return not re.match(r"[А-Я]\.\d", heading)


def column_widths(rows: list[list[str]], width: float) -> list[float]:
    """Share the page width by content; no column is narrower than its longest unbreakable word."""
    count = len(rows[0])
    cells = [[plain(row[c]) if c < len(row) else "" for row in rows] for c in range(count)]
    minimum = [max(pdfmetrics.stringWidth(w, "Mono" if "_" in w or "/" in w else "Body-Bold", 11)
                   for cell in column for w in (cell.split() or [""])) + 14 for column in cells]
    if sum(minimum) >= width:
        return [m * width / sum(minimum) for m in minimum]
    weight = [max(sum(map(len, column)) / len(column), 1) ** 0.8 for column in cells]
    rest = width - sum(minimum)
    return [m + rest * w / sum(weight) for m, w in zip(minimum, weight)]


class ReportDoc(BaseDocTemplate):
    """Portrait pages plus a landscape template for wide figures; headings feed the contents."""

    def afterFlowable(self, flowable):
        level = getattr(flowable, "toc_level", None)
        if level is not None:
            text = flowable.toc_text or flowable.getPlainText()
            key = f"h{id(flowable)}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)
            if in_contents(text):
                self.notify("TOCEntry", (level, text, self.page, key))


def link_text(md: str) -> str:
    """[text](target) -> text and <url> -> url: relative links do not work outside the repository."""
    md = re.sub(r"(?<!!)\[([^\]\n]+)\]\([^)\n]+\)", r"\1", md)
    return re.sub(r"<(https?://[^>\n]+)>", r"\1", md)


def no_break(text: str) -> str:
    """Keep "рисунку 2.1" together and do not start a line with a dash."""
    text = re.sub(r"\b((?:рисун|таблиц|додат|рядк|розділ)\w*|№) (?=[\dА-В])", "\\1\u00a0", text)
    return text.replace(" – ", "\u00a0– ")


def link_urls(markup: str) -> str:
    """Active links in the report look as in the previous reports."""
    return re.sub(r"https?://[^\s<]+", lambda m: f'<link href="{m.group(0)}" color="#1155CC"><u>{m.group(0)}</u></link>'
                  if "localhost" not in m.group(0) else m.group(0), markup)


def build_pdf(md: str, target: Path, font_dir: Path, guide: bool = False) -> None:
    words = WORDS[target.stem]
    pdfmetrics.registerFont(TTFont("Body", str(font_dir / "times.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Bold", str(font_dir / "timesbd.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Italic", str(font_dir / "timesi.ttf")))
    pdfmetrics.registerFont(TTFont("Body-BoldItalic", str(font_dir / "timesbi.ttf")))
    pdfmetrics.registerFont(TTFont("Mono", str(font_dir / "consola.ttf")))
    pdfmetrics.registerFont(TTFont("Mono-Bold", str(font_dir / "consolab.ttf")))
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic",
                                  boldItalic="Body-BoldItalic")

    base = ParagraphStyle("base", fontName="Body", fontSize=14, leading=21, alignment=TA_JUSTIFY,
                          firstLineIndent=1.25 * cm, spaceAfter=0)
    styles = {
        "h1": ParagraphStyle("h1", parent=base, fontName="Body-Bold", alignment=TA_CENTER, firstLineIndent=0, spaceBefore=18,
                             spaceAfter=10, keepWithNext=1),
        "h2": ParagraphStyle("h2", parent=base, fontName="Body-Bold", alignment=0, spaceBefore=12, spaceAfter=8,
                             keepWithNext=1),
        "h3": ParagraphStyle("h3", parent=base, fontName="Body-Bold", alignment=0, spaceBefore=8, spaceAfter=4,
                             keepWithNext=1),
        "item": ParagraphStyle("item", parent=base, firstLineIndent=0, leftIndent=1.25 * cm + 12,
                               bulletIndent=1.25 * cm),
        "ref": ParagraphStyle("ref", parent=base, firstLineIndent=0, leftIndent=1.25 * cm + 18,
                              bulletIndent=1.25 * cm, alignment=0),
        "quote": ParagraphStyle("quote", parent=base, firstLineIndent=0, leftIndent=12, fontName="Body-Italic"),
        "cell": ParagraphStyle("cell", parent=base, fontSize=12, leading=14, firstLineIndent=0, alignment=0),
        "cellh": ParagraphStyle("cellh", parent=base, fontName="Body-Bold", fontSize=12, leading=14,
                                firstLineIndent=0, alignment=TA_CENTER),
        "code": ParagraphStyle("code", fontName="Mono", fontSize=8, leading=10, leftIndent=0.3 * cm,
                               spaceBefore=4, spaceAfter=8, backColor=colors.HexColor("#F4F4F4"), borderPadding=4),
        "caption": ParagraphStyle("caption", parent=base, firstLineIndent=0, alignment=TA_CENTER, spaceBefore=6,
                                  spaceAfter=10),
        "tcaption": ParagraphStyle("tcaption", parent=base, firstLineIndent=0, alignment=0, spaceBefore=8,
                                   spaceAfter=4, keepWithNext=1),
        "title": ParagraphStyle("title", parent=base, firstLineIndent=0, alignment=TA_CENTER),
        "title_b": ParagraphStyle("title_b", parent=base, firstLineIndent=0, alignment=TA_CENTER,
                                  fontName="Body-Bold", spaceAfter=14),
        "title_r": ParagraphStyle("title_r", parent=base, firstLineIndent=0, alignment=TA_RIGHT),
        "toc_title": ParagraphStyle("toc_title", parent=base, fontName="Body-Bold", alignment=TA_CENTER,
                                    firstLineIndent=0, spaceAfter=12),
    }
    if guide:  # a manual is read on screen and next to the keyboard: denser text, no first-line indent
        for name, style in styles.items():
            if name.startswith("title") or name in ("code", "toc_title"):
                continue
            cell = name.startswith("cell")
            style.fontSize, style.leading = (9.5, 11.5) if cell else (12, 15)
            style.firstLineIndent, style.alignment = 0, style.alignment if name in ("h1", "cellh", "caption") else 0
            if name in ("item", "ref"):
                style.leftIndent, style.bulletIndent, style.spaceAfter = 18, 0, 3
        styles["h1"].fontSize = 15
        styles["quote"].borderColor, styles["quote"].borderWidth = colors.HexColor("#B45309"), 0.8
        styles["quote"].borderPadding, styles["quote"].spaceBefore, styles["quote"].spaceAfter = 5, 10, 12
        styles["code"].fontSize, styles["code"].leading = 8.5, 11
        base.fontSize, base.leading, base.firstLineIndent, base.alignment, base.spaceAfter = 12, 15, 0, 0, 5
    else:  # measured in the submitted reports No. 2-4
        base.leading, base.firstLineIndent = LINE, INDENT
        base.allowWidows = base.allowOrphans = 0  # no single line of a paragraph at a page edge
        for name, style in styles.items():
            if name not in ("cell", "cellh", "code"):
                style.leading = LINE
        for name in ("h1", "toc_title", "cellh"):
            styles[name].fontName = "Body"
        styles["cellh"].alignment = 0
        for name in ("h1", "h2", "h3", "caption", "tcaption"):
            styles[name].spaceBefore = styles[name].spaceAfter = LINE
        for name in ("h2", "h3", "tcaption", "ref"):
            styles[name].firstLineIndent = INDENT
        styles["h1"].spaceBefore = 0
        styles["caption"].spaceBefore, styles["tcaption"].spaceAfter = 6, 6
        styles["ref"].leftIndent, styles["ref"].alignment = 0, TA_JUSTIFY
        styles["title_b"].spaceAfter = 12.7
        styles["toc_title"].spaceAfter = 12
        styles["code"] = ParagraphStyle("code", fontName="Mono-Bold", fontSize=9, leading=11, leftIndent=INDENT,
                                        spaceBefore=12, spaceAfter=16)
    left, right, top, bottom = (2 * cm, 1.5 * cm, 2 * cm, 2 * cm) if guide else (2.5 * cm, 1 * cm, 2.14 * cm, 2 * cm)
    width = A4[0] - left - right
    height = A4[1] - top - bottom
    lw, lh = landscape(A4)
    l_width, l_height = lw - 4 * cm, lh - 3.5 * cm

    story: list = []
    # Title page: ministry, university, department, topic, author, reviewer, city and year.
    for line in title_page(md):
        if line.startswith("|"):
            story.append(Spacer(1, float(line[1:] or 2.2) * cm))
        elif line.startswith(">"):
            story.append(Paragraph(escape(line[1:]), styles["title_r"]))
        elif line.isupper():
            story.append(Paragraph(escape(line), styles["title_b"]))
        else:
            story.append(Paragraph(escape(line), styles["title"]))
    story.append(PageBreak())

    toc = TableOfContents(dotsMinLevel=0)
    step = (0.6 if guide else 0.63) * cm
    toc.levelStyles = [
        ParagraphStyle("toc0", parent=base, leading=17 if guide else 19.1, firstLineIndent=0, leftIndent=0, alignment=0),
        ParagraphStyle("toc1", parent=base, leading=17 if guide else 19.1, firstLineIndent=0, leftIndent=step, alignment=0),
        ParagraphStyle("toc2", parent=base, leading=17 if guide else 19.1, firstLineIndent=0, leftIndent=2 * step, alignment=0),
    ]
    if not guide:
        toc.tableStyle = TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                                     ("RIGHTPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0),
                                     ("BOTTOMPADDING", (0, 0), (-1, -1), 0)])
    story += [Paragraph(words["toc"], styles["toc_title"]), toc]

    numbers = Numbering(words, guide)
    # In the report file names stay in the text typeface, as in the previous reports.
    markup = inline_markup if guide else lambda text: inline_markup(no_break(re.sub(r"`([^`]+)`", r"\1", text)))
    blocks = list(parse(md))
    pending_tcaption: Paragraph | None = None
    back_to_portrait: list = []
    for index, (kind, payload) in enumerate(blocks):
        following = blocks[index + 1][0] if index + 1 < len(blocks) else ""
        if kind in ("h1", "h2", "h3"):
            text = inline_markup(payload.upper() if kind == "h1" else payload)
            style = styles[kind]
            if kind == "h1":
                numbers.heading(payload)
                if not guide and appendix(payload):
                    letter, title = appendix(payload)
                    text = f"ДОДАТОК {letter}<br/>{inline_markup(title)}"
                if story[-2:] == back_to_portrait and back_to_portrait:
                    pass  # the landscape page has already been closed with a page break
                else:
                    story.append(PageBreak())
            if not guide and following in ("h2", "h3"):  # no empty line between adjacent headings
                style = ParagraphStyle(kind + "t", parent=style, spaceAfter=0)
            if not guide and index and blocks[index - 1][0] in ("h1", "h2"):
                style = ParagraphStyle(kind + "f", parent=style, spaceBefore=0)
            para = Paragraph(text, style)
            para.toc_level, para.toc_text = int(kind[1]) - 1, "" if guide else plain(payload)
            story.append(para)
        elif kind == "para":
            style = base
            if not guide and following == "code":  # the introduction stays with its code
                style = ParagraphStyle("lead", parent=base, keepWithNext=1,
                                       alignment=0 if len(payload) < 160 else TA_JUSTIFY)
            text = markup(payload)
            if not guide:
                text = link_urls(text)
            story.append(Paragraph(text, style))
        elif kind == "item":
            text = re.sub(r"^(\*|\d+\.) ", "", payload)
            bullet = "–" if payload.startswith("*") else payload.split(" ", 1)[0]
            style = styles["ref"] if "URL:" in text else styles["item"]  # justified URLs leave wide gaps
            if guide or style is styles["item"]:
                story.append(Paragraph(markup(text), style, bulletText=bullet))
            else:
                story.append(Paragraph(f"{bullet} &nbsp;&nbsp;{link_urls(markup(text))}", style))
        elif kind == "quote":
            story.append(Paragraph(inline_markup(payload), styles["quote"]))
        elif kind == "code":
            if guide:
                code = Preformatted(clean(payload), styles["code"], maxLineLength=100, newLineChars="    ")
            else:
                limit = int((width - INDENT) / pdfmetrics.stringWidth("0", "Mono-Bold", styles["code"].fontSize))
                code = Preformatted(wrap_code(clean(payload), limit), styles["code"])
            story.append(code)
        elif kind == "tcaption":
            pending_tcaption = Paragraph(numbers.caption("table", markup(payload)), styles["tcaption"])
        elif kind == "table":
            head = [Paragraph(markup(c), styles["cellh"]) for c in payload[0]]
            data = [head] + [[Paragraph(markup(c), styles["cell"]) for c in row] for row in payload[1:]]
            t = Table(data, colWidths=column_widths(payload, width), repeatRows=1)
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            if pending_tcaption is not None:
                story.append(pending_tcaption)
                pending_tcaption = None
            story += [t, Spacer(1, 8 if guide else LINE)]
        elif kind == "image":
            caption, rel, option = payload
            path = DOC_DIR / rel
            iw, ih = ImageReader(str(path)).getSize()
            cap = Paragraph(numbers.caption("figure", escape(caption)), styles["caption"])
            if option == "landscape":
                scale = min(l_width / iw, (l_height - 1.5 * cm) / ih)
                block = KeepTogether([Image(str(path), iw * scale, ih * scale), cap])
                if back_to_portrait and story[-2:] == back_to_portrait:
                    # Consecutive landscape figures: stay on landscape pages (shared page if both fit)
                    # instead of inserting an empty portrait page between them.
                    del story[-2:]
                    story.append(block)
                else:
                    story += [NextPageTemplate("landscape"), PageBreak(), block]
                back_to_portrait = [NextPageTemplate("portrait"), PageBreak()]
                story += back_to_portrait
            else:
                scale = min(width / iw, (float(option[2:]) if option else 12 if guide else 16.5) * cm / ih)
                gap: list[Flowable] = [] if guide else [Spacer(1, LINE / 2)]
                story.append(KeepTogether([*gap, Image(str(path), iw * scale, ih * scale), cap]))

    def page_number(canvas, doc):
        if doc.page > 1:  # no number on the title page
            canvas.setFont("Body", 14)
            w, h = canvas._pagesize
            x, y = (1.5 * cm, 1.2 * cm) if guide else (right, 1.73 * cm)
            canvas.drawRightString(w - x, h - y, str(doc.page))

    doc = ReportDoc(str(target), pagesize=A4, leftMargin=left, rightMargin=right, topMargin=top,
                    bottomMargin=bottom, title=TITLES[target.stem],
                    author=words["author"])
    pad = {} if guide else dict(leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([
        PageTemplate("portrait", [Frame(left, bottom, width, height, id="p", **pad)], pagesize=A4, onPage=page_number),
        PageTemplate("landscape", [Frame(2 * cm, 1.5 * cm, l_width, l_height, id="l")],
                     pagesize=landscape(A4), onPage=page_number),
    ])
    doc.multiBuild(story)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--font-dir", default="C:/Windows/Fonts")
    parser.add_argument("--doc", choices=sorted(TITLES), default="REPORT", help="document to build")
    args = parser.parse_args()
    guide = args.doc != "REPORT"
    md = (DOC_DIR / f"{args.doc}.md").read_text(encoding="utf-8")
    if guide:
        md = link_text(md)
    (DOC_DIR / f"{args.doc}.txt").write_text(build_txt(md, WORDS[args.doc], guide), encoding="utf-8", newline="\n")
    build_pdf(md, DOC_DIR / f"{args.doc}.pdf", Path(args.font_dir), guide)
    print(f"{args.doc}.txt and {args.doc}.pdf written to", DOC_DIR)


if __name__ == "__main__":
    main()
