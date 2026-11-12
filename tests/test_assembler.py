from pathlib import Path

from pickui.assembler import (
    CHOICE_CONFIDENCE_FLOOR,
    MAX_PANELS,
    Block,
    assemble,
    explain,
)
from pickui.jev import AnswerMap, ChoiceAnswer, NoulAnswer, ScoreAnswer
from pickui.registry import load_registry

MINI = (Path(__file__).parent / "fixtures" / "mini.toml").read_text()
REG = load_registry(MINI)
LEGEND5 = {0: "irrelevant", 1: "minor", 2: "useful", 3: "important", 4: "decisive"}
URGENCY_LEGEND = {0: "none", 1: "soft", 2: "urgent"}


def answers(
    *,
    hero=("spec_table", 0.88),
    financing=0.22,
    urgency=0.35,
    specs=3.6,
) -> AnswerMap:
    choice, confidence = hero
    return AnswerMap(
        choices={"hero": ChoiceAnswer(choice, {choice: confidence}, confidence)},
        nouls={"financing": NoulAnswer(financing)},
        scores={"urgency": ScoreAnswer(urgency, {}, 0.6, URGENCY_LEGEND)},
        orders={"specs": ScoreAnswer(specs, {}, 0.6, LEGEND5)},
    )


def test_confident_choice_is_used():
    page = assemble(answers(hero=("spec_table", 0.88)), REG)
    assert page.hero == Block(slot_id="hero", variant="spec_table", gated=False)


def test_low_confidence_falls_back_to_the_declared_default():
    low = CHOICE_CONFIDENCE_FLOOR - 0.01
    page = assemble(answers(hero=("spec_table", low)), REG)
    assert page.hero == Block(slot_id="hero", variant="big_image", gated=True)


def test_choice_outside_the_declared_variants_falls_back():
    page = assemble(answers(hero=("hallucinated", 0.99)), REG)
    assert page.hero == Block(slot_id="hero", variant="big_image", gated=True)


def test_missing_choice_answer_falls_back_without_erroring():
    a = answers()
    a.choices.clear()
    page = assemble(a, REG)
    assert page.hero == Block(slot_id="hero", variant="big_image", gated=True)


def test_noul_below_half_hides_the_block():
    page = assemble(answers(financing=0.49), REG)
    assert "financing" not in [b.slot_id for b in page.panels]


def test_noul_at_half_shows_the_block():
    page = assemble(answers(financing=0.50), REG)
    assert "financing" in [b.slot_id for b in page.panels]


def test_financing_sits_directly_after_price_block():
    page = assemble(answers(financing=0.9), REG)
    ids = [b.slot_id for b in page.panels]
    assert ids.index("financing") == ids.index("price_block") + 1


def test_urgency_score_bands_to_the_nearest_level():
    assert assemble(answers(urgency=0.35), REG).urgency.variant == "none"
    assert assemble(answers(urgency=0.6), REG).urgency.variant == "soft"
    assert assemble(answers(urgency=1.9), REG).urgency.variant == "urgent"


def test_urgency_score_is_clamped_to_the_legend_range():
    assert assemble(answers(urgency=99.0), REG).urgency.variant == "urgent"
    assert assemble(answers(urgency=-5.0), REG).urgency.variant == "none"


def test_panels_sort_by_score_descending():
    a = answers()
    a.orders["specs"] = ScoreAnswer(4.0, {}, 0.9, LEGEND5)
    a.orders["related_items"] = ScoreAnswer(0.2, {}, 0.9, LEGEND5)
    ids = [b.slot_id for b in assemble(a, REG).panels]
    assert ids.index("specs") < ids.index("related_items")


def test_missing_order_answers_fall_back_to_declared_defaults():
    # mini.toml declares an order slot only for "specs" (default "useful", index 2),
    # so with every order answer cleared, "specs" ranks by that declared default
    # while the other four panels have no declared default and rank at 0.0,
    # falling back to ORDERED_PANELS declaration order among themselves.
    a = answers()
    a.orders.clear()
    ids = [b.slot_id for b in assemble(a, REG).panels]
    assert ids == ["specs", "price_block", "social_proof",
                   "shipping_returns", "related_items"]


def test_ties_break_by_declaration_order():
    a = answers()
    for panel in ["price_block", "social_proof", "specs", "shipping_returns", "related_items"]:
        a.orders[panel] = ScoreAnswer(2.0, {}, 0.9, LEGEND5)
    ids = [b.slot_id for b in assemble(a, REG).panels]
    assert ids == ["price_block", "social_proof", "specs",
                   "shipping_returns", "related_items"]


def test_ordered_panel_count_never_exceeds_the_cap():
    page = assemble(answers(financing=0.9), REG)
    ordered = [b for b in page.panels if b.slot_id != "financing"]
    assert len(ordered) <= MAX_PANELS


def test_cta_and_hero_are_always_present():
    page = assemble(answers(), REG)
    assert page.cta.slot_id == "cta"
    assert page.hero.slot_id == "hero"


def test_missing_noul_answer_falls_back_to_the_declared_default_without_erroring():
    a = answers()
    a.nouls.clear()
    page = assemble(a, REG)
    # financing's declared default in mini.toml is false, so the panel is absent.
    assert "financing" not in [b.slot_id for b in page.panels]


def test_missing_score_answer_falls_back_to_the_declared_default():
    a = answers()
    a.scores.clear()
    page = assemble(a, REG)
    assert page.urgency == Block(slot_id="urgency", variant="none", gated=True)


def test_confidence_exactly_at_the_floor_is_not_gated():
    page = assemble(answers(hero=("spec_table", CHOICE_CONFIDENCE_FLOOR)), REG)
    assert page.hero == Block(slot_id="hero", variant="spec_table", gated=False)


def test_explain_reports_one_row_per_question_with_the_gate_flag():
    low = CHOICE_CONFIDENCE_FLOOR - 0.01
    a = answers(hero=("spec_table", low))
    rows = explain(REG, a, assemble(a, REG))
    by_id = {r.question_id: r for r in rows}
    assert by_id["choice_hero"].gated is True
    assert by_id["choice_hero"].answer == "big_image"
    assert by_id["choice_hero"].question == REG.choices[0].question
    assert by_id["noul_financing"].answer == "hidden"
    assert by_id["score_urgency"].answer == "none"


def test_explain_distinguishes_low_confidence_from_no_answer_arriving():
    # A choice answer arrived but was below the confidence floor: gated for a
    # real reason distinct from "nothing came back".
    low = CHOICE_CONFIDENCE_FLOOR - 0.01
    a = answers(hero=("spec_table", low))
    rows = explain(REG, a, assemble(a, REG))
    by_id = {r.question_id: r for r in rows}
    assert by_id["choice_hero"].gated is True
    assert by_id["choice_hero"].gated_reason == "low_confidence"

    # No order answer arrived at all for "specs": gated for a different reason.
    b = answers()
    b.orders.clear()
    rows = explain(REG, b, assemble(b, REG))
    by_id = {r.question_id: r for r in rows}
    assert by_id["order_specs"].gated is True
    assert by_id["order_specs"].gated_reason == "no_answer"

    # A non-gated row carries no reason.
    assert by_id["choice_hero"].gated_reason is None
