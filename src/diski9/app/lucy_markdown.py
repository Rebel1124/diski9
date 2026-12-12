"""Safe rendering of Lucy's light Markdown (CP9.6 Stage 2, finding F).

Lucy's replies are model-generated and therefore untrusted. This renderer turns the small
subset of Markdown she is asked to use into Dash components - never into HTML strings:

* paragraphs (blank lines) and line breaks;
* bulleted lists (``-``, ``*`` or ``•``) and numbered lists (``1.`` or ``1)``);
* ``**bold**`` (or ``__bold__``) and ``*italic*`` (or ``_italic_``).

Everything else stays literal text: headings, links, images, code, tables and raw HTML are
shown as typed (Dash escapes every string), so nothing can execute, load or navigate. The
workspace and the floating assistant both render Lucy's turns through :func:`render`.
"""

from __future__ import annotations

import re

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


def inline(text: str) -> list:
    """Bold and italic spans of one line; everything else is plain (escaped) text."""
    out: list = []
    pos = 0
    for m in _INLINE.finditer(text):
        if m.start() > pos:
            out.append(text[pos : m.start()])
        bold = m.group(2) or m.group(3)
        if bold is not None:
            out.append(html.Strong(inline(bold)))
        else:
            out.append(html.Em(m.group(4) or m.group(5)))
        pos = m.end()
    if pos < len(text):
        out.append(text[pos:])
    return out


def _lines(lines: list[str]) -> list:
    out: list = []
    for k, line in enumerate(lines):
        if k:
            out.append(html.Br())
        out.extend(inline(line.strip()))
    return out


def render(text: str | None) -> list:
    """Paragraphs and lists as Dash components (an empty reply renders nothing)."""
    t = (text or "")[:MAX_CHARS].replace("\r\n", "\n").replace("\r", "\n")
    blocks: list = []
    para: list[str] = []
    items: list = []
    kind: str | None = None  # "ul" | "ol" while a list is open

    def flush_para():
        if para:
            blocks.append(html.P(_lines(para)))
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
            items.append(inline((b.group(1) if b else n.group(2)).strip()))
        elif items and raw.startswith(("  ", "\t")):
            items[-1] = [*items[-1], " ", *inline(raw.strip())]  # list item continuation
        else:
            flush_list()
            para.append(raw)
    flush_para()
    flush_list()
    return blocks


__all__ = ["inline", "render"]
