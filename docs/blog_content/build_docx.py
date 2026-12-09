"""Build a Word (.docx) version of synthetic_data_blog.md matching preview.html.

Uses the still PNG versions of all blog-figures artifacts (from
output/artifacts/*/still.png and figures/*.png) plus the header poster
(output/header/poster.png) and all remaining manuscript images.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import mistune
from bs4 import BeautifulSoup, NavigableString, Tag
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from PIL import Image

ROOT = Path(__file__).parent
MD_PATH = ROOT / "synthetic_data_blog.md"
MANIFEST_PATH = ROOT / "output" / "asset-manifest.json"
OUT_DOCX = ROOT / "synthetic_data_blog.docx"

# Same replaced images list as build_preview_html.py
REPLACED_OLD_IMAGES = {
    "figures/fig1_loop.png",
    "figures/fig2_dials.png",
    "rare_image_generation/blog_figures/fig6_generation_loop.png",
    "rare_image_generation/blog_figures/fig8_downstream_results.png",
    "qa_alignment_pipeline/images/SLM_finetuning_flowchart.png",
    "figures/fig4_same_loop.png",
}

MARKER_RE = re.compile(
    r"^[ \t]*<!--[ \t]*ARTIFACT:[ \t]*(?P<id>[A-Za-z0-9][A-Za-z0-9_-]*)[ \t]*\n.*?^[ \t]*-->[ \t]*$",
    re.DOTALL | re.MULTILINE,
)

# Palette matching preview.html
INK = RGBColor(0x22, 0x22, 0x22)
MUTED = RGBColor(0x5A, 0x5A, 0x5A)
PINK = RGBColor(0xEB, 0x08, 0x8A)
BLUE = RGBColor(0x31, 0x3C, 0xFF)
PINK_HEX = "EB088A"
RULE_HEX = "E2E2E2"
SURFACE_HEX = "F7F7F8"

CONTENT_WIDTH_IN = 6.3
MAX_IMAGE_HEIGHT_IN = 7.2


def strip_replaced_images(md_text: str) -> str:
    """Drop old image embeds (and their italic caption line) that artifacts replace."""
    out: list[str] = []
    skip_caption = False
    for line in md_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("![") and any(f"({p})" in stripped for p in REPLACED_OLD_IMAGES):
            skip_caption = True
            continue
        if skip_caption:
            if stripped == "":
                continue
            skip_caption = False
            if stripped.startswith("*Figure ") and stripped.endswith("*"):
                continue
        out.append(line)
    return "\n".join(out)


def set_paragraph_shading(paragraph, fill_hex: str) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    pPr.append(shd)


def set_paragraph_border(
    paragraph,
    *,
    left: tuple[str, int] | None = None,
    top: tuple[str, int] | None = None,
    bottom: tuple[str, int] | None = None,
) -> None:
    pPr = paragraph._p.get_or_add_pPr()
    pBdr = OxmlElement("w:pBdr")
    for side, spec in (("left", left), ("top", top), ("bottom", bottom)):
        if spec is None:
            continue
        color_hex, sz = spec
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), str(sz))
        el.set(qn("w:space"), "8")
        el.set(qn("w:color"), color_hex)
        pBdr.append(el)
    pPr.append(pBdr)


def set_cell_shading(cell, fill_hex: str) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_margins(cell, top=100, bottom=100, left=140, right=140) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color_hex: str = RULE_HEX) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{color_hex}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def add_hyperlink(paragraph, url: str, text: str, *, bold: bool = False, italic: bool = False) -> None:
    part = paragraph.part
    r_id = part.relate_to(
        url,
        "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink",
        is_external=True,
    )
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)

    new_run = OxmlElement("w:r")
    rPr = OxmlElement("w:rPr")

    rFonts = OxmlElement("w:rFonts")
    rFonts.set(qn("w:ascii"), "Calibri")
    rFonts.set(qn("w:hAnsi"), "Calibri")
    rPr.append(rFonts)

    color = OxmlElement("w:color")
    color.set(qn("w:val"), "313CFF")
    rPr.append(color)

    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rPr.append(u)

    if bold:
        rPr.append(OxmlElement("w:b"))
    if italic:
        rPr.append(OxmlElement("w:i"))

    new_run.append(rPr)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    new_run.append(t)
    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def add_image_fit(doc: Document, img_path: Path, max_width_in: float = CONTENT_WIDTH_IN) -> None:
    """Insert a centered image scaled to fit within max_width_in and MAX_IMAGE_HEIGHT_IN."""
    with Image.open(img_path) as im:
        w_px, h_px = im.size
    aspect = h_px / w_px if w_px else 1.0
    width_in = max_width_in
    height_in = width_in * aspect
    if height_in > MAX_IMAGE_HEIGHT_IN:
        height_in = MAX_IMAGE_HEIGHT_IN
        width_in = height_in / aspect

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    run = p.add_run()
    run.add_picture(str(img_path), width=Inches(width_in))


def append_inline(
    paragraph,
    node,
    *,
    bold: bool = False,
    italic: bool = False,
    code: bool = False,
    color: RGBColor | None = None,
) -> None:
    """Recursively append inline HTML nodes to a python-docx paragraph."""
    if isinstance(node, NavigableString):
        text = str(node)
        if not text:
            return
        run = paragraph.add_run(text)
        run.bold = bold
        run.italic = italic
        if code:
            run.font.name = "Consolas"
            run.font.size = Pt(9.5)
        if color is not None:
            run.font.color.rgb = color
        return

    if not isinstance(node, Tag):
        return

    name = node.name.lower()
    if name == "br":
        paragraph.add_run().add_break()
    elif name in ("strong", "b"):
        for child in node.children:
            append_inline(paragraph, child, bold=True, italic=italic, code=code, color=color)
    elif name in ("em", "i"):
        for child in node.children:
            append_inline(paragraph, child, bold=bold, italic=True, code=code, color=color)
    elif name == "code":
        for child in node.children:
            append_inline(paragraph, child, bold=bold, italic=italic, code=True, color=color)
    elif name == "a":
        href = node.get("href", "")
        text = node.get_text()
        if href.startswith(("http://", "https://", "mailto:")):
            add_hyperlink(paragraph, href, text, bold=bold, italic=italic)
        else:
            run = paragraph.add_run(text)
            run.bold = bold
            run.italic = italic
            run.font.color.rgb = BLUE
    elif name == "img":
        # Handled at block level when standalone, otherwise ignore inline
        pass
    else:
        for child in node.children:
            append_inline(paragraph, child, bold=bold, italic=italic, code=code, color=color)


def add_figure_artifact(doc: Document, art: dict) -> None:
    assets = art.get("assets", {})
    still = assets.get("still")
    if not still:
        return
    img_path = (ROOT / "output" / still["path"]).resolve()
    if not img_path.exists():
        raise FileNotFoundError(f"Still image missing for artifact {art['id']}: {img_path}")

    add_image_fit(doc, img_path)

    fig_num = art.get("figure", "")
    caption = art.get("caption", "")
    cap_p = doc.add_paragraph()
    cap_p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    cap_p.paragraph_format.space_before = Pt(2)
    cap_p.paragraph_format.space_after = Pt(14)
    cap_p.paragraph_format.left_indent = Inches(0.15)
    cap_p.paragraph_format.right_indent = Inches(0.15)

    r_label = cap_p.add_run(f"Figure {fig_num}. ")
    r_label.bold = True
    r_label.font.size = Pt(9.5)
    r_label.font.color.rgb = INK

    r_text = cap_p.add_run(caption)
    r_text.italic = True
    r_text.font.size = Pt(9.5)
    r_text.font.color.rgb = MUTED


def render_list(doc: Document, list_tag: Tag, ordered: bool, level: int = 0) -> None:
    style_name = "List Number" if ordered else "List Bullet"
    for li in list_tag.find_all("li", recursive=False):
        p = doc.add_paragraph(style=style_name)
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4)
        if level > 0:
            p.paragraph_format.left_indent = Inches(0.35 * (level + 1))

        # Render direct inline children (and <p> inside <li>), deferring nested lists
        nested_lists: list[tuple[Tag, bool]] = []
        for child in li.children:
            if isinstance(child, Tag) and child.name in ("ul", "ol"):
                nested_lists.append((child, child.name == "ol"))
            elif isinstance(child, Tag) and child.name == "p":
                for sub in child.children:
                    append_inline(p, sub)
            else:
                append_inline(p, child)

        for nested_tag, is_ord in nested_lists:
            render_list(doc, nested_tag, ordered=is_ord, level=level + 1)


def render_table(doc: Document, table_tag: Tag) -> None:
    rows = table_tag.find_all("tr")
    if not rows:
        return
    cols = max(len(r.find_all(["th", "td"])) for r in rows)
    tbl = doc.add_table(rows=len(rows), cols=cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl)

    for r_idx, tr in enumerate(rows):
        cells = tr.find_all(["th", "td"])
        is_header = any(c.name == "th" for c in cells)
        for c_idx, td in enumerate(cells):
            cell = tbl.cell(r_idx, c_idx)
            set_cell_margins(cell, top=90, bottom=90, left=120, right=120)
            if is_header:
                set_cell_shading(cell, SURFACE_HEX)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            for child in td.children:
                append_inline(p, child, bold=is_header)
            for run in p.runs:
                run.font.size = Pt(9.5)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(8)


def configure_styles(doc: Document) -> None:
    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11.0)
    section.top_margin = Inches(0.9)
    section.bottom_margin = Inches(0.9)
    section.left_margin = Inches(1.1)
    section.right_margin = Inches(1.1)

    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.font.color.rgb = INK
    normal.paragraph_format.line_spacing = 1.25
    normal.paragraph_format.space_after = Pt(7)


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    artifacts = {a["id"]: a for a in manifest.get("artifacts", [])}
    pub = manifest.get("publication", {})

    md_text = strip_replaced_images(MD_PATH.read_text(encoding="utf-8"))

    token_to_art: dict[str, dict] = {}

    def _sub(match: re.Match) -> str:
        art_id = match.group("id")
        if art_id not in artifacts:
            return ""
        token = f"BFARTIFACTDOCX{len(token_to_art)}END"
        token_to_art[token] = artifacts[art_id]
        return f"\n\n{token}\n\n"

    md_with_tokens = MARKER_RE.sub(_sub, md_text)
    md = mistune.create_markdown(plugins=["table", "strikethrough", "task_lists"])
    body_html = md(md_with_tokens)

    soup = BeautifulSoup(body_html, "html.parser")

    doc = Document()
    configure_styles(doc)

    # Header banner still (poster.png)
    poster = manifest.get("header", {}).get("assets", {}).get("poster")
    if poster:
        poster_path = (ROOT / "output" / poster["path"]).resolve()
        if poster_path.exists():
            add_image_fit(doc, poster_path)

    # Category & date meta bar
    category = pub.get("category", "")
    date = pub.get("date", "")
    if category or date:
        meta_p = doc.add_paragraph()
        meta_p.paragraph_format.space_before = Pt(8)
        meta_p.paragraph_format.space_after = Pt(4)
        if category:
            r_cat = meta_p.add_run(category.upper())
            r_cat.bold = True
            r_cat.font.size = Pt(9.5)
            r_cat.font.color.rgb = PINK
        if date:
            r_date = meta_p.add_run(f"   {date}")
            r_date.font.size = Pt(9.5)
            r_date.font.color.rgb = MUTED

    # Walk top-level HTML elements
    for el in soup.children:
        if isinstance(el, NavigableString):
            continue
        if not isinstance(el, Tag):
            continue

        name = el.name.lower()

        # Check for artifact placeholder token
        if name == "p":
            raw_text = el.get_text().strip()
            if raw_text in token_to_art:
                add_figure_artifact(doc, token_to_art[raw_text])
                continue

            # Standalone markdown image inside <p>
            imgs = el.find_all("img")
            if imgs and not raw_text:
                for img in imgs:
                    src = img.get("src", "")
                    if not src or src.startswith(("http://", "https://", "data:")):
                        continue
                    img_path = (MD_PATH.parent / src).resolve()
                    if not img_path.exists():
                        raise FileNotFoundError(f"Manuscript image missing: {src}")
                    add_image_fit(doc, img_path)
                continue

            # Regular paragraph (style italic figure captions slightly muted)
            p = doc.add_paragraph()
            is_caption = raw_text.startswith("Figure ") and len(el.contents) == 1 and isinstance(el.contents[0], Tag) and el.contents[0].name == "em"
            if is_caption:
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(14)
                p.paragraph_format.left_indent = Inches(0.15)
                p.paragraph_format.right_indent = Inches(0.15)
                for child in el.children:
                    append_inline(p, child, color=MUTED)
                for run in p.runs:
                    run.font.size = Pt(9.5)
            else:
                for child in el.children:
                    append_inline(p, child)

        elif name in ("h1", "h2", "h3", "h4"):
            level = int(name[1])
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            if level == 1:
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(10)
                size = Pt(22)
            elif level == 2:
                p.paragraph_format.space_before = Pt(18)
                p.paragraph_format.space_after = Pt(6)
                set_paragraph_border(p, top=(RULE_HEX, 6))
                size = Pt(15.5)
            elif level == 3:
                p.paragraph_format.space_before = Pt(13)
                p.paragraph_format.space_after = Pt(4)
                size = Pt(12.5)
            else:
                p.paragraph_format.space_before = Pt(10)
                p.paragraph_format.space_after = Pt(3)
                size = Pt(11.5)

            for child in el.children:
                append_inline(p, child, bold=True, color=INK)
            for run in p.runs:
                run.font.size = size

        elif name == "blockquote":
            for child in el.find_all(["p", "ul", "ol"], recursive=False):
                if child.name == "p":
                    p = doc.add_paragraph()
                    p.paragraph_format.left_indent = Inches(0.25)
                    p.paragraph_format.right_indent = Inches(0.15)
                    p.paragraph_format.space_before = Pt(4)
                    p.paragraph_format.space_after = Pt(6)
                    set_paragraph_shading(p, SURFACE_HEX)
                    set_paragraph_border(p, left=(PINK_HEX, 18))
                    for sub in child.children:
                        append_inline(p, sub)
                else:
                    render_list(doc, child, ordered=(child.name == "ol"), level=1)

        elif name in ("ul", "ol"):
            render_list(doc, el, ordered=(name == "ol"))

        elif name == "table":
            render_table(doc, el)

        elif name == "pre":
            code_text = el.get_text()
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.2)
            p.paragraph_format.right_indent = Inches(0.2)
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(8)
            set_paragraph_shading(p, SURFACE_HEX)
            run = p.add_run(code_text.rstrip("\n"))
            run.font.name = "Consolas"
            run.font.size = Pt(9)
            run.font.color.rgb = INK

        elif name == "hr":
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(8)
            p.paragraph_format.space_after = Pt(10)
            set_paragraph_border(p, bottom=(RULE_HEX, 6))

    doc.save(str(OUT_DOCX))
    size_mb = OUT_DOCX.stat().st_size / 1_000_000
    print(f"Wrote {OUT_DOCX} ({size_mb:.2f} MB)")


if __name__ == "__main__":
    main()
