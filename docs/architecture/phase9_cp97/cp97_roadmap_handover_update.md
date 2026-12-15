# CP9.7 closure: Master Roadmap and Chat Handover update pack

**Purpose.** The authoritative Master Roadmap and Chat Handover are owner-held documents. They are not in this repository or available to this session, and the register records them as kept outside it (P9-CP96-CLOSED, P9-CP96-COMPLETE). This pack lists every change CP9.7 closure makes to them, with text ready to paste. Nothing here removes, simplifies or supersedes an agreed requirement.

It is meant to be applied to the latest existing documents. When the owner shares those, Claude Code can produce the fully updated documents, keeping their structure, formatting and level of detail.

## 1. Status changes

| Item | Was | Becomes |
|---|---|---|
| CP9.7 | Functionally accepted subject to integrated CI | **Formally accepted and closed, 15 Dec 2026** (P9-CP97-CLOSED) |
| Next checkpoint | n/a | **CP9.8 Lucy voice integration**: next, **awaiting explicit authorisation** |
| CP9.9, CP9.10 | Not started | Unchanged: not started, not authorised |
| Phase 6 hosting | Paused | Unchanged: paused, with its activation gates |

## 2. Latest references (replace the CP9.7 reference block)

- **Branch:** `feature/phase-9-lucy`. Not merged to `main`; no deployment; no migration beyond `app_0016`.
- **Final accepted application implementation:** `eb82ac9`.
- **Owner functional acceptance:** `dd6639f` (P9-CP97-CA-ACC). R2 results: `8a92860`.
- **Integrated acceptance CI:** CI 245, run `49543970672`, commit `a35088b`. 6,401 passed, 0 failed, 0 errors, 4 environment-dependent skips, 6,405 collected, 1 h 04 min.
- **CI history:**
  - CI 243 (`49515210600`, `dd6639f`): 3 failures, fixed by tests and CI scope only in `aadd76d`.
  - CI 244 (`49529736363`, `aadd76d`): 1 historical Phase 6C.6 date-dependent test, fixed in `a35088b`.
- **CI results documentation:** `ca43f45`. **Formal closure:** `ff1a9f5` (P9-CP97-CLOSED).
- **Authoritative CP9.7 documents:** `docs/architecture/phase9_cp97/cp97_closure_record.md` (entry point), `cp97_current_assessment_record.md`, `cp97_stage4a_readiness.md`, and the register `docs/product/phase9_decisions.md`.
- **Previous baseline (CP9.6):** CI 242 (`49100470774`, `a2fa9d4`); final implementation commit `c352ce3`.

## 3. CP9.7 summary (paste into the roadmap's completed-checkpoint section and the handover's state section)

> **CP9.7: Lucy and Your View, portfolio review and the current assessment. Closed 15 Dec 2026.**
>
> - **Workstream A:**
>   - Lucy integrates with Your View through deterministic previews and explicit owner Apply: replace, never accumulate.
>   - Provenance, source compatibility, stale protection, idempotency, atomic records and Match Lab consistency.
>   - State A, B and C with the D-4 State B rule, and edition parameter provenance.
>   - The owner can save an independent, owner-sourced Your View under the heading "Your requested changes". It uses the Match Lab path and writes no Lucy record.
>
> - **Workstream B:**
>   - Read-only review of draft and submitted portfolios, with historical edition reconstruction and explicit probability perspectives.
>   - Bounded hypothetical comparisons (two replacement slots).
>   - Lucy never changes portfolios.
>
> - **Collaborative reasoning:**
>   - Lucy is evidence-led, independent and accommodating.
>   - Subjective judgements are allowed.
>   - The 0.05-goal increment is precision, not a cap.
>   - There are safeguards against sycophancy, double counting and drift.
>   - Lucy is capable of changing her mind, not obliged to.
>
> - **Option B current assessment:**
>   - Lucy has one current assessment: the research anchor plus the latest accepted unconditional reassessment.
>   - A single acceptance card shows the previous, suggested and reassessed values, is scope-bound and refuses stale cards.
>   - Original research and approved revisions are immutable. There is no drift, and conditional adjustments never become current.
>   - No migration was needed.
>
> - **Four-perspective Match Reference:**
>   - The order is Model, then Lucy, then Your View, then Market (Market-implied for goals).
>   - Stored market figures are available inside and outside the Weekly Challenge, with a freshness disclosure.
>   - Market sources are never silently substituted.
>
> - **Safeguards:**
>   - Conversation persistence and recovery.
>   - Reserve before dispatch, ×1.25 settlement, US$3 session cap and no automatic paid retries.
>   - Seven explicit owner filters.
>
> - **Evidence:**
>   - Offline, PostgreSQL, browser and mutation testing.
>   - Live sessions S1–S6C and rehearsals R1 and R2.
>   - Integrated CI 245.
>
> - **Spend:**
>   - Month to date US$12.798576 of the US$20 ceiling (US$16 review point).
>   - Programme US$2.914556 of US$5.5675.
>   - No paid activity after R2.

