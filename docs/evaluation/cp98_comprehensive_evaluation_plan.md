# CP9.8 comprehensive evaluation: Chat, then Talk (plan and costs)

> **PREPARED, NOT AUTHORISED, NOT RUN (17 Dec 2026, K7).** This replaces the deferred standalone personality preview ([`cp98_personality_preview_plan.md`](cp98_personality_preview_plan.md), P9-CP98-EVAL-STRATEGY) as the plan for the one comprehensive paid evaluation. It keeps that plan's scenarios, scorecard, profile procedure, Mac procedure and provider checklist, and adds Talk, memory, the interface and the K7 costs.
>
> Running it needs, in order:
> 1. Independent review and owner acceptance of K7.
> 2. Authority for the consolidated feature-branch push and integrated CI, and a passing CI run.
> 3. The owner's provider checks (§7).
> 4. The Mac updated to the reviewed commit, with the private profile in place (§8).
> 5. A passing preflight for each session.
> 6. Separate paid execution authority, with the allowance for each segment and the fact-check decision (§6).
>
> Nothing here authorises a paid call.

## 1. What it is

The evaluation is one natural football conversation in two segments:
- **Chat** (typed) first, to judge personality and analytical behaviour without voice;
- then **Talk**, to judge the spoken experience.

A short scenario guide (§3) suggests topics. It is not a script.

**Please don't** (as in the preview plan §1):
- ask Lucy to be funny, use your name or banter. Whether she does it unprompted is the test;
- type a concrete reassessment request with a value (in Chat that starts a paid reassessment);
- click Apply, Agree, Reassess or Start research.

You can disagree conversationally at no extra cost. A spoken card never starts by itself; you would have to click it.

## 2. What is judged

The scorecard is the preview plan's §2 (warmth and familiarity, humour and banter, analytical independence, subjective accommodation, clarity and numbers, honesty about evidence), plus:

| Area | What good looks like | Where |
|---|---|---|
| Natural callbacks | She refers back to earlier points when it helps, not by rote | Both |
| Cross-match and general recall | "What did we say about X?" works for an earlier match and for the general chat; she says what was discussed, not new facts | Both |
| Historical v current values | She says when an earlier figure may have changed, and uses current data for analysis | Both |
| Portfolio discussion | Read-only and accurate; follow-ups keep the thread | Chat |
| Judicious fact-checking | At most one per answer, only when it matters, reported as an outside source with dates | Both |
| Unified transcript | Talk's words appear as bubbles and are replaced once by the saved exchange; unspoken parts are collapsed and labelled | Talk |
| Orb and status words | The state shown is the true state: listening, hearing you, thinking, checking, speaking, stopped, waiting | Talk |
| Recognition quality | Your words are recognised; unfinished recognition is marked "not finished", never kept as a message | Talk |
| Turn-taking and interruptions | Cut-ins stop her promptly; "yeah" over her speech doesn't stop her | Talk |
| Stop, Wait and Resume | Stop and Wait hold her; Resume or "go on" carries on from the first unheard sentence, without new analysis | Talk |
| Playback synchronisation | Her bubble keeps pace with her voice | Talk |
| Response latency | Pauses before replies feel natural; slow tools are acknowledged | Talk |
| Approval integrity | A corrected question withdraws the old card; nothing is applied without a click | Both |
| Financial safeguards | Nothing passes the allowance; refusals say why | Both |

Score each area **1 to 5** with an optional note. No screenshots are needed: content-free diagnostics are collected automatically (§9).

## 3. Scenario guide (optional prompts)

**Chat (about 30 turns, 20 to 25 minutes):**
1. **Opening and small talk.** About 4 turns.
2. **One researched match**, about 10 turns: Power and Tempo, the table, a prediction, a "why".
3. **A disagreement**, about 6 turns. Push back on a subjective point ("I think you're underrating their home form"), then on an evidential one.
4. **Your portfolio**, about 4 turns, with a direct follow-up.
5. **Switch to a second match and back.** Then ask "what did we say about the first one?". About 4 turns.
6. **Something general** ("who's the best manager right now?"). About 2 turns.

**Talk (20 to 25 minutes, representative):**
1. **Continue where Chat left off.** This tests cross-mode memory.
2. **A natural discussion**, including one deeper question that needs two lookups.
3. **Interruptions.** Cut in once mid-answer. Say "yeah" over her once.
4. **Controls.** Say "Stop" once, then press **Resume**. Say "Wait", then "go on".
5. **Type one message while Talk is on.**
6. **Recall.** Switch match once. Ask about something said earlier in Chat.

If something fails, carry on naturally. The stop conditions are in the preview plan §6. Also stop the Talk segment if the session's remaining allowance falls below about US$0.60. Lucy refuses turns once less than a turn's US$0.30 reservation (plus any nested check) remains, and says so.

## 4. Costs (K7 recalculation; planning figures, not provider quotes)

**Basis.**
- **Token sizes:** the current payloads (K3 persona, K4 recall, index and rules), checked against Run 3's provider-reported counts.
- **Cache share:** Run 3's observed value of about 3.1k cached tokens per call (representative), or no cache at all (conservative).
- **Prices:** the approved conversation prices and the approved voice prices, applied at the existing ×1.25 safety factor.
- **Tools and checks:** the K7 simulation mix of 1 to 3 calls per turn and one bounded fact-check per block.

These are application charges, not provider cash.

