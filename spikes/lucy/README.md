# Lucy feasibility spike (Phase 9 CP9.1(b))

> **Status: accepted for technical feasibility (3 Dec 2026, P9-CP91B-CLOSE).** Baseline commit `a48a1e1`, personality `4a73b5ea3948cb07`, 391 offline tests. The accepted configuration, exceptions and deferred work are in `docs/architecture/phase9_lucy_design.md` §13, finding 33. This is not production readiness.

An isolated, throwaway spike that checks whether Lucy is technically feasible: LiveKit Agents
and LiveKit Cloud for transport, Deepgram for speech-to-text, OpenAI `gpt-6.2-sol` for
conversation, the OpenAI Responses API with web search for structured research, and Cartesia
for text-to-speech.

- **Not part of the application.** It has its own virtualenv and `requirements.txt`. It does
  not change `pyproject.toml` or `uv.lock`, and the app never imports it.
- **Runs locally on the owner's Mac.** The worker connects out to LiveKit Cloud. There is no
  inbound port, no VPS and no deployment.
- **Reuses production code only where it is safe.** It imports `goal_model.markets` (standard
  library only). The Match Lab constants are copied, and a test checks them against `lab.py`.
  The odds formulas are copied too, and a test checks them against the production source. The
  reason is that `diski9.odds.value` imports the API-Football package.
- **Design and decisions:** see
  [`docs/architecture/phase9_lucy_design.md`](../../docs/architecture/phase9_lucy_design.md)
  §13 and [`docs/product/phase9_decisions.md`](../../docs/product/phase9_decisions.md).

Live provider calls are part of **Stage 2** and need separate owner authorisation. See
[`LIVE_TEST_PLAN.md`](LIVE_TEST_PLAN.md).

## Safeguards

| Safeguard | How it is enforced |
|---|---|
| No API-Football, directly or indirectly | No import of `diski9.api_football`, the ingestion, jobs, odds or app packages, and no provider host strings in the spike (`tests/test_no_api_football.py`). The worker refuses to start if any API-Football-style or database credential is in the env file or the process environment. |
| No database writes, no refresh | Fixture extracts are read from the store with SQLite `mode=ro`, using the standard library only. Runtime tools read JSON files only. |
| Seal before reveal (State A) | The research input is market-free, built from an allowlist. A run is sealed (SHA-256) before `market_comparison` will open the separate prices file. Revisions are append-only and labelled. |
| No transcripts or audio stored | `session.start(record=False)` is tested, because LiveKit otherwise defers to the server's recording setting. Deepgram uses `mip_opt_out=True` and OpenAI uses `store=False`. The local log keeps timings and counts only, with an allowlist of fields. |
| Credentials | Values are only in `~/.config/diski9/lucy-spike.env` (700/600, outside every Git worktree) and are passed to each SDK explicitly. Checks report present or absent, never values. The browser receives only a 10-minute room token. |
| Spend (US$25 cap) | One shared, file-locked ledger (worker, scripts, auditions, restarts) reserves a pessimistic cost before each billable call and stops at **$20.00** at most, leaving a $5 buffer for billing lag (`LUCY_SPIKE_STOP_USD` can only lower it; a per-session stop is set this way for each approved live run and is never the permanent ceiling). Estimates include a ×1.25 safety factor. Voice uses your **recorded** Cartesia balance and stops 2,000 credits before it runs out, while Chat continues. The OpenAI project's $15 monthly hard limit (OpenAI spend only, set at the provider) remains a backstop; it is not raised automatically. |
| Session limits | 60-minute voice sessions, a 10-minute idle stop, one investigation at a time, at most 12 web searches per investigation, and a 180 s research safety timeout (`LUCY_RESEARCH_TIMEOUT_S`; 120 s until Run 2; owner-approved P9-T5R2-D3, not a latency change). The OpenAI SDK retries only a request that failed to start; a failed investigation is never retried without the owner's consent. |
| Terminal logs | LiveKit's conversation fields (`lk.pii.*`) and GenAI content fields are scrubbed from every log record, and the default level is INFO (`LUCY_LOG_LEVEL`). Provider errors are reduced to a stage and a reason code (`lucy_spike/privacy_log.py`, `research.classify`). |
| Targeted fact-checks | `fact_check`: one narrow question, at most 3 web searches, 1,500 output tokens, reasoning `low`, a 45 s limit, and a session cache. Defaults are 8 paid lookups and $1.00 per session (`LUCY_MAX_LOOKUPS_PER_SESSION`, `LUCY_LOOKUP_SESSION_USD`). Odds questions are refused. A fact-check never starts research or changes findings, and its spend is tracked under the label `lookup`. |
| Owner profile | The display name, an optional spoken form and a keyterm flag live in `local/owner_profile.json` (git-ignored), set with `python -m lucy_spike.profiles set-owner <name>`. No owner details are in the code. |

