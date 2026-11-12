from pickui.cache import AnswerCache, fingerprint
from pickui.jev import AnswerMap

A = AnswerMap(choices={}, nouls={}, scores={}, orders={})


def test_fingerprint_is_stable_across_key_order():
    assert fingerprint({"a": 1, "b": 2}) == fingerprint({"b": 2, "a": 1})


def test_different_profiles_fingerprint_differently():
    assert fingerprint({"summary": "x"}) != fingerprint({"summary": "y"})


def test_cache_returns_what_was_stored():
    cache = AnswerCache()
    profile = {"summary": "spec nerd"}
    assert cache.get(profile) is None
    cache.set(profile, A)
    assert cache.get(profile) is A


def test_cache_hit_is_independent_of_key_order():
    cache = AnswerCache()
    cache.set({"a": 1, "b": 2}, A)
    assert cache.get({"b": 2, "a": 1}) is A
