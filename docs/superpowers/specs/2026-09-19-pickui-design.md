# pickui Design Spec

**Date:** 2026-09-19
**Status:** Approved design, pre-implementation
**Primary goal:** A recordable demo proving that a genuinely personalized page can be
assembled in about 100 ms with no text generation anywhere in the request path.

## Problem

Generative UI today means an LLM writes a component tree token by token. That is slow
(seconds), expensive per request, non-deterministic, and hard to review. Most real
personalization does not need new UI invented at runtime. It needs the right one of a
handful of hand-built, designer-approved variants chosen for this user.

Choosing is a far smaller problem than generating, and a System One model answers a
choice in about 100 ms.

## What it is

`pickui` assembles a product page from pre-built UI fragments. A single batched call to
Jev answers every open question about the shopper. Deterministic Python then wires the
page together. No model writes markup, props, or copy.

The demo is an e-commerce product page that visibly reorganizes itself for a shopper
description typed in plain English.

## What it proves (the demo's claims)

- **C1, speed.** One network call per page. Roughly 100 ms end to end, versus seconds
  for a generating approach. Timings are shown on screen, not asserted in a README.
- **C2, real decisions, not a lookup table.** A free-text shopper profile the viewer
  invents on the spot still produces a sensible page. Preset buttons alone would be
  indistinguishable from an `if` statement, so the custom-profile box is the centre of
  the demo, not a footnote.
- **C3, reviewable.** Every rule that turns answers into a page is ordinary Python and
  is unit tested without a network. The model influences the page only through a typed
  answer map.

## Non-goals

Explicitly cut, and not to be reintroduced without a new design pass:

- No grammar compilation, no token masking, no streaming, no partial parsing. Nothing
  generates, so none of that machinery applies.
- No React. A single server-rendered HTML file, matching the existing `genui-grammar`
  demo pattern.
- No user database, no auth, no analytics, no A/B testing framework.
- No multi-page site. One product page.
- No writing of copy by the model. All strings are authored in the registry.

## Relationship to genui-grammar

`pickui` depends on `genui-grammar` for its manifest layer only: `parse_manifest` supplies
the typed component and prop model (`Component`, `Prop`, `PropKind`) that describes what a
UI block is and which values a prop may take. The grammar compiler and the llguidance
engine adapter are not imported and are irrelevant here.

`pickui` parses one additional TOML table, `[slots]`, from the same file. This requires no
change to `genui-grammar`; the extra table is read directly from the parsed TOML alongside
the call to `parse_manifest`.

## Architecture

```
shopper profile (JSON, from a preset or free text)
        |
        v
[question compiler]   registry -> one TypeSafe request (all questions)
        |
        v
    Jev              one call; questions answered in parallel; ~100 ms
        |
        v
[answer map]         slot -> variant | show/hide | rank, each with confidence
        |
        v
[assembler]          pure function; policy in code; no network
        |
        v
[renderer]           page tree -> HTML fragments -> response
```

Four units, each independently testable:

| Unit | Input | Output | Depends on |
| --- | --- | --- | --- |
| `registry` | TOML text | `Registry` (manifest + slots) | genui-grammar manifest |
| `questions` | `Registry`, profile | TypeSafe request body | registry |
| `assembler` | answer map, `Registry` | page tree | registry |
| `render` | page tree | HTML | fragment files |

Only `questions` knows about TypeSafe. Only `render` knows about HTML. The assembler
knows about neither, which is what makes the policy testable offline.

## The registry file

One hand-authored TOML file is the single source of truth. Variant descriptions serve
double duty: they document the fragment for a human and they are the criteria sent to Jev.

```toml
[components.Hero]
props.variant = { type = "enum", values = ["big_image", "spec_table", "video_first"] }

[slots.hero]
kind      = "choice"
component = "Hero"
default   = "big_image"
question  = "Which hero layout best fits this shopper?"
[slots.hero.criteria]
big_image   = "Shopper browses visually, cares about look and brand, not technical detail"
spec_table  = "Shopper compares numbers and specifications before buying"
video_first = "Shopper is undecided and responds to seeing the product used"

[slots.financing]
kind     = "noul"
default  = false
question = "Should a monthly financing option be shown to this shopper?"

[slots.urgency]
kind     = "score"
default  = "none"
question = "How strongly should limited stock be signalled to this shopper?"
levels   = ["none", "soft", "urgent"]

[slots.order.social_proof]
kind     = "score"
default  = 3
question = "How important are other people's reviews to this shopper's decision?"
levels   = ["irrelevant", "minor", "useful", "important", "decisive"]
```

