"""Load and validate the hand-authored slot registry.

The registry is one TOML file. Its `[components.*]` half is a genui-grammar
manifest and is parsed by genui-grammar. Its `[slots.*]` half is pickui's own
and is parsed here. Validation is strict and happens at load time so that a
malformed registry fails on startup rather than halfway through a request.
"""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from genui_grammar import Manifest, PropKind, parse_manifest

RESERVED_SLOT_IDS = frozenset({"order"})
VARIANT_PROP = "variant"
MIN_LEVELS = 2
MAX_LEVELS = 10


class RegistryError(ValueError):
    """Raised when a registry file is structurally invalid."""


@dataclass(frozen=True)
class ChoiceSlot:
    slot_id: str
    component: str
    default: str
    question: str
    criteria: dict[str, str]


@dataclass(frozen=True)
class NoulSlot:
    slot_id: str
    default: bool
    question: str
    criteria: dict[str, str]


@dataclass(frozen=True)
class ScoreSlot:
    slot_id: str
    default: str
    question: str
    levels: tuple[str, ...]


@dataclass(frozen=True)
class Registry:
    manifest: Manifest
    choices: tuple[ChoiceSlot, ...]
    nouls: tuple[NoulSlot, ...]
    scores: tuple[ScoreSlot, ...]
    orders: tuple[ScoreSlot, ...]

    def choice(self, slot_id: str) -> ChoiceSlot | None:
        return next((s for s in self.choices if s.slot_id == slot_id), None)


def _require(spec: dict, key: str, slot_id: str):
    if key not in spec:
        raise RegistryError(f"slot {slot_id!r} must declare a {key}")
    return spec[key]


def _variant_values(manifest: Manifest, slot_id: str, component: str) -> set[str]:
    comp = manifest.get(component)
    if comp is None:
        raise RegistryError(f"slot {slot_id!r} names unknown component {component!r}")
    prop = comp.get(VARIANT_PROP)
    if prop is None or prop.kind is not PropKind.ENUM:
        raise RegistryError(
            f"component {component!r} must declare an enum prop {VARIANT_PROP!r}"
        )
    return set(prop.values)


def _parse_choice(slot_id: str, spec: dict, manifest: Manifest) -> ChoiceSlot:
    component = _require(spec, "component", slot_id)
    default = _require(spec, "default", slot_id)
    question = _require(spec, "question", slot_id)
    criteria = _require(spec, "criteria", slot_id)
    variants = _variant_values(manifest, slot_id, component)
    if set(criteria) != variants:
        raise RegistryError(
            f"slot {slot_id!r} criteria {sorted(criteria)} do not match "
            f"component {component!r} variants {sorted(variants)}"
        )
    if default not in criteria:
        raise RegistryError(f"slot {slot_id!r} default {default!r} is not one of its variants")
    return ChoiceSlot(
        slot_id=slot_id,
        component=component,
        default=default,
        question=question,
        criteria=dict(criteria),
    )


def _parse_noul(slot_id: str, spec: dict) -> NoulSlot:
    default = _require(spec, "default", slot_id)
    if not isinstance(default, bool):
        raise RegistryError(f"slot {slot_id!r} default must be true or false")
    criteria = spec.get("criteria", {})
    if criteria and set(criteria) != {"true", "false"}:
        raise RegistryError(f"slot {slot_id!r} noul criteria must have exactly 'true' and 'false'")
    return NoulSlot(
        slot_id=slot_id,
        default=default,
        question=_require(spec, "question", slot_id),
        criteria=dict(criteria),
    )


def _parse_score(slot_id: str, spec: dict) -> ScoreSlot:
    levels = tuple(_require(spec, "levels", slot_id))
    if not MIN_LEVELS <= len(levels) <= MAX_LEVELS:
        raise RegistryError(
            f"slot {slot_id!r} must declare between {MIN_LEVELS} and {MAX_LEVELS} levels"
        )
    default = _require(spec, "default", slot_id)
    if default not in levels:
        raise RegistryError(f"slot {slot_id!r} default {default!r} is not one of its levels")
    return ScoreSlot(
        slot_id=slot_id,
        default=default,
        question=_require(spec, "question", slot_id),
        levels=levels,
    )


def load_registry(text: str) -> Registry:
    data = tomllib.loads(text)
    manifest = parse_manifest(data)
    slots = data.get("slots", {})

    choices: list[ChoiceSlot] = []
    nouls: list[NoulSlot] = []
    scores: list[ScoreSlot] = []
    orders: list[ScoreSlot] = []

    for slot_id, spec in slots.items():
        if slot_id in RESERVED_SLOT_IDS:
            if "kind" in spec:
                raise RegistryError(f"slot id {slot_id!r} is reserved for ordering scores")
            for panel, panel_spec in spec.items():
                if panel_spec.get("kind") != "score":
                    raise RegistryError(f"ordering slot {panel!r} must have kind = \"score\"")
                orders.append(_parse_score(panel, panel_spec))
            continue

        kind = spec.get("kind")
        if kind == "choice":
            choices.append(_parse_choice(slot_id, spec, manifest))
        elif kind == "noul":
            nouls.append(_parse_noul(slot_id, spec))
        elif kind == "score":
            scores.append(_parse_score(slot_id, spec))
        else:
            raise RegistryError(f"slot {slot_id!r} has unknown slot kind {kind!r}")

    return Registry(
        manifest=manifest,
        choices=tuple(choices),
        nouls=tuple(nouls),
        scores=tuple(scores),
        orders=tuple(orders),
    )


def load_registry_file(path) -> Registry:
    return load_registry(Path(path).read_text(encoding="utf-8"))
