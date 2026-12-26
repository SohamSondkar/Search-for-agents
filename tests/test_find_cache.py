from app.utils.find_cache import TTLCache


def test_updating_a_key_in_a_full_cache_evicts_nothing():
    cache = TTLCache(max_items=2)
    cache.set("a", 1, 60)
    cache.set("b", 2, 60)
    cache.set("b", 3, 60)
    assert cache.get("a") == 1
    assert cache.get("b") == 3


def test_a_new_key_still_evicts_the_oldest():
    cache = TTLCache(max_items=2)
    for key in "abc":
        cache.set(key, key, 60)
    assert cache.get("a") is None
    assert cache.get("b") == "b" and cache.get("c") == "c"
