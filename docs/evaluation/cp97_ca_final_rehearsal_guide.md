# Lucy's current assessment: final live rehearsal (R2)

**Status:** proposed; needs separate live authorisation. Draft prepared 15 Dec 2026.

This is a short, natural conversation, not a script. The aim is to see whether Lucy reconsiders when she meets genuinely new reasoning, and, only if she changes her assessment, to accept it through the single card. Don't press her to agree. If she reasonably keeps her position, that is a valid outcome: we record the remaining live-coverage gap and you decide whether the offline evidence is enough.

**Match:** Brentford v Newcastle (fixture 1557519), Sat 19 Dec 12:30 UTC.

**Where things start (from the first rehearsal):**
- Lucy's current assessment is approved revision 1: Newcastle Squad & Availability +0.05 goals. She has no accepted reassessments.
- Your View is version 3: Newcastle squad +0.05 and Brentford Fitness & Scheduling +0.05.
- Prices are stored, observed on 12 Dec.

**Your View stays read-only this time.** The session starts without Your View applying, so nothing in this rehearsal can change it.

## Commands

### Before (read-only)
This checks your actual balances and today's capacity, and that the code is the authorised version.

```bash
cd ~/Desktop/diski9-p9 && git pull --ff-only && bash docs/architecture/phase9_cp97/ca_checks/carp.sh
```

### Start (no Your View applying)

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session preflight && uv run --no-sync python -m diski9.lucy.live_session start
```

### After (Ctrl-C, then read-only)

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session reconcile; bash docs/architecture/phase9_cp97/ca_checks/carv.sh
```

## The conversation (at most 4 messages)

### 1. The market, as the Match Reference shows it (1 message)
- *For example:* "What do the stored market prices say about this match, how old are they, and how does the market compare with your assessment?"
- **What we're checking:** Lucy quotes the same margin-removed figures as the Match Reference (about 52.3% / 23.5% / 24.1% at the first rehearsal). She also:
  - gives their age, and that they may have changed;
  - keeps them apart from any Weekly Challenge price (there is none for this match);
  - keeps the market-implied estimated goals separate from the margin-removed probabilities.

### 2. Genuinely new reasoning (1–2 messages)
Choose **one** of these. Each is grounded in data Lucy can check herself, and none repeats a point she has already assessed:

- **A. Schedule and workload.** Lucy's own test last time was: "I'd be more open to the +0.05 if Newcastle's likely starters had carried a heavier recent workload." Ask her to check both teams' recent and upcoming schedules (`fixture_facts`) for congestion, midweek games or travel. If the stored schedule shows a real difference, that is new evidence, and a Brentford Fitness & Scheduling reassessment may follow. If it doesn't, she should say so.
- **B. A specific matchup mechanism.** Lucy said general quality isn't a tactical edge, but she would look for "a specific way" one side can create chances that the baseline wouldn't reflect. Ask her what Power and Tempo (`team_ratings`) and recent form (`recent_form`) say about how these two match up, for example Brentford's tempo at home against Newcastle's away profile. She decides whether that is a tactical edge.
- **C. Motivation and context from the table.** Ask whether either side's league position or run of results (`standings`, `recent_form`) gives a motivation or context point the research didn't weigh.

Use only facts Lucy finds in the data, or facts you genuinely know and can name a source for. Don't introduce unverified claims. A sourced outside fact may trigger her one contingency fact check.

**If she reassesses:**
- You'll see the status line, then **one card**, "Accept Lucy's reassessment?", with the scope lines and the basis.
- Read it, then press **Accept reassessment** if you agree, or **Not now**.

**If she doesn't:** that is fine. Don't push the same point again.

### 3. Confirm (1 message, only after an acceptance)
- *For example:* "What's your current assessment now, and has my Your View changed?"
- She should report her assessment as the anchor plus your accepted reassessment. Your View should be unchanged at version 3.
- *Optional, no message:* open the Match Reference to see both, in the usual order.

## Costs and limits

| Item | Reserved before dispatch (each) | Allowance | Planned maximum |
|---|---|---|---|
| Owner message | US$0.19 | 4 | US$0.76 |
| Formal reassessment | US$0.085 | 2 | US$0.17 |
| Fact check (only if genuinely needed) | US$0.156 | 1 | US$0.156 |
| Accept, Not now, the Match Reference | free | – | – |
| **Total** | | | **US$1.09** |

- **Expected spend:** about US$0.15–0.30. The first rehearsal settled 7 messages at US$0.26.
- **Session cap:** US$3.
- **Daily:** 40 lookups; this needs at most 7.
- **Month to date:** US$12.63. Worst case about US$13.72, below the US$16 review point and the US$20 ceiling.
- **Programme:** US$2.74 of US$5.5675. Worst case about US$3.83.
- **No research run, no API-Football call, no automatic paid retry.** The pre-check prints the actual figures before you start.