Rules:

- A `choice` slot must name a component whose `variant` enum values exactly match the
  keys of its `criteria` table. Mismatch is a load-time error, not a runtime surprise.
- Every slot must declare a `default`, used whenever confidence falls below threshold.
  A slot without a default is a load-time error.
- Slot ids are code-facing. The `question` text carries the full meaning, because
  TypeSafe does not send question ids to the model.

## Question compilation

One request, every question, including speculative ones. TypeSafe evaluates questions in
parallel, so a twelve-question page costs roughly what a one-question page costs in wall
clock. Answers for hidden blocks are computed and then discarded in code.

| Slot `kind` | Primitive | Criteria source | Consumed as |
| --- | --- | --- | --- |
| `choice` | Choice | `criteria` table | chosen variant name |
| `noul` | Noul | `true` and `false` descriptions | show if the returned probability >= 0.5 |
| `score` | Score | `levels` list | a float position along the levels |

A Score does not return a level. It returns a float that is the probability-weighted mean
of the level indices, plus the per-level `probabilities`, a `confidence`, and a `legend`
mapping index to description. Ordering therefore sorts on the float directly, which is
finer grained than an index and makes ties rare. The urgency banner bands the float with
`levels[clamp(round(score))]`. A Noul likewise returns a probability, not a boolean.

The shopper profile is passed as TypeSafe **state** under a `shopper` key, so questions
reference fields as `` `shopper.summary` ``, `` `shopper.history` `` and so on. Free-text
profiles are placed in `shopper.summary` verbatim; preset profiles are structured objects
committed as fixtures.

## Assembler policy

`assemble(answers, registry) -> Page`, a pure function. All policy lives here in plain
Python so it can be read, tested, and changed without re-running inference:

1. **Confidence gate.** For a `choice` slot, if `confidence < 0.55`, use the slot's
   `default` rather than the top-probability answer. The threshold is a module constant,
   documented as a value to tune against real data rather than a universal rule. The gate
   applies to `choice` slots only: a Noul reports a probability with no separate
   confidence, and a Score is already a probability-weighted position along its levels, so
   gating either one would discard the signal rather than protect against it.
2. **Visibility.** A `noul` slot renders when its probability is >= 0.5, otherwise it is
   dropped along with any answers that only mattered to it.
3. **Ordering.** The five orderable panels are `price_block`, `social_proof`, `specs`,
   `shipping_returns` and `related_items`. They sort by their `[slots.order.*]` score level
   index, descending; ties break by declaration order in the registry, so the ordering is
   always total and stable. A panel may carry both a `choice` slot and an order score
   (`price_block` and `social_proof` do): the choice decides which version renders, the
   score decides where it sits. `specs`, `shipping_returns` and `related_items` have a
   single version each and are only ordered. The `financing` panel is not ordered; when
   shown it is inserted directly after `price_block`.
4. **Structural caps.** Exactly one hero, in fixed position. At most five ordered panels,
   which is the whole current registry, so the cap only bites if the registry grows. The
   urgency banner and the call-to-action block sit in fixed positions and can never be
   hidden or ordered away.
5. **Unknown or missing answers.** Any slot without a usable answer falls back to its
   declared default. A missing answer is never an error at render time.

The function never performs I/O. Given the same answer map it returns the same page.

## Caching

- An in-process cache keyed on a stable hash of the profile fields the registry actually
  references. A repeated profile skips the network entirely.
- The four preset profiles are resolved once at server startup, so preset switching in a
  recording is instant and the on-screen timer honestly reports a cache hit.
- Cache entries are answer maps, not rendered pages, so editing a fragment or an assembler
  rule takes effect without re-running inference.

## Demo screen

A single page, split.

- **Left:** the assembled product page.
- **Right:** every question sent, Jev's answer, a probability bar per option, and whether
  the confidence gate fired. Below it a timer reading, for example,
  `Jev 104 ms · assemble 0.4 ms · render 1.1 ms`.
- **Top:** four preset shoppers (bargain hunter, spec comparer, luxury buyer, returning
  customer) and a free-text box, `Describe a shopper`, which is the primary control.
- **A toggle** showing the same page with all defaults and no personalization, for
  comparison.

