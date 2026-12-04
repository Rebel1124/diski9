"""Citation grounding against provider-reported search metadata (Phase 9 CP9.5-B, D-5-4).

What grounding means here, and what it does not:

* A source URL is **consulted** when the hosted search tool reported it during *this*
  provider call (``web_search_call.action.sources[].url``, or the page URL of an
  ``open_page`` / ``find_in_page`` action). It is **annotated** when it appears only in
  the model's ``url_citation`` annotations, and **none** otherwise.
* Only consulted sources count for credibility tiers, independent source counts,
  evidence classes and adjustment support. Annotation-only sources are weaker
  provenance: kept as context, never sufficient for a non-zero adjustment. Annotations
  alone are never treated as proof that a source was consulted.
* Grounding shows only that the provider reported a URL. It does **not** establish that
  the page supports the specific claim, nor that the claim is true.
* ``metadata_status`` describes what the provider *reported*, not completeness:
  ``reported`` (every search action carried a source list), ``partial`` (some did),
  ``unavailable`` (searches ran but no source list was reported) or ``no_searches``.
  Even ``reported`` does not mean every page the model encountered is known
  (``completeness`` is always ``"not_guaranteed"``).

URL matching is conservative and exact on a normalised key: scheme ``http``/``https``
only (treated alike), lower-case host without ``www.``, default ports removed, no user
information, fragment dropped, ``utm_*``/``gclid``/``fbclid`` tracking parameters
removed, a trailing ``/`` dropped except at the root. Paths keep their case; every other
query parameter is kept in its original order. Malformed URLs, unsupported schemes,
whitespace or control characters never match. No domain-only, prefix or fuzzy matching.

The full normalised metadata is sealed with the run (``record``): checks and later
revision validation use the complete lists; nothing is truncated.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit

CONSULTED, ANNOTATED, NONE = "consulted", "annotated", "none"
BASES = (CONSULTED, ANNOTATED, NONE)
METADATA_STATUSES = ("reported", "partial", "unavailable", "no_searches")
# Metadata beyond this many URLs is treated as unusable (fail closed), never truncated:
# twelve searches report far fewer.
MAX_URLS = 2000
MAX_URL_CHARS = 2000
RECORD_SCHEMA = "match_research.grounding/1"
TRACKING_PARAMS = frozenset({"gclid", "fbclid"})
_BAD_CHARS = re.compile(r"[\s\x00-\x1f\x7f]")


def normalise_url(url) -> str | None:
    """The exact matching key of an http(s) URL, or None when it cannot be matched."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL_CHARS:
        return None
    if _BAD_CHARS.search(url):
        return None
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https"):
        return None
    if "@" in parts.netloc or not parts.hostname:
        return None
    host = parts.hostname.lower().rstrip(".")
    if not host or ".." in host or host.startswith("."):
        return None
    if host.startswith("www."):
        host = host[4:]
    default = {"http": 80, "https": 443}[parts.scheme.lower()]
    netloc = host if port in (None, default) else f"{host}:{port}"
    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/") or "/"
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not (k.lower().startswith("utm_") or k.lower() in TRACKING_PARAMS)
    ]
    return netloc + path + (("?" + urlencode(query, doseq=True)) if query else "")


def domain_of(key: str) -> str:
    """The host of a normalised key (without port)."""
    return key.split("/", 1)[0].split(":", 1)[0]


