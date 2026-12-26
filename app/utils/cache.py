"""Small in-memory cache with expiry and a size limit."""
import time


class TTLCache:
    def __init__(self, ttl: float = 300, max_items: int = 100):
        self.ttl, self.max_items = ttl, max_items
        self._items: dict[str, tuple[float, object]] = {}

    def get(self, key: str):
        item = self._items.get(key)
        if item is None:
            return None
        if time.monotonic() >= item[0]:
            del self._items[key]
            return None
        return item[1]

    def set(self, key: str, value: object) -> None:
        self._items.pop(key, None)
        if len(self._items) >= self.max_items:
            del self._items[next(iter(self._items))]  # oldest entry
        self._items[key] = (time.monotonic() + self.ttl, value)

    def clear(self) -> None:
        self._items.clear()
