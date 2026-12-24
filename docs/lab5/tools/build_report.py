"""Build REPORT.txt and REPORT.pdf from REPORT.md (Laboratory work No. 5), or the user guide.

Usage (repository root):  .venv\\Scripts\\python.exe docs/lab5/tools/build_report.py
                          .venv\\Scripts\\python.exe docs/lab5/tools/build_report.py --doc USER_GUIDE
Requires reportlab (already in requirements.txt). Uses Windows Times New Roman / Consolas fonts
for Cyrillic text (the same typeface as the Lab 3 report); pass --font-dir to use another
directory with times.ttf, timesbd.ttf, timesi.ttf, timesbi.ttf and consola.ttf.

Markdown conventions understood by this script (besides headings, lists, tables, code):
  <!-- title-page ... -->        title page lines; "|" = vertical gap, ">" prefix = right-aligned
  Таблиця: <title>              caption of the next table ("Таблиця 5.N - <title>"); "Table:" in English
  ![caption](path){landscape}   figure placed on its own landscape page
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
LAB = 5  # figure/table numbers: "Рисунок 5.N", as "Рисунок 3.N" in the Lab 3 report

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
        elif m := re.match(r"!\[(.*?)\]\((.*?)\)(\{landscape\})?", line):
            yield "image", (m.group(1), m.group(2), bool(m.group(3)))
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


def build_txt(md: str, words: dict[str, str]) -> str:
    out: list[str] = []
    for line in title_page(md):
        if line == "|":
            out.append("")
        else:
            out.append(line[1:].rjust(78) if line.startswith(">") else line.center(78).rstrip())
    out += ["", "", words["toc"], ""]
    blocks = list(parse(md))
    for kind, payload in blocks:
        if kind in ("h1", "h2", "h3"):
            text = plain(payload).upper() if kind == "h1" else plain(payload)
            out.append("  " * (int(kind[1]) - 1) + text)
    out.append("")
    figure = table = 0
    for kind, payload in blocks:
        if kind == "h1":
            out += ["", "", plain(payload).upper(), "=" * min(len(payload), 78), ""]
        elif kind == "h2":
            out += ["", plain(payload), "-" * min(len(payload), 78)]
        elif kind == "h3":
            out += ["", plain(payload)]
        elif kind == "code":
            out += [""] + ["    " + l for l in clean(payload).splitlines()] + [""]
        elif kind == "tcaption":
            table += 1
            out += ["", f"{words['table']} {LAB}.{table} - {plain(payload)}"]
        elif kind == "table":
            widths = [max(len(plain(r[c])) if c < len(r) else 0 for r in payload) for c in range(len(payload[0]))]
            for n, row in enumerate(payload):
                out.append("  " + " | ".join(plain(c).ljust(widths[k]) for k, c in enumerate(row)))
                if n == 0:
                    out.append("  " + "-+-".join("-" * w for w in widths))
            out.append("")
        elif kind == "image":
            figure += 1
            out += ["", f"[{words['figure']} {LAB}.{figure} - {payload[0]}; {words['file']} docs/lab5/{payload[1]}]", ""]
        elif kind in ("quote", "item"):
            out.append("  " + plain(payload))
        else:
            out.append(plain(payload))
    return "\n".join(out).strip() + "\n"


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
            text = flowable.getPlainText()
            key = f"h{id(flowable)}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(text, key, level=level, closed=level > 0)
            self.notify("TOCEntry", (level, text, self.page, key))


def link_text(md: str) -> str:
    """[text](target) -> text and <url> -> url: relative links do not work outside the repository."""
    md = re.sub(r"(?<!!)\[([^\]\n]+)\]\([^)\n]+\)", r"\1", md)
    return re.sub(r"<(https?://[^>\n]+)>", r"\1", md)


def build_pdf(md: str, target: Path, font_dir: Path, guide: bool = False) -> None:
    words = WORDS[target.stem]
    pdfmetrics.registerFont(TTFont("Body", str(font_dir / "times.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Bold", str(font_dir / "timesbd.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Italic", str(font_dir / "timesi.ttf")))
    pdfmetrics.registerFont(TTFont("Body-BoldItalic", str(font_dir / "timesbi.ttf")))
    pdfmetrics.registerFont(TTFont("Mono", str(font_dir / "consola.ttf")))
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
    left, right, top, bottom = (2 * cm if guide else 3 * cm), 1.5 * cm, 2 * cm, 2 * cm
    width = A4[0] - left - right
    height = A4[1] - top - bottom
    lw, lh = landscape(A4)
    l_width, l_height = lw - 4 * cm, lh - 3.5 * cm

    story: list = []
    # Title page (Lab 3 layout): ministry, university, department, topic, author, reviewer, city and year.
    for line in title_page(md):
        if line == "|":
            story.append(Spacer(1, 2.2 * cm))
        elif line.startswith(">"):
            story.append(Paragraph(escape(line[1:]), styles["title_r"]))
        elif line.isupper():
            story.append(Paragraph(escape(line), styles["title_b"]))
        else:
            story.append(Paragraph(escape(line), styles["title"]))
    story.append(PageBreak())

    toc = TableOfContents(dotsMinLevel=0)
    toc.levelStyles = [
        ParagraphStyle("toc0", parent=base, leading=17, firstLineIndent=0, leftIndent=0, alignment=0),
        ParagraphStyle("toc1", parent=base, leading=17, firstLineIndent=0, leftIndent=0.6 * cm, alignment=0),
        ParagraphStyle("toc2", parent=base, leading=17, firstLineIndent=0, leftIndent=1.2 * cm, alignment=0),
    ]
    story += [Paragraph(words["toc"], styles["toc_title"]), toc]

    figure = table = 0
    pending_tcaption: Paragraph | None = None
    back_to_portrait: list = []
    for kind, payload in parse(md):
        if kind in ("h1", "h2", "h3"):
            text = payload.upper() if kind == "h1" else payload
            para = Paragraph(inline_markup(text), styles[kind])
            para.toc_level = int(kind[1]) - 1
            # Sections follow one another; only the first one and the appendices start a new page.
            if kind == "h1" and (guide or re.match(r"(1|21) ", payload)):
                story.append(PageBreak())
            story.append(para)
        elif kind == "para":
            story.append(Paragraph(inline_markup(payload), base))
        elif kind == "item":
            text = re.sub(r"^(\*|\d+\.) ", "", payload)
            bullet = "–" if payload.startswith("*") else payload.split(" ", 1)[0]
            style = styles["ref"] if "URL:" in text else styles["item"]  # justified URLs leave wide gaps
            story.append(Paragraph(inline_markup(text), style, bulletText=bullet))
        elif kind == "quote":
            story.append(Paragraph(inline_markup(payload), styles["quote"]))
        elif kind == "code":
            story.append(Preformatted(clean(payload), styles["code"], maxLineLength=100 if guide else 104, newLineChars="    "))
        elif kind == "tcaption":
            table += 1
            pending_tcaption = Paragraph(f"{words['table']} {LAB}.{table} - {inline_markup(payload)}", styles["tcaption"])
        elif kind == "table":
            head = [Paragraph(inline_markup(c), styles["cellh"]) for c in payload[0]]
            data = [head] + [[Paragraph(inline_markup(c), styles["cell"]) for c in row] for row in payload[1:]]
            t = Table(data, colWidths=column_widths(payload, width), repeatRows=1)
            t.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.5, colors.black),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            if pending_tcaption is not None:
                story.append(pending_tcaption)
                pending_tcaption = None
            story += [t, Spacer(1, 8)]
        elif kind == "image":
            caption, rel, wide = payload
            path = DOC_DIR / rel
            iw, ih = ImageReader(str(path)).getSize()
            figure += 1
            cap = Paragraph(f"{words['figure']} {LAB}.{figure} - {escape(caption)}", styles["caption"])
            if wide:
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
                scale = min(width / iw, (12 if guide else 16.5) * cm / ih)
                story.append(KeepTogether([Image(str(path), iw * scale, ih * scale), cap]))

    def page_number(canvas, doc):
        if doc.page > 1:  # no number on the title page, as in the Lab 3 report
            canvas.setFont("Body", 14)
            w, h = canvas._pagesize
            canvas.drawRightString(w - 1.5 * cm, h - 1.2 * cm, str(doc.page))

    doc = ReportDoc(str(target), pagesize=A4, leftMargin=left, rightMargin=right, topMargin=top,
                    bottomMargin=bottom, title=TITLES[target.stem],
                    author=words["author"])
    doc.addPageTemplates([
        PageTemplate("portrait", [Frame(left, bottom, width, height, id="p")], pagesize=A4, onPage=page_number),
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
    (DOC_DIR / f"{args.doc}.txt").write_text(build_txt(md, WORDS[args.doc]), encoding="utf-8", newline="\n")
    build_pdf(md, DOC_DIR / f"{args.doc}.pdf", Path(args.font_dir), guide)
    print(f"{args.doc}.txt and {args.doc}.pdf written to", DOC_DIR)


if __name__ == "__main__":
    main()