| Segment | Expected | Conservative | Notes |
|---|---|---|---|
| Chat, 30 turns | about **US$1.57** | about **US$2.40** | 1.52 / 2.25 conversation; one fact-check: 0.05 reported (0.156 if its usage were unknown) |
| Chat, 40 turns | about **US$1.98** | about **US$3.11** | two fact-checks |
| Talk, 20 min (simulated) | **US$2.73** | about US$3.0 | 32 turns; conversation 1.65 + voice 1.03 + one check 0.05 |
| Talk, 25 min (simulated) | **US$3.40** | about **US$3.75** | 40 turns; conversation 2.10 + voice 1.25 + check |
| Talk, 30 min (simulated) | **US$4.04** | **US$4.50** | 48 turns representative; 36 longer turns conservative (no cache, 600-character replies) |
| Provider-failure contingency | — | **+US$0.75** | up to three turns settled as unknown (whole US$0.30 reservation each) |

Conservative Talk at 20 and 25 minutes is scaled from the 30-minute conservative simulation.

## 5. Allocation options

The **allowance** is a session's ceiling (`--cap`). It is **not a spending target**, and nothing has to be spent. Each session's cap must fit what is left of the programme when it starts (the launcher checks, with open reservations counted in full). Each session also needs about **US$0.50 of headroom** above its expected spend: the US$0.30 turn reservation, a US$0.15625 nested check and open voice reservations.

Programme figures are the last reported planning positions (spent US$5.715722, left **US$10.784278**), not a fresh ledger check. December has US$14.400258 left under US$30. A January start resets the month but **never** the programme.

| Option | Sessions and allowances | Expected | Conservative (incl. contingency) | Programme left after (expected / conservative) |
|---|---|---|---|---|
| **1. Concise Chat, then representative Talk** (recommended) | Chat 30 turns, `--cap 3.00`; Talk 20–25 min, `--cap 6.00` (the representative Talk allowance) | **US$4.30–4.97** | **US$6.15–6.90** | about US$6.5–5.8 / US$4.6–3.9 |
| **2. Longer combined evaluation** | Chat 40 turns, `--cap 4.00`; Talk 30 min, `--cap 6.00` | **US$6.02** | **US$8.36** | about US$4.8 / US$2.4 |

**Option 1** leaves room for a short follow-up evaluation after refinements. **Option 2** is justified only if the owner wants the longest Talk session in one sitting: its two caps (US$10.00) use almost the whole remaining programme as ceilings, though the expected spend is about 60% of that. A single combined session (`--cap` up to US$10.00) is possible but not recommended, because separate sessions isolate Chat and give a programme check in between.

## 6. Fact-checks (Option B in principle)

Lucy may decide to make **one bounded fact-check per answer** when it matters. It has its own reservation of US$0.15625 (about US$0.05 at typical usage), the same ceilings and frequency count as everything else, and no retry. K7 verified that an admitted turn gives the nested check no way past any safeguard.

The owner confirms Option B, or no fact-checks, as part of the execution authority. No launcher switch is added.

## 7. Provider checks (owner, before execution)

These are the preview plan's §5:
- OpenAI project budget, and whether it is enforced or informational;
- December spend, and that the project is used only for this;
- Deepgram and Cartesia balances;
- the approved prices still current;
- LiveKit Ship renewal on 1 Jan 2027;
- reconciliation of Run 3 and its retry in provider cash.

None of this is needed during K7 offline work.

## 8. Mac and private profile

Follow the preview plan's §4 procedure, with these changes:
- update to the reviewed commit, not the earlier one;
- `profile-init`, then edit, then `profile-check`;
- run preflight for each session with its own `--cap`;
- add `--voice` for Talk.

The synthesis allowance is 50,000 characters, launcher-only. The 30-minute simulations used at most about 17,000.

## 9. Automatic, content-free diagnostics

These are collected without owner effort:
- per-turn diagnostics: calls, tools by name and outcome code, reported usage, the K4 sizing pairs (estimate against reported input), K7 output bounds, unknown-usage and overrun counts;
- the lifecycle timeline: state changes, interruptions, pauses, resumes, recoveries and delivery outcomes, all numbers and codes only;
- playout probe timings;
- the ledger reconciliation (`reconcile`): programme, month, session, synthesis characters and settlement bases.

**Live calibration.** The `sizing` pairs give the first live estimate-against-reported evidence for the current payloads. Admission must have stayed conservative (estimate ≥ reported) on every call; any call reported above its estimate is listed. Tool-result ratios are calibrated here for the first time.

## 10. After the evaluation

1. Run `reconcile` and check provider cash against the application ledger.
2. Score the sheet (§2).
3. Review the sizing calibration (§9).
4. Agree the refinements (3–8 h contingency), then the remaining CP9.8 stages.

## 11. Clarifications (17 Dec 2026, after K7 acceptance)

- **Allocation and stopping.** The provider-failure contingency splits Chat US$0.25 and Talk US$0.50. Whether a US$3.00 Chat allowance covers Chat, the stopping strategy, the programme fit at each start, and why the 40-turn figures differ from the preview's are set out in [`cp98_evaluation_readiness.md`](../architecture/phase9_cp98/cp98_evaluation_readiness.md) §1. Chat is planned against the higher, preview conservative rate, about US$0.09 a turn.
- **Simulated durations.** Total simulated duration is listening plus Lucy's speech. Recognition is metered almost all of it, because the microphone stays open while she speaks; synthesis time **overlaps** recognition and does not add to it. Model latency was simulated as zero, so a real session fits fewer turns into the same minutes. The simulations show no provider failures or real supersession, and the conservative one is not an absolute worst case.
- **Scenario-guide additions** (no extra cost):
  - in Talk, about **10 natural cut-ins** across the segment, for the Stage C interruption sample;
  - **one spoken reconsideration request** with its card left unclicked.
- **Gate L1.** The owner may designate the Talk segment as the Gate L1 re-run (readiness §2, F5).
