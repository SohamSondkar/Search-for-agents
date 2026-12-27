"""Scores search results: text match, provider rank, authority and freshness."""
import math
import re
from collections import Counter
from datetime import datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from app.schemas.models import FindResult, SearchHit
from app.services.freshness import freshness_score, version_mismatch

# Starting weights. Tune them on the practice tasks, never for one specific answer.
W_TEXT, W_PROVIDER, W_AUTHORITY, W_FRESH = 0.30, 0.15, 0.40, 0.15

AUTHORITY = {
    "official": 1.0, "official_repository": 0.9, "standard": 1.0, "government": 0.95, "documentation": 0.85,
    "repository": 0.75, "registry": 0.75, "academic": 0.75, "reference": 0.65,
    "web": 0.45, "community": 0.4, "blog": 0.25,
}

KNOWN_HOSTS = {
    "standard": ("ietf.org", "rfc-editor.org", "w3.org", "whatwg.org", "iso.org"),
    "repository": ("github.com", "gitlab.com"),
    "registry": ("pypi.org", "npmjs.com", "crates.io", "rubygems.org"),
    "reference": ("wikipedia.org",),
    "community": ("stackoverflow.com", "stackexchange.com", "reddit.com", "quora.com"),
    "blog": ("medium.com", "dev.to", "blogspot.com", "wordpress.com", "substack.com",
             "github.io", "hashnode.dev"),
}

STOPWORDS = {"a", "an", "and", "are", "at", "be", "by", "do", "does", "for", "from", "how",
             "in", "is", "it", "latest", "of", "on", "or", "the", "to", "what", "when",
             "which", "who", "with"}

# Words that say what KIND of page is wanted, not what it is about
DOC_WORDS = {"docs", "documentation"}
DOC_BONUS = 0.25
MAX_PER_SITE = 2
W_ROLE = 0.2

# What different readers usually care about. General vocabulary only, no task answers.
ROLE_FOCUS = {
    ("finance", "financial", "accountant", "accounting", "cfo", "procurement"):
        "pricing price cost billing plans",
    ("engineer", "engineering", "developer", "devops", "architect"):
        "documentation api limits implementation technical",
    ("security", "compliance", "auditor", "privacy"):
        "security compliance encryption vulnerability certification",
    ("legal", "lawyer", "counsel", "attorney"):
        "law legal terms regulation court",
}

TRACKING = ("utm_", "fbclid", "gclid")
CLICKBAIT = re.compile(r"\b(top \d+|\d+ best|best \d+|you won'?t believe|ultimate guide)\b", re.I)


def tokenize(text: str) -> list[str]:
    return [w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS]


def bm25(query: str, documents: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    """Classic keyword scoring: rare query words count more, long documents count less."""
    docs = [Counter(tokenize(d)) for d in documents]
    if not docs:
        return []
    lengths = [sum(d.values()) for d in docs]
    average = sum(lengths) / len(docs) or 1
    scores = [0.0] * len(docs)
    for word in set(tokenize(query)):
        with_word = sum(1 for d in docs if word in d)
        # "1 +" keeps the weight positive even when we only have a few documents
        idf = math.log(1 + (len(docs) - with_word + 0.5) / (with_word + 0.5))
        for i, doc in enumerate(docs):
            count = doc[word]
            if count:
                norm = k1 * (1 - b + b * lengths[i] / average)
                scores[i] += idf * count * (k1 + 1) / (count + norm)
    return scores


def canonical_url(url: str) -> str:
    """The same page written two ways should count once."""
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
                       if not k.lower().startswith(TRACKING)])
    return urlunsplit(("https", host, parts.path.rstrip("/"), query, ""))


def _matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith("." + domain)


def _main_name(host: str) -> str:
    """docs.python.org -> python, bbc.co.uk -> bbc"""
    labels = host.split(".")
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in ("co", "com", "org", "net", "ac", "gov"):
        return labels[-3]
    return labels[-2] if len(labels) >= 2 else host


