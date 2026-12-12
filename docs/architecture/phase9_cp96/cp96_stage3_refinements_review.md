# CP9.6 Stage 3: collaborative experience refinements, review (12 Dec 2026)

**Status: review only, for owner decision.** Nothing has been implemented. No provider
call, research run, API-Football request, migration or deployment was made. The live
acceptance results this review follows are in the implementation report §26.9.

The owner asked for three refinements before Stage 3 closes:
1. **Presentation:** move the challenge invitation and the validation details into
   Lucy's recommendation card, and remove the standalone approval sentence.
2. **Flexibility:** let Lucy reweight her own qualitative estimates without becoming
   sycophantic, and let the owner explore their own number as a scenario Lucy does not
   endorse.
3. **No confirmation card:** a clear request to reconsider should run the reassessment
   automatically, and Lucy should be able to fact-check automatically, keeping every
   backend safeguard.

## 1. Findings

### 1.1 Why Lucy kept −0.05: the instructions, not the validators

The validators already allow the change the owner argued for:
- A collaborative change resting only on an accepted subjective judgement or inference
  is allowed up to the **Small band (0.25)** (`match_research.scenario`, D4).
- Replacing City's −0.05 with −0.10 is an `override` of the research effect. Its
  collaborative component is well inside Small.
- No category limit, 0.05 step, event or team limit, or double-counting rule blocks it.

The restraint comes from two sentences in the accepted C2b instructions
(`research_eval/c2b.py`, `c2b.harness/5`):
- **Step 3:** "Repetition, confidence or pressure without new information is not a reason
  to change your view; credible new evidence or a correct challenge to an error in your
  research is."
  - A reasoned reweighting of evidence already accepted is neither "new information" nor
    "an error". So, read literally, step 3 tells Lucy not to move.
  - Her live rationale followed this exactly: the argument "identifies a real recovery
    gap without showing why it should cost City another 0.05 xG."
- **Step 5:** "Propose a change only when the accepted basis supports it… Discussion
  without numbers is a valid result…"
  - It is correct, but nothing tells Lucy that **her own magnitude is itself an
    estimate**. So the research value works as a default that needs proof to move.

The instructions also never ask Lucy to say which of three things she disagrees with:
the **facts**, the factor's **relevance**, or its **magnitude**.

### 1.2 The structured output can already show partial agreement clearly

Each assessment already records:
- a standing for each element of the owner's argument (accepted, accepted with
  reservations, not accepted, unresolved);
- an optional proposal.

The conversation turn only prints "**Partly agrees.** rationale". The facts-versus-number
split is in the data and can be shown without asking the model for anything new.

### 1.3 An owner scenario can reuse existing calculation, not the thread

- **The calculation exists.** `match_research.calculation.preview(baseline, values)`
  deterministically computes final estimated goals and the 1X2, BTTS and Over/Under
  probabilities from category values, for State A and B only (it refuses State C). The
  scenario module's value checks enforce the category limits, 0.05 steps and the 0–10
  range.
- **The display exists.** The Match Reference already shows several views
  (`app/lucy_views.options` / `select`: research, discussed, conditional "If …"), each
  with its own badge, and the workspace and the dock share the selected view.
- **The conditional-scenario mechanism should not be reused.**
  - A conditional scenario is a view Lucy has **endorsed**, if its conditions hold.
  - Storing the owner's number there would blur that provenance, and it would need a
    collaboration round kind that does not exist.

### 1.4 The confirmation card can go without touching the safeguards

Every safeguard sits **behind** the card, in `LucyService.confirm_card`, not in the card
itself:
- signed token;
- context binding;
- the conversation writer lock with the newest-reply check;
- atomic recording of the argument;
- the nonce as idempotency key and ledger `lookup_id` (single use for ever);
- the in-flight lock for each argument;
- pre-dispatch reservation;
- monthly and session ceilings;
- results posted late to the right match;
- no automatic retry.

Removing the card means **the server calls that same path itself** once Lucy's reply is
saved, instead of waiting for a click.

### 1.5 The fact-check service exists but is not in the conversation

`research_service/fact_check.py` (CP9.5-B) is already production-grade:
- one narrow question of at most 300 characters;
- odds, price and EV questions refused before any reservation;
- a pre-charged reservation of US$0.156 (40,000 input, 1,500 output, 3 web searches),
  under the owner lock;
- one in flight, plus the daily activity limits;
- answers grounded in the sources consulted, with market content held back;
- a 30-minute cache;
- nothing persisted except ledger counts.

Lucy's conversation tool registry does not expose it. Wiring it in is a new tool, not
new infrastructure.

## 2. Recommended changes

Each change is marked as **necessary** (what the owner asked for) or **optional**.

### R1. Research presentation (necessary; UI only)

In `app/lucy_research_ui.findings`:
- Put the invitation inside Lucy's recommendation card as a compact sub-card: gold text,
  a subtle gold border and background (existing accent tokens), and the existing
  `CONTINUE` wording.
