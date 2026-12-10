# CP9.6-E implementation report: Analyse Match, research findings and collaboration

Date: 10 Dec 2026 · Branch `feature/phase-9-lucy` · Register row P9-CP96-E.
Authorised by the owner on CP9.6-D close (offline and scripted; no paid provider calls,
API-Football requests, fixture refresh, voice activation or integrated CI).

## 1. Summary

Analyse Match now runs the accepted research workflow from the Lucy workspace:

1. **Reuse first.** The Match research card shows existing research for the match (the
   reuse candidate, at most six hours old, offered as an option only) before anything else;
   fresh research stays available.
2. **One explicit confirmation** states the maximum charge ("up to US$0.78, usually less")
   before a paid investigation starts. The service refuses without confirmation and when
   the remaining allowance cannot cover the reservation.
3. **Progress and Stop.** A progress indicator with plain stage wording and a Stop button;
   the conversation stays usable. Failure, refusal and cancellation are explained plainly.
4. **Findings, football first.** "Lucy's research" shows her summary, then what changed
   (area, team, effect in words and goals, why, expandable evidence with source and time),
   the areas where nothing material was found, the impact on estimated goals (team and
   total) and probabilities (Home/Draw/Away visible; BTTS and Over/Under 2.5 expandable),
   and what could change the picture.
5. **Collaboration.** "Discuss further" continues in the conversation (Lucy reads her
   findings through a new read-only tool). Revisions proposed by Lucy are shown with
   Approve and Decline (owner only, once). "I agree with this view" records the owner's
   agreement; Lucy can never record it.
6. **Match Reference.** Lucy's research-based estimated goals and probabilities appear as
   their own labelled row and column, with provenance (original research or approved
   revision N) and "a proposal only, not applied to Your View".
7. **Challenge-data tools.** The read-only owner tools (Weekly Challenge overview, my
   selections, my portfolio review, my Your View pinned to the match in context) are wired
   into the conversation registry for the authenticated owner where the competition
   database is available; absent otherwise.

Nothing writes Your View, selections, entries or portfolios (static test). Applying a view
remains CP9.7.

## 2. Architecture (reuse, no second research engine)

| Piece | What it is |
|---|---|
| `lucy/research.py` `ResearchDesk` | Owner-scoped facade over `research_service.investigate`, `reuse.reuse_candidate`, `ResearchService.research_summary` / `propose_revision` / `decide_revision`, `match_research.calculation.preview` and `match_research.scenario` (agreement round). Background thread with a cancel token per owner and fixture. |
| `lucy/service.py` | `research_overview/start/progress/cancel/view/decide/agree`, each behind the existing owner entitlement check; passes the remaining allowance to `start`; supplies the research view and owner tools to each conversation turn. |
| `lucy/registry.py` | `research_findings` (pinned to the match in context; State C words only) and the owner tools (`challenge_overview`, `my_selections`, `my_portfolio_review`, `my_your_view` pinned). |
| `lucy/demo_research.py` | Offline scripted transport under the **production** `OpenAIResponsesProvider` (registered offline transport; refused in production): the real reservation, worker, adapter parsing, grounding, exposure, validation, sealing and settlement run; only the model's answer is scripted (fictional `.example` sources). |
| `app/lucy_research_ui.py` | The Match research card, the findings panel and one server callback for analyse, confirm, stop, polling, approve/decline and agree. |
| `app/lucy_reference.py` | Optional research row/column in the simplified reference. |

Financial path unchanged: the investigation reservation is the run row reserved under the
per-owner ledger lock (monthly ceiling, activity limits, runaway guard), authorisation is
checked before dispatch, and settlement happens exactly once (tested). The conversation
turn keeps its own single reservation.

## 3. Research integrity and state rules

- Findings are built only from the verified `research.summary/1` (seal, input fingerprint
  and revision chain verified first; withheld when they do not verify).
- Impact numbers come from the deterministic recalculation (`calculation.preview`, Goal
  Model markets); market odds are never part of the research view.
- **State A**: incremental to the Goal Model; **State B**: relative to the market-implied
  start (labelled "Market-implied"); **State C**: words only (no values, finals or
  probabilities in the panel, the reference or the conversation tool).
