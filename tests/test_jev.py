import json
from pathlib import Path

import httpx
import pytest

from pickui.jev import (
    AnswerMap,
    ChoiceAnswer,
    JevError,
    NoulAnswer,
    ScoreAnswer,
    ask,
    parse_response,
)

FIXTURES = Path(__file__).parent / "fixtures"
BODY = json.loads((FIXTURES / "jev_response.json").read_text())


def test_parses_every_answer_kind_into_its_bucket():
    answers = parse_response(BODY)
    assert isinstance(answers, AnswerMap)
    assert set(answers.choices) == {"hero"}
    assert set(answers.nouls) == {"financing"}
    assert set(answers.scores) == {"urgency"}
    assert set(answers.orders) == {"specs"}


def test_choice_answer_fields():
    assert parse_response(BODY).choices["hero"] == ChoiceAnswer(
        choice="spec_table",
        probabilities={"big_image": 0.12, "spec_table": 0.88},
        confidence=0.81,
    )


def test_noul_answer_is_a_probability_not_a_bool():
    answer = parse_response(BODY).nouls["financing"]
    assert answer == NoulAnswer(probability=0.22)
    assert isinstance(answer.probability, float)


def test_score_answer_is_a_float_with_a_legend():
    answer = parse_response(BODY).scores["urgency"]
    assert isinstance(answer, ScoreAnswer)
    assert answer.score == 0.35
    assert answer.legend == {0: "none", 1: "soft", 2: "urgent"}
    assert answer.confidence == 0.62


def test_unknown_question_id_prefix_is_rejected():
    body = {"answers": {"wat_hero": {"type": "choice", "choice": "x"}}}
    with pytest.raises(JevError, match="unrecognised question id 'wat_hero'"):
        parse_response(body)


def test_missing_answers_key_is_rejected():
    with pytest.raises(JevError, match="response has no 'answers'"):
        parse_response({"model": "jev-1.13.0"})


def test_ask_posts_to_the_endpoint_with_bearer_auth(monkeypatch):
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["auth"] = request.headers["Authorization"]
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=BODY)

    transport = httpx.MockTransport(handler)
    answers, elapsed_ms = ask(
        {"model": "jev-latest", "state": {}, "questions": {}},
        api_key="secret-key",
        transport=transport,
    )

    assert seen["url"] == "https://api.typesafe.ai/v1/systemone"
    assert seen["auth"] == "Bearer secret-key"
    assert seen["body"]["model"] == "jev-latest"
    assert answers.choices["hero"].choice == "spec_table"
    assert elapsed_ms >= 0


def test_ask_raises_jev_error_on_http_failure():
    transport = httpx.MockTransport(lambda r: httpx.Response(401, json={"error": "bad key"}))
    with pytest.raises(JevError, match="401"):
        ask({"questions": {}}, api_key="nope", transport=transport)


def test_jev_error_message_never_contains_the_api_key():
    transport = httpx.MockTransport(lambda r: httpx.Response(401, text="unauthorized"))
    with pytest.raises(JevError) as exc:
        ask({"questions": {}}, api_key="super-secret-key", transport=transport)
    assert "super-secret-key" not in str(exc.value)


def test_jev_error_message_redacts_the_key_even_when_the_gateway_echoes_it_back():
    # A mock handler returning a fixed body can only catch explicit
    # interpolation of the key variable. A gateway that echoes request
    # headers into its error body is a real failure mode, not a stretch, so
    # this handler actually echoes the Authorization header back.
    def handler(request: httpx.Request) -> httpx.Response:
        auth = request.headers["Authorization"]
        return httpx.Response(403, json={"error": "forbidden", "received_auth": auth})

    transport = httpx.MockTransport(handler)
    with pytest.raises(JevError) as exc:
        ask({"questions": {}}, api_key="super-secret-key", transport=transport)
    assert "super-secret-key" not in str(exc.value)


def test_ask_raises_jev_error_on_non_json_body():
    transport = httpx.MockTransport(lambda r: httpx.Response(200, text="not json at all"))
    with pytest.raises(JevError) as exc:
        ask({"questions": {}}, api_key="super-secret-key", transport=transport)
    assert "super-secret-key" not in str(exc.value)


def test_choice_answer_missing_choice_key_is_rejected():
    body = {"answers": {"choice_hero": {"type": "choice", "probabilities": {}}}}
    with pytest.raises(JevError, match="malformed answer for 'choice_hero'"):
        parse_response(body)


def test_noul_answer_missing_noul_key_is_rejected():
    body = {"answers": {"noul_financing": {"type": "noul"}}}
    with pytest.raises(JevError, match="malformed answer for 'noul_financing'"):
        parse_response(body)


def test_score_answer_missing_score_key_is_rejected():
    body = {"answers": {"score_urgency": {"type": "score", "probabilities": {}}}}
    with pytest.raises(JevError, match="malformed answer for 'score_urgency'"):
        parse_response(body)


def test_score_answer_with_non_numeric_score_is_rejected():
    body = {"answers": {"score_urgency": {"type": "score", "score": "high"}}}
    with pytest.raises(JevError, match="malformed answer for 'score_urgency'"):
        parse_response(body)


# A gateway can answer 200 with JSON of the wrong shape. Every one of these has
# to surface as JevError, which the server turns into a 502, and never as a bare
# AttributeError or TypeError.
@pytest.mark.parametrize(
    "body",
    [
        None,
        3,
        [],
        "answers",
        {"answers": None},
        {"answers": []},
        {"answers": {"choice_hero": None}},
        {"answers": {"choice_hero": []}},
        {"answers": {"choice_hero": {"choice": "big_image", "probabilities": []}}},
        {"answers": {"choice_hero": {"choice": ["big_image"], "confidence": 0.9}}},
        {"answers": {"score_urgency": {"score": 1, "legend": None}}},
        {"answers": {"order_specs": {"score": 1, "probabilities": [0.5]}}},
    ],
)
def test_wrongly_shaped_json_is_a_jev_error(body):
    with pytest.raises(JevError):
        parse_response(body)


# json.loads accepts NaN and Infinity. Neither can be banded onto a level or
# written back out as JSON, so they are rejected at the boundary.
@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
@pytest.mark.parametrize(
    "qid, field", [("score_urgency", "score"), ("noul_financing", "noul"), ("choice_hero", "confidence")]
)
def test_non_finite_numbers_are_a_jev_error(qid, field, value):
    payload = {"choice": "big_image", field: value}
    with pytest.raises(JevError, match=f"malformed answer for '{qid}'"):
        parse_response({"answers": {qid: payload}})
