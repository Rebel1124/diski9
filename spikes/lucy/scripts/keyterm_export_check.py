"""CP9.8 WP-E Option A: check a production keyterm export before the microphone test
(offline: no provider call, no credential read, nothing written).

    .venv/bin/python scripts/keyterm_export_check.py PATH

Validates the file exactly as the worker will, then prints its identity (list, vocabulary
version, source commit, digest, match) and which of the 58 benchmark target terms the
exported list leaves out (those are reported separately after the test). Exit code 0 only
when the export is valid.
"""

from __future__ import annotations

import sys
from pathlib import Path

SPIKE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SPIKE))

from lucy_spike import terms  # noqa: E402


def report(path: str) -> tuple[int, list[str]]:
    try:
        doc = terms.load_keyterm_export(path)
    except terms.KeytermExportError as exc:
        return 1, [f"FAIL: export not usable ({exc}); the test must not run"]
    active = {t.casefold() for t in doc["terms"]}
    targets = [t for _, ts in terms.PHRASES for t in ts]
    out = [t for t in targets if t.casefold() not in active]
    m = doc["match"]
    match = "no match" if m["mode"] == "none" else (
        f"{m['home']} v {m['away']} ({m['competition']}), {m['mode']}"
        + (f" fixture {m['fixture_id']}" if "fixture_id" in m else ""))  # fmt: skip
    lines = [
        f"PASS: export valid: {doc['count']} terms (limit {doc['limit']})",
        f"INFO: list {doc['list_id']}, vocabulary {doc['vocabulary_version']}, "
        f"commit {doc['source_commit']}, digest {doc['terms_sha256'][:12]}, "
        f"created {doc['created_at']}",
        f"INFO: match: {match}",
        f"INFO: benchmark targets in the list: {len(targets) - len(out)} of {len(targets)}",
        "INFO: benchmark targets not in the list (reported separately): "
        + (", ".join(out) if out else "none"),
    ]
    if doc["source_commit"] == "unknown" or doc["source_commit"].endswith("+modified"):
        lines.append("WARN: the export was not made from a clean committed checkout")
    return 0, lines


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: scripts/keyterm_export_check.py PATH")
        return 2
    code, lines = report(args[0])
    print("\n".join(lines))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
