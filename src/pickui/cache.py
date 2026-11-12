"""In-process cache of answer maps, keyed on the shopper profile.

Answer maps are cached rather than rendered pages, so editing a fragment or an
assembler rule takes effect without spending another Jev call.
"""

import hashlib
import json

from .jev import AnswerMap


def fingerprint(profile: dict) -> str:
    canonical = json.dumps(profile, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class AnswerCache:
    def __init__(self) -> None:
        self._entries: dict[str, AnswerMap] = {}

    def get(self, profile: dict) -> AnswerMap | None:
        return self._entries.get(fingerprint(profile))

    def set(self, profile: dict, answers: AnswerMap) -> None:
        self._entries[fingerprint(profile)] = answers