@dataclass(frozen=True)
class Grounding:
    metadata_status: str
    searches: int
    consulted: tuple[str, ...] = ()  # normalised keys, sorted, unique
    annotated: tuple[str, ...] = ()
    invalid_urls: int = 0  # provider-reported URLs that could not be normalised
    source_retrieval_times: str = "not_provided_by_provider"
    completeness: str = "not_guaranteed"
    _consulted_set: frozenset = field(default=frozenset(), compare=False, repr=False)
    _annotated_set: frozenset = field(default=frozenset(), compare=False, repr=False)

    def __post_init__(self):
        if self.metadata_status not in METADATA_STATUSES:
            raise ValueError(f"unknown grounding metadata status {self.metadata_status!r}")
        if not isinstance(self.searches, int) or self.searches < 0:
            raise ValueError("searches must be a non-negative integer")
        for name in ("consulted", "annotated"):
            vals = getattr(self, name)
            if not isinstance(vals, tuple) or any(normalise_url("https://" + v) != v
                                                  for v in vals):  # fmt: skip
                raise ValueError(f"grounding {name} must hold normalised URL keys")
            if list(vals) != sorted(set(vals)):
                raise ValueError(f"grounding {name} must be sorted and unique")
        object.__setattr__(self, "_consulted_set", frozenset(self.consulted))
        object.__setattr__(self, "_annotated_set", frozenset(self.annotated))

    # ------------------------------------------------------------------ queries
    @property
    def usable(self) -> bool:
        """Whether consulted-source metadata exists at all (fail closed otherwise)."""
        return self.metadata_status in ("reported", "partial")

    def basis(self, url: str) -> str:
        key = normalise_url(url)
        if key is None:
            return NONE
        if key in self._consulted_set:
            return CONSULTED
        if key in self._annotated_set:
            return ANNOTATED
        return NONE

    def consulted_domains(self) -> tuple[str, ...]:
        return tuple(sorted({domain_of(k) for k in self.consulted}))

    # ------------------------------------------------------------------ builders
    @classmethod
    def build(
        cls,
        *,
        searches: int,
        search_sources: list[list[str] | None],
        opened: list[str] = (),
        annotations: list[str] = (),
    ) -> Grounding:
        """From provider metadata: ``search_sources`` has one entry per search action,
        None when the action carried no source list."""
        lists = [s for s in search_sources if s is not None]
        if searches == 0 and not search_sources and not opened:
            status = "no_searches"
        elif not lists and not opened:
            status = "unavailable"
        elif len(lists) == len(search_sources):
            status = "reported"
        else:
            status = "partial"
        raw = [u for s in lists for u in s] + list(opened)
        keys = [normalise_url(u) for u in raw]
        notes = [normalise_url(u) for u in annotations]
        if len(raw) + len(annotations) > MAX_URLS:
            return cls.unavailable(searches)
        invalid = sum(k is None for k in keys) + sum(k is None for k in notes)
        consulted = tuple(sorted({k for k in keys if k}))
        annotated = tuple(sorted({k for k in notes if k} - set(consulted)))
        return cls(status, searches, consulted, annotated, invalid)

    @classmethod
    def unavailable(cls, searches: int = 0) -> Grounding:
        return cls("unavailable", searches)

    # ------------------------------------------------------------------ audit record
    def record(self, evidence_bases: list[dict] | None = None) -> dict:
        """The sealed audit record: complete normalised metadata (never truncated)."""
        return {
            "schema": RECORD_SCHEMA,
            "metadata_status": self.metadata_status,
            "completeness": self.completeness,
            "searches": self.searches,
            "consulted": list(self.consulted),
            "annotated": list(self.annotated),
            "invalid_urls": self.invalid_urls,
            "source_retrieval_times": self.source_retrieval_times,
            "evidence_sources": evidence_bases or [],
            "claim_support": "not_verified",
        }

    @classmethod
    def from_record(cls, d) -> Grounding:
        """Rebuild from a sealed record; raises ValueError when malformed."""
        if not isinstance(d, dict) or d.get("schema") != RECORD_SCHEMA:
            raise ValueError("malformed grounding record")
        expected = {"schema", "metadata_status", "completeness", "searches", "consulted",
                    "annotated", "invalid_urls", "source_retrieval_times",
                    "evidence_sources", "claim_support"}  # fmt: skip
        if set(d) != expected:
            raise ValueError("grounding record has unknown or missing fields")
        if not isinstance(d["consulted"], list) or not isinstance(d["annotated"], list):
            raise ValueError("malformed grounding record")
        return cls(
            d["metadata_status"],
            d["searches"],
            tuple(d["consulted"]),
            tuple(d["annotated"]),
            d["invalid_urls"],
        )


def evidence_bases(grounding: Grounding, evidence) -> list[dict]:
    """Per evidence source: its grounding basis (sealed for audit)."""
    out = []
    for e in evidence:
        for i, s in enumerate(e.sources):
            out.append({"evidence_id": e.id, "index": i, "url": normalise_url(s.url),
                        "basis": grounding.basis(s.url)})  # fmt: skip
    return out


__all__ = [
    "ANNOTATED",
    "BASES",
    "CONSULTED",
    "METADATA_STATUSES",
    "NONE",
    "Grounding",
    "domain_of",
    "evidence_bases",
    "normalise_url",
]
