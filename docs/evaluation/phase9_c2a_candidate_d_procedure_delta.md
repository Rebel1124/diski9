<!-- Authoritative proposed procedure delta for CP9.5-C2a Candidate D (revision 4; revision 3 owner
accepted in principle, 8 Dec 2026, plus the owner-accepted API-Football URL copy-path amendment,
8 Dec 2026; subject to the later complete gate-numbered readiness procedure). Copied verbatim from
the reviewed artifact, SHA-256 76e99aca3db2db8038dadfa9473b486e43b74f94646b72343aad5f6254dda9de.
Revision 3 (artifact SHA-256 01e05c965c06abdd3f21408c115bdbaf1e74ca351346574fc382806f6679bfc0) is
preserved unchanged in this file's history at commit 6a81cd2. Design record:
../architecture/phase9_cp95f_design.md sections 61 and 63. Not executable; no owner action. -->

# C2a Candidate D: proposed procedure delta, revision 4 (revision 3 plus the URL copy-path amendment)

**Status:** PROPOSED. Revision 3 was accepted in principle; the URL copy-path amendment was accepted by the owner on 8 Dec 2026. Not executed. No owner Terminal work is requested now.

**Changes in revision 4** (revision 3, SHA-256 `01e05c965c06abdd3f21408c115bdbaf1e74ca351346574fc382806f6679bfc0`, is kept unchanged):

- the accepted API-Football renderer-safe URL copy-path amendment only (P9-CP95C2A-PROC-URL): section 2, item 7, and one validator in section 3. No other requirement changes.

**Changes in revision 3** (revision 2, SHA-256 `13d623f9…750a`, is kept unchanged):

- E1: sealed reservations must reconcile exactly to the recognised historical pricing contract `e8d3a6d993aa451e`;
- E3: the dispatch guarantee is worded precisely (section 4), and `provider_call_started` is described as application-observed only.

**What changed since revision 1** (`c2a_candidate_d_procedure_delta_proposed.md`, SHA-256
`8e63ab50…3a89`, kept unchanged):

- the revised programme thresholds (US$12 review, US$15 ceiling);
- the new SDK-entry evidence field;
- direct-database identity verification that goes beyond the URL;
- the stricter reservation-provenance refusal.

This document lists only what changes against the R5 revision 2 procedure
(`r5_c2a_run_20261208_instructions.md`, SHA-256 `86213942…98af`). The complete, gate-numbered
procedure is still a later readiness deliverable, after the API-Football URL copy-path
correction.

---

## 1. Values that change

| Item | R5 procedure | Candidate D procedure |
|---|---|---|
| `--approved-reservation-usd` | `0.60` | `0.775` |
| Inline `LUCY_MONTHLY_BUDGET_USD` | `10` | `10`, unchanged. It is now an **exact** preflight check (U6). |
| Preflight checks expected | 25 | **28**: limits consistency; application ceiling exactly US$10; no running research row |
| Programme check names | "…within the US$8 review threshold" and "…within the US$10 programme ceiling" | "…within the **US$12.00** review threshold" and "…within the **US$15.00** programme ceiling" |
| `c2_programme_before` facts | `review_threshold_usd 8.00`, `programme_ceiling_usd 10.00` | `review_threshold_usd 12.00`, `programme_ceiling_usd 15.00` |
| Expected configuration lines | 6000 / 180 / 0.600000 | See the list below this table. |
| `telemetry.dispatch` keys | `dispatch_committed`, `provider_call_started`, `provider_responded` | Adds **`provider_call_entry_refused`**: committed, but the final application check refused SDK invocation. `provider_call_started` means the final check passed and the application proceeded to invoke the SDK; it is not proof of transmission. |
| `--provider-limit-usd` | 15 (stated by the owner) | 15, unchanged. The owner re-confirms it at readiness, including whether it is enforceable or alert-only (readiness items 4 and 5). |

Expected Candidate D configuration lines:

- `max_output_tokens 20000`
- `deadline_s 600.0`
- `abandon_after_s 720`
- `http_read_timeout_s 600.0`
- `reservation_usd 0.775000`
- `reserved_units {openai_input 150000, openai_output 20000, openai_web_search_call 12}`

The application ceiling stays at US$10 and the programme ceiling becomes US$15. These are
separate controls, and the application ceiling can bind first: see the correction report,
section 8.

## 2. Mandatory operating conditions (procedural; U2)

These go in a new pre-run section, with an explicit owner confirmation line for each.

1. **Only one client.** The C2a CLI is the owner's only active research or fact-check client.
   No Lucy application server, app worker or other Diski 9 process that can reserve research
   is running.
   - A read-only process listing (names only) will be specified at readiness.
2. **No maintenance.** No concurrent reconciliation or maintenance operation (for example
   `reconcile_abandoned`) is started during the attempt.
