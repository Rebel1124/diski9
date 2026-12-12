"""Plain-language presentation of a sealed research recovery record (CP9.6 Stage 2, WP2.3).

Read-only. Recovery (P9-C2A-RELIABILITY, ``match_research.recovery``) excludes invalid
evidence, drops dependent citations, removes effects the remaining evidence cannot carry,
and replaces narrative sentences that named excluded evidence with a visible marker such
as ``[Removed in recovery: relied on excluded evidence E1.]``. The sealed record and its
hash are never changed here: this module only explains what the record already says, so
the owner can tell which adjustment remains active, what was withdrawn and why.
"""

from __future__ import annotations

import re

MARKER = re.compile(r"\s*\[Removed in recovery: relied on excluded evidence ([^\]]+?)\.\]")
ADJUSTMENT_REMOVED = re.compile(
    r"\s*\[Recovery: an adjustment was removed; see the recovery record\.\]"
)
SUMMARY_TAIL = re.compile(
    r"\s*\[Recovered: invalid evidence was excluded; see the recovery record\.\]"
)
_WHERE = re.compile(r"^categories\.([a-z_]+)\.")

# why an evidence item was excluded, in words (validator and recovery codes)
REASONS = {
    "post_kickoff": "its source was dated after kick-off",
    "published_after_analysis_cutoff": "its source was published after the research cut-off",
    "implausible_date": "its source date could not be trusted",
    "blocked_domain": "its source is on the blocked list",
    "ungrounded_source": "its source could not be matched to the pages Lucy actually read",
    "market_content": "it described betting-market information, which research may not use",
    "unknown_evidence_ref": "Lucy cited an evidence item that does not exist",
}


def reason_words(code: str | None) -> str:
    code = code or ""
    if code.startswith("invalid_evidence"):
        return "the evidence item was incomplete or malformed"
    return REASONS.get(code, "it did not pass the evidence checks")


def clean(text: str | None) -> tuple[str, list[str], bool]:
    """``text`` without recovery markers (for display only), the evidence ids the markers
    named, and whether any marker was present. The sealed text is not modified."""
    t = text or ""
    ids = []
    for m in MARKER.finditer(t):
        ids += [i.strip() for i in m.group(1).split(",") if i.strip()]
    found = bool(ids) or bool(ADJUSTMENT_REMOVED.search(t)) or bool(SUMMARY_TAIL.search(t))
    t = SUMMARY_TAIL.sub("", ADJUSTMENT_REMOVED.sub("", MARKER.sub("", t)))
    return " ".join(t.split()), sorted(set(ids)), found


def _excluded_reasons(reasons) -> dict[str, str]:
    """The sealed record's validator exclusions (``excluded``: code and ``evidence.<id>``)."""
    out = {}
    for r in reasons or []:
        code, where = ((r.get("code"), r.get("where")) if isinstance(r, dict)
                       else (r[0], r[1]) if isinstance(r, (list, tuple)) and len(r) >= 2
                       else (None, None))  # fmt: skip
        if isinstance(where, str) and where.startswith("evidence."):
            out[where.split(".", 1)[1]] = reason_words(code)
    return out


def view(record: dict | None, excluded_reasons=None) -> dict | None:
    """The recovery record of a recovered run, organised per research area, with the
    sealed validator exclusion reasons. ``None`` when the run was not recovered."""
    if not isinstance(record, dict) or record.get("status") != "recovered":
        return None
    excluded: dict[str, str] = _excluded_reasons(excluded_reasons)
    areas: dict[str, dict] = {}
    summary_withdrawn: list[str] = []
    coverage_changes = 0  # coverage entries that lost a citation of excluded evidence

    def area(key: str) -> dict:
        return areas.setdefault(key, {"citations_dropped": [], "kept": False,
                                      "effects_removed": [], "withdrawn": []})  # fmt: skip

    for r in record.get("repairs") or []:
        if not isinstance(r, dict):
            continue
        act, where = r.get("action"), str(r.get("where") or "")
        m = _WHERE.match(where)
        if act == "evidence_removed" and r.get("id"):
            excluded.setdefault(str(r["id"]), reason_words(r.get("reason")))
        elif act == "citation_removed" and m:
            a = area(m.group(1))
            a["citations_dropped"] += [str(i) for i in r.get("removed") or []]
            a["kept"] = a["kept"] or bool(r.get("retained_because"))
            for i, code in zip(r.get("removed") or [], r.get("reasons") or [], strict=False):
                excluded.setdefault(str(i), reason_words(code))
        elif act == "effect_removed" and m:
            eff = r.get("removed") if isinstance(r.get("removed"), dict) else {}
            area(m.group(1))["effects_removed"].append({
                "side": eff.get("side"), "value": eff.get("value"),
                "because": r.get("because") or "the remaining evidence could not support it",
            })  # fmt: skip
        elif act == "coverage_citation_removed":
            coverage_changes += 1
        elif act == "narrative_redacted":
            removed = [s for s in r.get("removed") or [] if isinstance(s, str)]
            if where == "summary":
                summary_withdrawn += removed
            elif m:
                area(m.group(1))["withdrawn"] += removed
    for code_id in record.get("excluded_evidence") or []:
        excluded.setdefault(str(code_id), reason_words(None))
    return {
        "excluded": [{"id": k, "reason": v} for k, v in sorted(excluded.items())],
        "areas": areas,
        "summary_withdrawn": summary_withdrawn,
        "removed_effects": int(record.get("removed_effects") or 0),
        "coverage_changes": coverage_changes,
        # areas whose reasoning had a sentence withdrawn: what remains there is shown as
        # partly withdrawn (owner decision, option A); it is not re-verified or rewritten
        "partly_withdrawn": sorted(k for k, a in areas.items() if a["withdrawn"]),
    }


__all__ = ["REASONS", "clean", "reason_words", "view"]
