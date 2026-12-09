"""Build a single self-contained HTML preview of synthetic_data_blog.md.

Every image, interactive figure, and the header banner is embedded in the
file itself (base64 data URIs and iframe srcdoc), so the one HTML file can be
emailed or shared on its own and opens in Chrome with no companion folder.
"""

from __future__ import annotations

import base64
import html
import json
import mimetypes
import re
from pathlib import Path

import mistune

ROOT = Path(__file__).parent
MD_PATH = ROOT / "synthetic_data_blog.md"
MANIFEST_PATH = ROOT / "output" / "asset-manifest.json"
OUT_HTML = ROOT / "preview.html"

# Old markdown images replaced by blog-figures artifacts (not shown in preview)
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

IMG_SRC_RE = re.compile(r'<img src="(?P<src>[^"]+)"')

IFRAME_HEIGHTS = {
    "dial-tradeoff": 520,
    "method-selection": 560,
}


def data_uri(path: Path) -> str:
    """Return the file as a base64 data URI so it needs no companion file."""
    mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def srcdoc_attr(path: Path) -> str:
    """Escape a whole HTML document for use as an iframe srcdoc attribute."""
    return html.escape(path.read_text(encoding="utf-8"), quote=True)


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


def render_artifact_html(art: dict) -> str:
    art_id = art["id"]
    fig_num = art.get("figure", "")
    caption = art.get("caption", "")
    alt = html.escape(art.get("alt", ""), quote=True)
    assets = art.get("assets", {})

    if "component" in assets and art_id in IFRAME_HEIGHTS:
        path = ROOT / "output" / assets["component"]["path"]
        h = IFRAME_HEIGHTS[art_id]
        body = (
            f'<iframe srcdoc="{srcdoc_attr(path)}" title="Figure {fig_num}: {art_id}" '
            f'style="width:100%;height:{h}px;border:1px solid #e5e5e5;border-radius:12px;background:#fff;"></iframe>'
        )
    elif "still" in assets:
        path = ROOT / "output" / assets["still"]["path"]
        body = f'<img src="{data_uri(path)}" alt="{alt}" />'
    else:
        body = f"<p><em>Artifact {art_id} has no rendered asset.</em></p>"

    return (
        f'<figure class="bf-figure" id="fig-{art_id}">'
        f"{body}"
        f"<figcaption><strong>Figure {fig_num}.</strong> {caption}</figcaption>"
        f"</figure>"
    )


def inline_markdown_images(body_html: str) -> str:
    """Embed remaining markdown images (author's original figures) as data URIs."""

    def _sub(match: re.Match) -> str:
        src = match.group("src")
        if src.startswith(("data:", "http://", "https://")):
            return match.group(0)
        path = (MD_PATH.parent / src).resolve()
        if not path.exists():
            raise FileNotFoundError(f"Image referenced by the manuscript is missing: {src}")
        return f'<img src="{data_uri(path)}"'

    return IMG_SRC_RE.sub(_sub, body_html)


