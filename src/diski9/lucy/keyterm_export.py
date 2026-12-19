"""CP9.8 WP-E Option A: export the production recognition vocabulary for the isolated
spike's recognition-only microphone test.

The export is the exact output of production's ``keyterms_for`` (the list a Talk session
sends to Deepgram) for one match context, with the identity needed to reproduce the test
later: a vocabulary version (a digest of the builder's inputs and rules), the source
commit and a digest of the terms. Nothing else: no private owner profile value, no
credential, no other configuration. The spike imports nothing from production and
production imports nothing from the spike; this file is the only hand-over.

Owner commands (read-only; nothing is called or written except the export file)::

    uv run --no-sync python -m diski9.lucy.keyterm_export --fixture-id 1234 --out PATH
    uv run --no-sync python -m diski9.lucy.keyterm_export --home "Leeds United" \\
        --away Fulham --competition "Premier League" --out PATH
    uv run --no-sync python -m diski9.lucy.keyterm_export --no-match --out PATH

``--fixture-id`` reads the stored fixture from the evaluation football store copy (the
store Talk uses in an evaluation session) and fails, rather than falling back to the
no-match list, if it cannot be resolved.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

from . import keyterms as K

FORMAT = "diski9-keyterm-export"
FORMAT_VERSION = 1
LIST_ID = "wpe-dynamic"
FIELDS = frozenset({
    "format", "format_version", "list_id", "created_at", "vocabulary_version",
    "source_commit", "base_list", "limit", "match", "count", "terms", "terms_sha256",
})  # fmt: skip
MATCH_FIELDS = frozenset({"mode", "fixture_id", "home", "away", "competition"})


class ExportError(Exception):
    """The export could not be built exactly as requested (never a silent fallback)."""


def terms_digest(terms: list[str]) -> str:
    """The canonical digest of an exported list (the spike recomputes it the same way)."""
    blob = json.dumps(list(terms), ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def vocabulary_version() -> str:
    """A digest of everything ``keyterms_for`` builds from: the accepted base list, the
    analytical terms, the displacement order, the limit and the name rule. A change to
    any of them changes the version."""
    spec = {
        "base_list": K.KEYTERM_LIST,
        "base": list(K.FOOTBALL_KEYTERMS),
        "analytical": list(K.ANALYTICAL_KEYTERMS),
        "displaceable": list(K.DISPLACEABLE),
        "limit": K.LIMIT,
        "rule": K._TERM.pattern,
    }
    blob = json.dumps(spec, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def source_commit() -> str:
    """The repository commit the export was made from ("unknown" outside a checkout;
    "+modified" when the working tree has uncommitted changes)."""
    here = Path(__file__).resolve().parent
    try:
        head = subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], cwd=here,
                              capture_output=True, text=True, timeout=10, check=True)  # fmt: skip
        dirty = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"],
                               cwd=here, capture_output=True, text=True, timeout=10)  # fmt: skip
    except (OSError, subprocess.SubprocessError):
        return "unknown"
    sha = head.stdout.strip()
    if not sha:
        return "unknown"
    return sha + ("+modified" if dirty.stdout.strip() else "")


def build(match=None, *, fixture_id: int | None = None, mode: str = "none",
          commit: str | None = None, now: datetime | None = None) -> dict:  # fmt: skip
    """The export document for ``match`` (anything with home, away and competition)."""
    terms = K.keyterms_for(match)
    if not terms or len(terms) > K.LIMIT:
        raise ExportError("list_out_of_bounds")
    m: dict = {"mode": mode}
    if match is not None:
        m |= {"home": str(match.home), "away": str(match.away),
              "competition": str(match.competition)}  # fmt: skip
        dropped = [k for k in ("home", "away", "competition")
                   if K._clean(m[k]) is None]  # fmt: skip
        if dropped:  # the builder would leave the match out: the export would not test it
            raise ExportError("unusable_match_names")
    if fixture_id is not None:
        m["fixture_id"] = int(fixture_id)
    doc = {
        "format": FORMAT,
        "format_version": FORMAT_VERSION,
        "list_id": LIST_ID,
        "created_at": (now or datetime.now(UTC)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "vocabulary_version": vocabulary_version(),
        "source_commit": commit if commit is not None else source_commit(),
        "base_list": K.KEYTERM_LIST,
        "limit": K.LIMIT,
        "match": m,
        "count": len(terms),
        "terms": list(terms),
        "terms_sha256": terms_digest(terms),
    }
    assert set(doc) == FIELDS and set(m) <= MATCH_FIELDS  # nothing else is ever exported
    return doc


def from_store(store, fixture_id: int, **kw) -> dict:
    """The export for a stored fixture, resolved exactly as Talk resolves it."""
    from .context import ContextError, resolve_context

    try:
        ctx = resolve_context(store, int(fixture_id))
    except (ContextError, TypeError, ValueError) as exc:
        raise ExportError(f"fixture_not_resolved:{getattr(exc, 'args', [''])[0]}") from None
    return build(ctx, fixture_id=ctx.fixture_id, mode="stored", **kw)


def write(doc: dict, out: Path, *, force: bool = False) -> None:
    if out.exists() and not force:
        raise ExportError("exists")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main(argv=None) -> int:  # pragma: no cover - owner command (tests call build/from_store)
    p = argparse.ArgumentParser(prog="python -m diski9.lucy.keyterm_export")
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--fixture-id", type=int)
    p.add_argument("--home")
    p.add_argument("--away")
    p.add_argument("--competition")
    p.add_argument("--no-match", action="store_true")
    p.add_argument("--force", action="store_true", help="replace an existing export file")
    a = p.parse_args(argv)
    given = [a.fixture_id is not None, bool(a.home or a.away or a.competition), a.no_match]
    if sum(given) != 1:
        print("PROBLEM: give exactly one of --fixture-id, --home/--away/--competition, "
              "--no-match")  # fmt: skip
        return 2
    try:
        if a.fixture_id is not None:
            from diski9.football_tools import FootballStore

            from .live_session import STORE

            if not STORE.is_file():
                print(f"PROBLEM: no football store copy at {STORE}")
                return 1
            store = FootballStore(f"sqlite:///{STORE}")
            try:
                doc = from_store(store, a.fixture_id)
            finally:
                store.dispose()
        elif a.no_match:
            doc = build(None)
        else:
            if not (a.home and a.away and a.competition):
                print("PROBLEM: give --home, --away and --competition together")
                return 2
            match = SimpleNamespace(home=a.home, away=a.away, competition=a.competition)
            doc = build(match, mode="given")
        write(doc, a.out, force=a.force)
    except ExportError as exc:
        print(f"PROBLEM: export not written ({exc})")
        return 1
    dynamic = sum(1 for t in doc["terms"]
                  if t not in K.FOOTBALL_KEYTERMS and t not in K.ANALYTICAL_KEYTERMS)  # fmt: skip
    print(
        f"OK: {doc['count']} terms ({dynamic} from the match), list {doc['list_id']}, "
        f"vocabulary {doc['vocabulary_version']}, commit {doc['source_commit']}, "
        f"digest {doc['terms_sha256'][:12]}"
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
