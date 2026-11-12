"""Compile a registry plus a shopper profile into one TypeSafe request body.

Every slot becomes exactly one question and they all travel in a single request.
TypeSafe answers questions in parallel, so asking about a block that later turns
out to be hidden costs almost nothing in wall clock. Code discards the answers it
does not need.
"""

from .registry import Registry

MODEL = "jev-latest"
STATE_KEY = "shopper"


def question_id(kind: str, slot_id: str) -> str:
    """Mint the request-facing id for a slot.

    Ids are for code only; TypeSafe never shows them to the model, so the full
    meaning of a question must live in its instructions.
    """
    return f"{kind}_{slot_id}"


def build_request(registry: Registry, profile: dict) -> dict:
    questions: dict[str, dict] = {}

    for slot in registry.choices:
        questions[question_id("choice", slot.slot_id)] = {
            "type": "choice",
            "instructions": slot.question,
            "criteria": dict(slot.criteria),
        }

    for slot in registry.nouls:
        question: dict = {"type": "noul", "instructions": slot.question}
        if slot.criteria:
            question["criteria"] = dict(slot.criteria)
        questions[question_id("noul", slot.slot_id)] = question

    for kind, slots in (("score", registry.scores), ("order", registry.orders)):
        for slot in slots:
            questions[question_id(kind, slot.slot_id)] = {
                "type": "score",
                "instructions": slot.question,
                "criteria": list(slot.levels),
            }

    return {
        "model": MODEL,
        "state": {STATE_KEY: profile},
        "questions": questions,
    }
