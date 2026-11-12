import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main

FIXTURE = json.loads(
    (Path(__file__).parent / "fixtures" / "jev_response.json").read_text()
)


@pytest.fixture
def client(monkeypatch):
    """Serve the app with Jev replaced by the recorded fixture."""

    def fake_ask(request, *, api_key, timeout=5.0, transport=None):
        from pickui.jev import parse_response

        return parse_response(FIXTURE), 12.5

    monkeypatch.setattr(main, "ask", fake_ask)
    monkeypatch.setenv("TYPESAFE_API_KEY", "test-key")
    main.CACHE._entries.clear()
    return TestClient(main.app)


def test_index_serves_the_demo_screen(client):
    response = client.get("/")
    assert response.status_code == 200
    assert "Describe a shopper" in response.text


def test_assemble_returns_html_explanations_and_timings(client):
    response = client.post("/assemble", json={"profile": {"summary": "spec nerd"}})
    assert response.status_code == 200
    body = response.json()
    assert "<section" in body["html"]
    assert body["timings"]["jev_ms"] == 12.5
    assert body["timings"]["assemble_ms"] >= 0
    assert body["timings"]["render_ms"] >= 0
    assert body["cached"] is False
    assert len(body["explanations"]) == 12


def test_second_identical_request_is_served_from_cache(client):
    payload = {"profile": {"summary": "spec nerd"}}
    client.post("/assemble", json=payload)
    body = client.post("/assemble", json=payload).json()
    assert body["cached"] is True
    assert body["timings"]["jev_ms"] == 0


def test_preset_name_resolves_to_a_profile(client):
    body = client.post("/assemble", json={"preset": "luxury"}).json()
    assert body["profile"]["summary"].startswith("Buys on design")


def test_unknown_preset_is_a_400(client):
    assert client.post("/assemble", json={"preset": "nope"}).status_code == 400


def test_baseline_mode_skips_jev_entirely(client):
    body = client.post("/assemble", json={"baseline": True}).json()
    assert body["timings"]["jev_ms"] == 0
    assert body["explanations"] == []


def test_baseline_mode_is_marked_in_the_response_and_never_leaks_a_resolved_profile(client):
    body = client.post(
        "/assemble", json={"baseline": True, "profile": {"summary": "spec nerd"}}
    ).json()
    assert body["baseline"] is True
    assert body["profile"] == {}


def test_non_baseline_response_reports_baseline_false(client):
    body = client.post("/assemble", json={"profile": {"summary": "spec nerd"}}).json()
    assert body["baseline"] is False


def test_response_never_contains_the_api_key(client):
    body = client.post("/assemble", json={"profile": {"summary": "x"}}).text
    assert "test-key" not in body


def test_jev_failure_returns_502_not_a_traceback(client, monkeypatch):
    from pickui.jev import JevError

    def boom(*a, **kw):
        raise JevError("TypeSafe returned 500: upstream")

    monkeypatch.setattr(main, "ask", boom)
    response = client.post("/assemble", json={"profile": {"summary": "y"}})
    assert response.status_code == 502
    assert "upstream" in response.json()["detail"]
