from pathlib import Path

import pytest

from pickui.registry import (
    ChoiceSlot,
    NoulSlot,
    Registry,
    RegistryError,
    ScoreSlot,
    load_registry,
    load_registry_file,
)

FIXTURES = Path(__file__).parent / "fixtures"
MINI = (FIXTURES / "mini.toml").read_text()


def test_loads_all_four_slot_kinds():
    reg = load_registry(MINI)
    assert isinstance(reg, Registry)
    assert [s.slot_id for s in reg.choices] == ["hero"]
    assert [s.slot_id for s in reg.nouls] == ["financing"]
    assert [s.slot_id for s in reg.scores] == ["urgency"]
    assert [s.slot_id for s in reg.orders] == ["specs"]


def test_choice_slot_fields():
    slot = load_registry(MINI).choices[0]
    assert slot == ChoiceSlot(
        slot_id="hero",
        component="Hero",
        default="big_image",
        question="Which hero layout best fits this shopper?",
        criteria={
            "big_image": "Shopper browses visually and cares about look and brand",
            "spec_table": "Shopper compares numbers and specifications before buying",
        },
    )


def test_noul_and_score_slot_fields():
    reg = load_registry(MINI)
    assert reg.nouls[0] == NoulSlot(
        slot_id="financing",
        default=False,
        question="Should a monthly financing option be shown to this shopper?",
        criteria={
            "true": "Shopper is price sensitive and buying something expensive",
            "false": "Shopper pays outright or the item is inexpensive",
        },
    )
    assert reg.scores[0] == ScoreSlot(
        slot_id="urgency",
        default="none",
        question="How strongly should limited stock be signalled to this shopper?",
        levels=("none", "soft", "urgent"),
    )


def test_load_registry_file(tmp_path):
    path = tmp_path / "r.toml"
    path.write_text(MINI)
    assert load_registry_file(path).choices[0].slot_id == "hero"


def _mini_without(section: str) -> str:
    """Return MINI with one key line removed, to build invalid fixtures."""
    return "\n".join(line for line in MINI.splitlines() if not line.startswith(section))


def test_rejects_choice_with_unknown_component():
    bad = MINI.replace('component = "Hero"', 'component = "Nope"')
    with pytest.raises(RegistryError, match="unknown component 'Nope'"):
        load_registry(bad)


def test_rejects_criteria_not_matching_variant_enum():
    bad = MINI.replace('values = ["big_image", "spec_table"]', 'values = ["big_image"]')
    with pytest.raises(RegistryError, match="criteria .* do not match"):
        load_registry(bad)


def test_rejects_missing_default():
    bad = _mini_without('default   = "big_image"')
    with pytest.raises(RegistryError, match="slot 'hero' must declare a default"):
        load_registry(bad)


def test_rejects_default_not_among_variants():
    bad = MINI.replace('default   = "big_image"', 'default   = "nonexistent"')
    with pytest.raises(RegistryError, match="default 'nonexistent'"):
        load_registry(bad)


def test_rejects_score_default_not_a_level():
    bad = MINI.replace('default  = "none"', 'default  = "extreme"')
    with pytest.raises(RegistryError, match="default 'extreme'"):
        load_registry(bad)


def test_rejects_slot_literally_named_order():
    bad = MINI + '\n[slots.order]\nkind = "noul"\ndefault = false\nquestion = "x"\n'
    with pytest.raises(RegistryError, match="reserved"):
        load_registry(bad)


def test_rejects_unknown_slot_kind():
    bad = MINI.replace('kind     = "noul"', 'kind     = "vibes"')
    with pytest.raises(RegistryError, match="unknown slot kind 'vibes'"):
        load_registry(bad)