def site_names(query: str) -> set[str]:
    """Words a site could be named after: "Node.js" gives node, js and nodejs."""
    joined = re.findall(r"\w+(?:[.\-]\w+)+", query.lower())
    return set(tokenize(query)) | {re.sub(r"[.\-]", "", word) for word in joined}


def source_type(query: str, url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.")
    labels = host.split(".")

    # A code organisation named after the thing, e.g. github.com/flask/...
    owner = parts.path.strip("/").split("/")[0].lower()
    if host in KNOWN_HOSTS["repository"] and owner in site_names(query):
        return "official_repository"

    for kind, domains in KNOWN_HOSTS.items():
        if any(_matches(host, d) for d in domains):
            return kind
    if "gov" in labels[-2:]:
        return "government"
    if "edu" in labels[-2:] or "ac" in labels[-2:] or _matches(host, "arxiv.org"):
        return "academic"
    # The query names the site itself, e.g. "python" -> python.org
    if _main_name(host) in site_names(query) and labels[-1] in ("org", "com", "io", "dev", "net", "ai"):
        return "official"
    # A subdomain named after the thing searched for, e.g. "flask" -> flask.example.org
    if len(labels) >= 3 and labels[0] in site_names(query):
        return "documentation"
    if labels[0] in ("docs", "developer", "developers") or "readthedocs" in host \
            or parts.path.startswith("/docs"):
        return "documentation"
    if labels[0] == "blog" or parts.path.startswith("/blog"):
        return "blog"
    return "web"


def limit_per_site(results: list[FindResult]) -> list[FindResult]:
    """Keep one website from filling the top. Extra pages move to the end, not away."""
    first, extra, seen = [], [], Counter()
    for result in results:
        parts = urlsplit(result.url)
        site = (parts.hostname or "").removeprefix("www.")
        if site in KNOWN_HOSTS["repository"]:  # each project counts separately
            site += "/" + parts.path.strip("/").split("/")[0].lower()
        seen[site] += 1
        (first if seen[site] <= MAX_PER_SITE else extra).append(result)
    return first + extra


def role_focus(role: str | None) -> str:
    """Words to look for on behalf of this role. Unknown roles use their own name."""
    words = tokenize(role or "")
    extra = [focus for names, focus in ROLE_FOCUS.items() if set(names) & set(words)]
    return " ".join(words + extra)


def rank(query: str, hits: list[SearchHit], now: datetime | None = None,
         role: str | None = None) -> list[FindResult]:
    unique: dict[str, SearchHit] = {}
    for hit in hits:
        unique.setdefault(canonical_url(hit.url), hit)
    hits = list(unique.values())

    wants_docs = bool(DOC_WORDS & set(tokenize(query)))
    topic = " ".join(w for w in tokenize(query) if w not in DOC_WORDS)
    text_scores = bm25(topic, [f"{h.title} {h.title} {h.snippet}" for h in hits])  # title counts twice
    best_text = max(text_scores, default=0) or 1
    role_scores = bm25(role_focus(role), [f"{h.title} {h.snippet} {h.url}" for h in hits])
    best_role = max(role_scores, default=0) or 1

    results, order = [], []
    for position, (hit, text_score) in enumerate(zip(hits, text_scores)):
        kind = source_type(query, hit.url)
        score = (W_TEXT * text_score / best_text
                 + W_PROVIDER * (1 - position / len(hits))
                 + W_AUTHORITY * AUTHORITY[kind]
                 + W_FRESH * freshness_score(hit.published, now))
        score += W_ROLE * role_scores[position] / best_role
        if wants_docs and kind in ("official", "documentation"):
            score += DOC_BONUS
        if CLICKBAIT.search(hit.title):
            score -= 0.1
        if version_mismatch(query, f"{hit.title} {urlsplit(hit.url).path}"):
            score -= 0.2
        order.append(score)
        results.append(FindResult(
            title=hit.title, url=hit.url, snippet=hit.snippet, published=hit.published,
            source_type="repository" if kind == "official_repository" else kind,
            score=round(min(max(score, 0.0), 1.0), 3),
        ))
    best_first = sorted(range(len(results)), key=order.__getitem__, reverse=True)
    return limit_per_site([results[i] for i in best_first])
