# CP9.8 Stage D: live evaluation of verbal confirmation and announcements (prepared; NOT authorised)

**Purpose:** observe, with the real microphone, recogniser, synthesis and LiveKit transport, what offline tests cannot establish:
- that read-backs are heard;
- that the exact phrases are recognised;
- that ordinary agreement starts nothing;
- that outcomes and completion announcements are accurate and well timed;
- that money reconciles.

These scenarios are folded into the already planned **targeted Talk check**, not a separate paid session. The microphone recognition test (Option A) stays recognition-only.

## 1. What can be established offline and what needs a live session

| Scenario | Offline evidence (done) | Live, no paid execution | Live, paid execution |
|---|---|---|---|
| Grammar: accepted, refused, ambiguous phrases | 80+ phrase table | Recognition of the exact phrases with the real microphone | — |
| Ordinary agreement ("yes", "go on", "do it") with an offer pending | Controller tests: nothing is relayed | Yes: offer pending, say each once | — |
| Interrupted read-back | Unit and controller tests | Yes: talk over the read-back, then say the phrase | — |
| Match change before confirmation | Controller tests | Yes | — |
| Expired window or withdrawn offer | Unit and controller tests | Yes (wait 3 minutes, or correct the point) | — |
| Research request and read-back wording, the reservation figure, the on-screen card | Controller and service tests | Yes: the offer costs nothing until confirmed | — |
| Spoken **reassessment** confirmation, then outcome | Service, PostgreSQL and real-SDK tests | — | **Yes** (US$0.085 reserved) |
| Spoken **research** confirmation, then outcome | Service and PostgreSQL tests | — | **Yes** (US$0.775 reserved; about US$0.35 typical, an estimate) |
| Completion while the owner is speaking; announcement after a pause | Controller and real-SDK tests | — | Yes, using the runs above |
| Captions and wording accuracy | — | Yes | Yes |
| Financial reconciliation | — | — | Yes |

## 2. Script (inside the targeted Talk check)

1. **Offer without spending.** On a match with research, say "Start research". Check that the read-back states:
   - the match;
   - "reserve US$0.78" (spoken as 78 US cents), described as a reservation with the actual charge usually lower;
   - that it hasn't started;
   - the phrase "confirm research";
   - that the screen option exists.

   The card must show the same.
2. **Refused agreement.** With the research offer pending, say "Yes", "Go on" and "Do it" (one each). Nothing starts; Lucy answers conversationally. Each is an ordinary paid conversation turn (small).
3. **Near misses.** Say "Start research" again: no second offer and no new window. Then say "Confirm the research" and "Don't confirm research": deterministic lines, no model turn, nothing starts.
4. **Interrupted read-back.** Ask Lucy to reassess a point so the card and read-back appear. Talk over the read-back, then say "Confirm reassessment". Expected: "I haven't finished reading that offer out…"; nothing starts; the card is still on screen.
5. **Match change.** With an offer pending, change match, then say the phrase. Expected: the offer is for another match, or no longer applies; nothing starts.
6. **Reassessment by voice (paid).** Get a fresh card and let the read-back finish. Say "Confirm reassessment". Expected:
   - "Your reassessment has started…" said only after the server's outcome;
   - the card shows the started state;
   - later, the completion announcement after a pause (never over your speech).
7. **Research by voice (paid, once).** From step 1's offer (or a fresh one), let the read-back finish and say "Confirm research". Expected:
   - "The research has started…" said only after the server's outcome;
   - the conversation shows "Full research confirmed by voice." and the card's started state.
8. **Completion while speaking.** While the research runs (a few minutes), keep talking about the match. The completion announcement must wait for a pause. Then ask "Is the research finished?" and check the answer agrees with the screen.
9. **Duplicate.** Repeat "Confirm research" once after it started. Expected: "That offer was already confirmed, so nothing new was started."

Stop at once if anything starts without the exact phrase, a line claims an outcome the screen does not show, the spending exceeds the cap, or Lucy speaks over you.

## 3. Prerequisites, costs and capacity

- **Fresh readings first:** the ledger (programme and month), OpenAI usage, Deepgram balance, the Cartesia allowance (resets 3 Jan) and the LiveKit plan.
- **The candidate:** the integrated, committed Stage D candidate after WP-F (CI-green). The Talk handoff, recognition and synthesis allowances are unchanged.

| Item | Reserved (ledger) | Expected cash |
|---|---|---|
| One full research | US$0.775 | about US$0.35 (estimate) |
| One reassessment | US$0.085 | below the reservation (estimate) |
| About 10 conversation turns (steps 2, 4, 8) | US$0.30 per turn while running, settled on use | about US$0.10–0.30 |
| Recognition, about 20 minutes | within the Talk recognition reservation | about US$0.12 |
| Synthesis: read-backs about 250–300 characters each, announcements about 70–120 | within the 50,000-character allowance | Cartesia credits |
| **Total addition to the Talk check** | peak open reservations below US$1.5 | **about US$0.6–0.9** |

This fits inside the existing US$10.00 Talk allowance and the programme ceiling (US$16.616587 left on the last reading). No new ceiling or allowance is requested.

**Avoid unnecessary paid execution:** steps 1–5 and 9 need no research run. Run research exactly once (step 7).

## 4. Reconciliation

After the session, reconcile as follows:
- **The ledger:** reconcile it (`reconcile`) against provider usage.
- **Two items to note separately:**
  - the research and reassessment rows, each reserved, then settled;
  - the conversation turns.
- **Synthesis characters:** check them against Cartesia.

Spike spending, if the microphone test runs the same day, is a separate line (it is not in the production ledger).
