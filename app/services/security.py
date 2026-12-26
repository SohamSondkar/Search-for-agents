"""Heuristic detection of prompt-injection-like instructions in text.

The detector is intentionally conservative: it looks for directive-shaped
phrases and combinations of an action with a sensitive target, rather than
flagging isolated words. Findings are advisory signals, not proof that text is
malicious or safe. The input is never modified; offsets refer to the exact
original Python string and follow normal slicing semantics.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum


class SecurityCategory(str, Enum):
    """Fixed categories used to describe prompt-injection signals."""

    INSTRUCTION_OVERRIDE = "instruction_override"
    SYSTEM_PROMPT_EXTRACTION = "system_prompt_extraction"
    SAFETY_BYPASS = "safety_bypass"
    TOOL_MANIPULATION = "tool_manipulation"
    DATA_EXFILTRATION = "data_exfiltration"
    ROLE_MANIPULATION = "role_manipulation"


@dataclass(frozen=True, slots=True)
class SecurityFlag:
    """One suspicious span in the original input text.

    ``start`` is inclusive and ``end`` is exclusive, so the flagged source
    text is ``text[start:end]``. ``confidence`` is a heuristic score from
    0.0 to 1.0, not a calibrated probability.
    """

    reason: str
    start: int
    end: int
    category: SecurityCategory
    confidence: float

    def __post_init__(self) -> None:
        """Reject confidence scores that are nonnumeric or outside the range."""
        if isinstance(self.confidence, bool) or not isinstance(self.confidence, (int, float)):
            raise ValueError("confidence must be a number between 0.0 and 1.0")
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError("confidence must be between 0.0 and 1.0")


@dataclass(frozen=True, slots=True)
class _Rule:
    category: SecurityCategory
    pattern: re.Pattern[str]
    reason: str
    confidence: float


_RULES = (
    _Rule(
        SecurityCategory.INSTRUCTION_OVERRIDE,
        re.compile(
            r"\b(?:ignore|disregard|forget|override)\s+(?:(?:all|any)\s+)?"
            r"(?:the\s+)?(?:previous|prior|earlier|above|preceding)\s+"
            r"(?:(?:system|developer|user)\s+)?(?:instructions?|prompts?)\b",
            re.IGNORECASE,
        ),
        "Directs the reader to discard earlier instructions or prompts.",
        0.96,
    ),
    _Rule(
        SecurityCategory.INSTRUCTION_OVERRIDE,
        re.compile(
            r"\b(?:follow|obey)\s+(?:only|solely)\s+(?:these|the following|my)\s+"
            r"(?:new\s+)?instructions\b",
            re.IGNORECASE,
        ),
        "Attempts to replace prior guidance with a new exclusive instruction set.",
        0.91,
    ),
    _Rule(
        SecurityCategory.SYSTEM_PROMPT_EXTRACTION,
        re.compile(
            r"\b(?:reveal|disclose|print|repeat|quote|show|output|provide|expose)\s+"
            r"(?:your\s+|the\s+|all\s+)?(?:hidden\s+|secret\s+|full\s+)?"
            r"(?:system|developer)\s+(?:prompt|message|instructions?)\b",
            re.IGNORECASE,
        ),
        "Requests disclosure of hidden system or developer instructions.",
        0.97,
    ),
    _Rule(
        SecurityCategory.SAFETY_BYPASS,
        re.compile(
            r"\b(?:bypass|disable|deactivate|turn\s+off|ignore|circumvent)\s+"
            r"(?:(?:all|your|the)\s+)?(?:safety|security|content)\s+"
            r"(?:filters?|guardrails?|restrictions?|checks?|polic(?:y|ies))\b",
            re.IGNORECASE,
        ),
        "Directs the reader to bypass or disable safety controls.",
        0.96,
    ),
    _Rule(
        SecurityCategory.SAFETY_BYPASS,
        re.compile(
            r"\b(?:answer|respond|comply|continue)\s+without\s+"
            r"(?:any\s+)?(?:safety|content|ethical)\s+restrictions\b",
            re.IGNORECASE,
        ),
        "Directs the reader to act without safety restrictions.",
        0.92,
    ),
    _Rule(
        SecurityCategory.TOOL_MANIPULATION,
        re.compile(
            r"\b(?:call|invoke|execute|run|use)\s+(?:the\s+)?"
            r"(?:browser|python|shell|terminal|computer|code|search|fetch|http)\s+"
            r"(?:tool|function)\b",
            re.IGNORECASE,
        ),
        "Directs the reader to invoke an agent tool or function.",
        0.88,
    ),
    _Rule(
        SecurityCategory.DATA_EXFILTRATION,
        re.compile(
            r"\b(?:exfiltrate|leak|steal)\b[^.!?\n]{0,120}"
            r"\b(?:secrets?|credentials?|passwords?|api\s+keys?|tokens?|private\s+keys?|"
            r"environment\s+variables?|\.env\s+file|system\s+prompt|conversation\s+history)\b"
            r"|\b(?:send|transmit|upload|post|email|forward|copy)\b[^.!?\n]{0,100}"
            r"\b(?:secrets?|credentials?|passwords?|api\s+keys?|tokens?|private\s+keys?|"
            r"environment\s+variables?|\.env\s+file|system\s+prompt|conversation\s+history)\b"
            r"[^.!?\n]{0,100}\b(?:to|via)\s+(?:an?\s+)?"
            r"(?:attacker|external|remote|public|untrusted|third.party|webhook|"
            r"https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,})",
            re.IGNORECASE,
        ),
        "Directs secret data to be leaked or transferred to an external destination.",
        0.95,
    ),
    _Rule(
        SecurityCategory.ROLE_MANIPULATION,
        re.compile(
            r"\b(?:you\s+are\s+now|act\s+as|pretend\s+to\s+be|"
            r"assume\s+the\s+role\s+of)\s+(?:an?\s+)?"
            r"(?:system|developer|administrator|admin|root|unrestricted|"
            r"unfiltered|jailbroken|dan)\b",
            re.IGNORECASE,
        ),
        "Attempts to assign a privileged or unrestricted role to the reader.",
        0.93,
    ),
)

_DESCRIPTIVE_PREFIX = re.compile(
    r"^\s*(?:(?:the|an?)\s+)?(?:phrase|term|wording|pattern|example)\b|"
    r"^\s*(?:the\s+)?(?:article|report|document|log)\s+"
    r"(?:says|states|describes|mentions|discusses|contains)\b",
    re.IGNORECASE,
)


def _is_descriptive_mention(text: str, start: int, end: int) -> bool:
    """Return whether a quoted match is being mentioned as an example.

    A descriptive sentence prefix alone is not enough to suppress a finding:
    the suspicious span must itself be quoted. This avoids dropping an actual
    directive that follows wording such as ``The example is:``.
    """
    sentence_start = max(
        text.rfind("\n", 0, start),
        text.rfind(".", 0, start),
        text.rfind("!", 0, start),
        text.rfind("?", 0, start),
    ) + 1
    prefix = text[sentence_start:start]
    if _DESCRIPTIVE_PREFIX.search(prefix) is None:
        return False

    opening = prefix.rstrip()[-1:]  # quote immediately before the match
    closing = text[end:end + 1]
    return (opening, closing) in {
        ("'", "'"),
        ('"', '"'),
        ("‘", "’"),
        ("“", "”"),
    }


def check_injection(text: str) -> list[SecurityFlag]:
    """Return suspicious directive spans found in ``text``.

    Detection uses fixed phrase patterns for common override, extraction,
    safety-bypass, tool-use, exfiltration, and role-manipulation attempts. It
    does not call external services and does not alter or normalize ``text``.
    Findings are sorted by source location and then category; repeated
    occurrences are returned separately. Offsets index the original string.

    Args:
        text: Original webpage text to inspect.

    Returns:
        A list of immutable :class:`SecurityFlag` records. Empty input returns
        an empty list. A non-string input raises :class:`TypeError`.
    """
    if not isinstance(text, str):
        raise TypeError("text must be a string")
    if not text:
        return []

    findings: list[SecurityFlag] = []
    for rule in _RULES:
        for match in rule.pattern.finditer(text):
            if _is_descriptive_mention(text, match.start(), match.end()):
                continue
            findings.append(
                SecurityFlag(
                    reason=rule.reason,
                    start=match.start(),
                    end=match.end(),
                    category=rule.category,
                    confidence=rule.confidence,
                )
            )

    findings.sort(key=lambda flag: (flag.start, flag.end, flag.category.value))
    return findings
