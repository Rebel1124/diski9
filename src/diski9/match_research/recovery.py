"""Recovery of research output with individually invalid evidence (P9-C2A-RELIABILITY).

Four tiers (design section 68):

1. **Critical** defects (structure outside evidence items, duplicate ids, missing
   structured findings, grounding, timing, baseline, market exposure, arithmetic,
   limits, steps, zero reasons, directions...) reject the investigation exactly as
   before. Recovery never runs when one is present.
2. **Invalid evidence items** (a parse error inside one item, a dangling reference to an
   item that does not exist, or an item the validator excluded) are excluded. Nothing is
   invented, promoted or rewritten: a parse-invalid item is removed from the proposal
   (its verbatim content kept in the repair history) and an excluded item stays excluded.
3. **Dependent content** is removed or downgraded, never kept silently:

   * a citation of excluded evidence is dropped. The effect is kept only when the
     remaining evidence on its own supports its direction, magnitude and reasoning
     (``_supported``): its own narrative never names the dropped item, the remaining
     items concern its side, and the strongest remaining item is at least as strong as
     the strongest dropped one (class, tier, impact confidence). The full validator then
     checks bands, event groups and coverage at the unchanged value. Otherwise the
     effect is removed;
   * category values are recalculated deterministically as the sum of the remaining
     effects (a value that falls to 0.00 records ``insufficient_evidence``);
   * coverage entries that relied only on excluded evidence are downgraded to
     ``insufficient_evidence``; statistics, profiles, matchups and insights that relied
     only on it (or on removed findings) are removed;
   * narrative sentences naming excluded evidence (or, in a category rationale, the
     evidence of a removed effect) are replaced by a visible recovery marker.
4. **Non-material** issues remain validator flags.

The repaired proposal then passes through the full, unchanged validator. Only a proposal
that passes is accepted; the outcome carries a ``recovery`` record (the original output's
digest, every repair with the removed content, the materiality figures and parameters)
and a ``recovered_output`` flag. The original response itself is not stored here.

The materiality limits are initial calibration parameters, not methodology: recovery is
refused when it would remove more than ``MAX_REMOVED_EFFECTS`` effects or exclude more
than ``MAX_REMOVED_EVIDENCE_SHARE`` of the evidence items.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import Any

from . import policy
from .contracts import Reason

RECOVERY_SCHEMA = "match_research.recovery/1"

# Initial, configurable calibration parameters (P9-C2A-RELIABILITY): not methodology.
MAX_REMOVED_EFFECTS = 2
MAX_REMOVED_EVIDENCE_SHARE = Decimal("0.25")
MAX_ROUNDS = 3
MAX_RECORDED_CHARS = 4000  # verbatim removed content per repair entry

ACCEPTED_KINDS = ("proposal_accepted", "qualitative_accepted")
RETAINED = (
    "the remaining evidence supports the direction, magnitude and reasoning; "
    "revalidated at the unchanged value"
)

# A citation the validator refused: the citation is dropped (the item may stay a finding).
CITATION_CODES = frozenset({
    "excluded_evidence_used",
    "unavailable_evidence_used",
    "reflected_evidence_used",
    "weather_effect_inadmissible",
    "irrelevant_evidence_used",
    "evidence_category_mismatch",
    "incorporation_basis_missing",
    "class_inconsistent_with_sources",
    "ungrounded_evidence_used",
    "stale_evidence_used",
    "schedule_not_known_at_research",
})  # fmt: skip
# An item-level validator defect: the item is excluded.
ITEM_CODES = frozenset({"incorporation_basis_missing"})
# Consequences of unusable evidence: resolved (or not) by the repairs, then re-checked by
# the full validator. Any other code is critical.
CONSEQUENTIAL_PREFIXES = ("band_requirement_unmet:", "event_group_band_unmet:")
CONSEQUENTIAL_CODES = frozenset({
    "event_without_primary",
    "shared_event_without_distinct_effect",
    "schedule_alone_insufficient",
    "tier4_only_support",
    "coverage_without_evidence",
    "coverage_wrong_team",
    "effect_evidence_not_in_coverage",
    "effect_without_material_coverage",
    "stat_evidence_excluded",
})  # fmt: skip

EFFECT_NARRATIVE = ("incremental_justification", "distinct_effect", "magnitude_basis",
                    "exceptional_justification", "market_rationale")  # fmt: skip
NARRATIVE_KEYS = frozenset({
    *EFFECT_NARRATIVE, "rationale", "summary", "uncertainty", "overlap_note", "note",
    "insight", "basis", "role_note", "importance_note", "significance", "conflict_resolution",
    "credibility_note", "applicability_note", "relevance_note", "incorporation_basis",
})  # fmt: skip
NOTE_LIMIT = policy.MAX_NOTE

CLASS_RANK = {"confirmed": 3, "credible_report": 2}
CONFIDENCE_RANK = {"high": 3, "medium": 2, "low": 1}

# P9-C2A-STATS (owner-approved simplification, 10 Dec 2026): a descriptive statistic in a
# player profile or insight that fails a statistic check is removed (disclosed, verbatim in
# the repair record) instead of rejecting the research. Statistics are discussion material,
# never a calculation input. A statistic naming a model or market quantity is not removable:
# it stays critical (market exposure).
_STAT_WHERE = re.compile(r"^structured_findings\.(?:players|insights)\.[^.]+\.stats\.(.+)$")
NON_REMOVABLE_STAT_CODES = frozenset({"stat_prohibited_quantity"})
_EV_INDEX = re.compile(r"^evidence\[(\d+)\]")
_EV_ID = re.compile(r"^evidence\.([^.\[\]]+)(?:\.|$)")
_CITATION = re.compile(r"^categories\.([a-z_]+)\.effects\[(\d+)\]:(.+)$")
_SENTENCE = re.compile(r"(?<=[.!?])\s+")


# ------------------------------------------------------------------------- utilities
def canonical(raw: Any) -> str:
    return json.dumps(raw, sort_keys=True, separators=(",", ":"), default=str,
                      ensure_ascii=False)  # fmt: skip


def output_digest(raw: Any) -> dict:
    """Digest and size of a provider output (canonical JSON): identifies the original
    response without storing it."""
    text = canonical(raw)
    return {"sha256": hashlib.sha256(text.encode()).hexdigest(), "bytes": len(text.encode())}


def _clip(obj: Any) -> Any:
    text = canonical(obj)
    if len(text) <= MAX_RECORDED_CHARS:
        return obj
    return {"truncated": True, "sha256": hashlib.sha256(text.encode()).hexdigest(),
            "head": text[:MAX_RECORDED_CHARS]}  # fmt: skip


def _ID_TOKEN(i: str) -> re.Pattern:  # noqa: N802 - a pattern factory
    return re.compile(rf"(?<![A-Za-z0-9_]){re.escape(i)}(?![A-Za-z0-9_])")


def _digest_only(obj: Any) -> dict:
    return {"withheld": "relates to market content", "sha256":
            hashlib.sha256(canonical(obj).encode()).hexdigest()}  # fmt: skip


def _mentions(text: Any, ids) -> list[str]:
    if not isinstance(text, str) or not ids:
        return []
    return sorted(i for i in ids if _ID_TOKEN(i).search(text))


def _marker(ids) -> str:
    return f"[Removed in recovery: relied on excluded evidence {', '.join(sorted(ids))}.]"


def _redact(text: str, ids) -> tuple[str, list[str], bool]:
    """Replace each sentence naming any of ``ids`` with one marker. Returns the new text,
    the removed sentences and whether any original sentence remains."""
    parts = _SENTENCE.split(text.strip()) if text and text.strip() else []
    out, removed, kept = [], [], False
    for s in parts:
        hit = _mentions(s, ids)
        if hit:
            removed.append(s)
            m = _marker(hit)
            if not out or out[-1] != m:
                out.append(m)
        else:
            out.append(s)
            kept = True
    return " ".join(out), removed, kept


def _dec(v) -> Decimal | None:
    if isinstance(v, bool) or not isinstance(v, (int, float, str)):
        return None
    try:
        d = Decimal(str(v))
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def _strength(item: Any) -> tuple:
    if not isinstance(item, dict):
        return (0, -4, 0)  # a dangling reference: no evidence at all
    tier = item.get("credibility_tier")
    tier = tier if isinstance(tier, int) and not isinstance(tier, bool) and 1 <= tier <= 4 else 4
    return (CLASS_RANK.get(item.get("evidence_class"), 0), -tier,
            CONFIDENCE_RANK.get(item.get("impact_confidence"), 0))  # fmt: skip


class _Refused(Exception):
    pass


# --------------------------------------------------------------------- classification
class Defects:
    def __init__(self):
        self.excluded: dict[str, str] = {}  # id -> reason: excluded everywhere
        self.invalid: dict[str, str] = {}  # parse-invalid ids: removed from the proposal
        self.invalid_indexes: dict[int, str] = {}  # parse-invalid items without a usable id
        self.citations: dict[tuple[str, int, str], str] = {}  # (category, effect, ref)
        self.stats: dict[str, str] = {}  # statistic id -> its statistic-check code


def _evidence_list(raw) -> list:
    ev = raw.get("evidence") if isinstance(raw, dict) else None
    return ev if isinstance(ev, list) else []


def _id_of(item) -> str | None:
    i = item.get("id") if isinstance(item, dict) else None
    return i if isinstance(i, str) and i.strip() and len(i) <= 20 else None


def classify(raw, outcome) -> Defects:
    """The recoverable defects of a rejected or invalid outcome. Raises ``_Refused``
    naming the first critical code."""
    d = Defects()
    ev = _evidence_list(raw)
    if outcome.kind == "output_invalid":
        for r in outcome.reasons:
            if r.code == "unknown_evidence_ref":
                d.excluded[r.text] = "unknown_evidence_ref"
                continue
            if r.code == "duplicate_evidence_id":
                raise _Refused(f"critical:{r.code}")
            m = _EV_INDEX.match(r.where)
            if m:
                idx = int(m.group(1))
                rid = _id_of(ev[idx]) if idx < len(ev) else None
                if rid is not None and not r.where.startswith(f"evidence[{idx}].id"):
                    d.invalid.setdefault(rid, f"invalid_evidence:{r.code}")
                else:
                    d.invalid_indexes.setdefault(idx, f"invalid_evidence:{r.code}")
                continue
            m = _EV_ID.match(r.where)
            if m and r.where != "evidence":
                d.invalid.setdefault(m.group(1), f"invalid_evidence:{r.code}")
                continue
            raise _Refused(f"critical:{r.code}")
        for rid, why in d.invalid.items():
            d.excluded.setdefault(rid, why)
        return d
    if outcome.kind != "proposal_rejected":
        raise _Refused(f"not_recoverable:{outcome.kind}")
    for x in outcome.excluded:
        if x.where.startswith("evidence."):
            d.excluded.setdefault(x.where.split(".", 1)[1], x.code)
    for r in outcome.reasons:
        m = _CITATION.match(r.where)
        if r.code in CITATION_CODES and m:
            d.citations.setdefault((m.group(1), int(m.group(2)), m.group(3)), r.code)
        elif r.code in ITEM_CODES and r.where.startswith("evidence."):
            d.excluded.setdefault(r.where.split(".", 1)[1], f"invalid_evidence:{r.code}")
        elif r.code.startswith(CONSEQUENTIAL_PREFIXES) or r.code in CONSEQUENTIAL_CODES:
            continue
        elif (r.code.startswith("stat_") and r.code not in NON_REMOVABLE_STAT_CODES
              and (m := _STAT_WHERE.match(r.where))):  # fmt: skip
            d.stats.setdefault(m.group(1), r.code)
        else:
            raise _Refused(f"critical:{r.code}")
    return d


def _cited_ids(raw) -> set[str]:
    out: set[str] = set()

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("evidence_ids", "premises", "conflicts_with") and isinstance(v, list):
                    out.update(r for r in v if isinstance(r, str))
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk({k: v for k, v in raw.items() if k != "evidence"} if isinstance(raw, dict) else raw)
    for e in _evidence_list(raw):
        walk(e)
    return out


def has_defect(raw, d: Defects) -> bool:
    return bool(d.invalid or d.invalid_indexes or d.citations or d.stats
                or set(d.excluded) & _cited_ids(raw))  # fmt: skip


# ------------------------------------------------------------------------------ repair
class _Repair:
    def __init__(self, raw, d: Defects):
        self.raw = copy.deepcopy(raw)
        self.orig = raw
        self.d = d
        self.log: list[dict] = []
        self.removed_effects = 0
        self.uncited: set[str] = set()  # evidence excluded or un-cited by recovery
        self.removed_findings: set[str] = set()
        # evidence withheld as market content: its text never enters the recovery record
        self.market = {k for k, v in d.excluded.items() if v == "market_content"}

    def note(self, action, where, **detail):
        if self.market and "removed" in detail and _mentions(canonical(detail["removed"]),
                                                             self.market):  # fmt: skip
            detail["removed"] = _digest_only(detail["removed"])
        self.log.append({"action": action, "where": where, **detail})

    # evidence ------------------------------------------------------------------------
    def evidence(self):
        ev = _evidence_list(self.raw)
        keep = []
        for idx, item in enumerate(ev):
            rid = _id_of(item)
            why = self.d.invalid_indexes.get(idx) or (self.d.invalid.get(rid) if rid else None)
            if why:
                self.note("evidence_removed", f"evidence[{idx}]", id=rid, reason=why,
                          removed=_clip(item))  # fmt: skip
                if rid:
                    self.uncited.add(rid)
                continue
            keep.append(item)
        if isinstance(self.raw, dict) and isinstance(self.raw.get("evidence"), list):
            self.raw["evidence"] = keep
        gone = set(self.d.invalid) | {k for k, v in self.d.excluded.items()
                                      if v == "unknown_evidence_ref"}  # fmt: skip
        for item in keep:
            cw = item.get("conflicts_with") if isinstance(item, dict) else None
            if isinstance(cw, list) and set(cw) & gone:
                item["conflicts_with"] = [c for c in cw if c not in gone]
                self.note("conflict_reference_removed", f"evidence.{_id_of(item)}",
                          removed=sorted(set(cw) & gone))  # fmt: skip

    def _item(self, rid):
        for src in (_evidence_list(self.raw), _evidence_list(self.orig)):
            for e in src:
                if _id_of(e) == rid:
                    return e
        return None

    # effects -------------------------------------------------------------------------
    def _supported(self, f: dict, side, remaining, dropped) -> str | None:
        """Why the remaining evidence cannot safely carry the effect (None: it can)."""
        if not remaining:
            return "no evidence remains"
        named = sorted({i for k in EFFECT_NARRATIVE for i in _mentions(f.get(k), dropped)})
        if named:
            return "the effect's reasoning names " + ", ".join(named)
        items = [self._item(r) for r in remaining]

        def concerns(e) -> bool:
            return isinstance(e, dict) and e.get("team") in (side, "both", "neither")

        # direction and attribution: when the dropped evidence was what tied the effect to
        # its side, something remaining must too (comparative effects stay comparative)
        if any(concerns(self._item(r)) for r in dropped) and not any(map(concerns, items)):
            return f"no remaining evidence concerns the {side} side"
        if max(map(_strength, items)) < max(_strength(self._item(r)) for r in dropped):
            return "the dropped evidence was stronger than any remaining item"
        return None

    def effects(self) -> dict[str, set[str]]:
        """Drop refused citations; keep or remove effects; recalculate values. Returns the
        evidence ids of removed effects per category (for narrative redaction)."""
        removed_refs: dict[str, set[str]] = {}
        cats = self.raw.get("categories") if isinstance(self.raw, dict) else None
        for c in cats if isinstance(cats, list) else []:
            if not isinstance(c, dict) or not isinstance(c.get("effects"), list):
                continue
            key, kept, touched = c.get("key"), [], False
            for i, f in enumerate(c["effects"]):
                refs = f.get("evidence_ids") if isinstance(f, dict) else None
                if not isinstance(refs, list):
                    kept.append(f)
                    continue
                dropped = [r for r in refs
                           if r in self.d.excluded or (key, i, r) in self.d.citations]  # fmt: skip
                if not dropped:
                    kept.append(f)
                    continue
                touched = True
                ghost = "unknown_evidence_ref"
                self.uncited.update(r for r in dropped if self.d.excluded.get(r) != ghost)
                remaining = [r for r in refs if r not in dropped]
                why = self._supported(f, f.get("side"), remaining, dropped)
                where = f"categories.{key}.effects[{i}]"
                if why is None:
                    f["evidence_ids"] = remaining
                    self.note("citation_removed", where, removed=dropped,
                              reasons=sorted({self.d.excluded.get(r) or
                                              self.d.citations.get((key, i, r)) for r in dropped}),
                              retained_because=RETAINED)  # fmt: skip
                    kept.append(f)
                else:
                    self.removed_effects += 1
                    removed_refs.setdefault(key, set()).update(refs)
                    self.note("effect_removed", where, because=why, removed=_clip(f))
            if touched:
                c["effects"] = kept
                self._recalculate(c)
        return removed_refs

    def _recalculate(self, c: dict) -> None:
        for side in ("home", "away"):
            old = _dec(c.get(side))
            if old is None:
                continue  # State C or a malformed value: left to the validator
            total = sum((_dec(f.get("value")) or Decimal(0) for f in c["effects"]
                         if isinstance(f, dict) and f.get("side") == side), Decimal(0))  # fmt: skip
            if total == old:
                continue
            c[side] = str(total.quantize(Decimal("0.01")))
            if total == 0:
                c[f"direction_{side}"] = "none"
                c[f"zero_reason_{side}"] = "insufficient_evidence"
            else:
                c[f"direction_{side}"] = "up" if total > 0 else "down"
                c[f"zero_reason_{side}"] = None
            self.note("value_recalculated", f"categories.{c.get('key')}.{side}",
                      before=str(old), after=c[side])  # fmt: skip

    # structured findings -------------------------------------------------------------
    def findings(self) -> None:
        sf = self.raw.get("structured_findings") if isinstance(self.raw, dict) else None
        if not isinstance(sf, dict):
            return
        gone = set(self.d.excluded)
        weather_down = False
        w = sf.get("weather")
        if (
            isinstance(w, dict)
            and isinstance(w.get("evidence_ids"), list)
            and set(w["evidence_ids"]) & gone
        ):
            hit = sorted(set(w["evidence_ids"]) & gone)
            left = [r for r in w["evidence_ids"] if r not in gone]
            w["evidence_ids"] = left
            if not left and w.get("status") in ("investigated_material",
                                                 "investigated_nothing_material",
                                                 "already_reflected"):  # fmt: skip
                # the weather finding relied only on excluded evidence: downgraded, and its
                # measurements (sourced from that evidence) removed
                before = w.get("status")
                removed = w.get("measurements") or []
                w["status"], w["measurements"] = "insufficient_evidence", []
                w["note"] = _marker(hit)
                weather_down = True
                self.note("weather_downgraded", "structured_findings.weather", before=before,
                          after="insufficient_evidence", removed=hit,
                          removed_measurements=_clip(removed))  # fmt: skip
            else:
                self.note("weather_citation_removed", "structured_findings.weather", removed=hit)
        cov = sf.get("coverage")
        for idx, entry in enumerate(cov if isinstance(cov, list) else []):
            ids = entry.get("evidence_ids") if isinstance(entry, dict) else None
            if not isinstance(ids, list):
                continue
            hit = set(ids) & gone
            downgrade_weather = weather_down and entry.get("factor") == "weather"
            if not hit and not downgrade_weather:
                continue
            left = [r for r in ids if r not in gone]
            where = f"structured_findings.coverage[{idx}]"
            entry["evidence_ids"] = left
            if downgrade_weather or (
                not left and entry.get("status") in ("investigated_material", "already_reflected")
            ):
                before = entry.get("status")
                entry["status"] = "insufficient_evidence"
                tail = _marker(hit or {"weather evidence"})
                note = entry.get("note") if isinstance(entry.get("note"), str) else ""
                note, _, _ = _redact(note, gone)
                entry["note"] = (f"{note} {tail}".strip() if len(note) + len(tail) + 1
                                 <= NOTE_LIMIT else tail)  # fmt: skip
                self.note("coverage_downgraded", where, before=before,
                          after="insufficient_evidence", removed=sorted(hit))  # fmt: skip
            else:
                self.note("coverage_citation_removed", where, removed=sorted(hit))
        for _ in range(10):  # removals cascade through premises and derivations
            if not self._prune(sf, gone | self.removed_findings, "structured_findings"):
                break

    def _prune(self, node, gone, where) -> bool:
        changed = False
        if isinstance(node, dict):
            for k, v in list(node.items()):
                if isinstance(v, list) and k in ("players", "matchups", "insights", "stats",
                                                  "measurements"):  # fmt: skip
                    keep = []
                    for i, x in enumerate(v):
                        sid = x.get("id") if isinstance(x, dict) and k == "stats" else None
                        why = (f"statistic check failed ({self.d.stats[sid]})"
                               if sid in self.d.stats else self._unsupported(x, gone))  # fmt: skip
                        if why:
                            fid = x.get("id") if isinstance(x, dict) else None
                            if isinstance(fid, str):
                                self.removed_findings.add(fid)
                            self.note("finding_removed", f"{where}.{k}[{i}]", id=fid,
                                      because=why, removed=_clip(x))  # fmt: skip
                            changed = True
                        else:
                            keep.append(x)
                            changed |= self._prune(x, gone, f"{where}.{k}[{i}]")
                    node[k] = keep
                elif isinstance(v, (dict, list)) and k != "coverage":
                    changed |= self._prune(v, gone, f"{where}.{k}")
        return changed

    @staticmethod
    def _unsupported(x, gone) -> str | None:
        if not isinstance(x, dict):
            return None
        ids = x.get("evidence_ids")
        if isinstance(ids, list) and set(ids) & gone:
            left = [r for r in ids if r not in gone]
            if not left:
                return "relied only on excluded evidence or removed findings"
            x["evidence_ids"] = left
        for k in ("premises", "derived_from"):
            refs = x.get(k)
            if isinstance(refs, list) and set(refs) & gone:
                return f"{k} name excluded evidence or removed findings"
        return None

    # narrative -----------------------------------------------------------------------
    def narrative(self, removed_refs: dict[str, set[str]]) -> None:
        gone = set(self.d.excluded) | self.removed_findings
        raw = self.raw
        if not isinstance(raw, dict):
            return
        cats = raw.get("categories") if isinstance(raw.get("categories"), list) else []
        for c in cats:
            if not isinstance(c, dict):
                continue
            ids = gone | removed_refs.get(c.get("key"), set())
            self._redact_field(c, "rationale", ids, f"categories.{c.get('key')}.rationale",
                               limit=policy.MAX_RATIONALE)  # fmt: skip
            if c.get("key") in removed_refs:
                tail = "[Recovery: an adjustment was removed; see the recovery record.]"
                r = c.get("rationale") if isinstance(c.get("rationale"), str) else ""
                if len(r) + len(tail) + 1 <= policy.MAX_RATIONALE:
                    c["rationale"] = f"{r} {tail}".strip()
        for k, limit in (("uncertainty", policy.MAX_RATIONALE),
                         ("overlap_note", policy.MAX_RATIONALE)):  # fmt: skip
            self._redact_field(raw, k, gone, k, limit=limit)
        summary = raw.get("summary")
        if isinstance(summary, str) and _mentions(summary, gone):
            new, removed, kept = _redact(summary, gone)
            if not kept:
                raise _Refused("the summary relies entirely on excluded evidence")
            raw["summary"] = new
            self.note("narrative_redacted", "summary", removed=[s[:600] for s in removed])
        if self.log:
            tail = " [Recovered: invalid evidence was excluded; see the recovery record.]"
            if isinstance(raw.get("summary"), str) and len(raw["summary"]) + len(tail) <= (
                policy.MAX_SUMMARY
            ):
                raw["summary"] += tail
        for i, e in enumerate(_evidence_list(raw)):
            if isinstance(e, dict):
                for k in NARRATIVE_KEYS & set(e):
                    self._redact_field(e, k, gone - {_id_of(e)}, f"evidence[{i}].{k}")
        sf = raw.get("structured_findings")
        if isinstance(sf, dict):
            self._redact_tree(sf, gone, "structured_findings")

    def _redact_field(self, d, k, ids, where, limit=NOTE_LIMIT) -> None:
        v = d.get(k)
        if isinstance(v, str) and _mentions(v, ids):
            new, removed, _ = _redact(v, ids)
            d[k] = new[:limit]
            self.note("narrative_redacted", where, removed=[s[:600] for s in removed])

    def _redact_tree(self, node, ids, where) -> None:
        if isinstance(node, dict):
            for k, v in node.items():
                if k in NARRATIVE_KEYS and isinstance(v, str):
                    self._redact_field(node, k, ids, f"{where}.{k}")
                elif isinstance(v, (dict, list)):
                    self._redact_tree(v, ids, f"{where}.{k}")
        elif isinstance(node, list):
            for i, v in enumerate(node):
                self._redact_tree(v, ids, f"{where}[{i}]")


# ----------------------------------------------------------------------------- attempt
def attempt(
    raw,
    outcome,
    revalidate: Callable[[Any], Any],
    *,
    max_removed_effects: int = MAX_REMOVED_EFFECTS,
    max_removed_evidence_share: Decimal = MAX_REMOVED_EVIDENCE_SHARE,
):
    """Try to recover ``outcome`` (output_invalid or proposal_rejected) for ``raw``.

    Returns the recovered outcome (accepted by ``revalidate``, the full validator) with a
    ``recovery`` record, or the original outcome: unchanged when nothing was recoverable,
    with a ``refused`` recovery record when a repair was attempted and refused."""
    from dataclasses import replace

    params = {"max_removed_effects": max_removed_effects,
              "max_removed_evidence_share": str(max_removed_evidence_share)}  # fmt: skip
    total = len(_evidence_list(raw))
    record = {
        "schema": RECOVERY_SCHEMA,
        "status": "refused",
        "parameters": params,
        "original": {
            "outcome_kind": outcome.kind,
            "reason_codes": sorted(outcome.codes()),
            "output": output_digest(raw),
        },  # fmt: skip
        "repairs": [],
        "removed_effects": 0,
        "excluded_evidence": [],
        "evidence_total": total,
        "note": "the original response is not stored in the record (digest only); the "
        "repairs list every removed or changed element verbatim",
    }
    cur_raw, cur_out = raw, outcome
    removed_effects, uncited = 0, set()

    def refused(why):
        return replace(outcome, recovery=record | {"refusal": why})

    for rnd in range(MAX_ROUNDS):
        try:
            d = classify(cur_raw, cur_out)
        except _Refused as exc:
            return outcome if rnd == 0 else refused(str(exc))
        if not has_defect(cur_raw, d):
            return (
                outcome
                if rnd == 0
                else refused("not valid after recovery: " + ", ".join(sorted(cur_out.codes())))
            )
        rep = _Repair(cur_raw, d)
        try:
            rep.evidence()
            removed_refs = rep.effects()
            rep.findings()
            rep.narrative(removed_refs)
        except _Refused as exc:
            record["repairs"] += rep.log
            return refused(str(exc))
        record["repairs"] += [dict(x, round=rnd + 1) for x in rep.log]
        removed_effects += rep.removed_effects
        uncited |= rep.uncited
        record["removed_effects"] = removed_effects
        record["excluded_evidence"] = sorted(uncited)
        if removed_effects > max_removed_effects:
            return refused(f"materiality: {removed_effects} effects removed "
                           f"(limit {max_removed_effects})")  # fmt: skip
        if total and Decimal(len(uncited)) / Decimal(total) > max_removed_evidence_share:
            return refused(f"materiality: {len(uncited)} of {total} evidence items excluded "
                           f"(limit {max_removed_evidence_share})")  # fmt: skip
        cur_raw = rep.raw
        cur_out = revalidate(cur_raw)
        if cur_out.kind in ACCEPTED_KINDS:
            record = record | {
                "status": "recovered",
                "recovered_output": output_digest(cur_raw),
                "rounds": rnd + 1,
                "note": record["note"] + "; the sealed proposal is the recovered proposal, "
                "accepted by the full validator",
            }  # fmt: skip
            flag = Reason("recovered_output", "proposal",
                          f"{len(record['repairs'])} recovery repairs: "
                          f"{removed_effects} effects removed, "
                          f"{len(uncited)} evidence items excluded")  # fmt: skip
            return replace(cur_out, flags=(*cur_out.flags, flag), recovery=record)
    return refused("not valid after recovery: " + ", ".join(sorted(cur_out.codes())))


__all__ = ["MAX_REMOVED_EFFECTS", "MAX_REMOVED_EVIDENCE_SHARE", "RECOVERY_SCHEMA", "attempt",
           "output_digest"]  # fmt: skip
