"""Build REPORT.txt and REPORT.pdf from REPORT.md (Laboratory work No. 4).

Usage (repository root):  .venv\\Scripts\\python.exe docs/lab4/tools/build_report.py
Requires reportlab (already in requirements.txt). Uses Windows Arial/Consolas fonts
for Cyrillic text; pass --font-dir to use another directory with arial.ttf,
arialbd.ttf and consola.ttf.
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

DOC_DIR = Path(__file__).resolve().parents[1]
SRC = DOC_DIR / "REPORT.md"

# Symbols missing from Arial are replaced in both outputs.
REPLACEMENTS = {"📷": "[Фото]", "☐": "[ ]", "✅": "[OK]", "⏳": "[...]", "→": "->", "−": "-", "·": "*"}


def clean(text: str) -> str:
    for src, dst in REPLACEMENTS.items():
        text = text.replace(src, dst)
    return text


def inline_markup(text: str) -> str:
    """Markdown inline (bold, code) -> reportlab mini-HTML."""
    text = escape(clean(text))
    # Code spans first, hidden behind placeholders so "_" inside them is not italic.
    spans: list[str] = []

    def keep(match: re.Match) -> str:
        spans.append(f'<font face="Mono" size="8.5">{match.group(1)}</font>')
        return f"\x00{len(spans) - 1}\x00"

    text = re.sub(r"`([^`]+)`", keep, text)
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    text = re.sub(r"(?<![\w/])_([^_]+)_(?!\w)", r"<i>\1</i>", text)
    return re.sub(r"\x00(\d+)\x00", lambda m: spans[int(m.group(1))], text)


def plain(text: str) -> str:
    text = clean(text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"`([^`]+)`", r"\1", text)
    return text


def parse(md: str):
    """Yield (kind, payload) blocks."""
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
        elif m := re.match(r"!\[(.*?)\]\((.*?)\)", line):
            yield "image", (m.group(1), m.group(2))
        elif m := re.match(r"(#{1,3}) (.*)", line):
            yield f"h{len(m.group(1))}", m.group(2)
        elif line.startswith("> "):
            yield "quote", line[2:]
        elif re.match(r"(\*|\d+\.) ", line):
            yield "item", line
        elif line.strip():
            yield "para", line
        i += 1


def build_txt(md: str) -> str:
    out: list[str] = []
    for kind, payload in parse(md):
        if kind == "h1":
            title = plain(payload)
            out += ["", title.upper(), "=" * min(len(title), 78), ""]
        elif kind == "h2":
            out += ["", plain(payload), "-" * min(len(payload), 78)]
        elif kind == "h3":
            out += ["", plain(payload)]
        elif kind == "code":
            out += [""] + ["    " + l for l in clean(payload).splitlines()] + [""]
        elif kind == "table":
            widths = [max(len(plain(r[c])) if c < len(r) else 0 for r in payload) for c in range(len(payload[0]))]
            for n, row in enumerate(payload):
                out.append("  " + " | ".join(plain(c).ljust(widths[k]) for k, c in enumerate(row)))
                if n == 0:
                    out.append("  " + "-+-".join("-" * w for w in widths))
            out.append("")
        elif kind == "image":
            out += ["", f"[Рисунок: {payload[0]} — файл docs/lab4/{payload[1]}]", ""]
        elif kind == "quote":
            out.append("  " + plain(payload))
        elif kind == "item":
            out.append("  " + plain(payload))
        else:
            out.append(plain(payload))
    return "\n".join(out).strip() + "\n"


def build_pdf(md: str, target: Path, font_dir: Path) -> None:
    pdfmetrics.registerFont(TTFont("Body", str(font_dir / "arial.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Bold", str(font_dir / "arialbd.ttf")))
    pdfmetrics.registerFont(TTFont("Body-Italic", str(font_dir / "ariali.ttf")))
    pdfmetrics.registerFont(TTFont("Mono", str(font_dir / "consola.ttf")))
    pdfmetrics.registerFontFamily("Body", normal="Body", bold="Body-Bold", italic="Body-Italic", boldItalic="Body-Bold")

    base = ParagraphStyle("base", fontName="Body", fontSize=10.5, leading=14.5, spaceAfter=4)
    styles = {
        "h1": ParagraphStyle("h1", parent=base, fontName="Body-Bold", fontSize=16, leading=20, alignment=TA_CENTER,
                             spaceAfter=10),
        "h2": ParagraphStyle("h2", parent=base, fontName="Body-Bold", fontSize=13, leading=17, spaceBefore=10,
                             spaceAfter=6, textColor=colors.HexColor("#1F3A5F")),
        "h3": ParagraphStyle("h3", parent=base, fontName="Body-Bold", fontSize=11.5, spaceBefore=6),
        "item": ParagraphStyle("item", parent=base, leftIndent=14, bulletIndent=4),
        "quote": ParagraphStyle("quote", parent=base, leftIndent=12, textColor=colors.HexColor("#8A6D1F"),
                                backColor=colors.HexColor("#FFF8E1"), borderPadding=4),
        "cell": ParagraphStyle("cell", parent=base, fontSize=8.5, leading=11, spaceAfter=0),
        "code": ParagraphStyle("code", fontName="Mono", fontSize=7.8, leading=9.6, backColor=colors.HexColor("#F4F6F8"),
                               borderPadding=5, leftIndent=4, spaceBefore=4, spaceAfter=8),
        "caption": ParagraphStyle("caption", parent=base, fontSize=9, alignment=TA_CENTER,
                                  textColor=colors.HexColor("#555555")),
    }
    width = A4[0] - 4 * cm
    story = []
    figure = 0
    for kind, payload in parse(md):
        if kind in ("h1", "h2", "h3"):
            if kind == "h2" and payload.startswith(("6.", "7.")):
                story.append(PageBreak())
            story.append(Paragraph(inline_markup(payload), styles[kind]))
        elif kind == "para":
            story.append(Paragraph(inline_markup(payload), base))
        elif kind == "item":
            text = re.sub(r"^(\*|\d+\.) ", "", payload)
            bullet = "•" if payload.startswith("*") else payload.split(" ", 1)[0]
            story.append(Paragraph(inline_markup(text), styles["item"], bulletText=bullet))
        elif kind == "quote":
            story.append(Paragraph(inline_markup(payload), styles["quote"]))
        elif kind == "code":
            story.append(Preformatted(clean(payload), styles["code"], maxLineLength=110))
        elif kind == "table":
            data = [[Paragraph(inline_markup(c), styles["cell"]) for c in row] for row in payload]
            table = Table(data, colWidths=[width / len(payload[0])] * len(payload[0]), repeatRows=1)
            table.setStyle(TableStyle([
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#9AA5B1")),
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E3EAF3")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            story += [table, Spacer(1, 6)]
        elif kind == "image":
            path = DOC_DIR / payload[1]
            iw, ih = ImageReader(str(path)).getSize()
            max_h = A4[1] - 6 * cm
            scale = min(width / iw, max_h / ih)
            figure += 1
            story += [Image(str(path), iw * scale, ih * scale),
                      Paragraph(f"Рисунок {figure} — {escape(payload[0])}", styles["caption"]), Spacer(1, 6)]

    def footer(canvas, doc):
        canvas.setFont("Body", 8)
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"ЛР №4 «Створення IoT-клієнта» — с. {doc.page}")

    SimpleDocTemplate(str(target), pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=1.8 * cm,
                      bottomMargin=1.8 * cm, title="Звіт ЛР4 — IoT-клієнт ESP32",
                      author="Бардакова С.С.").build(story, onFirstPage=footer, onLaterPages=footer)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--font-dir", default="C:/Windows/Fonts")
    args = parser.parse_args()
    md = SRC.read_text(encoding="utf-8")
    (DOC_DIR / "REPORT.txt").write_text(build_txt(md), encoding="utf-8")
    build_pdf(md, DOC_DIR / "REPORT.pdf", Path(args.font_dir))
    print("REPORT.txt and REPORT.pdf written to", DOC_DIR)


if __name__ == "__main__":
    main()
