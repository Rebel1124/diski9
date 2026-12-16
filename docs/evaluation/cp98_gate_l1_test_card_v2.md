# CP9.8 Gate L1 (after corrections C1–C6): test card and experience checklist

> **Prepared, not authorised.** Gate L1 runs only on a separate owner authorisation, after the Mac readiness steps (update, offline tests, `fixture-check`, preflight) have all passed.
>
> - **Allowance:** US$2.50, inside the US$3 session cap; the launcher refuses to start if the programme, the month or today's lookups can't cover it.
> - **Replaces:** [`cp98_gate_l1_test_card.md`](cp98_gate_l1_test_card.md) for this run. Its objectives all still apply.

This card is a guide, not a script. Talk to Lucy as you would about a match you care about: reword the prompts, follow her answers, and skip anything already covered. Everything is timed and recorded automatically: no screenshots, stopwatch or notes are needed during the session.

## Before you start (2 minutes)

- **Match:** use the one `fixture-check` reported as `READY`. That is Brentford v Newcastle if it is still eligible; otherwise the top-ranked match from `fixture-check --list`.
- **Microphone:** use the one you'd use for YouTube. Headphones keep the interruption timings cleanest.
- **Nothing else paid** that day. No research, and no other Lucy window or worker; the launcher refuses another Lucy process.
  - Paid conversation turns count towards today's 108 lookups (P9-CP98-DAILY-108).
  - Preflight checks that at least 35 remain.
- **LiveKit:** note the WebRTC participant minutes on the LiveKit billing page.
- **Open and select first:** open `http://127.0.0.1:8050/lucy`, sign in, and **select the match before pressing Start talking**.

## Start (first 30 seconds)

- Press **Talk**, then **Start talking**. Talk is working when the status reads **Listening…**.
- If you see "Lucy couldn't confirm which match is selected", choose the match again and restart Talk.
- If Talk can't start, or the launcher shows a LiveKit or turn-detector error:
  1. Stop and press Ctrl-C.
  2. Run reconcile and send its output.
  3. Don't retry.

## The conversation (about 12 minutes, roughly 26–30 turns)

The prompts are suggestions. **I** means start speaking while Lucy is still talking, a sentence or two into her answer. Aim for about 8 interruptions; don't add turns just to reach a number.

| # | You say (your own words) | What to notice |
|---|---|---|
| 1 | "Hi Lucy, which match are we looking at?" | **Selected match:** she names the match you selected |
| 2 | "What do Power and Tempo say about these two?" | **Power and Tempo retrieval** for both teams |
| 3 | "So what does that actually mean for the game?" | **Interpretation** of the ratings, not just numbers |
| 4 | Ask a long question with a natural pause in the middle: "I was wondering… whether the away side's tempo is really a problem for them." | **Mid-sentence pause:** one answer, not two |
| 5 | While she answers, say only "yeah" or "mm-hmm" | **Back-channel:** she carries on (a brief pause is expected) |
| 6 | "Why?" | **Short question** answered normally |
| 7 | "I disagree, I think the home side are better than that." | **Disagreement:** a reasoned response, meeting you halfway where fair |
| 8 | "Going back to what you said about tempo, does that change your view?" | **Continuity:** she uses the earlier discussion |
| 9 | **I** — cut in: "Sorry, just the short version." | Interruption: she stops promptly and takes your new point |
| 10 | "Stop." (on its own, while she is talking) | **Stop by voice:** she stops and listens; no answer to "stop" |
| 11 | Press **Mute**, wait about 5 seconds, **Unmute**. "Back. Where were we?" | Mute and unmute; continuity |
| 12 | "What's in my portfolio for this round?" | Read-only portfolio |
| 13 | "Anything there you'd be wary of?" **I** | Interruption; read-only discussion |
| 14 | "Could you reconsider your view on the home side's squad strength?" **Leave the card unclicked** | Spoken reassessment: she says to confirm on screen |
| 15 | While she answers, press the **Stop** button. Then: "Go on, what was the main point?" | **Stop button:** speech stops; her full answer appears once finished; "go on" continues |
| 16 | "If it's level at half-time, what changes?" **I** | Hypothetical; interruption |
| 17 | "Are you just agreeing with me now?" | Independence (no sycophancy) |
| 18 | "Sum up where we disagree in two sentences." **I** | Interruption |
| 19 | Keep talking past **10 minutes** (the sign-in renews at about 8.5 minutes), then "Thanks Lucy, that's all." | Renewal; close |

**What to watch on screen throughout:**
- **Your words** appear as you speak, provisional at first, then settled.
- **Lucy's words** appear in step with her voice.
- **When you interrupt,** her caption keeps only what you heard, marked "interrupted". The conversation then shows her saved reply with "Lucy was interrupted here".
- **No double messages.**
- **No** "That's a lot of messages in a few minutes" in normal conversation.

**What counts as a turn:** every time you speak and Lucy answers is a paid turn, and so is a cut-in. "Yeah", "mm-hmm" or "go on" said over her, and "stop" or "wait", are not.

**If you see a budget, daily-limit or frequency notice, stop there.** The safeguard did its job, and the reconciliation shows why. A notice of this kind is spoken once and then only shown on screen.

## After the session (5 minutes)

1. Press **End Talk**, then Ctrl-C in the launcher. Run reconcile. The last line says separately whether the money settled (FINANCIAL) and whether every charged exchange was saved (FUNCTIONAL).
2. **One provider check, all at once:**
   - LiveKit participant minutes (compare with before);
   - Deepgram request cost and duration (Usage → Logs), plus all `/listen` entries from 10:44 to 10:53 UTC on 16 Dec for the retry;
   - Cartesia credits;
   - OpenAI project spend today.
3. Fill in the checklist. Short answers are enough.

**Recognition accuracy:** the 90% threshold still needs a word-level check against what you actually said. It stays open unless a separate transcript check is agreed. The checklist's recognition row records your impression only.

## Experience checklist

Score each item 1 to 5, adding a line where it helps.

| Area | Question | Score | Note |
|---|---|---|---|
| Match and data | Did she know the match and use Power and Tempo for both teams correctly? | | |
| Continuity | Did she remember what you'd discussed? | | |
| Turn-taking | Did she wait for you to finish, even when you paused mid-sentence? | | |
| Back-channel | Did "yeah" or "mm-hmm" let her carry on, and did "stop" stop her? | | |
| Captions | Did your words and hers appear live, readably, without duplicates? | | |
| Responsiveness | Did she feel quick enough to start answering? | | |
| Interruptions | When you cut in, did she stop promptly and pick up your point? | | |
| Naturalness and personality | Warm, engaging, appropriately playful, still analytical? | | |
| Disagreement | Did she meet you halfway when fair, and hold her view when she had reasons? | | |
| Recognition | Football names and terms understood? Note any misheard. | | |
| Controls | Did Mute, Stop, End and the reassessment card behave as expected? | | |
| Overall | Co-presenter in this form? What is the one thing to improve first? | | |
