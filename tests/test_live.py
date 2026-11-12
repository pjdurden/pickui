"""One real call to Jev. Skipped unless PICKUI_LIVE=1 and a key is present."""

import os
from pathlib import Path

import pytest

from pickui.jev import ask
from pickui.questions import build_request
from pickui.registry import load_registry_file

pytestmark = pytest.mark.skipif(
    os.environ.get("PICKUI_LIVE") != "1" or not os.environ.get("TYPESAFE_API_KEY"),
    reason="set PICKUI_LIVE=1 and TYPESAFE_API_KEY to run the live check",
)

REG = load_registry_file(Path(__file__).parents[1] / "registry" / "product.toml")


def test_one_live_call_answers_every_slot():
    profile = {"summary": "Reads benchmarks, ignores star ratings, has no budget limit."}
    answers, elapsed_ms = ask(build_request(REG, profile), api_key=os.environ["TYPESAFE_API_KEY"])

    assert set(answers.choices) == {s.slot_id for s in REG.choices}
    assert set(answers.nouls) == {s.slot_id for s in REG.nouls}
    assert set(answers.scores) == {s.slot_id for s in REG.scores}
    assert set(answers.orders) == {s.slot_id for s in REG.orders}
    # Regression guard, not the spec's latency target. Set against a measured 724 ms
    # baseline (see README.md and the design spec's success criteria); deliberately not
    # the spec's 300 ms bar, which is not currently met, so asserting it here would make
    # this opt-in smoke test fail today and turn it flaky at that margin.
    assert elapsed_ms < 1500
    print(f"live Jev call: {elapsed_ms:.0f} ms")
