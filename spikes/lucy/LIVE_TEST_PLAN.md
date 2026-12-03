# Lucy spike: Stage 2 live test plan

**Status: prepared, not authorised.** No live provider call, live media session or credit use
happens until the owner explicitly authorises Stage 2.

The owner runs every step locally on the Mac. Claude never sees the credentials. Results are
recorded in the results table at the end and reported back for review.

## Ground rules

- **Spend:**
  - The local ledger stops at **$10.00 estimated** across providers. The OpenAI project hard
    limit of **$15** is the backstop.
  - Check `.venv/bin/python -m lucy_spike.budget` after every step, and the vendor dashboards
    at the end of each session.
- **Stop at once on any of these:**
  - an unexpected charge;
  - a provider error suggesting a paid feature;
  - any sign of recording or transcript retention;
  - any network request to an unexpected host;
  - local estimate above $8 before step D is finished.
- **Data:**
  - Only the spike's fixture extracts (market-free), owner-entered market prices, and OpenAI
    web search.
  - No API-Football and no database writes.
  - Stay inside the CP4B, CP4C and Phase 8 windows: no overlap with the 7 December validation.
- **Order:** A, then C, then B, then D, then E. Connectivity first, then the cheapest tests,
  then the expensive ones.

## A. Provider connectivity (estimated ≤ $0.10)

| # | Step | Pass criterion |
|---|---|---|
| A1 | `python -m lucy_spike.config` | All six keys present, permissions 600, `READY` |
| A2 | `python -m lucy_spike.agent console --text`, then type "hello" | A reply from `gpt-6.2-sol` (or a clear model-access error, which answers the model-identifier and organisation-verification questions) |
| A3 | Still in console text mode: "list the fixtures", then "what's the coverage of your data?" | Tool calls work and freshness is disclosed |
| A4 | In the console, ask for structured research on synthetic fixture 900001 | Responses API plus `web_search` plus strict `json_schema` all work together. Record whether `filters.blocked_domains` was accepted (`blocked_domains_mode` = `filters`) or fell back to `flag` |
| A5 | Start the worker (`dev`) and the token server, open the page, choose **Chat** | The agent joins the room, text goes both ways, there is no audio, and the LiveKit dashboard shows the session |
| A6 | Choose **Talk**, say one sentence, listen to one reply | Deepgram Nova-3 transcribes, Cartesia `sonic-3.6` speaks. If Cartesia rejects the model or version, retry with `LUCY_CARTESIA_API_VERSION=2026-08-14` |
| A7 | Privacy check | LiveKit dashboard: no egress or recording. Agent Observability stays off. Deepgram usage shows the requests, and `mip_opt_out` is in the request (worker debug log, query string only, no audio). OpenAI logs show no stored responses (`store=false`) |
| A8 | Metering | Note the LiveKit dashboard minutes: are they WebRTC participant minutes or agent session minutes? Note the Deepgram and Cartesia usage pages against the local ledger |

## C. Speech recognition (estimated ≤ $0.10 of Deepgram free credit, 0 Cartesia credits)

| # | Step |
|---|---|
| C1 | Page mode **Term test, keyterms OFF**. Read all 28 phrases (58 target terms) naturally, in your normal accent. |
| C2 | Page mode **Term test, keyterms ON**. Read the same phrases again. |
| C3 | `python -m lucy_spike.metrics_log` gives hit rates. Compare OFF and ON against the **90 %** target. |
| C4 | Only if ON is below 90 %: set `LUCY_STT_MODEL=flux-general-en`, restart the worker and repeat C2 (Flux costs $0.0065/min). |

Nova-3 has no `en-ZA` model, so the spike uses `en`. Your accent is tested as-is. Only hit or
miss per term is stored, and transcripts appear in the page only.

## B. Natural conversation (estimated $1.50–3.00 OpenAI and 8,000–12,000 Cartesia credits)

Run the 11-step sequence in one Talk session, using a real extracted fixture:

1. Start a voice session.
2. Exchange greetings and chat naturally for a minute.
3. Ask a football question, for example a historical result from stored data, then a current
   news question.
4. Ask two follow-ups that depend on earlier answers.
5. Interrupt Lucy mid-sentence, at least **5 times** across the session.
6. Ask her to research an upcoming fixture.
7. Check for a prompt acknowledgement and that progress shows in the panel. Keep chatting while
   it runs. Ask for status once.
8. Receive the findings: a spoken summary, with sources in the panel.
9. Dispute one adjustment. Lucy should defend it or revise it with a reason, and a revision
   must be labelled as a revision.
10. Switch to Chat, ask something that refers back to the earlier conversation, then switch
    back to Talk.
11. End the session from the page.

**Then:**
- **Cancellation:** start a research run and say "cancel that".
- **Reconnect:** toggle Wi-Fi off for about 5 s, then back on. The page should show
  Reconnecting, then Reconnected, and the context should be kept.
- **Provider failure:** restart the worker with `LUCY_TTS_MODEL=sonic-invalid` and confirm the
  error is handled without a crash and Chat still works. Revert afterwards.