3. **Machine awake.** The Mac stays awake for the whole attempt.
   - Proposed: wrap only the run command with the built-in `caffeinate -i -s`. The exact form
     will be finalised and checked for zsh safety at readiness.
   - Keep the lid open and the machine on mains power.
4. **Direct local database, verified by identity, not only by the URL.** The URL check
   (database name `diski9_phase9`, backend `postgresql`) is kept. In addition, readiness
   specifies read-only checks of the connection the runner will actually use:
   - the ledger identity (`pg:<system_identifier>/diski9_phase9`), compared with the value
     recorded for R5;
   - `current_database()`;
   - the server address family and port: a local socket or loopback, not a pooler port;
   - `inet_server_addr()` / `inet_server_port()` where available;
   - the effective research role.

   No pooler and no remote host. These are specified at readiness, not here.
5. **Single attempt.** The existing single-attempt lock and marker safeguards remain. A new
   attempt needs a new, owner-authorised output directory. The R5 marker, lock and output
   directory are never removed, reset or reused.
6. **Unresolved running records refuse.** Any running research row refuses. So does any row
   whose reservation provenance cannot be established, including the new cases: missing or
   unrecognised provider identity; invalid units or settlement metadata; an unrecognised
   pricing version; and sealed amounts that do not reconcile to the reserved units under the
   historical contract. Nothing is
   reconciled automatically to make the preflight pass. Such a row needs separate,
   owner-authorised review.
7. **Renderer-safe API-Football base URL (revision 4).** Where a procedure sets
   `DISKI9_API_FOOTBALL_BASE_URL` in the shell, it uses exactly
   `DISKI9_API_FOOTBALL_BASE_URL="http""://127.0.0.1:9/"` (`c2a.CLOSED_PORT_URL_SHELL`). No
   procedure shell block contains a linkable closed-port URL. The shell value is defence in
   depth only: the runner always deletes API-Football keys and unconditionally overwrites the
   URL, and preflight check 13 verifies the result; none of these runtime safeguards changes.
   Copy commands only from the raw procedure file, never from rendered text.

## 3. Validators to update (at readiness)

Configuration and report validators (R4/R5 style):

- expected limits move to 20000 / 600 / 720 / 0.775;
- they also check `reserved_units` and `abandon_after_s`;
- the preflight check count moves from 25 to 28;
- the programme check names and the `c2_programme_before` thresholds move to 12.00 / 15.00;
- the `telemetry.dispatch` key set includes `provider_call_entry_refused`;
- (revision 4) the final procedure is validated mechanically: the validator rejects a
  procedure whose shell blocks contain a linkable closed-port URL, or any assignment of
  `DISKI9_API_FOOTBALL_BASE_URL` other than `CLOSED_PORT_URL_SHELL`. This is the same rule as
  `test_repository_procedures_set_the_base_url_only_in_the_renderer_safe_form`, which covers
  only `docs/`; the validator must cover the gate-numbered calibration procedure explicitly.

Outcome verification (R6 style):

- a new run's sealed `reserved_usd` must be `0.775000`;
- R5's sealed 0.60 and its 0.316922 settlement must be unchanged;
- historical R5/R6 reports keep the US$8 / US$10 values that applied at the time. Validators
  must not re-check old reports against 12 / 15.

## 4. Limits of these procedural safeguards (recorded)

- **Procedural, not enforced.** Conditions 1 to 3 cannot be enforced by code in this
  checkpoint.
  - The code-level protections are the final running-row gate under the budget lock (U3,
    owner-scoped) and the derived 720 s threshold.
  - A second same-owner process started during the attempt could still reserve, and so
    trigger reconciliation, after 720 s.
  - Machine sleep, or a database stall longer than about 120 s, can still let a healthy run be
    reconciled.
- **Dispatch timing (E3).** Dispatch commitment, the final application entry check, SDK
  invocation, network transmission and provider-side processing are distinct.
  - The application refuses to invoke the SDK when the final guard, under its lock,
    observes the deadline, a stop or a cancellation.
  - The lock is released before the SDK is invoked. A small scheduling window therefore
    remains in which the deadline can pass after the check and the SDK is still invoked.
    Transmission happens inside the SDK and is not observed.
  - Provider processing and billing may continue after a local timeout or cancellation;
    they are not guaranteed to continue in every case.
  - Settlement remains conservative, late results are rejected and settlement is exactly
    once.
- **Engineering assumption.** The 120 s grace is an engineering assumption for this
  controlled owner-only environment.
- **Before external beta testing:**
  - stronger lifecycle and concurrency protections must be revisited, for example leases or
    heartbeats and multi-user admission;
  - the dedicated non-superuser, non-BYPASSRLS connection role remains mandatory.

  Neither is introduced here.