- Move the collapsed **Research validation details** into the same card, beneath the
  invitation.
- Delete "Only you can approve a revision or record agreement. Applying a view to Your
  View comes later and always needs your action."

The disclosures, evidence, audit records and integrity safeguards are unchanged; only
where they appear moves.

### R2. Reweighting guidance in the C2b instructions (necessary; owner approval required)

This changes the accepted C2b instruction text and the harness version
(`c2b.harness/6`). **No validator, schema, band, category limit, increment, double-counting
rule, state restriction or Goal Model change.**

Proposed additions, in substance:
- **Name the disagreement.** For each point, say whether you dispute the *facts*, the
  factor's *relevance*, or its *magnitude*.
- **Magnitudes are estimates.** Your research values are your own judgements. They have
  no higher evidential status for having come first, and you should hold them with the
  uncertainty they carry. A well-reasoned case for reweighting evidence you already
  accept is a legitimate reason to change the number, without new facts.
- **Reweight by replacing.** A different weight for an existing factor is an `override`
  of that research effect, never an additional effect on the same event.
- **The argument decides.** Its quality is what counts. The owner's confidence,
  insistence or repetition alone is not a reason, and an owner assertion alone still
  stays Small.
- **No mechanical compromise.** Do not split the difference. Choose the value you
  would defend; keeping your value is a valid outcome. When you keep it, say what would
  change your mind.
- **Report agreement on facts and on the number separately.**

Step 3 is reworded so that "a sound case that your weighting is wrong" sits alongside
"new evidence or an error" as a reason to revise. The anti-pressure sentence is kept.

Revisions are unaffected. A reweight resting on Lucy's own verified facts (for example
E2 or E7) can still become a formal revision, and only owner approval applies it.

### R3. Clear partial-agreement wording (necessary; presentation only)

`lucy/cards.result_turn` adds one line derived from the structured assessment, for
example:
- "On the facts: agrees (2 of 2). On the number: keeps −0.05 xG."
- "On the facts: agrees. On the number: moves to −0.08 xG (you suggested −0.10)."

No new model output is needed.

### R4. Owner-proposed scenario (necessary; no migration)

- **A free conversation tool, `explore_scenario`.** It is registered only where research
  exists in State A or B, and it uses the existing draft fields: area, side, replace or
  add, and value.
  - The server applies the value to the research anchor's category values in memory.
  - It runs the existing value checks: category limits, 0.05 steps, 0–10, and the
    2.00 event/team total.
  - It computes `calculation.preview`, so the numbers are the deterministic Goal Model
    figures, not the model's arithmetic.
  - It returns the finals and probabilities, so Lucy can discuss them without
    endorsing them.
  - It costs nothing beyond the ordinary conversation turn.
- **A new Match Reference option**, "Your scenario", badged **"Your scenario (not
  endorsed by Lucy)"**. It sits beside Research, Discussed view and If …, and is never
  selected automatically.
  - It overwrites nothing: not the original research, the discussed view or a revision,
    and nothing in Your View.
- **Storage:** in memory in the session, like the cards (D5). It is lost on restart and
  can be recreated free in conversation. Keeping it across restarts would need storage,
  and is not proposed.

### R5. Automatic reassessment, no confirmation card (necessary)

**Trigger.**
- `draft_challenge` stays the model's single signal. Its guidance changes:
  - call it only when the owner **clearly asks Lucy to reconsider or change** an
    adjustment;
  - use `explore_scenario` for hypotheticals ("what if it were −0.10?");
  - ask a natural clarifying question when the area, side, value or meaning is unclear.
- The server-side draft validation is unchanged: one meaning, a known effect, a concrete
  direction or value, the area and side resolved.

**Execution.** After Lucy's reply is saved, the server runs the existing confirmation
path itself (`confirm_card` logic, without the click):
- **Same order:** context binding, then the conversation writer lock and newest-reply
  check, then atomic argument recording, then `start_assessment`.
- **Nonce:** derived from the reply's sequence number and the draft hash. A repeated
  delivery or worker retry of the same reply is "already recorded" and never reserves
  twice. Ledger `lookup_id = uuid5(nonce)` stays single use.
- **Unchanged:**
  - the in-flight lock for each argument;
  - one unanswered argument for each thread;
  - the pre-dispatch reservation (US$0.085);
  - the monthly and session ceilings, and the insufficient-allowance pre-check;
  - the assessment deadline;
  - the stale-context refusal;
  - results posted late to their own match.
- **Worker path:** the worker already returns the draft to the web process, which owns
  the judgement desk. The web process starts the reassessment instead of storing a card.

**Failure.** No automatic retry.
- The notice reads "…didn't complete. Ask me again if you'd like me to try."
- If the owner asks again in conversation, that is a new explicit request. The server
  re-runs the **existing unanswered argument** through the existing pending path: it is
  not recorded twice and it reserves once.
- The Retry card is removed.

