# Current-assessment addendum: read-only role and history check (owner Mac). Nothing is changed.
# Run: bash docs/architecture/phase9_cp97/s6_checks/ca_role_check.sh
bash <<'CARC'
set -Eeuo pipefail
trap 'echo "CARC-FAILED at line $LINENO (nothing was changed)"' ERR
cd "$HOME/Desktop/diski9-p9" 2>/dev/null || { echo "CARC-FAILED: worktree ~/Desktop/diski9-p9 not found"; exit 1; }
uv run --no-sync python -I - <<'PY'
# The connection URL is read from the Phase 9 env file and never printed. Only role
# attributes and counts are shown. A read-only transaction is used throughout.
import sys
from sqlalchemy import create_engine, text
from diski9.lucy.live_session import APPDB_ENV, read_env_file

url = read_env_file(APPDB_ENV).get("DISKI9_APP_DATABASE_URL", "")
if not url:
    sys.exit("CARC-FAILED: no application database URL in the Phase 9 env file")
try:
    eng = create_engine(url)
    with eng.connect() as c:
        c.execute(text("SET TRANSACTION READ ONLY"))
        db = c.execute(text("SELECT current_database()")).scalar_one()
        if db != "diski9_phase9":
            sys.exit("CARC-FAILED: not the evaluation database")
        r = c.execute(text(
            "SELECT current_user, session_user, r.rolsuper, r.rolbypassrls, "
            "pg_has_role(current_user, 'diski9_app', 'MEMBER') AS app_member, "
            "pg_has_role(current_user, 'diski9_research', 'MEMBER') AS research_member, "
            "(SELECT relowner::regrole::text = current_user FROM pg_class "
            " WHERE oid = 'match_research.runs'::regclass) AS owns_runs, "
            "(SELECT relforcerowsecurity FROM pg_class "
            " WHERE oid = 'match_research.runs'::regclass) AS forced "
            "FROM pg_roles r WHERE r.rolname = current_user")).mappings().one()
        print("ROLE  current_user=%s session_user=%s superuser=%s bypassrls=%s "
              "member_of_diski9_app=%s member_of_diski9_research=%s owns_runs=%s rls_forced=%s"
              % (r["current_user"], r["session_user"], r["rolsuper"], r["rolbypassrls"],
                 r["app_member"], r["research_member"], r["owns_runs"], r["forced"]))
        applies = not (r["rolsuper"] or r["rolbypassrls"] or (r["owns_runs"] and not r["forced"]))
        print("RLS   applies to the application's connection: %s" % applies)
        a = c.execute(text(
            "SELECT count(*) FILTER (WHERE kind = 'agreement') AS agreements, "
            "count(*) FILTER (WHERE kind = 'agreement' AND (content->>'conditional')::boolean) "
            "  AS conditional_agreements, "
            "count(*) FILTER (WHERE kind = 'agreement_withdrawn') AS withdrawals, "
            "count(*) FILTER (WHERE kind = 'carry_forward') AS carry_forwards "
            "FROM match_research.judgement_rounds")).mappings().one()
        print("HIST  agreement rounds=%(agreements)s conditional=%(conditional_agreements)s "
              "withdrawn=%(withdrawals)s carry_forwards=%(carry_forwards)s" % a)
        v = c.execute(text(
            "SELECT count(*) FILTER (WHERE decision IS NULL) AS pending, "
            "count(*) FILTER (WHERE decision = 'approved') AS approved, "
            "count(*) FILTER (WHERE decision = 'declined') AS declined "
            "FROM match_research.revisions")).mappings().one()
        print("REVS  pending=%(pending)s approved=%(approved)s declined=%(declined)s" % v)
        c.rollback()
except Exception as exc:  # noqa: BLE001 - the class only; never the message (it may hold the URL)
    sys.exit("CARC-FAILED: " + type(exc).__name__)
print("CARC-DONE (read-only; nothing was changed)")
PY
CARC
