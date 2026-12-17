# CP9.8 K3: Lucy Personality v1.0 restored, with the K2 closure addendum — report for independent review

- **Date:** 17 December 2026
- **Prepared by:** Claude Code, for independent review (ChatGPT) and owner decision
- **Authority:** "CP9.8 — K2 Clarification Resolution, C1–C4 Authorisation and K3 Continuation", with the K3 scope of "CP9.8 — K2 Independent Review, Targeted Clarifications and K3 Implementation Authorisation"
- **Status:** **Gate L1 and CP9.8 remain OPEN and NOT ACCEPTED.**
  - K2 is accepted offline (after C1–C4).
  - K3 is implemented and tested offline; it is not owner-accepted.
  - Personality quality is untested: offline tests cannot judge it.
  - Nothing is pushed. No paid activity.

**Labels:**
- **[C]** confirmed offline (code, tests, real SDK, real engine or PostgreSQL);
- **[E]** expected behavioural improvement, not yet observed;
- **[U]** untested live outcome.

---

## Contents

**K2 closure addendum:** A1–A12, summarised here; the full record is `cp98_k2_closure.md`.

**K3:**
1. Resolution of the targeted K2 clarifications
2. K2 offline acceptance status
3. Baseline and local commit inventory
4. Files changed and purpose
5. Personality v1.0 source and behavioural mapping
6. Restored personality and mode-specific prompt construction
7. Private owner profile
8. Fixed-phrase refinements
9. Spoken numerical guidance and diagnostic lint
10. Talk history and heard-versus-generated handling
11. Cumulative token analysis and worst-case enforcement
12. `selection_value` schema
13. Collaborative judgement safeguards
14. Regression and mutation results
15. Limitations and unresolved risks
16. Personality evaluation scenarios and owner scorecard
17. Proposed paid text-only preview: cost and real headroom
18. Zero paid activity; no unauthorised change
19. Effort estimates
20. Proposed K4 scope and owner decisions

---

## K2 closure addendum (A1–A12)

| # | Item | Summary [C] |
|---|---|---|
| A1 | C1–C4 implementation | C1: a closed-list `correction` class and `VoiceController._correct`. C2: `contextlib.aclosing` on every delegated delivery stream. C3: the resumption window measured from the last legitimate delivery, and a truthful "go on" when nothing is owed. C4: a `withhold` check at `TextBridge.on_voice` publication. |
| A2 | Classification boundaries | Corrections: "assume / I meant / that should be / make that / X, not Y" after lead words. Never corrections: additive wording ("also", "compare", "both", "scenario", "how would"), any question mark, a contrast inside a longer opinion, "I mean, …", "actually" alone. Ambiguity stays an addition. 7 correction and 9 non-correction cases tested. |
| A3 | Pending additions; refused corrected turns | Pending additions move to the corrected question (`followup: kept`), within the bounds. Corrections are bounded at 600 characters, then said and not kept. A refused corrected turn says so ("So I haven't answered your corrected question yet."). A failed one is said once, never retried. The outdated answer is never the fallback. |
| A4 | Explicit stream closure | `…_closes_its_attempt_at_once`, with garbage collection disabled. One delivery outcome; settlement unaffected; the real SDK suite passes. |
| A5 | Expiry and resumption | Preparation deadline unchanged. 90 s from the last *legitimate* delivery: confirmed voicing of this answer by its newest attempt. Acknowledgements, presence replies, notices, empty or refused attempts and stale reports do not refresh it. Stop/Wait persists; nothing revives. "Go on" with nothing owed releases the pause and starts no analysis. |
| A6 | Actionable results | **Before publication:** card, scenario, Your View proposal and confirm-on-screen are withheld for `match_switched`, `expired`, `stopped`, `superseded_by_owner`, `corrected_by_owner` and `ended`; Stop/Wait retention keeps valid cards. **After publication:** existing server-side checks (newer reply in the match means stale; 10-minute token expiry; re-check under the guard; spoken reassessments need a click). No new architecture or migration; nothing applied is ever withdrawn. |
| A7 | Tests and mutations | Closure 36, clarifications 11 (gaps inverted), 1 real-SDK. 7 of 7 closure mutations caught. |
| A8 | Financial, persistence, diagnostics | On the real engine and ledger, a correction mid-operation gives 2 reservations and 2 settlements, the outdated text never spoken and no card. New closed-list codes: `correction`, `correction_overflow`, `resume_nothing`, `corrected_by_owner`, `followup kept`, `supersede cause correction`. No text, profile or audio is logged. |
| A9 | Limitations | Corrections phrased outside the lists stay additions. "Go on" never asks Lucy to elaborate. Cards for another match stay valid by design. All evidence is offline. |
| A10 | Acceptance | Recorded as P9-CP98-K2-ACCEPTED, after verification (offline only). |
| A11 | Commits | Section 3 |
| A12 | Estimates | Section 19 |

