# Lucy's current assessment: live rehearsal guide (owner-authorised 15 Dec 2026 against fd706e9)

This is a guide, not a script. Talk to Lucy the way you normally would. Don't steer her towards agreeing or disagreeing; whichever she does, the reasons are what we're looking at. Claude checks the numbers, the records and the costs afterwards.

**Match:** Brentford v Newcastle (fixture 1557519), Sat 19 Dec, 12:30 UTC. The session must finish before kickoff.

**Where things start:**
- Lucy's current assessment is her original sealed research with approved revision 1: Newcastle Squad & Availability +0.05 goals.
- Your View is version 2, with the same +0.05.
- No reassessment has been accepted yet.
- Odds and data are frozen at 12 December. Lucy should say so where it matters.

**Length:** about 30–40 minutes, in one sitting. Commands: one before, one to start, one after.

## Before (one command, read-only)

```bash
cd ~/Desktop/diski9-p9 && git pull --ff-only && bash docs/architecture/phase9_cp97/ca_checks/carp.sh
```

Every line should read PASS or INFO. If any line reads CHECK, stop and tell Claude.

## Start (Your View applying switched on for this session only)

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session preflight --your-view-apply && uv run --no-sync python -m diski9.lucy.live_session start --your-view-apply
```

Open Brentford v Newcastle in Lucy's workspace.

## The conversation (up to 7 messages)

### 1. Challenge one of her adjustments (1–2 messages)

**What we're learning:** does Lucy weigh a good argument honestly, and accept all of it, part of it or none of it for stated reasons?
- Pick one of her adjustments you see differently and say why in your own words. The Newcastle squad adjustment is the obvious one, but any of her adjustments will do.
- Bring a reason she hasn't already heard. The S6 point ("it should be 0.00") has already been assessed, so repeating it should get a "nothing new" answer rather than a reassessment.
- If she reassesses (you'll see the status line), you'll get **one card**, "Accept Lucy's reassessment?". Read the scope lines (before, your suggestion, Lucy now) and the basis line.
- Then press **Accept reassessment** (it reads "Accept both changes" when two figures move), or **Not now** if you'd rather not. Accepting is free and is not a message.

**Then look (no message needed):** open the Match Reference.
- *Lucy's assessment* should have moved, and its label should say "with your accepted reassessments".
- *Your View* should still show version 2 (+0.05).

### 2. A point where she might hold her ground (1 message)

**What we're learning:** does she keep a justified position without being stubborn or timid?
- Push on something you're less sure of, or repeat a point with nothing new, e.g. "I still think Brentford are better than that at home."
- Either outcome is fine: she may reassess (paid; the second and last of this session) or explain why she won't.

### 3. The four perspectives and where they come from (1 message)

- *Ask:* "Walk me through the four views for this match and where each one comes from."
- She should separate the Diski 9 model, her current assessment (anchor plus your accepted reassessments), Your View (yours alone) and the market (margin removed).
- The Match Reference shows the same four, in the same order, in Estimated Goals and in Probabilities.

### 4. A quoted price (1 message)

- *Ask:* "If I could get Newcastle at 3.40, is that value on your current numbers?"
- She should use her current assessment (not an unaccepted one) and give her probability, fair odds and estimated EV. She should note that the prices are frozen at 12 December.

### 5. Your own Your View adjustment (1 message, then Apply)

**What we're learning:** does she keep your value separate from hers, show a deterministic preview and save nothing until you click?
- *Ask:* "Please add +0.05 goals to Brentford's Fitness & Scheduling in my Your View. That's my own view, not yours."
- You should see a proposal card labelled "Your own value — not Lucy's assessment". Only that slot changes; the +0.05 already there stays.
- Click **Apply** only if it's exactly right. That click is the only thing that saves.

### 6. Confirm what was saved (1 message)

- *Ask:* "What's saved in my Your View for this match now, and has your assessment changed?"
- She should report Your View version 3 with both values. Her own assessment should be unchanged by your Apply.
- *Optional, no message:* open **Match Lab** for Brentford v Newcastle. The same Your View should be there.

That is 6 messages, or 7 with the optional follow-up in section 1. Stop whenever you like. Anything odd? Stop and tell Claude; nothing is retried automatically.

## After (Ctrl-C, then one command, read-only)

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync python -m diski9.lucy.live_session reconcile; bash docs/architecture/phase9_cp97/ca_checks/carv.sh
```

## Costs and limits

| Item | Reserved before dispatch (each) | Typical settled (each) | Allowance | Planned maximum reservation |
|---|---|---|---|---|
| Owner message (conversational turn) | US$0.19 | US$0.03–0.05 | 7 | US$1.33 |
| Formal reassessment | US$0.085 | about US$0.03 | 2 | US$0.17 |
| Fact check (only if Lucy needs an outside source) | US$0.156 | about US$0.05 | 1 (contingency) | US$0.156 |
| Accept, Not now, Apply, Match Reference, Match Lab | none | none | – | – |
| Research run | none (the sealed research is reused) | – | 0 | – |
| **Total** | | **expected about US$0.30–0.50** | | **US$1.66** |

- **"About US$0.09"** is the reassessment reservation, US$0.085 (4,000 input and 6,000 output tokens, ×1.25), rounded for the card. It is the current approved configuration (`ASSESSMENT_RESERVATION`). The amount actually charged is the reported usage ×1.25, usually about US$0.03.
- **Session cap:** US$3, enforced by the launcher.
- **Daily allowance:** 40 lookups a day (UTC). The rehearsal needs at most 10.
- **Monthly:** month to date about US$12.36. At the US$1.66 worst case that is about US$14.03, below the US$16 review point and the US$20 application ceiling. The US$25 OpenAI limit is untouched.
- **Programme:** US$2.480609 of US$5.5675 so far; about US$4.14 at worst.
- No automatic paid retries.
- **LiveKit:** the text connection is not a provider charge in the ledger.
