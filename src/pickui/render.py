"""Render a Page into HTML by looking up one fragment file per block.

The mapping is purely positional: a block with slot id S and variant V renders
`fragments/S/V.html`. Adding a variant means adding a file and a criteria line,
nothing else. The exception is the layout slot, which becomes a `data-layout`
attribute on the page wrapper and is realised entirely in CSS.
"""

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import escape

from .assembler import Block, Page

# Resolves to <repo>/app/templates. This assumes the editable install from
# Task 1; a non-editable wheel would need the templates packaged instead.
TEMPLATES_DIR = Path(__file__).parents[2] / "app" / "templates"
FRAGMENTS_DIR = TEMPLATES_DIR / "fragments"

_env = Environment(
    loader=FileSystemLoader(TEMPLATES_DIR),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)


def _render_block(block: Block, product: dict) -> str:
    template = _env.get_template(f"fragments/{block.slot_id}/{block.variant}.html")
    inner = template.render(product=product, block=block)
    if not inner.strip():
        return ""
    gated = ' data-gated="true"' if block.gated else ""
    return (
        f'<div data-slot="{block.slot_id}" data-variant="{block.variant}"{gated}>'
        f"{inner}</div>"
    )


def render_page(page: Page, product: dict) -> str:
    """Compose the product page.

    The page is one wrapper carrying the model's layout choice as an attribute,
    a static header, and two columns: the media rail holding the hero treatment,
    and the detail column holding everything the model ordered. CSS restructures
    the whole thing off `data-layout`, so a layout variant needs no fragment.
    """
    media = _render_block(page.hero, product)
    detail = [
        _render_block(page.urgency, product),
        *[_render_block(block, product) for block in page.panels],
        _render_block(page.cta, product),
    ]
    name = escape(product["name"])
    tagline = escape(product["tagline"])
    layout = escape(page.layout.variant)
    gated = ' data-layout-gated="true"' if page.layout.gated else ""

    return (
        f'<article class="pdp" data-layout="{layout}"{gated}>'
        f'<header class="pdp-head">'
        f'<h1 class="pdp-title">{name}</h1>'
        f'<p class="pdp-tagline">{tagline}</p>'
        f"</header>"
        f'<div class="pdp-cols">'
        f'<div class="pdp-media">{media}</div>'
        f'<div class="pdp-detail">' + "\n".join(part for part in detail if part) + "</div>"
        f"</div></article>"
    )
