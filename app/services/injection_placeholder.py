"""TEMPORARY stand-in for M3's app/services/security.py. Finds nothing."""
from dataclasses import dataclass


@dataclass
class SecurityFlag:
    reason: str
    start: int  # inclusive offset in the slice content
    end: int  # exclusive
    category: str
    confidence: float


def check_injection(text: str) -> list[SecurityFlag]:
    return []
