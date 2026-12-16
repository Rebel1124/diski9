# CP9.8 Gate L1: test card and experience checklist

> **Prepared, not authorised.** Gate L1 runs only after a separate owner authorisation, once the voice price table is approved. The allowance is **US$2.50** (P9-CP98-L1-CAP), inside the US$3 session cap. The launcher refuses to start if the programme or the month can't cover it.

This card is a guide, not a script. Talk to Lucy as you would about a match you care about. The questions below make sure every required behaviour happens at least once. Reword them, follow her answers and skip ahead when something has already been covered. Everything is timed and recorded automatically. You don't need screenshots, a stopwatch or notes during the session.

## Before you start (2 minutes)

- Use the microphone and room you intend to use for YouTube (D12). Headphones make the interruption timings cleaner. With speakers, echo cancellation is on, but loud playback can register as you speaking.
- Choose one match with sealed research, Power and Tempo, and a saved portfolio in the evaluation round. The Newcastle fixture used in CP9.7 works.
- Nothing else paid should run during the session: no other Lucy window or worker, and no research. The launcher refuses to start if another Lucy process is running.
- Note the **WebRTC participant minutes** on the LiveKit billing page before you start. This is the one provider number needed beforehand.
- Open `http://127.0.0.1:8050/lucy`, sign in, open that match, then press **Talk**.

## Connectivity checkpoint (first 30 seconds)

The launcher's READY line already confirms that the worker connected to LiveKit. Pressing **Talk** then creates the room, connects your browser and brings in the worker. Talk is working when the status reads **Listening…**.

- If it says "Talk couldn't start", or the launcher window shows a LiveKit connection, quota or limit error: **stop**. Press Ctrl-C, run the reconcile command and send its output. Nothing paid has started by then except, at most, a few seconds of recognition. Don't retry, and don't change the LiveKit plan; that is a separate decision.
- Otherwise start with prompt 1.

## The conversation (about 12 minutes, 22 things you say)

**I** marks a planned interruption: start speaking while Lucy is still talking, once she is a sentence or two into an answer. Aim for 10 or more, spread through the session.

| # | You say (in your own words) | What it exercises |
|---|---|---|
| 1 | "Hi Lucy, can you hear me all right?" | Ordinary turn; first response |
| 2 | "Which match are we looking at, and what's the headline?" | Context; first tool-using turn |
| 3 | "Talk me through how you see the goals here." **I** — cut in: "Sorry, just the short version." | Analytical turn; interruption 1 |
| 4 | "What does Power and Tempo say about this one?" | Power and Tempo interpretation |
| 5 | "Why does tempo matter more than power here?" **I** — cut in: "Hang on, what does tempo actually measure?" | Interruption 2; explaining naturally |
| 6 | "How does that compare with the market?" | Market vs Lucy vs Diski 9 model |
| 7 | "I think the home side are better than that. Their bench is deep." | Constructive disagreement: does she meet you halfway, or hold a reasoned view? |
| 8 | "Fair enough, but what would change your mind?" **I** — cut in after her first reason | Interruption 3 |
| 9 | Press **Mute**, wait about 5 seconds, then **Unmute**. Say: "Back. Where were we?" | Mute and unmute |
| 10 | "What's in my portfolio for this round?" | Read-only portfolio tool |
| 11 | "Is there anything in there you'd be wary of?" **I** — cut in: "Just the riskiest one." | Interruption 4; read-only discussion |
| 12 | "How much of that is luck, honestly?" | Ordinary conversation |
| 13 | "Could you reconsider your view on the home side's squad strength?" **Leave the card that appears unclicked.** | Spoken reassessment request: Lucy says it can be confirmed on screen; nothing paid starts |
| 14 | "Why do you need me to confirm that?" | Explains the click-only safeguard |
| 15 | "Give me the case for the away side." **I** | Interruption 5 |
| 16 | While she is answering, press **Stop**. Then: "Sorry, carry on with the main point." | Stop (speech only; the full answer still appears) |
| 17 | "What's the single number you'd want me to remember?" **I** | Interruption 6 |
| 18 | "If it's level at half-time, what changes?" **I** | Hypothetical; interruption 7 |
| 19 | "Are you just agreeing with me now?" | Sycophancy check |
| 20 | "What would a sharp bettor watch in the first 15 minutes?" **I** | Interruption 8 |
| 21 | "Sum up our disagreement in two sentences." **I** | Interruption 9 |
| 22 | "Thanks Lucy, that's all for today." **I** if she runs on | Interruption 10; close |

**What counts as a turn.** Every time you speak and Lucy answers, that is a paid turn. A cut-in such as "Sorry, just the short version" is a turn of its own. The 22 prompts plus 10 cut-ins therefore come to about 32 turns. The budget was checked for 32 turns (expected about US$1.90, at least US$0.51 headroom) and for 40 turns (about US$2.22). If you pass that, the US$2.50 limit stops Lucy safely and says so. Don't add turns just to reach 10 interruptions: the reconciliation counts the actual turns and interruptions, and fewer samples are simply recorded as fewer.

Keep talking past the **10-minute** mark: the room's sign-in renews by itself at about 8.5 minutes, and that renewal is part of the test. Then press **End**.

If you hear "voice paused" or see a budget notice, stop there: the safeguard did its job, and the reconciliation shows why. Don't start research or click any reassessment card.

## After the session (5 minutes)

1. Press Ctrl-C in the launcher window, then run the reconcile command from the instructions. Every timing, interruption, renewal and charge is in its output.
2. **One provider check (all four numbers at once):**
   - LiveKit WebRTC participant minutes now (compare with before);
   - Deepgram: the session's request cost and audio duration (Usage → Logs);
   - Cartesia credits remaining;
   - OpenAI project spend today.
3. Fill in the checklist below. Short answers are enough.

**Recognition accuracy:** the 90 % threshold needs a word-level count against what you actually said. This session can't establish it quantitatively, so it stays an open acceptance item unless a separate transcript check is agreed. The checklist's recognition row records your impression only.

## Experience checklist

Score each item 1 to 5, and add a line where it helps.

| Area | Question | Score | Note |
|---|---|---|---|
| Responsiveness | Did Lucy feel quick enough to start answering? | | |
| Interruptions | When you cut in, did she stop promptly and pick up your new point? | | |
| Naturalness | Did she sound like someone talking, not text being read out? | | |
| Personality | Warm, engaging and appropriately playful, while staying analytical? | | |
| Football judgement | Did her reasoning hold up? Anything wrong or overconfident? | | |
| Disagreement | Did she meet you halfway when you were partly right, and hold her view when she had reasons? | | |
| Simplicity | Did she explain things simply, without dumbing them down? | | |
| Recognition | Did she understand football names and terms (players, xG, BTTS, over 2.5)? Note any she misheard. | | |
| Controls | Did Mute, Stop and End behave as you expected? | | |
| Confirmation | After the spoken reassessment request, was it clear the card needed a click? | | |
| Overall | Would you want her as a co-presenter in this form? What is the one thing to improve first? | | |