## 4. Remaining effort (proposed update; owner to confirm)

The baseline is the reconciled estimate in readiness §24.4 (14 Dec 2026), which was to be refreshed after CP9.7:

| Checkpoint | §24.4 estimate | Proposed | Change and assumption |
|---|---|---|---|
| CP9.8 Voice, including research and portfolio discussions | 22–36 h | **24–40 h** | +2–4 h. Assumes voice instructions and tools must fit the measured turn capacity (34 spare tokens in the busiest turn). This may need prompt or tool consolidation, or a reviewed change to the reservation. |
| CP9.9 Presenter and YouTube, including portfolio presentation | 22–34 h | **22–36 h** | +0–2 h. The same capacity constraint applies if Presentation Mode adds Lucy context. It is a view layer, so the impact is expected to be small. |
| CP9.10 Security, resilience, integrated evaluation, final assurance | 18–28 h | **20–32 h** | +2–4 h. Confirmed superuser/RLS-bypass evaluation connection to replace with least-privilege roles, re-verified under effective RLS. The integrated rehearsal now also includes observing the acceptance pathway. |
| **Total remaining Phase 9** | 62–98 h | **66–108 h** | |

- **Uncertainty:** these are indicative engineering hours, including owner review. They exclude owner testing time, hosting and the external Beta (Phase 6 gates).
- The voice latency and recognition exceptions carried from CP9.1(b) could move CP9.8 materially in either direction.
- The figures are not a budget or a deadline, and they will be refreshed at each checkpoint's design review.
- The elapsed effort spent on CP9.7 was not measured, so no actual-versus-estimate figure is given.

## 5. Outstanding requirements (add or confirm; do not remove any existing item)

1. **Acceptance pathway not seen live.** The single-card acceptance was validated offline only. Observe it in the Phase 9 integrated rehearsal without forcing agreement.
2. **Terminology.** "Goals, not xG" is guidance, not a hard filter.
3. **Capacity.** 4,182 against 4,000 before the fourth call, and 63,966 of 64,000 in the busiest turn. Consider both before extending Lucy's instructions, tools or context in CP9.8 and CP9.9.
4. **Security (mandatory in CP9.10).** The evaluation app connects as a superuser with RLS bypass and table ownership. Least-privilege connections and effective RLS are required before any other user gets access (P9-CP910-LEAST-PRIV). The other CP9.10 assurance items stand: role, RLS, month boundary, late usage, provider hard limit, voice costs, retention and the orphaned-worker incident.
5. **Browser test timeout.** The intermittent timeout (`test_cp96s1_context`) did not recur, but its root cause is not established.
6. **Earlier limitations.** All earlier CP9.7 limitations stay (closure record §6), and CP9.7 acceptance is not Beta readiness.
7. **Deferred enhancements, not authorised:**
   - P9-UX-WITHDRAW-POINT;
   - any Stage 4C backlog items not implemented;
   - `docs/product/future_enhancements.md`.
8. **Unchanged:**
   - the CP9.1(b) voice exceptions (latency, recognition) carried to CP9.8;
   - the approved LiveKit, OpenAI, Deepgram and Cartesia architecture, with its privacy, budget and voice design decisions;
   - paused Phase 6 hosting and its activation gates;
   - the Beta strategy;
   - Jenkins as a separate future public assistant;
   - the broader Diski 9 roadmap.

## 6. Handover: next-session instructions (replace the "next step" block)

> **Diski 9 Phase 9 is at CP9.7 closed. CP9.8 is next and not authorised.**
>
> - Branch `feature/phase-9-lucy`, clean, at the CP9.7 closure commit.
> - Before any CP9.8 work, the owner explicitly authorises the CP9.8 investigation and design.
> - The CP9.8 design must address the capacity limits (item 3) and preserve every voice decision and exception.
> - Standing constraints:
>   - never print secrets;
>   - never restore over `diski9_phase9` in a way that loses charges or audit records;
>   - leave the main `diski9` database untouched;
>   - keep production Your View applying disabled;
>   - push only to `feature/phase-9-lucy`, with `[skip ci]` except for authorised integrated CI;
>   - no merge to `main` and no deployment;
>   - no paid activity without explicit authorisation.
> - **Budget:**
>   - US$20 application ceiling, US$16 review point, US$25 OpenAI limit, US$3 session cap;
>   - programme maximum US$5.5675;
>   - reserve before dispatch, settle at ×1.25, no automatic paid retries.
