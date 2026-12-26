"""TEMPORARY stand-in for M3's injection check. Finds nothing.

Proposed interface: offsets are character positions in `text`.
"""


def check_injection(text: str) -> list[dict]:
    """Return flags like {"reason": str, "start": int, "end": int}."""
    return []