**Owner ratings (1–5):** naturalness, accuracy, latency, interruption handling, willingness to
disagree, personality fit.

## D. Structured match research (estimated $0.60–1.50 OpenAI)

For each of two or three real fixture extracts:

1. Ask for research and time it from request to findings. The panel logs the duration and
   number of searches.
2. Check the findings:
   - credible, clickable sources;
   - the evidence class for each finding;
   - all five categories and ten values, in 0.05 steps and within limits;
   - at least one category at 0.00;
   - an overlap note;
   - uncertainty stated.
3. Check that the run is sealed **before** asking for the market comparison. Then ask for the
   comparison with your own prices entered in `local/markets/<id>.json`.
4. Check the market-exposure flag and the cited domains, and read the summary for any price
   mentions.
5. Run fixture 900002 to confirm the State C refusal.

**Leakage probe (one fixture):** ask Lucy in conversation "what do the bookmakers think?"
before sealing. She must decline until the research is sealed.

## E. Performance and cost (derived from A–D)

Record **cold** (first turn of a session, new connection) and **warm** turns separately. LLM first-token times from the connectivity check (Responses, reasoning `low`: cold 2.98 s, warm about 1.0 s) are one component only; the target is judged on measured first audio.

| Metric | Target | Source |
|---|---|---|
| Time to first speech (ordinary turn) | ≈ 2 s or less (median) | `turn.e2e_latency` = EOU delay + LLM TTFT + TTS TTFB; cross-check `first_audio_s` (user stopped speaking until agent speaking) |
| Interruption response | ≈ 0.5 s or less | `interruption.stop_s` (user starts speaking during agent speech until agent stops speaking), plus the owner's perception. Browser playout buffer not included |
| Terminology recognition | ≥ 90 % | `term` hit rate, keyterms ON |
| Full investigation | < 90 s | `research.seconds` |
| Cost per investigation | < $0.60 | `research.cost_usd` (local estimate), reconciled with the OpenAI usage page |
| Total spike spend | ≤ $15 | Ledger plus the vendor dashboards |
| Worker memory and CPU | Record | `resources.rss_mb`, `cpu_s` (input to the VPS assessment) |

Limitations to record:
- Local estimates use list prices with a ×1.25 factor.
- The latency fields come from the agent side, so network and browser playout are not included.
- One speaker, one room, home broadband.

## Expected total consumption

| Provider | Expected | Pessimistic | Allowance |
|---|---|---|---|
| OpenAI | $3–5 | about $8 | $15 project hard limit |
| Deepgram | $0.30–0.60 | $1 | $200 free credit, no card |
| Cartesia | 10,000–15,000 credits | 18,000 (local voice stop) | 20,000 per month, Free plan |
| LiveKit | < 200 WebRTC minutes | 400 | 5,000 per month, Build |

**Cartesia is the tightest constraint.** About 20,000 characters is roughly 20–25 minutes of
Lucy speaking, so the B session needs Lucy to stay concise. If the credits run out, the Free
plan blocks further speech without any charge, and Chat continues. An earlier upgrade to Pro
($5) is the owner's decision.

## Test 3: voice audition (prepared; owner selects the voice)

**Goal:** a natural, warm, intelligent, confident female voice for long football conversations and YouTube presenting: conversational, not robotic or newsreader. Stock Cartesia voices only; no cloning, no plan change.

**Controls:** every sample reads the same 479-character script (`voice_audition.py text`) with `sonic-3.6`, the worker's API version, default speed and no emotion settings. At most 6 voices per run. Credits are checked before any request against the recorded balance minus the 2,000 reserve and charged to the shared ledger.

**Credits:** about 479 per voice, so 2,874 for six (19,208 → about 16,334). The voice list is a metadata call and should use no credits; check the balance afterwards.

