"""FastAPI server for the pickui demo.

One POST per page. The response carries the rendered HTML, every question and
answer, and the measured timings, because the explanation panel is what makes
the demo credible rather than a slideshow of four canned pages.
"""

import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

from dataclasses import asdict

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from pickui.assembler import assemble, explain
from pickui.cache import AnswerCache
from pickui.jev import AnswerMap, JevError, ask
from pickui.presets import PRESETS
from pickui.product import PRODUCT
from pickui.questions import build_request
from pickui.registry import load_registry_file
from pickui.render import TEMPLATES_DIR, render_page

ROOT = Path(__file__).parents[1]
REGISTRY = load_registry_file(ROOT / "registry" / "product.toml")
CACHE = AnswerCache()
EMPTY_ANSWERS = AnswerMap(choices={}, nouls={}, scores={}, orders={})


def warm_presets() -> None:
    """Resolve the four presets once so a recording switches between them instantly."""
    api_key = os.environ.get("TYPESAFE_API_KEY")
    if not api_key:
        print("warm_presets: skipped, TYPESAFE_API_KEY is not set")
        return
    warmed = 0
    for profile in PRESETS.values():
        if CACHE.get(profile) is None:
            try:
                answers, _ = ask(build_request(REGISTRY, profile), api_key=api_key)
            except JevError:
                continue
            CACHE.set(profile, answers)
            warmed += 1
    print(f"warm_presets: warmed {warmed} preset(s), each cost one metered Jev call")


@asynccontextmanager
async def lifespan(app: FastAPI):
    warm_presets()
    yield


app = FastAPI(title="pickui demo", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "app" / "static"), name="static")


class AssembleRequest(BaseModel):
    profile: dict | None = None
    preset: str | None = None
    baseline: bool = False


def _resolve_profile(body: AssembleRequest) -> dict:
    if body.preset is not None:
        if body.preset not in PRESETS:
            raise HTTPException(status_code=400, detail=f"unknown preset {body.preset!r}")
        return PRESETS[body.preset]
    profile = body.profile or {}
    try:
        json.dumps(profile, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except ValueError:
        # The parser accepts lone surrogates and NaN; neither can be sent on.
        raise HTTPException(status_code=422, detail="profile is not valid JSON text") from None
    return profile


@app.get("/", response_class=HTMLResponse)
def index() -> str:
    return (TEMPLATES_DIR / "index.html").read_text(encoding="utf-8")


@app.post("/assemble")
def assemble_page(body: AssembleRequest) -> JSONResponse:
    profile = _resolve_profile(body)

    if body.baseline:
        answers, jev_ms, cached = EMPTY_ANSWERS, 0.0, False
        explanations = []
    else:
        cached_answers = CACHE.get(profile)
        if cached_answers is not None:
            answers, jev_ms, cached = cached_answers, 0.0, True
        else:
            api_key = os.environ.get("TYPESAFE_API_KEY")
            if not api_key:
                raise HTTPException(status_code=500, detail="TYPESAFE_API_KEY is not set")
            try:
                answers, jev_ms = ask(build_request(REGISTRY, profile), api_key=api_key)
            except JevError as exc:
                raise HTTPException(status_code=502, detail=str(exc)) from None
            CACHE.set(profile, answers)
            cached = False
        explanations = None  # filled after assembly, which knows whether the gate fired

    started = time.perf_counter()
    page = assemble(answers, REGISTRY)
    assemble_ms = (time.perf_counter() - started) * 1000.0

    if explanations is None:
        explanations = [asdict(row) for row in explain(REGISTRY, answers, page)]

    started = time.perf_counter()
    html = render_page(page, PRODUCT)
    render_ms = (time.perf_counter() - started) * 1000.0

    return JSONResponse(
        {
            "html": html,
            "profile": {} if body.baseline else profile,
            "cached": cached,
            "baseline": body.baseline,
            "explanations": explanations,
            "timings": {
                "jev_ms": round(jev_ms, 1),
                "assemble_ms": round(assemble_ms, 2),
                "render_ms": round(render_ms, 2),
            },
        }
    )
