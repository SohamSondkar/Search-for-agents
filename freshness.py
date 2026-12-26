"""Dates and version numbers."""
import re
from datetime import datetime, timezone

UNKNOWN_DATE_SCORE = 0.4
VERSION = re.compile(r"(?<![\d.])v?(\d{1,2}\.\d{1,2})(?:\.\d{1,3})?(?![\d])", re.IGNORECASE)


def parse_date(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        date = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return date if date.tzinfo else date.replace(tzinfo=timezone.utc)


def freshness_score(published: str | None, now: datetime | None = None) -> float:
    """1.0 for today, 0.5 after one year. Unknown dates get a middle-low score."""
    date = parse_date(published)
    if date is None:
        return UNKNOWN_DATE_SCORE
    now = now or datetime.now(timezone.utc)
    age_days = max((now - date).days, 0)
    return 1 / (1 + age_days / 365)


def versions_in(text: str) -> set[str]:
    """'Python 3.12.1' and '/v3.12/' both give {'3.12'}."""
    return set(VERSION.findall(text))


# A name followed by a whole number: "Node.js 22", "nodejs-22", "Java v17"
MAJOR = re.compile(r"\b([a-z][a-z.+#]*)[ _/-]v?(\d{1,3})(?![\d]|\.\d)", re.IGNORECASE)


def major_versions(text: str) -> dict[str, set[str]]:
    """"Node.js 22 vs Node 24" gives {"node": {"22", "24"}}."""
    found: dict[str, set[str]] = {}
    for name, number in MAJOR.findall(text):
        key = name.lower().replace(".", "")
        if len(key) > 4 and key.endswith("js"):
            key = key[:-2]
        found.setdefault(key, set()).add(number)
    return found


def version_mismatch(query: str, title_and_url: str) -> bool:
    """True when the query names a version and the result names only other versions."""
    wanted = versions_in(query)
    found = versions_in(title_and_url)
    if wanted and found and not wanted & found:
        return True
    found_majors = major_versions(title_and_url)
    return any(name in found_majors and not numbers & found_majors[name]
               for name, numbers in major_versions(query).items())
