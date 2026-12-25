# Up for grabs: pickui

I built a working demo of this, then stopped. I'm not going to work on it any
more, so if you have the time, take it. It's MIT-licensed: fork it, rename it,
ship it, no need to ask.

## The idea in one line

Personalized UI with no generated UI at all: every button, panel and layout
has a few hand-built variants, one batched call to a fast classification
model picks which variant this shopper sees, and plain Python assembles the
page.

## Why it might matter

"Generative UI" usually means an LLM writing a component tree token by token.
That is slow, costs money on every request, gives different output each time
and is hard to review. Most personalization doesn't need new UI invented at
runtime. It needs the right one of a few designer-approved variants, and
choosing is a much smaller problem than generating.

## What exists (Python, FastAPI)

- A product registry (`registry/product.toml`): the variants, the criteria
  sent to the model, the questions, the defaults.
- A typed transport to the Jev model (TypeSafe API) that asks twelve questions
  about the shopper in one batched call.
- A deterministic page assembler with a confidence gate and ordering, unit
  tested with no network.
- Hand-written fragments, a renderer, caching, and a split-view demo screen
  with a free-text shopper box.
- An opt-in live test. Measured result: 468 to 724 ms for an uncached profile,
  which misses the project's own 300 ms target. Cached profiles cost 0 ms.
  The README records this honestly.

Spec: [`docs/superpowers/specs/2026-09-19-pickui-design.md`](docs/superpowers/specs/2026-09-19-pickui-design.md).

## What's left

- Get uncached latency under 300 ms: a closer region, fewer questions, or a
  different picker model.
- More than one page type, and a way for designers to add variants without
  touching Python.
- A real A/B test against a static page.

## Where to start

Read the README's "How it works", then `app/` and `registry/product.toml`. It
depends on genui-grammar (github.com/pjdurden/genui-grammar) for the
storefront components.
