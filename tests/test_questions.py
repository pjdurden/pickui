from pathlib import Path

from pickui.questions import MODEL, build_request, question_id
from pickui.registry import load_registry

MINI = (Path(__file__).parent / "fixtures" / "mini.toml").read_text()
PROFILE = {"summary": "Compares specs obsessively, hates being upsold."}


def test_question_id_is_kind_prefixed():
    assert question_id("choice", "hero") == "choice_hero"
    assert question_id("order", "specs") == "order_specs"


def test_request_envelope():
    req = build_request(load_registry(MINI), PROFILE)
    assert req["model"] == MODEL
    assert req["state"] == {"shopper": PROFILE}


def test_every_slot_produces_exactly_one_question():
    req = build_request(load_registry(MINI), PROFILE)
    assert set(req["questions"]) == {
        "choice_hero",
        "noul_financing",
        "score_urgency",
        "order_specs",
    }


def test_choice_question_carries_criteria_verbatim():
    q = build_request(load_registry(MINI), PROFILE)["questions"]["choice_hero"]
    assert q["type"] == "choice"
    assert q["instructions"] == "Which hero layout best fits this shopper?"
    assert q["criteria"] == {
        "big_image": "Shopper browses visually and cares about look and brand",
        "spec_table": "Shopper compares numbers and specifications before buying",
    }


def test_score_criteria_is_a_list_in_level_order():
    q = build_request(load_registry(MINI), PROFILE)["questions"]["score_urgency"]
    assert q["type"] == "score"
    assert q["criteria"] == ["none", "soft", "urgent"]


def test_noul_criteria_included_when_declared():
    q = build_request(load_registry(MINI), PROFILE)["questions"]["noul_financing"]
    assert q["type"] == "noul"
    assert q["criteria"] == {
        "true": "Shopper is price sensitive and buying something expensive",
        "false": "Shopper pays outright or the item is inexpensive",
    }


def test_noul_criteria_omitted_when_absent():
    text = MINI.replace(
        '[slots.financing.criteria]\n'
        'true  = "Shopper is price sensitive and buying something expensive"\n'
        'false = "Shopper pays outright or the item is inexpensive"\n',
        "",
    )
    q = build_request(load_registry(text), PROFILE)["questions"]["noul_financing"]
    assert "criteria" not in q


def test_api_key_never_enters_the_request_body():
    req = build_request(load_registry(MINI), PROFILE)
    assert "Authorization" not in req
    assert "api_key" not in req