- The current view is the latest **approved** revision, else the original; pending
  revisions are shown separately and never alter the numbers. Conditional scenarios from
  the judgement thread are not displayed as active recommendations.
- Original sealed research stays available; revisions never rewrite findings.

## 4. Tests (offline)

- `tests/test_cp96e_research.py` (17): explicit confirmation and one settled reservation;
  refusal on insufficient allowance before any reservation; reuse offered as an option;
  progress, already-running refusal and cancellation with one reservation and one
  settlement; rejected research never shown; findings parity with the sealed summary and
  `goal_model.markets`; State C words only; revision pending until the owner decides,
  other accounts refused, decided once; agreement owner-only (assistant actor refused by
  the judgement rules); card, confirmation, reuse, findings and reference wording;
  guest refusal and cross-owner isolation; research tool pinned and state-filtered; owner
  tools offered only when supplied and pinned; scripted conversation about research; no
  Your View, selection or portfolio writer imported; offline transport identified and
  production refused; page wiring; **browser journey at 390, 768 and 1280 px** (Analyse →
  confirm → progress → findings → reference column → agree → Discuss further; no console
  errors, no horizontal overflow).
- CP9.6-D tests updated where Analyse Match became live.
- Regression results: see section 7.

## 5. Screenshots

`docs/screenshots/cp96e/`: `lucy_research_confirm_*`, `lucy_research_running_*`,
`lucy_research_findings_*` (full page, with the reference column) at 390, 768 and 1280.

## 6. Decisions made, limitations and outstanding issues

1. **Formal argument rounds.** "Discuss further" continues in the conversation with the
   findings tool; Lucy's structured assessment rounds (C2b `judgement/1`, a separate paid
   tool-free call through `collab_assess.assess_once`) are not yet triggered from the
   workspace, so revisions in the demonstration arrive only through the tested
   `propose_revision` path. Wiring assessment rounds needs the live model and belongs with
   CP9.6-F (recommended), where it can be exercised for real within the controlled paid
   session.
2. **Thread persistence.** Judgement threads (the agreement round) are held in memory in
   this checkpoint; their PostgreSQL repository (app_0014) is wired with the live runtime
   in CP9.6-F, alongside weekly conversation persistence.
3. **Owner tools** need the PostgreSQL competition database; the demonstration has none,
   so they are absent there (wiring tested with a stand-in; the tools themselves are
   PostgreSQL-tested since CP9.4-C).
4. **Progress stages** are elapsed-time wording; the worker's internal stage is not yet
   surfaced.
5. **Research in the Match Lab** is not shown (no Match Lab change, as instructed).

## 7. Regression and estimates

Regression (this checkpoint): 367 passed, 0 failed across the CP9.6-E, CP9.6-D (core and
interface, browser at three widths), research service, reuse freshness, F2 summary, F3
judgement, navigation, Challenge state and interface, Match Lab stages, Match Lab, Power &
Tempo interface, app and detail-layout suites. Lint and format clean. Effort: CP9.6-E about 15 h of the 13–20 h estimate. Remaining: CP9.6-F 15–23 h
(live model and LiveKit text 5–8 h, weekly persistence 8–12 h, assessment rounds and
thread persistence 2–3 h); CP9.7 22–36 h; CP9.8 22–35 h; CP9.9 20–30 h; CP9.10 17–26 h;
Power & Tempo items 11–19 h.

## 8. Acceptance (10 Dec 2026, P9-CP96-E-ACCEPT)

CP9.6-E is accepted by the owner **for its implemented offline scope** at commit `a38f705`
(367 targeted tests). Offline acceptance is not acceptance of live research or live
collaborative judgement. The outstanding integration items are **mandatory CP9.6-F
deliverables**: structured collaborative judgement rounds from the workspace (paid
assessment with confirmation, Lucy's independent assessment, revisions with quantitative
implications and explicit owner approval), persistence of recorded agreements in their
existing database storage, actual research progress (or a plain indicator), research age
distinguished from evidence freshness, and live verification of the Challenge-data tools
against a controlled local competition database. CP9.6-D is closed and accepted
(P9-CP96-D-ACCEPT).