The right-hand panel is the demo's credibility. Without it the demo is four canned pages.

## Stack

Python 3.11+, FastAPI, Jinja2 fragments, `httpx`, one HTML file with no build step. This
matches `genui-grammar/demo/app.py`, which is a working reference for the server and page
structure.

**Transport: the HTTP API directly, not `typesafe-sdk`.** The demo's right-hand panel needs
`probabilities`, `confidence` and `legend` for every answer, and the HTTP response documents
all of them precisely, while the SDK's answer objects expose a narrower documented surface.
One plain `POST` to `https://api.typesafe.ai/v1/systemone` also matches the story the demo
is telling: a single call. If the SDK later proves to expose the full answer objects, it is
a drop-in swap behind `jev.ask`.

`genui-grammar` is not published on PyPI, so it is installed from the local checkout as a
path dependency (`pip install -e ~/genui-grammar`). Its README's `pip install genui-grammar`
line is currently wrong; unrelated to this build, but worth fixing there.

The API key is read from the environment (`TYPESAFE_API_KEY`, already present at
`~/.typesafe.env`) and stays server-side. The browser never sees it and never calls
TypeSafe directly.

## Scope

One product page. Six decision slots plus five ordering scores, so eleven questions in a
single request:

| Slot | Kind | Variants or levels |
| --- | --- | --- |
| `hero` | choice | big_image, spec_table, video_first |
| `price_block` | choice | plain_price, discount_emphasis, financing_split |
| `social_proof` | choice | star_summary, review_quotes, expert_verdict |
| `cta` | choice | add_to_cart, buy_now, save_for_later |
| `urgency` | score | none, soft, urgent |
| `financing` | noul | shown or hidden |
| `order.*` | score x5 | price_block, social_proof, specs, shipping_returns, related_items |

Hand-written fragments: twelve for the four choice slots, three urgency banners, one
financing panel, and three single-version panels (`specs`, `shipping_returns`,
`related_items`). Nineteen small fragments in total. Deliberately small.

## Testing

- **Registry:** valid file loads; enum and criteria mismatch rejected; missing default
  rejected.
- **Assembler:** pure-function unit tests over hand-written answer maps covering the
  confidence gate, hiding, ordering ties, and the structural caps. No network.
- **Questions:** compiled request body asserted against the registry, including that every
  slot produced exactly one question and every criteria key survived.
- **End to end:** one recorded Jev response committed as a fixture, so the full path from
  profile to HTML runs offline in CI.
- **Live check:** a single opt-in test, skipped without an API key, that calls Jev once and
  asserts the response parses and every slot received an answer.

## Risks

- **"That is just an if statement."** The strongest objection and the reason C2 exists.
  Mitigation: the free-text box leads the demo, and the right-hand panel shows a real
  probability distribution rather than a verdict.
- **Registry authoring cost.** Good criteria are the actual work; vague variant
  descriptions produce flat distributions and the confidence gate then falls back to
  defaults, which looks like the model doing nothing. Mitigation: the criteria contrast
  concrete shopper situations, and the demo surfaces when the gate fires so a bad
  registry is visible rather than silent.
- **Latency claim.** The roughly 100 ms figure is TypeSafe's documented typical latency,
  not a measurement of this application. The on-screen timer reports observed numbers, and
  no fixed figure is baked into copy.

## Success criteria

1. A shopper description typed live produces a visibly different page from the default.
2. The observed end-to-end time for an uncached profile is under 300 ms on a normal
   connection. **Status: not met as written.** The original target was 300 ms. The
   first two live measurements, taken 2026-09-19 against the real Jev API, were 724 ms
   (`tests/test_live.py`, one batched eleven-question call) and 468.5 ms (a free-text
   profile assembled through the running server). Both are uncached calls, both exceed
   the target, by 2.4x and 1.6x respectively. The honest reason is that `ask()` times
   the full HTTP round trip to Jev, and that round trip dominates the pipeline:
   `build_request`, `assemble`, and `render_page` are pure Python and each run in
   fractions of a millisecond, so there is no local work left to optimize. If this
   criterion is to be kept, it should be revised, and any revised number here is a
   proposal based on exactly two measurements, not a re-measured fact: a target in the
   600-800 ms range would match what has actually been observed so far.
3. The assembler test suite passes with no network access.
4. A viewer can watch the recording and state correctly which four things the model decided.
