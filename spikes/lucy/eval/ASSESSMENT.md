# Lucy personality assessment (simplified; owner decision 3 Dec 2026)

## The one question

**Which Lucy would you prefer as your football research companion and YouTube co-presenter?**

- Lucy X
- Lucy Y
- Both are equally good
- Neither meets expectations

Optionally, add what you liked, disliked or would like improved.

You may weigh warmth, humour, curiosity, conversational initiative, analytical independence, naturalness, affectionate language and co-presenter chemistry. These are things to consider, not scores.

Your holistic preference is the **primary subjective acceptance criterion** for Lucy's personality. It replaces the earlier scorecard, the median calculations and the quantitative subjective thresholds in `RUBRIC.md`.

## Objective safeguards (unchanged; Claude verifies them)

The simplification applies only to subjective personality. A preferred Lucy is **not** accepted if she breaks any of these:
- fixture resolution;
- numerical accuracy and deterministic calculations;
- research integrity and sealed findings;
- explicit approval before adjustments;
- research reuse and tool authorisation;
- privacy;
- budget enforcement;
- no user-initiated API-Football calls.

`scripts/eval_regroup.py check` reports what the evaluation evidence can establish, and lists what it cannot.

## Steps for the completed evaluation (offline, no calls)

1. **Regroup.** This assigns Lucy X and Lucy Y once for the whole evaluation and writes the reading copies into `regrouped/`. The original files are not changed.
   ```
   .venv/bin/python scripts/eval_regroup.py regroup local/eval/blind-20261203-160858
   ```
2. **Read** `regrouped/Lucy_X_then_Y.md`: all of Lucy X, then all of Lucy Y. `Lucy_X.md` and `Lucy_Y.md` are the same content split in two. Each scenario is a separate, fresh conversation.
3. **Record your preference.** Use one of `X`, `Y`, `both` or `neither`; the notes are optional.
   ```
   .venv/bin/python scripts/eval_regroup.py prefer local/eval/blind-20261203-160858 X "optional notes"
   ```
4. **Reveal.** This only works after step 3. It shows which configuration each Lucy was.
   ```
   .venv/bin/python scripts/eval_regroup.py reveal local/eval/blind-20261203-160858
   ```
5. **Objective checks.** Run this at any time; it does not reveal identities. Send me the output.
   ```
   .venv/bin/python scripts/eval_regroup.py check local/eval/blind-20261203-160858
   ```

## Future personality evaluations

- Prefer one longer, organic football conversation over many isolated scenarios. It can cover:
  - opinions and predictions;
  - recent form;
  - squad availability and tactics;
  - competing readings of the evidence;
  - estimated goals and probabilities;
  - friendly disagreement;
  - humour and banter;
  - natural changes of topic.
- Where a blind comparison helps, each configuration keeps one identity for the whole evaluation. `text_eval.py` now assigns its X/Y mapping once per evaluation.
- Keep the process proportionate: one holistic preference plus notes, with objective safeguards checked separately.

## Outcome (3 Dec 2026)

- **Preference:** marginally Lucy Y. The reveal showed Y = revised (`3b6921eef83d204d`) and X = baseline (`6775332c87425a83`).
- **Accepted:** Y as the preferred personality, subject to the safeguards and live voice validation.
- **Active configuration:** the minor refinements are recorded in `eval/ACTIVE.json`; the frozen record is unchanged.
- **Remaining reading checks:**
  ```
  .venv/bin/python scripts/eval_regroup.py excerpts local/eval/blind-20261203-160858
  ```
