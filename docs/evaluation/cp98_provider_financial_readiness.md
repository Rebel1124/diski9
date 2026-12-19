# CP9.8 provider and financial readiness for live acceptance (prepared; NOT authorised)

**Sources:** the authoritative evaluation record (`cp98_evaluation_diagnostic_record.md`, 18 Dec 2026) and the approved configuration. **These readings are historical.** Each figure marked *(reading needed)* must be refreshed by the owner before any live authority is requested. No new ceiling, allowance, provider change or paid call is proposed.

## 1. Financial position (last authoritative figures)

| Item | Figure | Status |
|---|---|---|
| Programme | US$8.383413 spent; **US$16.616587 left** of US$25.00 | From the ledger, 18 Dec. *(reading needed: preflight)* |
| Month (December) | about US$18.267433 spent of US$35; review point US$24 | Calculated, to be confirmed by the preflight. **A January session starts a new month**; the programme figure carries over |
| Allowances | Chat US$5.00, Talk US$10.00, session maximum US$10.00 | Approved, unchanged |
| Synthesis | 50,000 characters (approved); the temporary 25,000 is approved in principle only | Unchanged; no change proposed |
| Turn reservation | US$0.30 per turn (108,000 input / 2,400 output, 700 per call, 4 calls); nested fact-check US$0.15625; ×1.25 uplift | Unchanged |
| Research reservation | **US$0.775** (`research.reserved_usd()`, confirmed in code); about US$0.35 typical (estimate, Run 3 US$0.3468) | Unchanged |
| Reassessment reservation | **US$0.085** (`assessment_reserved_usd()`, confirmed in code) | Unchanged |
| Prices | OpenAI US$2.00 / 0.10 / 10.00 per 1M (input / cached / output); voice prices valid to **30 Jan 2027** | Sessions must finish before the expiry, or prices must be re-approved |
| Daily lookups; frequency | 108 per day; Chat 30, Talk 45 per 600 s | Unchanged (frequency review after session 2) |

## 2. Providers

| Provider | Last reading | Before live authority |
|---|---|---|
| OpenAI | Talk priced US$0.815887 against about US$0.88 on the dashboard (gap US$0.054–0.074; the ledger is conservative by about 19%) | Usage line items to close the gap; project hard limit; balance *(reading needed)* |
| Deepgram | Balance about US$198.77; Nova-3 with keyterms about US$0.0062 per minute (observed) | Balance and the current Nova-3 with keyterms price *(reading needed)* |
| Cartesia | Allowance shown fell 120K → 110K while consumption stayed 64.3K (**unresolved**); as little as about 35K credits may remain; resets **3 Jan**; overage off | Credits remaining and pending usage *(reading needed)*. A session's synthesis (about 10K characters in the last Talk session) must fit, or wait for 3 Jan |
| LiveKit | Ship subscription (outside the ceiling); display lagging | **Renewal decision before 1 Jan** (owner); plan capacity *(reading needed)* |
| Spike (microphone test) | Its own ledger; per-session stop through `LUCY_SPIKE_STOP_USD` | Spike ledger basis *(reading needed)*; **its spending is added to the programme total by hand** |

## 3. Proposed session caps and exposure

| Session | Proposed cap | Estimated cash | Worst case permitted |
|---|---|---|---|
| Microphone test (spike) | US$0.15 | about US$0.09 | US$0.15 (the spike stop) |
| Targeted Talk check, with Stage D | US$3.00 | about US$2.1–2.9 | The session cap (US$3.00); the session maximum stays US$10.00 |
| Final rehearsal | US$4.00 | about US$3–4 | The session cap |
| **Total** | **US$7.15** | **about US$5.2–7.0** | US$7.15 against US$16.616587 left in the programme |

**Cash and ledger differ.** The ledger charges conservatively: reservations plus a ×1.25 uplift, settled on reported usage. Provider cash is usually lower (the last Talk session: ledger US$2.18, priced AI US$0.82 plus voice US$1.16). Peak open reservations in session 2 are expected to stay under **US$1.5** (one research run at US$0.775, one reassessment at US$0.085, and turns at US$0.30 each while running).

## 4. Stopping and reconciliation

- **Stopping:** the conditions in `cp98_live_acceptance_plan.md` §5, plus the existing ledger stops. No automatic paid retry.
- **Reconciliation after each session:** the ledger `reconcile`, provider dashboards, and spike spending as a separate programme line. Record cash, ledger and the difference for each provider.

## 5. Readings the owner must obtain before requesting live authority

1. **Ledger:** a preflight for the programme and month (it confirms US$16.616587 and the month position).
2. **OpenAI:** usage with line items, the project limit and the balance.
3. **Deepgram:** the balance and the current Nova-3 with keyterms price.
4. **Cartesia:** the credits remaining, pending usage, the reset date and that overage is off.
5. **LiveKit:** the plan status (the Ship renewal decision before 1 Jan).
6. **Spike ledger:** its basis (for the US$0.15 stop).
7. **Prices:** confirmation that the approved voice prices are still valid on the session date (they expire 30 Jan 2027).
