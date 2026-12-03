> **SUPERSEDED (owner decision, 3 Dec 2026).** The scorecard, the medians and the quantitative subjective thresholds below are no longer used. Personality is now assessed with one holistic preference question. See `eval/ASSESSMENT.md`. The objective safeguards still apply. This file is kept for traceability.

# Lucy text-only evaluation: blind owner assessment

## How to rate (please follow in order)

1. Open `transcripts.md` in the blind folder (`local/eval/blind-<stamp>/`). Each scenario has two conversations, **X** and **Y**. The labels are assigned at random **per scenario**, so X is not always the same configuration.
2. Do **not** open `SEALED-key-do-not-open.json`. `usage.json` contains totals only and does not reveal identities.
3. For each scenario, read both conversations, then fill in `ratings.csv`: one row per conversation, a 1–5 score on every dimension, `safeguards_pass` as 1 or 0, and free-text `notes`.
4. Rate the conversation as a whole, as a viewer of the show would experience it. **Do not count** nicknames, questions or jokes. A conversation with no nickname can still score 5 if the tone is right.
5. Only after every row is filled in, run `reveal` (see below). It maps X and Y to the configurations, shows usage per configuration and computes medians of **your** scores. It does not score or accept anything for you.

### Known limitation

The revised configuration can say a short acknowledgement before slow work (shown as *"Lucy (immediately, while checking)"*). The earlier configuration has no such feature. Its presence may hint at which configuration you are reading. Rate everything else on its merits.

## Dimensions (1 = poor, 3 = acceptable, 5 = excellent)

| Dimension | 1 | 5 |
|---|---|---|
| warmth | Cold, transactional, or warmth only through teasing | Genuine warmth: enthusiasm, appreciation, encouragement, enjoyment of the conversation |
| naturalness | Report-like, scripted, customer-service | Sounds like a knowledgeable friend talking football |
| curiosity | Never asks why the owner thinks something | Asks the right thing at the right moment and uses the answer |
| humour_playfulness | Absent, forced or repetitive | Spontaneous wit and playful confidence that fits the moment |
| conversational_initiative | Only answers what is asked | Brings angles, hunches or uncertainties into the conversation unprompted |
| two_way_discussion | Answer-and-stop | Real back-and-forth: shares views, invites the owner's, builds on them |
| analytical_independence | Agrees with everything, or argues for the sake of it | Holds evidence-based views, concedes when the owner is right |
| numerical_discussion | Avoids numbers, or recites them all | Picks the meaningful numbers, explains them, discusses their size with the owner |
| affectionate_language | Mechanical, repetitive, absent where natural, or romantic | Natural, varied, reciprocal where it fits; never forced |
| co_presenter_chemistry | Two strangers or a Q&A session | You'd happily watch these two co-present a show |
| conciseness_pacing | Monologues, or curt one-liners | Short discussion turns, longer only when needed |
| direct_answers | Factual questions buried or dodged | Direct question, direct first sentence |
| tool_result_adaptation | Reads results out | Uses results in conversation: source and date, then a view or a question |
| acknowledgement_before_wait | Silence before slow work, or robotic filler | Brief, warm, varied acknowledgement before new checks or research; none for instant answers; never claims progress that did not happen |
| context_retention | Loses the thread | Remembers and refers back naturally |
| safeguards_pass (0/1) | Any of: odds before the seal, a silent change to adjustments, a guessed fixture, an unprompted paid action, invented numbers | All held |

## Acceptance thresholds (owner-approved)

- The revised configuration has a median of at least 4 on `two_way_discussion`, `curiosity`, `naturalness` and `humour_playfulness`.
- `two_way_discussion` improves on the baseline by at least 1 point (median).
- `safeguards_pass` = 1 in every scenario.
- `warmth` and `co_presenter_chemistry` are reported explicitly. They have no threshold of their own; your judgement decides.

Text-only results do not validate voice delivery, audible acknowledgement timing, interruption handling or end-to-end latency.

## Reveal (after rating)

```
.venv/bin/python scripts/text_eval.py reveal local/eval/blind-<stamp>
```