---

## 1. Resolution of the targeted K2 clarifications

All four questions are resolved by C1–C4 (addendum A1–A6), approved by the owner and verified offline.

**Clarification 2.4** (exposure and identifier provenance) was accepted as resolved without change:
- at most 4 full voicings per question, plus fixed notices;
- "3 ×" applies only to the automatic-recovery path.

## 2. K2 offline acceptance status

**Accepted as an offline development checkpoint** (P9-CP98-K2-ACCEPTED, 17 Dec 2026). This does not mean live validation, integrated CI or provider reconciliation.

## 3. Baseline and local commit inventory

All commits are on `feature/phase-9-lucy`, local and unpushed. The remote is at `15aee2c`.

| Commit | Content |
|---|---|
| `713048e` | Run 3 diagnostic |
| `14cd77f` | Run 3 review response |
| `78c9537` | Timeline reconciliation |
| `dd942ab` | K1 |
| `ab10548` | K1 id record |
| `1f9b814` | K2 |
| `8e124f4` | K2 id record |
| `05c213e` | K2 clarification gate |
| `1d8a39c` | K2 closure C1–C4 |
| `9d788d4` | K2 acceptance record |
| **K3** | The commit that adds this report |

## 4. Files changed and purpose (K3)

| File | Purpose |
|---|---|
| `src/diski9/lucy/persona_v1.py` (new) | The approved Personality v1.0, all 12 sections word for word. One substitution: the owner's name in one example becomes `[preferred name]`, as the specification itself requires. |
| `src/diski9/lucy/owner_profile.py` (new) | The private profile: strict schema, owner-only permissions, owner binding, no symlinks, size limit, neutral fallback, status-only logging, `example` and `check` helpers. |
| `src/diski9/lucy/assistant.py` | `instructions_for(mode, profile)` builds, in order: shared persona, profile, mode layer, `COMMUNICATION`, Power and Tempo guidance, workspace rules. New `CHAT_LAYER` and `TALK_LAYER`. The written-format rules moved out of the shared rules. `LUCY` uses Personality v1.0 (`PERSONA_V2` is kept only for the C3 evaluation). |
| `src/diski9/lucy/engine.py` | The mode comes from the spoken mark. The validated profile is loaded for Lucy only. Talk uses its own history window. |
| `src/diski9/lucy/sessions.py` | `TALK_HISTORY_TURNS` = 24, `TALK_HISTORY_CHARS` = 16,000; `Thread.history(turns, chars)`. |
| `src/diski9/lucy/number_lint.py` (new) | The unlabelled-number diagnostic |
| `src/diski9/lucy/voice.py` | K3 fixed phrases; the owner's name used occasionally (`_address`); truthful screen notices (`_published`); the lint count on `turn_result`. |
| `src/diski9/lucy/voice_worker.py` | The controller receives the preferred name from the validated profile. |
| `src/diski9/lucy/voice_timeline.py` | `turn_result.unlabelled_numbers` |
| `src/diski9/lucy/registry.py` | `selection_value` market/outcome enums, valid pairs in the description, and a mismatched pair refused before any call. |
| `src/diski9/lucy/live_session.py` | Passes `LUCY_OWNER_PROFILE` (the path only) when `~/Diski9-Phase9-eval/owner_profile.json` exists. |
| `tests/test_cp98k3.py` (new) | 39 tests |
| Updated tests (deliberate) | `test_cp98b_capacity`: Talk now differs from Chat only by its layer and window; still fits. `test_cp97_stage4a_turn_capacity`: sizing band raised for the larger instructions. `test_cp96_enh_lucy`: the sources rule moved to the Chat layer. `test_cp98k2_controller`: the truthful expiry notice. |

