"""Transport and typed parsing for the one TypeSafe call pickui makes.

The raw HTTP API is used rather than typesafe-sdk because the demo's explanation
panel needs probabilities, confidence and legend for every answer, and the HTTP
response documents all of them. If the SDK later exposes the same surface, it is
a drop-in swap behind `ask`.
"""

import math
import time
from dataclasses import dataclass

import httpx

ENDPOINT = "https://api.typesafe.ai/v1/systemone"
DEFAULT_TIMEOUT = 5.0
_PREFIXES = ("choice_", "noul_", "score_", "order_")


class JevError(RuntimeError):
    """Raised when the TypeSafe call fails or returns something unusable."""


@dataclass(frozen=True)
class ChoiceAnswer:
    choice: str
    probabilities: dict[str, float]
    confidence: float


@dataclass(frozen=True)
class NoulAnswer:
    probability: float


@dataclass(frozen=True)
class ScoreAnswer:
    score: float
    probabilities: dict[int, float]
    confidence: float
    legend: dict[int, str]

    def level_name(self) -> str:
        """Band the float onto the nearest declared level, rounding half up."""
        top = max(self.legend) if self.legend else 0
        index = min(top, max(0, int(self.score + 0.5)))
        return self.legend.get(index, "")


@dataclass(frozen=True)
class AnswerMap:
    choices: dict[str, ChoiceAnswer]
    nouls: dict[str, NoulAnswer]
    scores: dict[str, ScoreAnswer]
    orders: dict[str, ScoreAnswer]


def _number(value) -> float:
    """Read a float, refusing the NaN and Infinity that json.loads lets through."""
    number = float(value)
    if not math.isfinite(number):
        raise ValueError("not a finite number")
    return number


def _score_answer(payload: dict) -> ScoreAnswer:
    return ScoreAnswer(
        score=_number(payload["score"]),
        probabilities={int(k): _number(v) for k, v in payload.get("probabilities", {}).items()},
        confidence=_number(payload.get("confidence", 0.0)),
        legend={int(k): v for k, v in payload.get("legend", {}).items()},
    )


def parse_response(body: dict) -> AnswerMap:
    if not isinstance(body, dict) or "answers" not in body:
        raise JevError("response has no 'answers' key")
    if not isinstance(body["answers"], dict):
        raise JevError("response 'answers' is not an object")

    choices: dict[str, ChoiceAnswer] = {}
    nouls: dict[str, NoulAnswer] = {}
    scores: dict[str, ScoreAnswer] = {}
    orders: dict[str, ScoreAnswer] = {}

    for qid, payload in body["answers"].items():
        prefix = next((p for p in _PREFIXES if qid.startswith(p)), None)
        if prefix is None:
            raise JevError(f"unrecognised question id {qid!r}")
        slot_id = qid[len(prefix):]

        try:
            if prefix == "choice_":
                if not isinstance(payload["choice"], str):
                    raise TypeError("choice is not a string")
                choices[slot_id] = ChoiceAnswer(
                    choice=payload["choice"],
                    probabilities={k: _number(v) for k, v in payload.get("probabilities", {}).items()},
                    confidence=_number(payload.get("confidence", 0.0)),
                )
            elif prefix == "noul_":
                nouls[slot_id] = NoulAnswer(probability=_number(payload["noul"]))
            elif prefix == "score_":
                scores[slot_id] = _score_answer(payload)
            else:
                orders[slot_id] = _score_answer(payload)
        except (AttributeError, KeyError, ValueError, TypeError) as exc:
            raise JevError(f"malformed answer for {qid!r}: {type(exc).__name__}") from None

    return AnswerMap(choices=choices, nouls=nouls, scores=scores, orders=orders)


def ask(
    request: dict,
    *,
    api_key: str,
    timeout: float = DEFAULT_TIMEOUT,
    transport: httpx.BaseTransport | None = None,
) -> tuple[AnswerMap, float]:
    """POST one request and return the parsed answers plus elapsed milliseconds.

    `transport` exists so tests can supply httpx.MockTransport. Production code
    leaves it None.
    """
    started = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout, transport=transport) as client:
            response = client.post(
                ENDPOINT,
                json=request,
                headers={"Authorization": f"Bearer {api_key}"},
            )
    except httpx.HTTPError as exc:
        raise JevError(f"TypeSafe request failed: {type(exc).__name__}") from None

    elapsed_ms = (time.perf_counter() - started) * 1000.0

    if response.status_code != 200:
        # The body is echoed verbatim in this message, and some gateways echo
        # back request headers (including Authorization) on a 4xx, so the key
        # is redacted from it here rather than assumed absent.
        body = response.text
        if api_key:
            body = body.replace(api_key, "[redacted]")
        raise JevError(f"TypeSafe returned {response.status_code}: {body[:200]}")

    try:
        payload = response.json()
    except ValueError as exc:
        raise JevError(f"TypeSafe returned a non-JSON body: {type(exc).__name__}") from None

    return parse_response(payload), elapsed_ms
