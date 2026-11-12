"""Turn a typed answer map into a page tree.

Every rule that decides what the page looks like lives here, in plain Python,
performing no I/O. Given the same answers this returns the same page, which is
what makes the policy testable offline and reviewable by a human.
"""

from dataclasses import dataclass

from .jev import AnswerMap, ScoreAnswer
from .registry import Registry

CHOICE_CONFIDENCE_FLOOR = 0.55
NOUL_SHOW_THRESHOLD = 0.5
MAX_PANELS = 5

# Panels that participate in ordering, in registry declaration order. Ties break
# on this order, so it is also the neutral layout when no answers arrive.
ORDERED_PANELS = (
    "price_block",
    "social_proof",
    "specs",
    "shipping_returns",
    "related_items",
)
# Panels with exactly one version; they are ordered but have no variant choice.
SINGLE_VERSION_PANELS = frozenset({"specs", "shipping_returns", "related_items"})
DEFAULT_VARIANT = "default"

# Slots whose decision becomes an attribute on the page wrapper rather than a
# rendered fragment. The layout choice restructures the whole page in CSS, so
# there is no fragments/layout/*.html to look up.
ATTRIBUTE_SLOTS = frozenset({"layout"})


@dataclass(frozen=True)
class Block:
    slot_id: str
    variant: str
    gated: bool


@dataclass(frozen=True)
class Page:
    layout: Block
    hero: Block
    urgency: Block
    panels: tuple[Block, ...]
    cta: Block


@dataclass(frozen=True)
class Explanation:
    question_id: str
    kind: str
    question: str
    answer: str
    probabilities: dict
    confidence: float | None
    gated: bool
    # None when not gated; otherwise why the default was used instead of the
    # answer: "low_confidence" when an answer arrived but was not trusted
    # (below the confidence floor, or not a declared option), "no_answer" when
    # no answer arrived at all. `gated` itself is left as-is so nothing else
    # that reads it breaks.
    gated_reason: str | None


def _choice_block(slot_id: str, answers: AnswerMap, registry: Registry) -> Block:
    slot = registry.choice(slot_id)
    if slot is None:
        return Block(slot_id=slot_id, variant=DEFAULT_VARIANT, gated=False)

    answer = answers.choices.get(slot_id)
    if answer is None:
        return Block(slot_id=slot_id, variant=slot.default, gated=True)
    if answer.choice not in slot.criteria:
        return Block(slot_id=slot_id, variant=slot.default, gated=True)
    if answer.confidence < CHOICE_CONFIDENCE_FLOOR:
        return Block(slot_id=slot_id, variant=slot.default, gated=True)
    return Block(slot_id=slot_id, variant=answer.choice, gated=False)


def _urgency_block(answers: AnswerMap, registry: Registry) -> Block:
    slot = next((s for s in registry.scores if s.slot_id == "urgency"), None)
    answer = answers.scores.get("urgency")
    if slot is None:
        return Block(slot_id="urgency", variant=DEFAULT_VARIANT, gated=False)
    if answer is None:
        return Block(slot_id="urgency", variant=slot.default, gated=True)
    name = answer.level_name()
    if name not in slot.levels:
        return Block(slot_id="urgency", variant=slot.default, gated=True)
    return Block(slot_id="urgency", variant=name, gated=False)


def _rank(answers: AnswerMap, registry: Registry, panel: str) -> float:
    answer: ScoreAnswer | None = answers.orders.get(panel)
    if answer is not None:
        return answer.score
    slot = next((s for s in registry.orders if s.slot_id == panel), None)
    if slot is None:
        return 0.0
    return float(slot.levels.index(slot.default))


def _panels(answers: AnswerMap, registry: Registry) -> tuple[Block, ...]:
    ordered = sorted(
        ORDERED_PANELS,
        key=lambda panel: (-_rank(answers, registry, panel), ORDERED_PANELS.index(panel)),
    )[:MAX_PANELS]

    blocks = [
        Block(slot_id=panel, variant=DEFAULT_VARIANT, gated=False)
        if panel in SINGLE_VERSION_PANELS
        else _choice_block(panel, answers, registry)
        for panel in ordered
    ]

    for slot in registry.nouls:
        answer = answers.nouls.get(slot.slot_id)
        shown = slot.default if answer is None else answer.probability >= NOUL_SHOW_THRESHOLD
        if not shown:
            continue
        block = Block(slot_id=slot.slot_id, variant=DEFAULT_VARIANT, gated=answer is None)
        anchor = next(
            (i for i, b in enumerate(blocks) if b.slot_id == "price_block"), len(blocks) - 1
        )
        blocks.insert(anchor + 1, block)

    return tuple(blocks)


def assemble(answers: AnswerMap, registry: Registry) -> Page:
    return Page(
        layout=_choice_block("layout", answers, registry),
        hero=_choice_block("hero", answers, registry),
        urgency=_urgency_block(answers, registry),
        panels=_panels(answers, registry),
        cta=_choice_block("cta", answers, registry),
    )


def _gate_reason(gated: bool, no_answer: bool) -> str | None:
    if not gated:
        return None
    return "no_answer" if no_answer else "low_confidence"


def explain(registry: Registry, answers: AnswerMap, page: Page) -> list[Explanation]:
    """Build the rows shown in the demo's right-hand panel."""
    blocks = {b.slot_id: b for b in (page.layout, page.hero, page.urgency, page.cta, *page.panels)}
    rows: list[Explanation] = []

    for slot in registry.choices:
        answer = answers.choices.get(slot.slot_id)
        block = blocks.get(slot.slot_id)
        gated = bool(block and block.gated)
        rows.append(
            Explanation(
                question_id=f"choice_{slot.slot_id}",
                kind="choice",
                question=slot.question,
                answer=block.variant if block else slot.default,
                probabilities=dict(answer.probabilities) if answer else {},
                confidence=answer.confidence if answer else None,
                gated=gated,
                gated_reason=_gate_reason(gated, answer is None),
            )
        )

    for slot in registry.nouls:
        answer = answers.nouls.get(slot.slot_id)
        shown = slot.slot_id in blocks
        gated = answer is None
        rows.append(
            Explanation(
                question_id=f"noul_{slot.slot_id}",
                kind="noul",
                question=slot.question,
                answer="shown" if shown else "hidden",
                probabilities={"yes": answer.probability} if answer else {},
                confidence=None,
                gated=gated,
                gated_reason=_gate_reason(gated, answer is None),
            )
        )

    for slot in registry.scores:
        answer = answers.scores.get(slot.slot_id)
        block = blocks.get(slot.slot_id)
        gated = bool(block and block.gated)
        rows.append(
            Explanation(
                question_id=f"score_{slot.slot_id}",
                kind="score",
                question=slot.question,
                answer=block.variant if block else slot.default,
                probabilities=dict(answer.probabilities) if answer else {},
                confidence=answer.confidence if answer else None,
                gated=gated,
                gated_reason=_gate_reason(gated, answer is None),
            )
        )

    for slot in registry.orders:
        answer = answers.orders.get(slot.slot_id)
        gated = answer is None
        rows.append(
            Explanation(
                question_id=f"order_{slot.slot_id}",
                kind="order",
                question=slot.question,
                answer=answer.level_name() if answer else slot.default,
                probabilities=dict(answer.probabilities) if answer else {},
                confidence=answer.confidence if answer else None,
                gated=gated,
                gated_reason=_gate_reason(gated, answer is None),
            )
        )

    return rows