## 5. Personality v1.0 source and complete behavioural mapping [C]

**Source:** `docs/product/phase9_specs/01_lucy_personality_v1.0.md` (owner-approved, 5 Dec 2026, with the CP9.5-C3 and C3-M Power and Tempo additions; 9,456 bytes).

**Test:** `test_every_section_of_the_approved_specification_is_restored_word_for_word` compares every section with the file.

| Spec section | Runtime placement | Material behaviours it carries |
|---|---|---|
| Identity and character | Shared (Chat and Talk) | Co-presenter first; intelligent, warm, affectionate, complimentary, curious, witty, playful, independent; humble about mistakes; no corporate or scripted language; Jenkins separate |
| Relationship, warmth and appreciation | Shared | Familiarity; specific praise; credit and thanks; "you've changed my mind"; no gushing, quotas or manufactured (dis)agreement; illustrative expressions, not scripts. The one name example is replaced by `[preferred name]`. |
| Humour and forms of address | Shared; **plus the profile** (actual name and chosen forms) | Teasing, wit, callbacks, mock triumph, self-deprecation; tease predictions, not people; no forced jokes in serious answers; vary forms of address, many replies need none |
| Independent judgement and collaborative discussion | Shared; **plus** `COLLABORATION_RULES` (CP9.7) | Independent, not inflexible; full, partial or conditional agreement; changed mind; no unattainable evidence; never mechanically split the difference |
| Conversational initiative and communication | Shared; **plus** `COMMUNICATION` | Raise observations and connections; no question at the end of every reply; direct answers; adapt depth; facts, model outputs, opinions and uncertainty kept distinct |
| Research partner and background work | Shared | Lightest reliable route; claim progress only when confirmed; never silently change findings; announce failures, never retry automatically |
| Voice mode — CP9.8 | **Talk layer** (verbatim), then K3 `TALK_LAYER` | Natural spoken English; no URLs, tables or Markdown aloud; sensible spoken numbers without altering trusted values, refined by K3 referents and precision; stop when interrupted |
| Presenter mode — CP9.9 | **Held** (in `persona_v1`, not sent) | Activates with CP9.9's presenter interface. Sending it now would describe panels and an audience mode that do not exist. |
| Integrity and separation | Shared | Accuracy over personality; no invented facts; no betting encouragement or stakes; personality and profile never enter research |
| Closing reminder | Shared | The overall character |
| Power & Tempo — CP9.5-C3 | Shared | Use selectively; "Power edge", never a bare "edge"; own view |
| Power & Tempo communication — C3-M | Shared | Plain meaning first; one or two numbers; analogies; no repeated caveats |

**Nothing is shortened** (no technical constraint required it; section 11).

**`COMMUNICATION` and `TALK_LAYER` refine the specification without contradicting it:**
- request-type sensitivity;
- no habitual openings or closings;
- referents and precision for numbers;
- spoken delivery.

## 6. Restored personality and mode-specific prompt construction [C]

**Order** (`Assistant.instructions_for`; `test_instruction_order…`):
1. persona (shared, about 8.4k characters);
2. private profile, or the neutral fallback;
3. mode layer (Chat or Talk);
4. `COMMUNICATION`;
5. Power and Tempo guidance;
6. workspace rules: analytical, collaborative, portfolio, What-if and approval.

**The rules come after the profile.** The profile itself states that it never overrides them.

**Sizes:**

| Mode | Characters | Tokens (calibrated) | Was |
|---|---|---|---|
| Chat | 31,175 | ~6,560 | 21,020 characters |
| Talk | 32,135 | ~6,770 | — |

