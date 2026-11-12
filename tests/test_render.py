from pathlib import Path

from pickui import assembler
from pickui.assembler import assemble
from pickui.jev import AnswerMap
from pickui.product import PRODUCT
from pickui.registry import load_registry_file
from pickui.render import FRAGMENTS_DIR, render_page

REG = load_registry_file(Path(__file__).parents[1] / "registry" / "product.toml")
EMPTY = AnswerMap(choices={}, nouls={}, scores={}, orders={})


def test_registry_order_slots_match_the_assembler_panel_constant():
    registry_panels = {slot.slot_id for slot in REG.orders}
    assembler_panels = set(assembler.ORDERED_PANELS)
    assert registry_panels == assembler_panels, (
        "registry/product.toml's [slots.order.*] slots "
        f"{sorted(registry_panels)} have drifted from assembler.ORDERED_PANELS "
        f"{sorted(assembler_panels)}. These two lists are not linked by code: "
        "update assembler.ORDERED_PANELS (and SINGLE_VERSION_PANELS if the panel "
        "has no variant choice) to match the registry, or vice versa."
    )


def test_every_declared_variant_has_a_fragment_file():
    missing = []
    for slot in REG.choices:
        if slot.slot_id in assembler.ATTRIBUTE_SLOTS:
            continue
        for variant in slot.criteria:
            if not (FRAGMENTS_DIR / slot.slot_id / f"{variant}.html").exists():
                missing.append(f"{slot.slot_id}/{variant}")
    for slot in REG.scores:
        for level in slot.levels:
            if not (FRAGMENTS_DIR / slot.slot_id / f"{level}.html").exists():
                missing.append(f"{slot.slot_id}/{level}")
    for name in ["financing", "specs", "shipping_returns", "related_items"]:
        if not (FRAGMENTS_DIR / name / "default.html").exists():
            missing.append(f"{name}/default")
    assert missing == []


def test_attribute_slots_have_no_fragment_directory():
    """The exclusion above must not be able to hide a genuinely missing fragment.

    An attribute slot becomes a data- attribute on the wrapper and is realised in
    CSS. If someone later gives one a fragment directory, the slot has changed
    kind and the exclusion is no longer correct.
    """
    for slot_id in assembler.ATTRIBUTE_SLOTS:
        assert not (FRAGMENTS_DIR / slot_id).exists(), (
            f"{slot_id} is listed in assembler.ATTRIBUTE_SLOTS, so it renders as an "
            f"attribute, but fragments/{slot_id}/ exists. One of the two is wrong."
        )


def test_layout_choice_becomes_a_data_attribute_on_the_wrapper():
    page = assemble(EMPTY, REG)
    html = render_page(page, PRODUCT)
    assert f'data-layout="{page.layout.variant}"' in html
    assert 'class="pdp"' in html


def test_page_has_a_media_rail_and_a_detail_column():
    html = render_page(assemble(EMPTY, REG), PRODUCT)
    assert 'class="pdp-media"' in html
    assert 'class="pdp-detail"' in html


def test_every_ordered_panel_renders_inside_the_detail_column():
    """A layout change must never scatter the ordered panels across containers.

    Their order is the model's decision and is expressed as DOM order within one
    container; if some landed in the media rail the ordering would be meaningless.
    """
    page = assemble(EMPTY, REG)
    html = render_page(page, PRODUCT)
    detail_start = html.index('<div class="pdp-detail">')
    for block in page.panels:
        assert html.index(f'data-slot="{block.slot_id}"') > detail_start


def test_renders_the_default_page_without_any_answers():
    html = render_page(assemble(EMPTY, REG), PRODUCT)
    assert PRODUCT["name"] in html
    assert "<section" in html


def test_rendered_page_contains_every_assembled_block():
    page = assemble(EMPTY, REG)
    html = render_page(page, PRODUCT)
    for block in (page.hero, page.cta, *page.panels):
        assert f'data-slot="{block.slot_id}"' in html


def test_panel_order_in_html_matches_panel_order_in_the_page():
    page = assemble(EMPTY, REG)
    html = render_page(page, PRODUCT)
    positions = [html.index(f'data-slot="{b.slot_id}"') for b in page.panels]
    assert positions == sorted(positions)


def test_no_em_dashes_in_any_rendered_copy():
    html = render_page(assemble(EMPTY, REG), PRODUCT)
    assert "—" not in html