def main() -> None:
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    artifacts = {a["id"]: a for a in manifest.get("artifacts", [])}
    pub = manifest.get("publication", {})

    md_text = strip_replaced_images(MD_PATH.read_text(encoding="utf-8"))

    placeholders: dict[str, str] = {}

    def _sub(match: re.Match) -> str:
        art_id = match.group("id")
        if art_id not in artifacts:
            return ""
        token = f"BFARTIFACTPLACEHOLDER{len(placeholders)}END"
        placeholders[token] = render_artifact_html(artifacts[art_id])
        return f"\n\n{token}\n\n"

    md_with_tokens = MARKER_RE.sub(_sub, md_text)

    md = mistune.create_markdown(plugins=["table", "strikethrough", "task_lists"])
    body_html = md(md_with_tokens)

    for token, snippet in placeholders.items():
        body_html = body_html.replace(f"<p>{token}</p>", snippet).replace(token, snippet)

    body_html = inline_markdown_images(body_html)

    header_html = ""
    hdr = manifest.get("header", {}).get("assets", {}).get("html")
    if hdr:
        header_html = (
            '<div class="bf-header-wrap">'
            f'<iframe srcdoc="{srcdoc_attr(ROOT / "output" / hdr["path"])}" '
            'title="Generative header banner" class="bf-header-frame"></iframe>'
            "</div>"
        )

    title = pub.get("title", "Blog Preview")
    category = pub.get("category", "")
    date = pub.get("date", "")

    page = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <style>
    :root {{
      --ink: #222222;
      --muted: #5a5a5a;
      --rule: #e2e2e2;
      --surface: #f7f7f8;
      --pink: #EB088A;
      --blue: #313CFF;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      color: var(--ink);
      background: #ffffff;
      line-height: 1.68;
      font-size: 17px;
    }}
    .bf-header-wrap {{
      width: 100%;
      max-width: 1120px;
      margin: 24px auto 0;
      padding: 0 20px;
    }}
    .bf-header-frame {{
      width: 100%;
      aspect-ratio: 2000 / 857;
      border: none;
      border-radius: 16px;
      display: block;
      box-shadow: 0 8px 30px rgba(0, 0, 0, 0.08);
    }}
    .meta-bar {{
      max-width: 820px;
      margin: 24px auto 0;
      padding: 0 24px;
      font-size: 13px;
      letter-spacing: 0.04em;
      text-transform: uppercase;
      color: var(--pink);
      font-weight: 700;
    }}
    .meta-bar span {{ color: var(--muted); font-weight: 500; margin-left: 12px; }}
    main {{
      max-width: 820px;
      margin: 8px auto 96px;
      padding: 0 24px;
    }}
    h1 {{ font-size: 2.35rem; line-height: 1.18; margin: 0.3em 0 0.4em; letter-spacing: -0.02em; }}
    h2 {{ font-size: 1.6rem; line-height: 1.25; margin: 2.2em 0 0.7em; padding-top: 0.8em; border-top: 1px solid var(--rule); }}
    h3 {{ font-size: 1.22rem; line-height: 1.35; margin: 1.6em 0 0.5em; }}
    a {{ color: var(--blue); text-decoration: none; }}
    a:hover {{ text-decoration: underline; }}
    blockquote {{
      margin: 1.4em 0;
      padding: 14px 20px;
      border-left: 4px solid var(--pink);
      background: var(--surface);
      border-radius: 0 10px 10px 0;
    }}
    blockquote p:first-child {{ margin-top: 0; }}
    blockquote p:last-child {{ margin-bottom: 0; }}
    table {{
      width: 100%;
      border-collapse: collapse;
      margin: 1.5em 0;
      font-size: 0.94rem;
    }}
    th, td {{
      text-align: left;
      padding: 10px 12px;
      border-bottom: 1px solid var(--rule);
      vertical-align: top;
    }}
    th {{ background: var(--surface); font-weight: 700; }}
    hr {{ border: none; border-top: 1px solid var(--rule); margin: 2.5em 0; }}
    img {{ max-width: 100%; height: auto; border-radius: 10px; display: block; margin: 0 auto; }}
    .bf-figure {{
      margin: 2em -48px;
      padding: 18px;
      background: #ffffff;
      border: 1px solid var(--rule);
      border-radius: 14px;
      box-shadow: 0 4px 18px rgba(0, 0, 0, 0.04);
    }}
    .bf-figure iframe {{ display: block; }}
    .bf-figure figcaption {{
      margin-top: 12px;
      font-size: 0.92rem;
      color: var(--muted);
      line-height: 1.45;
    }}
    .bf-figure figcaption strong {{ color: var(--ink); }}
    @media (max-width: 960px) {{
      .bf-figure {{ margin: 1.6em 0; }}
    }}
  </style>
</head>
<body>
  {header_html}
  <div class="meta-bar">{html.escape(category)} <span>{html.escape(date)}</span></div>
  <main>
    {body_html}
  </main>
</body>
</html>
"""
    OUT_HTML.write_text(page, encoding="utf-8")
    size_mb = OUT_HTML.stat().st_size / 1_000_000
    print(f"Wrote {OUT_HTML} ({size_mb:.2f} MB, self-contained)")


if __name__ == "__main__":
    main()
