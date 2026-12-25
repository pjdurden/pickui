# pickui

A product page that personalizes itself in about one model call and no generated text.

Every button, panel and layout has a small number of hand-built versions. One batched
call to Jev answers twelve questions about the shopper in parallel. Plain Python then
picks the versions and assembles the page. Nothing is generated at runtime, so the page
cannot be malformed, the assembly rules are unit tested, and the whole path is one HTTP
request.

Measured live, before the page layout became the twelfth question: one batched Jev call
for an eleven-question profile took 724 ms
(`tests/test_live.py`, run against the real API, not a fixture). Repeat requests for a
profile already seen are served from an in-process cache and cost 0 ms of Jev time.

This project's own target for an uncached profile was under 300 ms end to end. Two
uncached live measurements, 724 ms and 468.5 ms, both miss that target, by 2.4x and
1.6x. Both numbers are one HTTP round trip to Jev; the rest of the pipeline
(`build_request`, `assemble`, `render_page`) is pure Python and adds fractions of a
millisecond. A cached profile skips the call entirely and costs 0 ms of Jev time. The
comparison that still holds is against generating the UI itself: a token-by-token
generation would cost seconds and need validation before it could be rendered, so even
at 724 ms this is still a small fraction of that cost, just not under the original
300 ms bar.

## Run it

Python 3.11 or newer. The install fetches
[genui-grammar](https://github.com/pjdurden/genui-grammar) from GitHub, so it needs git.
Keep the `-e`: templates are read from the checkout, not from the package.

    pip install -e ".[dev]"
    pytest
    export TYPESAFE_API_KEY=...
    uvicorn app.main:app --port 8000

With the key set, startup makes four metered Jev calls to warm the preset buttons.
Without it the server still runs, but only the "No personalization" button works.

## How it works

    shopper profile -> questions.build_request -> one POST -> jev.parse_response
                    -> assembler.assemble (pure, no I/O) -> render.render_page

`registry/product.toml` owns which variants exist, the criteria sent to the model, the
questions asked, the defaults, and the level names. A variant's description is both its
documentation and the criterion sent to the model, so within a slot the UI and the
questions can never drift apart. It does not own which panels exist or which are
single-version; those live in `assembler.py`'s `ORDERED_PANELS` and
`SINGLE_VERSION_PANELS` constants, kept in sync with the registry's order slots by a
test (`tests/test_render.py`), not by shared code.

## Why not generate the UI

Generating a component tree token by token costs seconds and produces something that has
to be validated before it can be rendered. Choosing among versions a designer already
approved costs one round trip and cannot produce a page that does not exist. The
trade is less novelty at runtime for latency, determinism, and reviewable behaviour.