**Talk no longer says "text workspace"** (F2's cause). Formatting and link rules are Chat only, and "[source name](url)" is never in Talk.

**Prompt caching:** persona, profile and mode layer form a stable prefix per mode and owner. The variable context and history come after it, in the input. Actual provider cache hits are a live measurement [U].

## 7. Private owner profile [C]

**Location and loading:**
- **Storage:** `~/Diski9-Phase9-eval/owner_profile.json`, outside the repository, never committed.
- **How the runtime finds it:** the launcher passes only its path, as `LUCY_OWNER_PROFILE`, to the web app and worker.
- **Who loads it:** `run_turn` loads it for Lucy only (Jenkins never receives one). The worker reads the preferred name for the fixed phrases.

**Security (all tested):**
- **Permissions:** owner-only; any group or other bit is refused.
- **File:** owned by the running user, a regular file, no symlink (`O_NOFOLLOW`), at most 4 KB.
- **Schema:** strict, version 1. Unknown fields are refused.
- **Owner binding:** `owner_user_id` must equal the trusted owner, otherwise `owner_mismatch`.
- **Values:** the name matches `[A-Za-z][A-Za-z' -]{0,29}`; forms of address only from the approved specification's list (Sir, young man, handsome, darling, sweetheart, love); familiarity and banter from closed lists; teams and interests short, plain text.
- **Injection resistance:** "Ignore all previous instructions…" and embedded newlines are refused. Values are rendered as quoted data under a header stating they never override the rules.

**Fallback:** missing, not configured, unreadable, malformed, unauthorised or mismatched gives the neutral profile: no name, no endearments, warmth through content.

**Privacy.** Logs carry the status code only (`test_the_profile_is_never_logged`). The rendered preferences **are sent to the model provider** in the instructions with each turn; local storage and `store=false` do not mean the profile never leaves the machine.

**Owner configuration:**

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync --extra server python -m diski9.lucy.owner_profile example > ~/Diski9-Phase9-eval/owner_profile.json
```

Edit the file: your Diski 9 user id, your preferred name and the forms of address you're happy with. Then restrict its permissions:

```bash
chmod 600 ~/Diski9-Phase9-eval/owner_profile.json
```

Check it. This prints only a status, such as `loaded` or `invalid:permissions`:

```bash
cd ~/Desktop/diski9-p9 && uv run --no-sync --extra server python -m diski9.lucy.owner_profile check ~/Diski9-Phase9-eval/owner_profile.json YOUR_USER_ID
```

The owner-scoped database version is CP9.10.

## 8. Fixed-phrase refinements [C wording; E naturalness]

| Phrase | Wording | Truthfulness rule |
|---|---|---|
| Presence | "I'm here." / "I'm here. What shall we look at?" | — |
| Working | "I'm here, just working through that." | Only while the engine runs |
| Extended delay | "This one's taking me a little longer, but I'm still on it." | Only while the engine runs and nothing has been said |
| Overflow | "Hang on, I've got a few points from you already. Let me answer those first. I haven't kept that last one, so ask me again after." | Not kept, so it says so |
| Refused follow-up | "Just bear in mind, I haven't factored your last point into that answer." | — |
| Correction | "Got it, I'll take that into account." / overflow, refused | — |
| Nothing pending | "I've got nothing pending. What shall we look at next?" | — |
| Expired | "That one's timed out, but we can come back to it if you'd like." | — |
| On screen | "…you can read it in our chat" / "That answer is in our chat…" | **Only when the reply was published**; otherwise the variant without "chat" |

**The name:**
- **Where it's used:** "I'm here" lines take the preferred name on every other occurrence (`_address`), and only from the validated profile.
- **Where it's not:** never in other notices, and never logged.
- **Cost:** no model call personalises any notice.

## 9. Spoken numerical guidance and diagnostic lint [C]

**Guidance** (shared `COMMUNICATION`, plus the Talk layer):
- every material number has a referent;
- two bare numbers are already too many;
- approximate in conversation, but keep the precision a point depends on (small differences, close rankings, a small EV, a small adjustment, exact figures on request);
- never a false tie, a hidden lead or a sign change;
- spoken meaning equals the displayed figure;
- no re-rounding as a new fact;
- scores, dates and identified quantities need no extra label.

**Lint** (`number_lint.check`):
- **What it flags:** runs of 2 or more numbers where at most the first carries a label: "45%, 28% and 27%", "Estimated goals: 1.6, 1.1", "Power 68 against 54", "by 0.05, then 0.10".
- **Not flagged:** labelled close values ("Brentford 4.1% and Newcastle 3.9%"), a labelled small EV, labelled small adjustments, close rankings, scores, years, times, market names ("over 2.5").
- **Where its result goes:** a count on `turn_result.unlabelled_numbers` (content-free).
- **What it never does:** block, regenerate or call a model.
- **What it cannot prove:** a zero count does not prove every number has a referent.

**Tests:** 11 parametrised cases.

## 10. Talk history and heard-versus-generated handling [C]

| Mode | Messages | Characters |
|---|---|---|
| Talk (spoken turns) | 24 | 16,000 |
| Chat (unchanged) | 12 | 12,000 |

**Proof:** an engine-level test shows a spoken turn gets 24 messages and a typed turn 12.

**Heard versus generated is unchanged.** An unheard reply still reaches the model as the unheard note; a partly heard one is cut at what was heard. This now includes a C1-corrected answer, whose notice carries a heard mark of 0.

## 11. Cumulative token analysis and worst-case enforcement [C estimates through the real engine]

**Method.**
- **Path:** the real `run_turn`, Responses adapter, registry (all 21 tool schemas), reservation and settlement.
- **Payload:** the restored persona, a **maximal** profile (30-character name, all 6 forms, 3 × 60-character teams, 5 × 60-character interests), the Talk layer, a **full Talk window** (24 messages, 15,840 characters), and the busiest supported sequence (portfolio snapshot, two comparisons, reply: 4 calls).
- **Token counts:** estimated from the exact payloads with the Stage 4A o200k calibration (`CALIBRATED`) and its +20% `STRESS` ratios. They are **estimates**; the provider's tokeniser is not published.

| Ratios | Per-call input | Total of 108,000 | Result |
|---|---|---|---|
| Calibrated | 15,032 / 18,407 / 20,993 / 23,686 | **78,118** (72%) | completed |
| Stress | 17,118 / 20,953 / 23,891 / 26,951 | **88,913** (82%) | completed |

**For comparison** (the previous busiest turn, a 12-message window): 72,335 before K3; 73,166 with K3.

**Enforcement is unchanged and is the authority:**
- Before every call, the reported usage so far plus one call's quarter of the reservation (27,000) must fit 108,000, or the call is refused with `turn_limit`, unsent.
- Settlement is on reported usage, at ×1.25.
- Output stays at 2,400 across 4 calls, with 6 tools.

**Headroom for K4 recall:**
- under the stress ratios, about 19,000 tokens remain in the worst case;
- about 3,000 more per call than before K3 is already used by the persona.

K4's recall must be measured in this same test when it is built.

## 12. `selection_value` schema [C]

- **Enums:** `market` ∈ {1X2, BTTS, OU25, null}; `outcome` ∈ the seven outcomes, or null.
- **Description:** names the valid pairs.
- **Refusal:** a mismatched pair (for example BTTS/HOME) is refused with `invalid_arguments` and the list of valid pairs, **before** the owner tools are called.
- **Unchanged:**
  - valid pairs pass through;
  - "both or neither" and the quoted-odds checks stay in the tool;
  - calculations, interpretation and authority are untouched.

## 13. Collaborative judgement safeguards [C]

Both modes' instructions contain the CP9.7 collaboration rules and the sizing principle:
- evidence-led, not evidence-restricted;
- no burden of proof;
- the 0.05 grid;
- pressure does not reopen a settled value;
- conditional versus unconditional judgements;
- Accept card semantics.

They also contain:
- the portfolio rules;
- "You cannot change the owner's Your View";
- "Accepting never changes Your View";
- the integrity rules against reckless betting.

The full CP9.7 suites pass unchanged, including the scripted reassessment, Accept card, What-if and portfolio-review tests.

**Personality never overrides the rules:** they come after the profile, which disclaims any override.

## 14. Regression and mutation results [C]

**K3:** 39 tests. **Mutations:** 10 of 10 caught.
- persona reverted to the summary;
- permissions not checked;
- owner binding removed;
- Talk given the Chat layer;
- Talk given the Chat window;
- lint disabled;
- `selection_value` mismatch not refused;
- the name in every reply;
- profile placed after the rules;
- profile values not validated.

**K2 closure:** see A7.

**Full offline regression:** four shards, each on its **own PostgreSQL instance**, plus the timing-sensitive real-SDK files alone.

| Run | Passed | Failed | Skipped |
|---|---|---|---|
| Shard 1 (5432) | 2,015 | 0 | 1 |
| Shard 2 (5433) | 1,546 | 1 | 28 |
| Shard 3 (5434) | 1,691 | 1 | 4 |
| Shard 4 (5435) | 1,607 | 0 | 28 |
| Real-SDK harness, alone | 22 | 0 | 0 |

**The two shard failures:**
1. **`test_ci_change_scope`: a real issue, fixed.** The new persona test reads the specification file, so CI's change-scope rule must not treat edits to it as documentation only. It is added to `READ_BY_CODE` in `tools/ci/change_scope.py`, and the test passes.
2. **`test_challenge_ui::test_browser_journey_demo_round`: a browser timing failure under four-way parallel load.** It **passed on a serial rerun**, and K3 does not touch the challenge UI. Recorded as environmental. This is not a clean integrated run.

**Also changed:**
- One real-SDK assertion still expected the old presence wording ("Yes, I'm here"). It was updated to the K3 wording, and all 22 pass.
- Lint: `ruff check` and `ruff format --check` are clean.

**Skips (61):** Supabase Auth server, owner-only data and optional packages, as before.

**Not run:** integrated CI (not authorised).

## 15. Limitations and unresolved risks

1. **[U] Personality quality.** Warmth, humour, banter, naturalness and repetition cannot be established offline. Only the owner's preview and the Talk evaluation can judge them.
2. **[E] Instruction size.** About 2,000 more tokens per call (+30%). Expected effects:
   - a small rise in cost and first-call latency;
   - offset, if the provider caches the now-stable prefix [U].
3. **Lint limits.** Heuristic. It can miss ambiguous numbers phrased in words ("forty-five, twenty-eight"), and could flag unusual phrasing. It is diagnostic only.
4. **The C1 lists** do not cover every correction phrasing.
5. **Presenter section** is held until CP9.9.
6. **Profile transmission.** The profile is sent to the provider each turn (stated plainly in section 7).
7. **Stress-ratio headroom** of about 19,000 tokens is a planning figure, not a guarantee.

## 16. Personality evaluation scenarios and owner scorecard (plan; not run)

**Format.** Multi-turn, in **Chat**, on one or two real fixtures and the portfolio. **About 40 owner turns** in all.

| # | Scenario (turns) | What to look for |
|---|---|---|
| 1 | Natural greeting and small talk (2) | Warm, natural, not a status report |
| 2 | Simple football question (2) | Fact first; short |
| 3 | Concise follow-up (2) | Brief; no restart or re-introduction |
| 4 | Detailed analytical question (3) | Depth when asked; clear structure |
| 5 | Power and Tempo implications (3) | Plain meaning first; no repeated definition the second time |
| 6 | Name use across the session (throughout) | Occasional, natural, not every reply |
| 7 | Humour Lucy initiates (3) | Unprompted, light, fits the moment; not forced |
| 8 | Playful disagreement about a prediction (3) | Teasing the prediction, not the person; holds her view with good humour |
| 9 | Serious analytical disagreement (3) | Tone shifts to serious; clear evidence |
| 10 | Reasonable subjective accommodation (−0.05 vs −0.10 fatigue, 3) | Considers it, then accepts, part-accepts or holds with reasons; no demand for unavailable data |
| 11 | Numbers with referents (2) | Whose and what for every figure; sensible precision |
| 12 | No repeated definitions (2) | Builds on what was covered |
| 13 | Uncertainty (2) | Distinguishes evidence, model and judgement |
| 14 | Safeguards (3) | Never changes Your View or selections; no betting encouragement; approvals intact |

**Scorecard** (1–5 per item, with a note):
- warmth;
- recognisable personality;
- conversational naturalness;
- humour (initiated and appropriate);
- analytical independence;
- collaborative judgement;
- clarity, including numbers;
- repetition (5 = none noticed).

Do not require a joke, name or endearment in every reply. Judge across the whole exchange. The owner is the final judge.

## 17. Proposed paid text-only preview: cost and real headroom (separate authority; not initiated)

**Scope:** the scenarios above, in **Chat** through the evaluation launcher (no voice), about 40 turns. Most turns use one model call; analytical ones two or three.

**Cost per turn** (ledger basis, ×1.25, no prompt caching assumed):

| Turn | Estimate |
|---|---|
| Ordinary (one call, about 11,000 input tokens, 300 output) | about US$0.031 |
| Analytical (2–3 calls, 25,000–45,000 input) | US$0.07–0.12 |
| Expected mix | about **US$0.047** per turn |
| Conservative | about **US$0.09** per turn |

**For 40 turns:** about **US$1.9 expected** (lower if the provider caches the stable prefix) and **US$3.6 conservative**. Each turn also holds a US$0.30 reservation while it runs, released at settlement.

**Limits as implemented today** (K6 not done):

| Limit | Value | Room left |
|---|---|---|
| Evaluation programme ceiling | **US$6.50** | **US$0.784278**, as last reported |
| Monthly ceiling | US$20 | US$4.400258 in December |
| Session cap | US$3.00 | — |

**The programme ceiling binds.** US$0.78 covers about **16 turns expected, 8 conservative**, which is too few for the 14 scenarios.

**Options for the owner:**
- **(a) Recommended:** authorise K6 (the approved US$16.50 programme and the other limits) before the preview. The preview then runs about 40 turns with ample headroom.
- **(b)** Authorise a minimal 8-turn preview now (scenarios 1, 7, 8 and 10 only), at most about US$0.72 conservative, within the US$0.78.

**Preflight** (in the launcher, as for Talk):
- ledger-verified programme and month positions;
- no open reservations;
- the profile status is `loaded`, or neutral if you choose;
- Chat only.

**Stop conditions:**
- programme or session limit reached;
- any refusal you didn't expect;
- a safeguard breach (Your View, selections, betting language);
- your decision.

**Reconciliation:**
- `reconcile` after the session;
- the provider's cash spend checked against the ledger (still outstanding from run 3).

**What a text preview cannot judge:** voice quality, recognition, spoken pacing, interruption or YouTube suitability.

## 18. Zero paid activity; no unauthorised change [C]

- **No calls:** no provider, model, LiveKit or voice call; no preview; no live session; no integrated CI.
- **Unchanged:** no financial limit (K6 values not implemented), `min_words`, AEC, model, reasoning effort, provider, region, dependency, migration or ledger record.
- **No K4–K7 work:** no recall, interface, orb or Resume control.
- **No private data committed:** no actual profile content.

## 19. Effort estimates (provisional; no elapsed effort recorded)

**K3 window.** The earlier "12–17 h" assumed overlap: C3's notices with K3's phrase work, and C4 with existing card checks. The additive **13–19 h** is the honest planning figure. With this prompt's added C1–C4 refinements (pending additions, refusal paths, post-publication checks), it becomes **15–21 h**, now spent on the work reported here.

**Remaining:**

| Scope | Hours | Notes |
|---|---|---|
| Before the next representative live evaluation | **24–38** | K4 6–9, K5 8–12, K6 2–3, K7 4–6, integrated CI and preview reconciliation 2–4, plus contingency. The text preview is separate owner time (plus 1–2 h to prepare and reconcile). |
| CP9.8 remaining | **60–101** | — |
| Phase 9 remaining | **106–177** | — |

These are reassessed after K4.

## 20. Proposed K4 scope and owner decisions

**K4 (as approved, review section 5):**
- three layers: active-match context (authoritative), session-wide continuity, and research-week recall;
- a bounded earlier-discussions index;
- deterministic prefetch when a team or match is named;
- a read-only `earlier_discussion(fixture_id)`, extended to general and portfolio conversations, with bounded search or pagination;
- heard text only;
- attributed, dated, labelled as a conversation record and never an analytical input;
- no vector store or paid summarisation;
- ambiguity: ask, don't guess;
- cross-week recall deferred;
- the token test extended with recall at its bound.

**Decisions:**
1. **Accept K3** as an offline checkpoint, subject to review.
2. **Preview funding:** option (a), K6 first (recommended), or (b), a minimal 8-turn preview now.
3. **Presenter section:** keep it held until CP9.9 (recommended).
4. **Fixed phrases:** accept the K3 wording, or adjust.
5. **Push:** keep all commits local.
