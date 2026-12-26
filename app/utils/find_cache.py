"""A tiny in-memory cache whose entries expire. It saves search credits."""
import time


class TTLCache:
    def __init__(self, max_items: int = 200):
        self.max_items = max_items
        self._data: dict = {}

    def get(self, key):
        item = self._data.get(key)
        if item is None:
            return None
        expires, value = item
        if time.monotonic() >= expires:
            del self._data[key]
            return None
        return value

    def set(self, key, value, seconds: float):
        if key not in self._data and len(self._data) >= self.max_items:
            self._data.pop(next(iter(self._data)))  # drop the oldest entry
        self._data[key] = (time.monotonic() + seconds, value)

    def clear(self):
        self._data.clear()