## Setup (owner, on the Mac)

1. Create the credential file. This makes the directory `700` and the file `600`, never
   overwrites an existing file, and refuses any location inside a Git worktree:

   ```bash
   bash spikes/lucy/scripts/init_env.sh
   ```

2. Open it in a local editor, paste the six values and save. Never paste them into chat:

   ```bash
   open -e ~/.config/diski9/lucy-spike.env
   ```

   (Or `nano ~/.config/diski9/lucy-spike.env`.) Do not add any API-Football key or database URL.

3. Create the isolated virtualenv (Python 3.12):

   ```bash
   bash spikes/lucy/scripts/setup_venv.sh
   ```

4. Check readiness. This reports present or absent only, never values:

   ```bash
   cd spikes/lucy && .venv/bin/python -m lucy_spike.config
   ```

5. Run the offline tests. These need no credentials, make no network calls and cost nothing:

   ```bash
   cd spikes/lucy && .venv/bin/python -m pytest
   ```

## Before any voice test: record your actual Cartesia balance

The ledger never assumes the nominal 20,000 credits. Read the remaining credits in the
Cartesia dashboard and record them (repeat whenever you check the dashboard). Voice is off,
and the audition and TTS checks refuse, until a balance is recorded. Voice output stops when
the estimate falls below a 2,000-credit reserve (`LUCY_CARTESIA_RESERVE`).

```bash
cd spikes/lucy && .venv/bin/python -m lucy_spike.budget set-cartesia-remaining <credits>
```

The ledger (`local/usage.json`) is shared by the worker, the token server and every script.
It is file-locked and cumulative across restarts. Delete it only to start a new month's count.

## Fixture extracts

Write market-free JSON extracts for two or three upcoming fixtures from your local football
store. This is read-only: no refresh and no API-Football. Files go to `local/fixtures/`, which
Git ignores:

```bash
cd spikes/lucy && .venv/bin/python scripts/extract_fixtures.py --db ../../data/diski9.sqlite --list
```

```bash
cd spikes/lucy && .venv/bin/python scripts/extract_fixtures.py --db ../../data/diski9.sqlite --fixture 1557500 --fixture 1550218 --fixture 1600385
```

The store was last ingested on 16 Nov 2026, so form and positions are as of that date, and each
extract records this freshness. The upcoming fixtures have **no stored odds**. For the
post-seal market comparison, copy `fixtures/markets/TEMPLATE.json.example` to
`local/markets/<fixture id>.json` and enter consensus reference prices yourself before kickoff.
The synthetic fixtures 900001 (State A) and 900002 (State C) are always available for dry runs.

## Running (Stage 2 only, after authorisation)

Terminal 1, the worker:

```bash
cd spikes/lucy && .venv/bin/python -m lucy_spike.agent dev
```

Terminal 2, the local test page:

```bash
cd spikes/lucy && .venv/bin/python -m lucy_spike.token_server
```

Then open http://localhost:8765 in Chrome and use a headset.