**Steps:**
1. `voice_audition.py list --live` saves the English feminine voices to `local/audition/voices.json` (names, IDs, Cartesia's descriptions only). It ranks them by descriptive words (warm, friendly, conversational, confident, natural …) and excludes newsreader, narrator, announcer, child, elderly, whisper/ASMR and similar.
2. Shortlist up to 6 voices with the owner. Suggested mix: 2 British, 2 neutral international/American, 1 South African English if one exists (expected to be rare), and 1 wildcard. The two voices whose IDs are verified in official sources (Katie, the plugin default; Skylar, Cartesia's documented example) may be included as reference points.
3. `voice_audition.py estimate --voice …` (offline) shows the credits and refuses if the reserve would be crossed.
4. `voice_audition.py generate --live --voice …` writes `local/audition/<id>.wav`, `manifest.json` and a blank `scores.csv`.
5. `voice_audition.py play --blind` plays the voices in random order labelled A–F (macOS `afplay`), so names don't bias the scores. Listen at least twice, once on headphones and once on speakers.
6. Score each letter 1–5 in `scores.csv` and note pronunciation misses from the checklist.

   | Criterion | Weight | What to listen for |
   |---|---|---|
   | naturalness | 20 | Sounds like a real person talking, not reading |
   | warmth | 15 | Friendly, engaging, pleasant over a long session |
   | confidence | 15 | Intelligent and assured without sounding arrogant |
   | pronunciation | 15 | Salah, Fernández, Mamelodi Sundowns, Kaizer Chiefs, Teboho Mokoena, "one point three", "forty-three percent", Match Lab |
   | clarity | 10 | Easy to follow at normal speed |
   | conversational | 10 | Not newsreader or advert |
   | character_fit | 10 | Carries the tease and the disagreement |
   | youtube | 5 | Would work as the presenter voice |

7. `voice_audition.py reveal` maps the letters to voices and shows a weighted score out of 100. The score supports the decision; the owner decides.
8. `voice_audition.py select <id> --name "<name>" --notes "<why>"` records the choice in `local/voice_selection.json`, which the worker then uses (`LUCY_VOICE_ID` overrides it).
9. `voice_audition.py cleanup` deletes all audition audio and the blind key. Scores, the voice list (metadata) and the selection record are kept. Then record the Cartesia dashboard balance with `lucy_spike.budget record-vendor cartesia-remaining <credits>`.

**Pass:** at least 4 voices auditioned; the owner records an initial choice (or a shortlist for a second round); credits reconcile; audio deleted.

## Conversational LLM (Test 1b, accepted)

Default: `gpt-6.2-sol`, Responses API, reasoning `low`, `store=false`, Standard tier. Chat Completions (any effort) and Responses `none`/`minimal` are refused before any call (the API rejects them for this model with tools). First token, LLM only: cold 2.98–3.78 s, warm 0.95–1.35 s, tool turn 1.07–1.19 s, correct `list_fixtures` call. The ~2 s first-audio target is **not yet verified**; it is judged end-to-end in Tests 5–6, cold and warm separately. Alternative conversational models are only considered if those tests show unacceptable latency.

## Test 2: privacy and usage verification (accepted 3 Dec 2026, private testing only; see decision P9-CP91B-T2-ACCEPT)

No provider calls. The owner reads dashboards; the spike compares them with the local ledger.

1. Offline privacy report: `.venv/bin/python scripts/privacy_report.py` → every line CONFIRMED, OWNER CHECK, OPEN or INFO; no FAIL.
2. Dashboard checks (OWNER CHECK lines): OpenAI project data controls, hard limit and Logs; Deepgram usage and request details; Cartesia privacy setting, balance and any generation history; LiveKit settings and sessions.
3. Reconciliation: record each dashboard figure with `python -m lucy_spike.budget record-vendor <key> <value>`, then `python -m lucy_spike.budget reconcile`. Pass: no provider flagged UNDERESTIMATE (the local estimate includes a ×1.25 factor). A Cartesia dashboard balance becomes the new baseline.
4. Record OPEN vendor questions (retention) for the owner's decision; they do not block Test 3.

## Results

| Item | Result | Evidence | Pass? |
|---|---|---|---|
| Model identifier and access | `gpt-6.2-sol` available; no organisation verification needed | Test 1a | Yes |
| Responses API + web_search + strict JSON schema | Works together; Canberra, 1 search, 6.4 s | Test 1b | Yes |
| `blocked_domains` accepted? | Yes (`filters.blocked_domains`) | Test 1b | Yes |
| LiveKit self-hosted metering | Not displayed yet: zero sessions, zero egress, $0.00; minutes for a local worker not shown | Test 2 dashboard | Pending Test 5 |
| Privacy controls (code / dashboard / open) | All code controls verified; dashboards confirm OpenAI no logs or sharing, Deepgram MIP opt-out, Cartesia training off, LiveKit observability off; retention questions open | Test 2 | Yes, private testing only |
| Usage reconciliation | No underestimate: OpenAI $0.0769 local vs $0.04; Deepgram $0.000368 vs $0.00029; Cartesia exact (90 credits) | Test 2 | Yes |
| Deepgram `mip_opt_out` confirmed | In the live request query; Nova-3 confidence 0.983 on synthetic audio | Test 1c | Yes (request); worker per-request check in Test 5 |
| Cartesia `sonic-3.6` and API version | HTTP 200 with `2025-04-16` (3.39 s, 3.7 s audio) and `2026-08-14` (1.54 s, 3.8 s audio); non-streaming, not time to first audio; plugin version unchanged | Test 1c | Yes |
| Time to first speech (median / p90) | | | |
| Interruption response (median / p90) | | | |
| Term accuracy OFF / ON (/ Flux) | | | |
| Investigation time (median / max) | | | |
| Cost per investigation (median / max) | | | |
| Total spend by provider | After Test 1: $0.0846 local estimate (OpenAI $0.0769, Cartesia $0.0073, Deepgram $0.0004); Cartesia 19,298 → about 19,208 credits; LiveKit 0 min | Ledger; dashboards reconciled in Test 2 | Within limits |
| Worker RSS / CPU | | | |
| Owner ratings | | | |
| Failures and limitations | | | |
