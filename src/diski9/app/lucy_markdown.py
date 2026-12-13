"""Safe rendering of Lucy's light Markdown (CP9.6 Stage 2, finding F).

Lucy's replies are model-generated and therefore untrusted. This renderer turns the small
subset of Markdown she is asked to use into Dash components - never into HTML strings:

* paragraphs (blank lines) and line breaks;
* bulleted lists (``-``, ``*`` or ``•``) and numbered lists (``1.`` or ``1)``);
* ``**bold**`` (or ``__bold__``) and ``*italic*`` (or ``_italic_``).

CP9.6 enhancement F adds links, built as ``html.A`` components (never HTML strings):

* ``[text](url)`` and bare ``http(s)://`` URLs. Only http and https with a real host are
  linked (parsed with ``urllib.parse``); anything else - ``javascript:``, ``data:``,
  ``vbscript:``, protocol-relative ``//host``, encoded or obfuscated schemes, URLs with
  quotes, angle brackets, backslashes, credentials or control characters - stays as
  plain, escaped text. Known tracking parameters (:data:`TRACKING`, ``utm_*``) are removed
  from the presented link only; every other query parameter is kept. Links open in a new
  tab with ``rel="noopener noreferrer nofollow"``. The visible text is the link text, or
  the site name for a bare URL: a full URL is never shown;
* optional :class:`Refs` for sealed research presentation: recognised evidence ids
  ("E7", "(E7)", "E7, E9", "[E7]") become small "source" links to that evidence's
  source, and "fixture <id>" / "match <id>" for the current fixture becomes its name.
  Unknown ids and every other number stay as written. The stored text is never changed.

Everything else stays literal text: headings, images, code, tables and raw HTML are
shown as typed (Dash escapes every string), so nothing can execute or load. The
workspace and the floating assistant both render Lucy's turns through :func:`render`.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import unquote_plus, urlsplit, urlunsplit

from dash import html

MAX_CHARS = 8000  # the stored turn limit; anything longer is already cut there
_BULLET = re.compile(r"^\s{0,3}(?:[-*•])\s+(.*)$")
_NUMBER = re.compile(r"^\s{0,3}(\d{1,3})[.)]\s+(.*)$")
# bold first (two markers), then italics (one marker) that is not part of a word or a list
_INLINE = re.compile(
    r"(\*\*(?=\S)(.+?)(?<=\S)\*\*"  # **bold**
    r"|__(?=\S)(.+?)(?<=\S)__"  # __bold__
    r"|(?<![\w*])\*(?=\S)([^*]+?)(?<=\S)\*(?![\w*])"  # *italic*
    r"|(?<![\w_])_(?=\S)([^_]+?)(?<=\S)_(?![\w_]))"  # _italic_
)


# ------------------------------------------------------------------------ links
REL = "noopener noreferrer nofollow"
MAX_URL = 2000
# known tracking parameters only (owner clarification 8); functional parameters stay
TRACKING = frozenset({"fbclid", "gclid", "mc_cid", "mc_eid", "ref_src", "igshid", "msclkid",
                      "_hsenc", "_hsmi", "yclid"})  # fmt: skip
_HOST = re.compile(r"^[a-z0-9](?:[a-z0-9-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]*[a-z0-9])?)+$")
_UNSAFE = set('"<>\\`{}|^')


def _tracking(key: str) -> bool:
    k = unquote_plus(key).strip().lower()
    return k.startswith("utm_") or k in TRACKING


def safe_href(url: str | None) -> str | None:
    """The presented href for ``url``: http(s) with a real host and no credentials,
    known tracking parameters removed; ``None`` for anything else (shown as text)."""
    if not isinstance(url, str):
        return None
    u = url.strip()
    if not u or len(u) > MAX_URL or not u[:8].lower().startswith(("http://", "https://")):
        return None
    if any(ch in _UNSAFE or ch.isspace() or unicodedata.category(ch).startswith("C")
           for ch in u):  # fmt: skip
        return None
    try:
        parts = urlsplit(u)
        host = parts.hostname or ""
        parts.port  # noqa: B018 - raises ValueError for a malformed port
    except ValueError:
        return None
    if parts.scheme.lower() not in ("http", "https") or "@" in parts.netloc:
        return None
    if not _HOST.match(host):
        return None
    query = "&".join(q for q in parts.query.split("&") if q and not _tracking(q.split("=")[0]))
    return urlunsplit((parts.scheme.lower(), parts.netloc, parts.path, query, parts.fragment))


def site_name(href: str) -> str:
    """The site a link goes to, as shown for a bare URL ("bbc.co.uk")."""
    host = (urlsplit(href).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _looks_like_url(text: str) -> bool:
    t = text.strip().lower()
    return "://" in t or t.startswith("www.") or bool(_PATHLIKE.match(t))


def link(text: str | None, url: str | None):
    """An ``html.A`` for a safe ``url`` (visible text: ``text``, or the site name when
    ``text`` is empty or itself a URL), or ``None`` when the URL is not allowed."""
    href = safe_href(url)
    if href is None:
        return None
    shown = (text or "").strip()
    if not shown or _looks_like_url(shown):
        shown = site_name(href)
    return html.A(shown, href=href, target="_blank", rel=REL, className="lucy-link")


@dataclass(frozen=True)
class Refs:
    """Presentation references for sealed research text. ``evidence``: recognised
    evidence id -> {"url", "title"} (only ids in that run's evidence list); ``fixture``:
    (current fixture id, its label)."""

    evidence: dict = field(default_factory=dict)
    fixture: tuple | None = None


def _chip(ev_id: str, item: dict):
    title = item.get("title") or "Evidence"
    href = safe_href(item.get("url"))
    attrs = {"title": title, "aria-label": f"Source: {title}", "data-evidence": ev_id}
    if href is None:
        return html.Span("source", className="lucy-cite", **attrs)
    return html.A("source", href=href, target="_blank", rel=REL, className="lucy-cite",
                  **attrs)  # fmt: skip


# a Markdown link (one level of nested brackets or parentheses), a bare URL, an evidence
# reference group, or an internal fixture id; checked in that order at each position
_URL_IN = r"[^\s()<>]+(?:\([^\s()<>]*\)[^\s()<>]*)*"
_MDLINK = r"\[(?P<lt>(?:[^\[\]\n]|\[[^\[\]\n]*\])+)\]\(\s*(?P<lu>" + _URL_IN + r")\s*\)"
_BARE_RE = r"(?i:https?)://[^\s<>\"'`\[\]{}|\\^*]+"
_BARE = re.compile(_BARE_RE)
_PATHLIKE = re.compile(r"^[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/?#:]\S*)?$")  # "bbc.co.uk/sport"
_FIXTURE = r"(?P<fx>\b(?i:fixture|match)\s+(?:(?i:id)\s+)?#?(?P<fid>\d{3,12})\b)"
_GENERIC_ID = r"E\d{1,4}"  # an evidence-style id that may be unknown (left as written)


@lru_cache(maxsize=64)
def _patterns(known: tuple[str, ...]) -> tuple[re.Pattern, re.Pattern]:
    """The token pattern and the single-id pattern for one run's evidence ids. Ids are
    matched exactly (case-sensitive, whole words); generic "E<n>" ids are recognised as
    part of a group only so that an unknown one can be left exactly as written."""
    alts = [re.escape(i) for i in sorted(known, key=len, reverse=True)] + [_GENERIC_ID]
    one = r"(?<![\w-])(?:" + "|".join(alts) + r")(?![\w-])"
    sep = r"\s*(?:,|;|&|\band\b)\s*"
    group = (r"(?P<eg>[(\[]\s*" + one + "(?:" + sep + one + r")*\s*[)\]]"
             r"|" + one + "(?:" + sep + one + ")*)")  # fmt: skip
    tokens = re.compile(
        "(?P<md>" + _MDLINK + ")|(?P<bare>" + _BARE_RE + ")|" + group + "|" + _FIXTURE
    )
    return tokens, re.compile("(" + one + ")")


_PH = "\ue000"  # placeholders stand in for links while emphasis is parsed
_PH_RE = re.compile(_PH + "([\ue100-\uf8ff])")
_PUA = re.compile("[\ue000-\uf8ff]")


def _trim_bare(url: str) -> tuple[str, str]:
    """A bare URL without trailing sentence punctuation (and an unbalanced ")")."""
    tail = ""
    while url and (url[-1] in ".,;:!?'\"" or (url[-1] == ")" and url.count("(") < url.count(")"))):
        tail = url[-1] + tail
        url = url[:-1]
    return url, tail


def _evidence_group(text: str, refs: Refs, one: re.Pattern) -> list | None:
    """Chips for the recognised ids of one group; None when none is recognised (the
    group then stays exactly as written)."""
    ids = one.findall(text)
    known = [i for i in ids if i in refs.evidence]
    if not known:
        return None
    if len(known) == len(ids):  # every id recognised: chips replace the whole group
        out: list = []
        for k, i in enumerate(known):
            if k:
                out.append(" ")
            out.append(_chip(i, refs.evidence[i]))
        return out
    out, pos = [], 0  # mixed: only the recognised ids change; unknown ones stay text
    for m in one.finditer(text):
        if m.group(1) in refs.evidence:
            out += [text[pos : m.start()], _chip(m.group(1), refs.evidence[m.group(1)])]
            pos = m.end()
    out.append(text[pos:])
    return [x for x in out if x != ""]


def _protect(text: str, refs: Refs | None) -> tuple[str, list]:
    """``text`` with each link, evidence chip group and fixture reference replaced by a
    placeholder, and the components they stand for."""
    parts: list = []
    out: list[str] = []
    pos = 0

    def hold(kids) -> str:
        parts.append(kids)
        return _PH + chr(0xE100 + len(parts) - 1)

    known = tuple(sorted(refs.evidence)) if refs is not None and refs.evidence else ()
    tokens, one = _patterns(known)
    for m in tokens.finditer(text):
        rep = None
        if m.group("md"):
            a = link(m.group("lt"), m.group("lu"))
            rep = hold([a]) if a is not None else None
        elif m.group("bare"):
            url, tail = _trim_bare(m.group("bare"))
            a = link(None, url)
            rep = hold([a]) + tail if a is not None else None
        elif m.group("eg") and refs is not None and refs.evidence:
            kids = _evidence_group(m.group("eg"), refs, one)
            rep = hold(kids) if kids else None
        elif m.group("fx") and refs is not None and refs.fixture:
            fid, label = refs.fixture
            if m.group("fid") == str(fid):
                rep = hold([label])
        if rep is None or len(parts) > 0x17FF:
            continue
        out.append(text[pos : m.start()])
        out.append(rep)
        pos = m.end()
    out.append(text[pos:])
    return "".join(out), parts


def _expand(nodes: list, parts: list) -> list:
    out: list = []
    for n in nodes:
        if isinstance(n, str):
            pos = 0
            for m in _PH_RE.finditer(n):
                if m.start() > pos:
                    out.append(n[pos : m.start()])
                out.extend(parts[ord(m.group(1)) - 0xE100])
                pos = m.end()
            if pos < len(n):
                out.append(n[pos:])
        else:
            kids = n.children if isinstance(n.children, list) else [n.children]
            n.children = _expand(kids, parts)
            out.append(n)
    merged: list = []  # adjacent strings join, so plain text stays one string
    for x in out:
        if isinstance(x, str) and merged and isinstance(merged[-1], str):
            merged[-1] += x
        else:
            merged.append(x)
    return merged


def _emphasis(text: str) -> list:
    """Bold and italic spans of one line; everything else is plain (escaped) text."""
    out: list = []
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            out.append(text[pos : m.start()])
        bold = m.group(2) or m.group(3)
        if bold is not None:
            out.append(html.Strong(_emphasis(bold)))
        else:
            out.append(html.Em(m.group(4) or m.group(5)))
        pos = m.end()
    if pos < len(text):
        out.append(text[pos:])
    return out


def inline(text: str, refs: Refs | None = None) -> list:
    """One line: links (and, with ``refs``, evidence chips and the current fixture's
    name), bold and italic; everything else is plain (escaped) text."""
    text = _PUA.sub("", text or "")
    protected, parts = _protect(text, refs)
    return _expand(_emphasis(protected), parts)


def prose(value: str | None, refs: Refs | None = None) -> list:
    """Research prose (summary, reasons, "What could change this", findings) for an
    inline container: one flowing text with links, chips and emphasis."""
    return inline(" ".join((value or "").split()), refs)


def _lines(lines: list[str], refs: Refs | None = None) -> list:
    out: list = []
    for k, line in enumerate(lines):
        if k:
            out.append(html.Br())
        out.extend(inline(line.strip(), refs))
    return out


def render(text: str | None, refs: Refs | None = None) -> list:
    """Paragraphs and lists as Dash components (an empty reply renders nothing)."""
    t = (text or "")[:MAX_CHARS].replace("\r\n", "\n").replace("\r", "\n")
    blocks: list = []
    para: list[str] = []
    items: list = []
    kind: str | None = None  # "ul" | "ol" while a list is open

    def flush_para():
        if para:
            blocks.append(html.P(_lines(para, refs)))
            para.clear()

    def flush_list():
        nonlocal kind
        if items:
            tag = html.Ul if kind == "ul" else html.Ol
            blocks.append(tag([html.Li(i) for i in items]))
            items.clear()
        kind = None

    for raw in t.split("\n"):
        b, n = _BULLET.match(raw), _NUMBER.match(raw)
        if not raw.strip():
            flush_para()
            flush_list()
        elif b or n:
            flush_para()
            want = "ul" if b else "ol"
            if kind != want:
                flush_list()
                kind = want
            items.append(inline((b.group(1) if b else n.group(2)).strip(), refs))
        elif items and raw.startswith(("  ", "\t")):
            items[-1] = [*items[-1], " ", *inline(raw.strip(), refs)]  # list item continuation
        else:
            flush_list()
            para.append(raw)
    flush_para()
    flush_list()
    return blocks


__all__ = ["REL", "TRACKING", "Refs", "inline", "link", "render", "prose", "safe_href", "site_name"]