| Item | Behaviour |
|---|---|
| Session types | Talk (voice), Chat (text), and the term test with keyterms on or off |
| Switch between Chat and Talk | Possible during a session; the context is kept because it is one session |
| Terminal-only text chat (no browser, no LiveKit room) | `.venv/bin/python -m lucy_spike.agent console --text` |
| Usage so far | `.venv/bin/python -m lucy_spike.budget` |
| Measurement summary | `.venv/bin/python -m lucy_spike.metrics_log` |
| Per-session breakdown | `.venv/bin/python -m lucy_spike.metrics_log sessions` |
| Owner profile | `.venv/bin/python -m lucy_spike.profiles show` / `set-owner <name> [--spoken-as <respelling>]` |
| Keep a run's metrics separate | `export LUCY_RUN_LABEL=run3` before the worker, the token server and the post-session commands; then `metrics_log --run run3` and `metrics_log research --run run3` |
| Record the audio condition actually used | `.venv/bin/python -m lucy_spike.metrics_log audio <headset\|speakers\|external_mic\|other>` |
| Text-only conversation evaluation | `scripts/text_eval.py preflight` / `plan` / `dry-run` (no calls); `run-blind --live --owner-approved` (paid, owner-run; blind X/Y pack); `reveal <folder>` after rating; see `eval/RUBRIC.md` |
| Interruption strategy | Local VAD by default (`LUCY_INTERRUPTION_MODE=vad`, owner-approved); `auto` = LiveKit's choice (adaptive in `dev`, hosted inference) |
| Run 4 preflight (effective configuration, limits, session stop) | `scripts/run4_preflight.py` |
| Acknowledgement evidence per dispatch (lifecycle or indirect) | `metrics_log acks [--run X]` |
| Latency by turn type, long browser waits | `metrics_log latency [--run X]` |
| Manual safeguard excerpts (completed evaluation) | `scripts/eval_regroup.py excerpts <blind folder>` |
| Active personality identity (separate from the frozen evaluation) | `scripts/text_eval.py active` → `eval/ACTIVE.json` |
| Test 4 retest (benchmark + supplementary) | `LUCY_TERM_SET=retest`, keyterm list `football-v2` (`LUCY_KEYTERM_LIST=benchmark-v1` reproduces runs 1–2); results: `metrics_log sessions --run t4retest` |
| CP9.8 microphone test (Option A; prepared, not authorised) | `LUCY_TERM_SET=wpe`, `LUCY_KEYTERM_LIST=wpe-dynamic`, `LUCY_KEYTERM_EXPORT=PATH` (an export from `python -m diski9.lucy.keyterm_export`; validated strictly, no fallback; check first with `scripts/keyterm_export_check.py PATH`); procedure: `docs/evaluation/cp98_microphone_recognition_test.md` |
| Events in a time window (content-free) | `metrics_log timeline HH:MM:SS HH:MM:SS [--run X]` |
| Simplified personality assessment (completed evaluation) | `scripts/eval_regroup.py regroup / prefer / reveal / check <blind folder>`; see `eval/ASSESSMENT.md` |
| Latency outliers with context / isolated historical sessions | `metrics_log outliers --run run3`; `metrics_log --session <id>` |
| Research timeline (start, end, outcome, stage, reason; timings only) | `.venv/bin/python -m lucy_spike.metrics_log research` |
| Record an understanding outcome (Test 5) | `.venv/bin/python -m lucy_spike.metrics_log understanding <clear\|ambiguous> <resolved\|clarified\|wrong> <short label>` |
| Provider connectivity (Test 1) | `.venv/bin/python scripts/connectivity.py --live` |
| Cartesia voice audition (Test 3) | `scripts/voice_audition.py` (`text`, `list --live`, `estimate`, `generate --live`, `play --blind`, `reveal`, `select`, `cleanup`) |

Do not use the console's `--record` option. It writes a local session report that includes
the conversation.

## Layout

```
spikes/lucy/
  requirements.in / requirements.txt   pinned, universal lock (uv pip compile)
  scripts/        init_env.sh, setup_venv.sh, extract_fixtures.py, connectivity.py,
                  voice_audition.py
  lucy_spike/     config, budget, framework, markets, leakage, seal, research, lookup
                  (fact-checks), core, profiles (shared rules, personality, owner),
                  persona, privacy_log, terms, metrics_log, agent (LiveKit worker),
                  token_server
  client/         index.html, app.js, vendor/livekit-client.umd.js (2.26.2, SHA-256 in README)
  fixtures/       synthetic fixtures and synthetic market prices for offline tests
  tests/          offline tests (fake OpenAI client, sockets blocked where relevant)
  local/          git-ignored: credentials never; extracts, ledger, timing logs, audition WAVs
```