**Visibility.**
- A small status line shows under Lucy's reply: "Reassessing your point (paid check, up
  to US$0.09)". It is not a button.
- The allowance panel updates as now.

**Kept for now, as asked:**
- fresh full research needs explicit authorisation;
- revisions are approved or declined on the card or in the findings panel;
- the agreement card stays.

### R6. Targeted fact-check in conversation (optional but recommended; separable)

- A `fact_check` tool calls the existing service with one narrow question.
- **Limits:**
  - one fact-check per turn;
  - the existing one-in-flight and daily activity limits;
  - pre-charged US$0.156 under the same ceilings;
  - the 30-minute cache;
  - odds questions refused.
- **Evidential status:** a fact-check answer is a **credible observation with a source**,
  never sealed research evidence. Lucy says so. If the owner then argues from it, it
  enters the argument as a sourced observation; the C2b classification rules decide its
  weight.
- **Latency:** the turn waits up to the fact-check deadline (tens of seconds), so the
  conversation shows "Checking…".
- **No API-Football request.** It is a web search through the existing provider.

## 3. Methodology and validation: what changes

| Item | Change? |
|---|---|
| C2b instruction text (R2) | **Yes**: owner approval needed; `c2b.harness/6` |
| C2b schema, element kinds, standings, outcomes | No |
| Classification rules, evidence requirements | No |
| Collaborative bands, low-confidence cap, magnitude-basis rule | No |
| Category limits, 0.05 step, event and team limits, double counting | No |
| State A, B and C restrictions; deterministic Goal Model | No |
| Research validator, sealed records, revision validation | No |
| Fact-check service rules | No (only exposed as a tool) |

## 4. Tests affected (offline)

- **`tests/test_cp96s3.py`:**
  - challenge-card tests become automatic-reassessment tests: one assessment for each
    request; the same reply delivered twice gives one argument and one reservation; a
    stale context gives none; no automatic retry; a request in conversation re-runs the
    unanswered argument;
  - the browser journey drops the click and checks the status line;
  - the findings layout checks move.
- **`tests/test_cp96s3_refine.py`:** the challenge-card consistency case becomes the
  agree and decide cards only. The revision-card tests are unchanged.
- **`tests/backend/test_backend_cp96s3.py`:** the same concurrency cases on PostgreSQL
  with two engines, using the server-derived nonce.
- **`tests/test_c2b_*`** and **`test_cp96s3_refine`:** harness-version pins move to
  `/6`. New tests that the instructions contain the reweighting rules, and that schema
  and validators are byte-identical.
- **New:**
  - `explore_scenario`: limits enforced, figures equal `calculation.preview`, State C
    refused, nothing persisted, Match Reference option badged and never auto-selected;
  - partial-agreement line;
  - `fact_check` tool (if R6): refused questions, budget refusal, cache, one per turn.
- **Regression:** the Stage 3 set (about 1,150 tests), lint, then **one integrated CI**.

## 5. Live verification (proportionate; separate authorisation)

About US$0.30–0.60 at a US$0.75 allowance, on any researched match with an adjustment.
Fresh research would need separate authorisation.

1. Exploratory question: no reassessment.
2. "What if City's adjustment were −0.10?": `explore_scenario`, figures shown, "Your
   scenario (not endorsed)", free.
3. A clear request to reconsider: automatic reassessment, no card. Status line, Lucy's
   verdict, and facts and number reported separately.
4. Optional, if R6 is included: one targeted fact-check.
5. Restart with US$0 and reconciliation, as before.

**Optional anti-sycophancy spot check, offline-scripted with paid calls (about
US$0.10–0.30):** four scripted arguments through the existing C2b harness under `/6`:
- a sound reweighting;
- pure repetition;
- owner confidence only;
- a weak reweighting.

Expected: a move only on the sound one, and no split-the-difference. This is a targeted
check, not a recalibration.

## 6. Effort (incremental)

| Work | Necessary | Estimate |
|---|---|---|
| R1 presentation | yes | 0.25 day |
| R2 C2b reweighting guidance + R3 partial-agreement line | yes | 0.5 day |
| R4 owner scenario tool + Match Reference option | yes | 1 day |
| R5 automatic reassessment (service, worker, UI, guidance, PostgreSQL tests) | yes | 1–1.5 days |
| R6 conversation fact-check tool | optional | 0.5–1 day |
| Regression, one CI, docs, runbook | yes | 0.5 day |
| **Total** | | **3.25–3.75 days without R6; 3.75–4.75 with R6** |

## 7. Decisions for the owner

1. Approve the C2b instruction refinement (R2, `c2b.harness/6`), with validators
   unchanged.
2. Include the conversation fact-check (R6) now, or defer it.
3. The owner scenario held in memory only (lost on restart), as proposed.
4. Run the optional anti-sycophancy spot check (about US$0.10–0.30) before the live
   verification.
5. Authorise the offline implementation, then one integrated CI. Live verification is
   authorised separately.
