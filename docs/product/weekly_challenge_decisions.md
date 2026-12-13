# Diski 9 Weekly Challenge — Decision Register (revised, Phase 6C.2)

**Phase 6C.5 Stage A (owner approval, 20 Nov 2026):** the Phase 6C.5 business
requirements (L-01 to L-37) and the specification
[`docs/architecture/phase6c5_design_specification.md`](../architecture/phase6c5_design_specification.md)
are approved, with decisions **CH-01 to CH-12** (the Stage A questions Q-1 to Q-12)
and the amendment **D-30a** below. Stage B is authorised; Stage C needs separate
approval. Private mini-leagues are removed from the MVP roadmap.

**Phase 6C.6 Stage A (owner approval of the design, 21 Nov 2026):**
* The design `docs/architecture/phase6c6_design_proposal.md` is approved with
  decisions **Q-01 to Q-14** (its §11): remove `--by-email` operator identity
  (Q-01); authenticated manual lock, unattended lock only as `SYSTEM` (Q-02);
  bootstrap verifies control of the target account, emergency recovery only after
  a documented, fail-closed security design (Q-03); **phased automation — 6C.6
  automates preparation, lock, results import, settlement, finalisation and
  championship processing, while publication stays operator-approved; automatic
  publication is a later, separately authorised phase** (Q-04); configurable
  fail-closed provider limits proposed in Stage C (Q-05); environment
  configuration with stream allowlist and pause, Official disabled (Q-06); host
  decision before Stage F (Q-07); one webhook channel approved in Stage D (Q-08);
  no alerts table initially (Q-09); `/healthz` deferred to hosting (Q-10); the
  **S-02 finalisation rule preserved unchanged** — "deadline + 24 h" wording means
  max(settlement cutoff, last material change) + 24 h (Q-11; design §12); local
  restore drill in Stage F (Q-12); continue on `feature/phase-6c6-operations`, no
  merge (Q-13); practice-round timing evidence is not competitive-lifecycle
  evidence, no time overrides (Q-14).
* Stage A closed; Stage B (S-07) authorised; Stage C onwards not authorised.
* Record: [`docs/architecture/phase6c6_implementation.md`](../architecture/phase6c6_implementation.md) §1.

**Phase 6C.6 Stage B (owner review, 21 Nov 2026 — provisional acceptance):**
* S-07 remediation provisionally accepted, subject to final verification.
* **Q-03 emergency owner recovery deferred:** no recovery command, recovery secret,
  bypass, endpoint or migration; authenticated bootstrap retained; interim manual
  database-administrator procedure documented (`docs/authentication.md` §6.1);
  Q-03 remains an open security decision.
* **Browser tests in GitHub CI approved:** Node and pinned Playwright in the full
  CI path; the documentation-only path, the `checks` status check and protection
  settings unchanged.
* Stage B not yet formally accepted; Stage C not authorised.

**Phase 6C.6 Stage B formal acceptance and Stage C authorisation (21 Nov 2026):**
* **Stage B formally accepted** (candidate `85b8608`, CI run 86: 1,731 passed, 0
  skipped; documentation head `607bf64`, CI run 87).
* Q-03 remains deferred; CI timeout of 40 minutes ratified; GitHub Actions runtime
  warnings recorded as separate maintenance item M-CI-1.
* **Stage C (scheduling and lifecycle orchestration) authorised:** a database-driven
  reconciler run by an external cron-style trigger; **Beta publication stays
  supervised** (no automatic publication or round creation; no unused autonomous
  publication path); `SYSTEM` only for lock, results import, settlement and
  finalisation; Official unreachable; no live provider calls in development or
  tests; no new migration unless separately justified. Stages D–G not authorised.

**Phase 6C.6 Stage C formal acceptance and Stage D authorisation (21 Nov 2026):**
* **Stage C formally accepted** (candidate `f89de9d`, CI run 89: 1,750 passed, 0
  skipped; documentation head `490f5e4`, CI run 90).
* Provider limits accepted **provisionally as defaults only**; automated provider
  calls stay disabled; live use needs the subscription allowance, account-wide
  consumption, competing workloads and a safety reserve verified first; no cap
  increase without approval.
* Scheduler advisory lock accepted for now; behaviour under realistic hosted
  PostgreSQL timeouts and pooling to be evidenced before hosted Beta (no timeout
  weakening as the default answer).
* **Stage D (monitoring, alerts and recovery) authorised:** `ops status`,
  `ops check`, three-level severity, one disabled-by-default webhook, recovery
  runbook, read-only job history, locking review; no real notification
  destination, no migration without separate approval, no force-finalise, no
  automatic alert resolution. Stages E–G not authorised.

**Phase 6C.6 Stage F3 Checkpoint 1: PASSED (23 Nov 2026):**
* **O-6 PASSED:** the B2 Application Keys page lists no application keys besides the
  master key section (owner-verified, read-only; nothing displayed, shared, created or
  regenerated).
* **Running cost PASSED, with qualification:** Supabase Pro, spend cap enabled,
  current and projected $25.00, billing recipient configured. Supabase offers no custom
  dollar-threshold alert; quota notifications are automatic (provider-documented).
  **Delivery not tested; no custom $65 Supabase alert exists.** The $65 warning relies
  on the S-2 cost log.
* O-1 to O-7 and running cost all evidenced (implementation record §13.13). SSH password
  login is still enabled; its hardening is deferred to Checkpoint 2.
* **Checkpoint 2 not started;** it requires separate explicit owner authorisation.

**Phase 6C.6 Stage F3 Checkpoint 1, O-6: spending controls S-1 to S-3 APPROVED (23 Nov 2026, owner):**
* **S-1:** per-provider controls implement the $75/month ceiling; unenforceable charges
  and residual risks documented.
* **S-2:** amounts-only monthly cost log (`docs/operations_f3_cost_log.md`), reconciled on
  the 1st; provider notifications; $65 warning; at $75, new discretionary spending stops
  pending owner approval.
* **S-3 (reconciled):** B2 storage cap $0.10/day and download cap $0.05/day, alerts at
  75 %/100 % (owner-verified). No transaction caps: Class A/B/C are free under current
  pricing. Class D uncapped; Event Notifications not to be enabled without separate
  approval. Practical cap behaviour is tested in Checkpoint 5. Emergency cap increases
  need explicit owner approval, then the limit is restored and verified.
* **Residual risks accepted:** no combined hard cap; taxes, price changes, add-ons,
  extra projects and reverse charge are monitored; a drill month may exceed $65. **$75 is
  not an absolute technical hard cap.**
* `~/.b2_account_info` deleted by the owner ("BACKBLAZE CACHE REMOVED").
* **Checkpoint 1 not yet PASSED:** outstanding are the owner's confirmation that no B2
  application keys exist (O-6 "no keys created yet"), and verification that Supabase
  usage notifications are enabled.

**Phase 6C.6 Stage F3 Checkpoint 1, O-5: PASSED; Düsseldorf finally accepted for Stage F3 (23 Nov 2026):**
* Original day-one JSON (22 Nov 2026), retrieved by the owner and reviewed independently;
  **not committed** (it contains the full direct host name and project ref). Sanitised
  summary in implementation record §13.11.
* **IT-1 PASS:** pooler IPv4 100/100, p95 5.730 ms; direct IPv6 100/100, p95 4.533 ms;
  pooler IPv6 and direct IPv4 `"resolved": false` (zero-success check complete).
  **IT-2 PASS**; IT-9 owner-verified PASS.
* System facts: Ubuntu 24.04.5 LTS, 2 vCPU, 7.8 GiB, 95.8 GiB, NTP synchronised, IPv4 and
  IPv6 routes. Listening baseline: SSH 22 (IPv4/IPv6), loopback DNS 53, no application
  listener (host view, not an external exposure test).
* **F3-D1a/F3-D2a:** the owner's final-acceptance condition (IT-1 PASS plus the
  zero-success check) is met; **accepted for Stage F3 only**. No other control changes.

**Phase 6C.6 Stage F3 Checkpoint 1, O-4: PASSED, SSH hardening deferred (23 Nov 2026, owner-verified):**
* **Day-25 refund-decision reminder PASSED:** calendar event, Thu 17 Dec 2026, 09:00
  SAST, before the expected 22 Dec 2026 refund deadline (subject to Hostinger's terms).
* **SSH password authentication is currently ENABLED** (confirmed by Hostinger support);
  an SSH key is configured for root. **No SSH configuration change made; the VPS is not
  hardened.**
* **Owner decision:** disabling password authentication is deferred to Checkpoint 2 VPS
  hardening (key login verified in a separate session, console kept available, `sshd -T`
  validated, no lockout). Recorded as a deviation from runbook O-4 step 3, with the
  residual risk (root password login reachable until then; long random password).
* All O-4 checklist criteria are evidenced; final acceptance of the Düsseldorf location
  stays under O-5.

**Phase 6C.6 Stage F3 Checkpoint 1, O-3: PASSED (23 Nov 2026, owner-verified):**
* Supabase organisation "Diski 9" on Pro; project `diski9-f3`, `eu-central-1`
  (Frankfurt), Micro.
* Spend cap on; SSL enforcement on (non-SSL rejected); CA certificate saved;
  leaked-password protection on; signups off (22 Nov); dashboard account MFA on; project
  Auth TOTP enabled; owner confirms no credential was shared.
* Invoice EGXGMN-00001: Pro **USD 25.00**, tax USD 0.00, PAID (plus a USD 0.00 invoice).
  Recorded as the verified subscription charge, not a ceiling; reverse-charge tax
  unassessed.
* Running-cost baseline updated to ≈ $55.46/month (implementation record §13.9). The
  **$65 warning and $75 ceiling are unchanged**; S-1 to S-3 remain open owner decisions.
* No host name, full project ref, credential or payment detail is recorded.

**Phase 6C.6 Stage F3 Checkpoint 1, O-2: PASSED (22 Nov 2026):**
* **Offline recovery round trip** on the recovery MacBook (age v1.3.2):
  * encrypted to `age1vdhzrg30tplkq9ahcx2dkffynrshh8qkscjme3kself0jc63m5wqsssfrt`;
  * identity decrypted into a temporary RAM disk;
  * exact expected plaintext recovered;
  * RAM disk detached and test file removed.
* With the primary round trip, the primary storage and the offline custody recorded
  earlier, **every O-2 criterion is satisfied: O-2 PASSED**.
* Both public recipients are preserved as the approved backup-encryption recipients.
* No private material is recorded.

**Phase 6C.6 Stage F3 Checkpoint 1, O-2: `age` identity evidence (22 Nov 2026):**
* **Public recipients recorded**, with bech32 checksums verified: primary
  `age19sqxj3etzcl03gqzvcsn86p7v2xp8nheu4t2j6y9wpkd27ggyptqwkkty7`; offline-recovery `age1vdhzrg30tplkq9ahcx2dkffynrshh8qkscjme3kself0jc63m5wqsssfrt`.
* **PASSED:**
  * primary storage (passphrase-protected file in 1Password);
  * primary recovery test (age v1.3.2: encrypted to the recipient, identity decrypted
    into a RAM disk, exact plaintext recovered, cleanup verified);
  * offline custody (separate MacBook, FileVault, stored securely);
  * offline passphrase and format check.
* **O-2 not yet PASSED:** a ciphertext round trip for the offline identity against its
  recipient is not yet evidenced.
* No private material is recorded. Recorded in
  `docs/architecture/phase6c6_implementation.md` §13.8 and the runbook §8.2.

**Phase 6C.6 Stage F3 O-6: live canary verification PASSED; spending control open (22 Nov 2026):**
* **Owner-run `--verify-canary`** at `c332cd9` (evidence
  `diski9-f3-b2-canary-verification/1`, 2026-11-22T18:38:03Z):
  * bucket `diski9-f3-3cd4db18` private, Object Lock on, default Governance 30 days,
    lifecycle rules matched;
  * canary `setup-20261122T174727Z.txt` Governance-locked until 2026-12-22T17:47:32Z
    (30.0 days), no legal hold, 0 hide markers;
  * master key rotated afterwards; no residue.
* **Subchecks:** canary verification **PASSED**; credential cleanup **PASSED**.
* **Not closed:**
  * the monthly $65 warning / $75 ceiling is unresolved. B2's daily alerts are
    alert-only;
  * proposed (owner decisions, not applied):
    * **S-1:** per-provider enforced maxima summing to ≤ $75;
    * **S-2:** a monthly cost log plus provider alerts as the $65 warning;
    * **S-3:** B2 daily caps (not just alerts) at about $0.10 storage, $0.05 Class B and
      $0.05 Class C.
* Deleting the pre-existing default B2 cache is recommended. Thresholds are unchanged.

**Phase 6C.6 Stage F3 O-6: canary verification incident and remediation (22 Nov 2026):**
* **Live run:** Governance 30 days was configured and re-verified on
  `diski9-f3-3cd4db18`, and the canary was uploaded. The script then stopped at
  upload parsing, so the canary's retention is unverified. The owner rotated the master
  key.
* **Cause (confirmed):** B2 CLI 5.0.3 prints two `URL by …` lines before the upload
  JSON.
* **Owner-authorised remediation:**
  * the parser now handles the URL lines and cross-checks the file IDs;
  * read-only `--verify-canary` mode, which fails closed unless exactly one uploaded
    canary is identified (hide markers recognised) and verifies that version's
    Governance lock and expiry;
  * regression tests for the failure and every fail-closed case;
  * a test proving verify mode cannot update, upload, hide or delete.
* Unchanged: Governance (never Compliance), RAM-disk isolation, output sanitisation,
  cleanup rules, explicit owner approval for live runs.
* **O-6 remains open.** The live verify-only run needs separate owner authorisation.

**Phase 6C.6 Stage F3 Checkpoint 1: owner evidence update (22 Nov 2026):**
* **Owner decision:** the second MacBook is the **official offline recovery device**
  for the `age` offline-recovery identity. It is stored securely and disconnected when
  not in use. This resolves the §X.3.5 deviation noted earlier. Backup decryption is
  still tested in Checkpoint 5.
* **Owner-verified:**
  * Supabase Auth: signup disabled, manual linking disabled, anonymous sign-ins
    disabled, Confirm email enabled;
  * Hostinger: data centre Düsseldorf (hPanel), account 2FA on, no add-ons;
  * WireGuard: the official client is installed on the owner's MacBook and iPhone,
    with no tunnels. The server and hardening are not authorised.
* **Still outstanding:**
  * O-2: recipients, round trip and primary storage;
  * O-3: spend cap, SSL enforcement, leaked-password protection, CA certificate, MFA,
    invoice;
  * O-4: the day-25 reminder and the password-login setting;
  * O-5: the full JSON;
  * O-6: on hold.
  * Recorded in `docs/architecture/phase6c6_implementation.md` §13.5 and the runbook
    §8.2.

**Phase 6C.6 Stage F3 O-6: Backblaze Governance configuration — decisions A–C (22 Nov 2026):**
* **A approved (architecture):** private B2 EU Central bucket with Object Lock and a
  **30-day Governance default retention**, configured through the verified CLI
  procedure. The web UI offers only Compliance defaults, so the bucket is created there
  with no default and Governance is set with B2 CLI `bucket update`.
* **B approved:** the list-only inventory key adds `readFileRetentions` and
  `readBucketRetentions`. Still no file-content access, modification, deletion or
  Governance bypass.
* **C conditionally approved:** one-time master-key use with a RAM-disk credential cache
  and immediate master-key rotation, subject to final source-code and test review.
* **Execution is not authorised by these decisions.** Creating the bucket, generating a
  master key, accessing Backblaze and running `f3-b2-configure-governance.sh` each wait
  for an explicit owner authorisation.
* **Findings from the B2 CLI 5.0.3 source:**
  * `account authorize` and `account get` print the key and token;
  * the login cache stores the key in plain text;
  * `bucket create` cannot set a default retention.
* **How the script handles them:**
  * all `b2` output is captured or discarded; a failure shows only a fixed step
    message (raw responses never printed; the digit-based scrubber was replaced after
    owner review);
  * a RAM-disk cleanup failure prints CLEANUP FAILED with the removal command and an
    instruction to rotate the master key, and the run exits with an error;
  * RAM-disk initialisation is cleaned up on every failure path (trap installed before
    attaching; a partially attached macOS device is detached; a partial Linux tmpfs
    directory is removed), and signals during initialisation exit rather than
    continue;
  * the cache lives on a RAM disk;
  * one cleanup path, with interrupts turned into an exit;
  * it fails closed on privacy, Object Lock, lifecycle, retention mode and the canary
    check (exact file ID, Governance, ~30-day expiry, no legal hold).
* Unchanged: no operational key ever receives `bypassGovernance`. Recorded in plan
  §Y.6, runbook O-6 and `deploy/f3/owner/f3-b2-configure-governance.sh`.

**Phase 6C.6 Stage F3 Checkpoint 1: owner verification results (22 Nov 2026):**
* **Owner-reported results:**
  * dedicated SSH key login works (fingerprint recorded);
  * the server host-key fingerprint is recorded;
  * IT-9 hPanel console **PASS**;
  * **IT-1:** pooler IPv4 100/100, p95 5.730 ms; direct IPv6 100/100, p95 4.533 ms;
    **PASS** (p95 strictly below 10 ms);
  * IT-2 IPv6 **PASS**;
  * the offline-recovery `age` identity was copied to a second MacBook and verified as
    decryptable and well formed. Its decryption of a real backup is proven in the
    Checkpoint 5 drills.
* **IT-1 review:** a resolving address family with zero successful connections was
  ignored by the evaluation. It is corrected to fail (stricter; plan §Z.8, for explicit
  review).
* F3-D1a/F3-D2a remain conditionally approved. Final acceptance waits for the full JSON
  confirming the unreported families did not resolve (or a re-run).
* **For owner confirmation:** the offline copy is on a second computer rather than an
  encrypted USB drive or paper (§X.3.5).

**Phase 6C.6 Stage F3: Düsseldorf VPS location amendment — conditionally approved (22 Nov 2026):**
* **Owner-reported:**
  * the Hostinger KVM 2 VPS was provisioned in **Düsseldorf** (reported as Hostinger's
    only German location);
  * the Supabase Pro project is in Frankfurt (`eu-central-1`, Micro);
  * first payment USD 12.64 including USD 1.65 tax.
* The pre-sales AI statement "Frankfurt" and the checkout's "taxes $0" are contradicted.
* **Owner decision:** **F3-D1a** (keep the provisioned Hostinger VPS in Düsseldorf;
  DigitalOcean FRA1 fallback unchanged) and **F3-D2a** (VPS Düsseldorf, Supabase
  Frankfurt, backups Amsterdam) are **approved in principle for Stage F3 only**, with
  corrections.
  * **Final acceptance requires the hosted IT-1 measurement to pass.**
  * IT-1 is preserved exactly: VPS-to-Supabase database RTT **p95 strictly below
    10 ms**. Only the location clause "VPS really in Frankfurt" is replaced. It must not
    be replaced by connection-establishment time, which includes TLS and
    authentication.
  * The measurement methodology is documented separately for explicit review (plan
    §Z.8): TCP-handshake RTT samples, 100 per target and family, nearest-rank p95, a
    95 % success floor, and persistence meaning FAIL on two different days.
  * Persistent failure invokes the DigitalOcean Frankfurt fallback and the refund-window
    decision (by 17 Dec 2026).
* **Unchanged:** Supabase in Frankfurt; TLS, private-access, backup, recovery,
  scheduler-locking and spending controls; Stage F3–F6 boundaries.
* **Kept out of the repository:** the public VPS address, host name and credentials.
* **Correction:** the Checkpoint 0 day-one script had evaluated a median ≤ 10 ms. It now
  evaluates the approved p95 < 10 ms.
* Cost re-estimate with tax: about $59/month from month 2. In a drill month with the
  IPv4 add-on it is about $69, above the $65 alert and within the $75 ceiling.

**Phase 6C.6 Stage F3: controlled implementation authorisation; Checkpoint 0 (22 Nov 2026):**
* **Owner authorisation:** the owner authorised Stage F3 implementation, subject to the
  approved architecture, decisions, spending limits and checkpoint controls.
  * Infrastructure: Hostinger KVM 2 monthly (Germany/Frankfurt); Supabase Pro
    (Frankfurt, smallest compute); self-hosted WireGuard; private HTTPS with the IP-SAN
    certificate; Backblaze B2 EU Central.
  * Budget: ≤ $75/month all-in, alert at $65; no long-term prepayment; no Hostinger daily
    backups.
  * Decisions: §X and §Y approved, including F3-D6, D8, D12, D15 and D22, subject to
    their implementation-time checks. F3-D10 and F3-D11 deferred until before F4.
  * Not authorised: F4, F5, public deployment, live API-Football calls, participant
    onboarding or production release.
* **Owner instructions:**
  * the owner makes every purchase personally;
  * no secrets through chat;
  * version-controlled scripts run by the owner, with redacted evidence;
  * hard-stop gates kept;
  * backup completeness verified against the managed database including Auth
    identities (not by exit status);
  * no reliance on file deletion for SSD key erasure;
  * F3-D7 corrected;
  * Stage F safeguards preserved.
* **Checkpoint 0 delivered:** `docs/operations_f3_owner_setup.md` (owner sequence O-1–O-7,
  gates CP0–CP7, residual risks, completeness criteria, checklists) and `deploy/f3/`
  scripts with tests. Nothing purchased, provisioned or accessed. STOP before
  Checkpoint 1.

**Phase 6C.6 Stage F3: final technical clarifications before implementation authorisation (22 Nov 2026):**
* Recorded in `docs/architecture/phase6c6_stage_f3_plan.md` §Y. Not F3 implementation
  authorisation; nothing purchased, created or deployed.
* **Owner-approved** (effective with Step 0): F3-D6 self-hosted WireGuard, no Tailscale;
  F3-D8 Backblaze B2 EU Central, two owner-held `age` identities, no private key on the
  VPS; F3-D15 separate backup-user model subject to verifying minimum privileges (IT-11);
  F3-D22 Claude-prepared version-controlled scripts run by the owner, secret-free
  evidence, no production credential through chat; F3-D12 no external uptime monitor.
* **Private HTTPS (§Y.1):** a one-shot private CA generated on the owner's computer, a
  server certificate with `subjectAltName=IP:10.88.0.1`, and the CA key destroyed after
  signing. The IP name-constrained CA (§X.2) is withdrawn and no name constraint is
  relied on. Diski 9's email links go straight to the app (`token_hash`, server-side
  verification), so Supabase never redirects to or connects to the VPS. Local
  proof of concept (Chromium 153, OpenSSL 3.0.13): trusted IP-SAN certificate loads
  as a secure context; untrusted root and CN-only certificates are rejected (curl
  wrongly accepts CN-only); `__Host-` Secure/HttpOnly/Lax/Strict cookies behave as
  designed.
* **Object Lock (§Y.2):** the documentation shows the upload key's required `writeFiles`
  also permits **hiding** versions (not deleting, reading, listing, changing retention
  or bucket rules). The design was revised accordingly: governance retention 30 days,
  lifecycle hide-to-delete 30 days, a weekly owner inventory with a list-only key on the
  owner's computer, daily caps and alerts, and a prefix-restricted key. Negative tests
  N1–N9 and P1 are defined (IT-7). Governance limitations are documented; compliance
  mode is to be revisited before F5.
* **Backup least privilege (§Y.3):** `postgres` is not a superuser; the CLI needs Docker.
  A local PostgreSQL 16 test showed:
  * a SELECT-only role fails closed on RLS tables;
  * `--enable-row-security` silently dumps nothing (prohibited);
  * BYPASSRLS gives a complete dump;
  * the roles dump works with `--no-role-passwords`;
  * granting BYPASSRLS requires holding it.

  Design: a restricted read-only `diski9_backup` role on the VPS and native `pg_dump`
  using the CLI's `--dry-run` flags; the `postgres` password is used only by the owner
  from the owner's computer. An isolated fallback applies if IT-11 fails.
* **Remaining blockers before implementation authorisation: none.** Open items are
  implementation-time checks with stop rules and fallbacks (IT-1–IT-3, IT-6, IT-7,
  IT-9, IT-11).

**Phase 6C.6 Stage F3: final owner decisions and implementation-authorisation package (22 Nov 2026):**
* Provider selection closed by the owner. Recorded in `docs/architecture/phase6c6_stage_f3_plan.md`
  §X. **Not F3 implementation authorisation**: approved decisions take effect only with the
  owner's separate Step 0 authorisation; nothing purchased, subscribed, created or deployed.
* **Owner-approved:** F3-D1 Hostinger KVM 2, monthly, Germany/Frankfurt (DigitalOcean FRA1
  fallback if a material hosted acceptance test fails); F3-D2 Frankfurt for VPS and Supabase;
  F3-D3 maximum recurring infrastructure budget $75/month all-in, alert at $65, no long-term
  prepayment; F3-D4 Supabase Pro, Micro, Frankfurt, created by the owner; F3-D5 existing
  connection-mode rule, hosted advisory-lock tests and fail-closed behaviour kept; F3-D7 no
  public domain; F3-D9 hosted M1 and M3 drills, target-database-first hold verification and
  operator sign-in test; F3-D13 owner plus at most one operator; F3-D14 24-month promotion
  declined; F3-D16 Supabase Pro from the start; F3-D17 monthly billing; F3-D19 leaked-password
  protection; F3-D20 $6 Hostinger daily backups declined, independent encrypted off-host
  backups mandatory; F3-D21 no verified credit-backed uptime SLA accepted as a residual risk,
  monitoring and recovery unchanged.
* **Approved as a rule:** F3-D6 Tailscale only if licence-compliant and within budget.
  Tailscale Personal is "for non-commercial use"; Standard is $8/user/month. Recommendation:
  self-hosted WireGuard (split tunnel, at most 3 peers, private CA name-constrained to the VPS
  tunnel address, no public port other than one UDP port) unless the owner states the F3 use
  is non-commercial and prefers Tailscale Personal.
* **Proposed (owner acceptance needed):** F3-D8 Backblaze B2 EU Central with Object Lock
  (governance, 14 days), bucket-restricted write-only upload key on the VPS, expiring
  read-only retrieval key held by the owner, two owner-held `age` identities (public
  recipients only on the VPS); F3-D15 full dump on the VPS as a separate `diski9-backup`
  user; new F3-D22 execution model (owner runs Claude-prepared scripts; no cloud session
  holds production credentials); F3-D12 no external monitor.
* Implementation-time checks IT-1 to IT-10, fallback triggers and an ordered plan
  (Step 0, owner actions O-1 to O-6 including the Hostinger purchase and Supabase Pro
  subscription, then steps 1–10 with gates G1–G5) recorded in §X. Safeguards unchanged
  (live SQLite replacement disabled, provider calls and refresh off, Official disabled,
  human-only publication, D-29b unchanged, D-39a, Stage D locking, provisional RPO).

**Phase 6C.6 Stage F3: Hostinger pre-sales verification and provider selection (22 Nov 2026):**
* Recorded in `docs/architecture/phase6c6_stage_f3_plan.md` §W; not authorisation to
  purchase, provision, subscribe or begin F3.
* **Checkout-verified [C]:** KVM 2 VPS, one-month billing, $13.99 first month, $24.49/month
  renewal, Germany available, taxes displayed $0, optional daily backups $6/month.
  **Hostinger AI-agent statements [AI] (not contractual):** German data centre in
  Frankfurt; outbound IPv6 on KVM 2 when configured; VPS plans include an uptime
  guarantee (no percentage or compensation terms given); South African customers
  qualify for the 30-day KVM VPS money-back guarantee (policy and payment-method
  conditions). **Not confirmed:** included backup frequency and retention.
* **Owner-preferred decisions** (to be confirmed formally with the F3 implementation
  authorisation): F3-D1 Hostinger KVM 2 monthly, Germany/Frankfurt (DigitalOcean
  Frankfurt fallback if a material technical acceptance test fails); F3-D14 decline the
  24-month prepayment; F3-D16 Supabase Pro from the beginning; F3-D17 monthly billing;
  F3-D20 no $6 daily backups, independent encrypted off-host backups mandatory; F3-D21
  no verified credit-backed uptime SLA accepted as a documented residual risk without
  weakening monitoring or recovery. **Proposed:** F3-D3 ≤ $75/month all-in (final
  approval). Decision table rebuilt (malformed F3-D19/F3-D21 rows corrected); approvals
  required before purchase and provisioning listed in §W.2. Safeguards unchanged.

**Phase 6C.6 Stage F3: owner hosting direction (22 Nov 2026):**
* **Owner preference (not purchase or implementation authorisation):** Hostinger KVM 2
  VPS on **monthly billing** in Germany, with **Supabase Pro from the beginning**;
  DigitalOcean Basic 2 vCPU / 4 GB Frankfurt retained as the fallback. Recorded in
  `docs/architecture/phase6c6_stage_f3_plan.md` §V.
* Owner-verified checkout: KVM 2 VPS (not shared hosting), one-month term, **$13.99
  first month, renewal $24.49/month**, Germany at the same price, taxes displayed $0,
  optional daily backups $6/month not selected.
* Remaining checks before purchase: IPv6 on the Germany KVM 2 (not a blocker alone —
  session pooler or the Supabase IPv4 add-on; lock-test failure still a hard stop),
  provisioning in Frankfurt, and written uptime, backup and refund terms.
* Proposed (open): F3-D1 Hostinger KVM 2 monthly subject to the checks; F3-D3 ≤ $75/month
  all-in subject to final approval (estimated ≈ $51–56/month, worst case ≈ $66 with
  optional daily backups and IPv4 add-on); F3-D14 24-month prepayment declined; F3-D16
  Supabase Pro from the beginning; F3-D17 monthly billing only; new F3-D20 (daily
  Hostinger backups optional) and F3-D21 (uptime-terms residual risk). No safeguard
  weakened.

**Phase 6C.6 Stage F3: hosting quality and final provider selection (22 Nov 2026):**
* Owner direction: quality, reliability, security, operational simplicity and
  scalability over small savings; Supabase Pro from the start; monthly VPS billing;
  Hostinger reconsidered on merit. Recorded in `docs/architecture/phase6c6_stage_f3_plan.md`
  §U (research only; nothing purchased or provisioned).
* Hostinger website-hosting plans (e.g. "Unlimited" $18.99/month) are shared hosting,
  not VPS, and are excluded; only KVM VPS products qualify.
* **Proposed ranking (open, F3-D1):** (1) DigitalOcean Basic 2 vCPU / 4 GB Frankfurt,
  monthly, ≈ $64/month all-in incl. assumed VAT (99.99 % per-Droplet SLA with credits,
  in-place resize); (2) Hostinger KVM 2 Frankfurt one-month term, ≈ $59/month, co-equal
  if pre-sales confirm the one-month price, IPv6, written uptime terms and refund terms;
  (3) Vultr ≈ $59/month; (4) Hetzner only if orderable. Proposed: F3-D16 Supabase Pro
  from the start; F3-D17 monthly billing, 2 vCPU / 4 GB class; F3-D3 ≤ $75/month, no
  prepayment; F3-D14 decline the 24-month promotion; F3-D18 withdrawn; F3-D19
  leaked-password protection on from the start. All safeguards unchanged.

**Phase 6C.6 Stage F3: Lean MVP hosting and cost-optimisation assessment (22 Nov 2026):**
* Assessment only (`docs/architecture/phase6c6_stage_f3_plan.md` §T); no earlier decision
  superseded. Measured: ≈ 94 MB per warm Gunicorn worker (≈ 214 MB for master + 2
  workers), so 2 GB RAM is the practical minimum and 2 vCPU / 4 GB is comfortable;
  competition database ≈ 20–130 MB for 100–1,000 users.
* Supabase Free fits size, Auth, locking, TLS and the off-host CLI dump (M3), but has
  no daily backups or restore-to-new-project (M1/M2 impossible), pauses after ~7 days of
  inactivity and lacks the IPv4 add-on and (to re-confirm) leaked-password protection.
* **Proposed (open):** F3-D16 Supabase Free for F3 build/soak, Pro before the hosted
  recovery drills and F3 acceptance, Pro mandatory before F4/F5; F3-D17 monthly-billed
  2 vCPU / 4 GB server in Germany (Hetzner CX23 if orderable, else DigitalOcean/Vultr
  2 GB Frankfurt), no prepayment; F3-D18 accepting M3-only recovery on Free — not
  recommended; F3-D19 leaked-password protection required from F5. Estimated staged
  cost ≈ $64 (3 months), $186 (6), $429 (12), $915 (24) incl. assumed VAT, versus
  Hostinger 24-month + Pro ≈ $336 / $429 / $615 / $988. F3-R1 and F3-R2 remain gates.

**Phase 6C.6 Stage F3: final recovery clarifications (22 Nov 2026):**
* **Auth recovery** (`docs/architecture/phase6c6_stage_f3_plan.md` §S.8): backup scope
  extended to the `auth` schema and roles via Supabase's supported CLI dump plus an
  encrypted export of project Auth configuration; recovery methods distinguished (M1
  in-place daily backup, M2 restore-to-new-project **beta, never the only path**, M3
  off-host CLI dump into a new project as the supported fallback, M4 local restore =
  partial). The hosted acceptance test must show an **existing operator signing in**
  after recovery; otherwise the method is partial recovery and an F3 blocker. New open
  decision F3-D15 (where the CLI dump runs and who holds the owner password).
* **Provider-hold sequencing** (§S.9; runbook `docs/operations_hosting.md` §8): the hold
  is recorded and verified **in the restored target** through an operator-only
  connection before any scheduler or provider-capable process connects; the original
  database's hold state is insufficient; cutover happens only afterwards and the drill
  records ordering evidence. Manual provider-command bypasses still to be addressed
  before F4. Planning only; no implementation, purchase or provisioning.

**Phase 6C.6 Stage F3 plan accepted in principle; final hosting decision preparation (22 Nov 2026):**
* F3 implementation plan **accepted in principle** subject to refinements, recorded in
  `docs/architecture/phase6c6_stage_f3_plan.md` §S; documentation and research only.
  F3 implementation, provisioning and purchasing **not authorised**.
* Owner-verified Hostinger Black Friday terms: KVM 2 (2 vCPU / 8 GB / 100 GB NVMe),
  $8.79/month equivalent, **$210.96 upfront for 24 months before taxes**, renewal
  $14.99/month equivalent, promotion ends 14 Dec 2026. Hostinger KVM 2 retained as the
  preferred commercial candidate, then DigitalOcean, then Hetzner, subject to the
  pre-purchase checks (Frankfurt, IPv6, VAT, refund terms, renewal billing).
* Plan refinements: Tailscale-based private access with no public endpoint (fallback
  WireGuard); TLS `verify-full` to Supabase with the pinned CA and SSL enforcement;
  session pooler for the app, direct (IPv6) or session pooler for the scheduler lock,
  transaction pooling still prohibited, hosted lock-test failure a hard stop; local
  restore times reported only as local drill measurements and hosted recovery proven on a
  temporary second Supabase project with the provider hold confirmed before cutover;
  budget reconciliation with verified versus assumed charges. **F3-D1 to F3-D14 remain
  open proposals**; the $75/month and $250 ceilings are proposals, not approved limits.
  F3-R1 and F3-R2 remain acceptance gates.

**Phase 6C.6 Stage F2 formally accepted and closed; F3 implementation planning authorised (22 Nov 2026):**
* **F2 accepted and closed.** Baseline: application `c7630fe`; evidence `0c46526`; full
  CI run 114 passed (1,987 tests, 0 skipped, 13 browser tests); documentation CI run
  115 passed; head `app_0007`; fingerprint and configurations unchanged. All four
  mandatory safeguards accepted. **Explicitly accepted:** live SQLite replacement
  disabled; verified new-path restoration with a supervised offline switch. F2 is not
  evidence of hosted operational readiness or real-clock Beta validation.
* **F3-R1 (residual risk):** provider-hold activation depends on recording the
  restore, and manual provider commands are not covered. **Before F4:** a fail-closed
  hosted recovery procedure, explicit confirmation that the hold is active before
  database cutover, and an assessment of manual provider-command bypasses.
* **F3-R2 (residual risk):** encrypted off-host backups, successful retrieval and
  genuine off-host restore drills not yet demonstrated. **F3 must verify these on the
  selected private host before operational acceptance.**
* The provisional 24-hour PostgreSQL RPO remains restricted to operator-only testing;
  a tighter RPO remains a gate before F5.
* **F3 implementation planning authorised** (planning only):
  `docs/architecture/phase6c6_stage_f3_plan.md`, with owner decisions F3-D1 to F3-D14;
  addendum A.2 (owner request) compares Hostinger KVM 2 (Black Friday 24-month promo),
  Hetzner CX33 and DigitalOcean, ranks them, and proposes a spending ceiling
  (≤ $60/month average, $75 cap, one-off prepayment ≤ $250, 24-month cap ≈ $1,200);
  research only, nothing purchased.
  No provisioning, purchase, hosted Supabase project, deployment or F3 implementation.
  F3 boundaries: D-39a, human-only publication, Stage D locking and provider
  safeguards, refresh and provider calls off, no live API-Football calls, Official off,
  D-29b unchanged, no participant accounts, no public exposure, no merge/tag/release.

**Phase 6C.6 Stage F2 offline deployment readiness — implemented (22 Nov 2026; accepted above):**
* **F2 implementation authorised** (plan `fa80245`, CI run 113) with four mandatory
  safeguards; application commit `c7630fe` (CI run 114 passed: 1,987 tests, 0 skipped, 13 browser tests). **Not accepted or closed.**
* **Safeguard A:** live replacement of the SQLite football store is **disabled in F2**
  (an SQLite lock cannot prove every consumer has stopped; that needs the host's
  service manager). Restores go to new, unused paths only; the offline, supervised
  switch procedure is documented for F3.
* **Safeguard B:** four backup evidence levels are recorded and reported separately
  (local created; local verified; off-host copy reported by the host; off-host copy
  restored in a drill matching a recorded backup). F2 establishes levels 1–2 only.
  Backup monitoring is off by default.
* **Safeguard C:** rehearsals and drills run only on disposable PostgreSQL databases
  created by the harness (random name, empty, marker token re-checked before every
  destructive step), loopback servers, temporary football stores and mock transports;
  production, protected and configured targets refused; evidence labelled simulated.
* **Safeguard D:** a recorded competition-database restore places a **provider hold**
  (scheduler provider calls and refresh off across restarts) until an authenticated
  operator reconciles and runs `ops provider-resume`; runbook lists every loss. No
  change to Stage D locking or provider accounting; no migration.
* Health checks implemented as WSGI middleware (deviation from "Flask routes", for
  first-request and cookie isolation); Gunicorn `26.2.0` as an optional extra.
* Not done: hosting, provisioning, Supabase project, live provider calls, refresh
  activation, participant accounts, D-29b change, webhooks, Official, merge, tag,
  release, deployment. F3–F6 and Stage G not authorised.

**Phase 6C.6 Stage F design approval and F2 implementation planning (22 Nov 2026):**
* **Stage F architecture approved** (design `0953375`, CI run 112); **F1 accepted**;
  **F2 implementation planning authorised** — not F2 implementation, provisioning,
  live provider calls, deployment or Beta activation. Every implementation checkpoint
  needs separate authorisation and acceptance.
* **SF decisions recorded** (`docs/architecture/phase6c6_stage_f_design.md` §16):
  SF-01 six checkpoints F1–F6; SF-02 single small VM target architecture (no provider,
  region or spending limit chosen); SF-03 Supabase Auth + PostgreSQL direction (no
  project created); SF-04 → D-39a below; SF-05 staged activation as a future plan, no
  live calls; SF-06 F4 operator-only practice round, F5 invited private Beta, no fake
  competitive rounds; SF-07 ML-01 before F5; SF-08 D-36 deletion workflow and
  retention statement before F5 after a separate privacy design review; SF-09 backup
  architecture, with the 24-hour PostgreSQL RPO provisional for the operator-only
  exercise and a tighter RPO evaluated before F5; SF-10 CLI monitoring plus a
  backup-health check, webhooks off; SF-11 evidence pack with the four evidence
  levels kept distinct, S-02 on real elapsed time; SF-12 no public launch, Official,
  merge, tag or release, F3/F4 private; SF-13 Gunicorn and a minimal `/healthz`;
  SF-14 D-29b schedule unchanged, contention analysis before F4.
* **D-39a — owner ruling (amendment to D-39):** "A private, access-restricted, single-host environment used exclusively for supervised Phase 6C.6 Stage F testing may retain the SQLite football store, provided the application and scheduler are co-located, verified off-host backups are maintained, and the environment is not publicly accessible. The PostgreSQL football-store migration remains mandatory before public or production deployment." This is a new ruling, not an
  interpretation of the original wording, which did not define "hosted deployment";
  it neither authorises the migration nor waives it for public launch.
* **F2 implementation plan** delivered: `docs/architecture/phase6c6_stage_f2_plan.md`;
  **implementation not authorised**. F3–F6 and Stage G not authorised.

**Phase 6C.6 Stage F design and readiness assessment authorised and delivered (22 Nov 2026):**
* **Design and readiness assessment only** (baseline `77f22ad`). No implementation,
  deployment, provisioning, hosting selection or purchase, live provider call,
  refresh activation, migration, participant account, webhook or Official activation.
  Stage G not authorised.
* **Delivered for review:** `docs/architecture/phase6c6_stage_f_design.md`, decisions
  **SF-01 to SF-14** (proposals, not approvals): six checkpoints (F1 architecture,
  F2 offline deployment readiness, F3 environment and recovery, F4 supervised live
  integration with an operator-only practice week, F5 invited private Beta,
  F6 regression and handover); one small VM with private access and Supabase Pro
  (Q-07 recommendation; no host selected); a requested **D-39 ruling** (recommended
  clarification: "hosted deployment" = public/production deployment, so a private
  single-host Stage F environment may use SQLite; migration remains a pre-launch
  gate — not a waiver); staged API-Football activation; independent verified backups
  and drills; ML-01 and a minimum D-36 workflow before real participants.

**Phase 6C.6 Stage E.1b formal acceptance and closure (22 Nov 2026):**
* **Stage E.1b formally accepted and closed** (`4394485`, CI run 109: 1,908 passed,
  0 failed, 0 skipped, 13 browser tests; Level 1 243 passed twice; Level 2 916
  passed, one known environment-specific skip covered by CI; evidence `27f7396`, CI
  run 110; head `app_0007`, fingerprint, `broad60-432-v1` and `points-150-75-v2`
  unchanged; no live API-Football call, migration, deployment or activation).
* Accepted: Balanced scheduling, ingestion reuse, fetch-then-write, resumable
  per-league steps, complete/partial sweeps, Screener and readiness coordination,
  class-aware budgets with protected results capacity, cross-process pacing and
  persisted cooldowns, bounded waits, quota observations and preparation floors,
  monitoring, the read-only `round readiness` refresh line, Stage D locking and
  recovery preserved, Beta-only and disabled by default, human-authenticated
  publication preserved. **D-1, D-2, D-3 accepted and implemented.**
* **Accepted deviations (documented decisions):** zero pacing in fake-provider
  scheduler tests (real pacing and concurrency tested separately); low-quota
  CRITICAL threshold fixed at 600; three ticks per sweep at the default 10-request cap.
* **Activation gates carried forward:** subscription, quotas and billing; odds-update
  timing in a real Beta week; actual results-import consumption; hosting Q-07; D-39
  interpretation before hosted deployment; SQLite backup and recovery; shared-key
  consumption and quota observations; supervised first live refresh; genuine
  Beta-week lifecycle and real-clock finalisation. **No live activation authorised;
  refresh stays disabled.**
* **Next: Stage F** (integration and genuine Beta-week validation: hosting,
  deployment architecture, real provider integration, backups, authentication,
  scheduler operation, publication, results, settlement, corrections, Beta-week
  validation), awaiting separate review and authorisation of scope, checkpoints and
  dependencies. Stage G not authorised.

**Phase 6C.6 Stage E.1b implementation authorised (22 Nov 2026):**
* **Implementation authorised** on the plan at `bda1b14` (CI run 108): implementation,
  offline tests, documentation and CI verification only. No live API-Football call,
  activation of automated refresh, production provider-limit change, hosting
  selection, merge, release or deployment. Stage F and Stage G not authorised.
* **D-1 approved:** the scheduler defaults stay 10 requests per tick and 100 per
  rolling 24 hours; the 20/450 limits must be configured explicitly at activation,
  after separate owner approval (refresh is refused by configuration validation
  until then).
* **D-2 approved:** historical `scheduler.provider` ledger rows without a request
  class count as results traffic (conservative; compatible with existing records).
* **D-3 approved:** a display-only "data refresh" line in `round readiness`; it does
  not change the Stage E validator, snapshot construction, fingerprint checks or the
  publication workflow.
* **Mandatory safeguards:** pacing correct across ticks, restarts, concurrent
  reservations, crashes after reservation, future send slots and clock changes;
  every provider attempt reserved and checked against the per-tick, 24-hour and
  non-essential caps with results capacity protected, and no partially fetched or
  applied league counted as successful; partial sweeps terminal, never reported
  complete, bounded, and never suppressing the next slot. Planning baseline
  unchanged (20/tick when configured, 450/24 h, 300 non-essential, 150 results,
  3 s pacing, 30 s maximum wait, floor 2,000, client reserve 500).

**Phase 6C.6 Stage E.1b design approved in principle; implementation planning (22 Nov 2026):**
* **Approved in principle:** REF-01 to REF-10, REF-15, REF-16 — Balanced schedule,
  fixtures and odds for all eight leagues, standings excluded from preparation,
  existing pipeline reused, fetch-then-write with short SQLite transactions,
  resumable per-league steps in `jobs tick`, Stage D locking and recovery preserved,
  class-aware budgets protecting results imports and corrections, refresh off by
  default, human publication and competition rules unchanged.
* **Planning baseline (not authorised for application or live use):** 20
  requests/tick, 450/24 h, 300 non-essential, 150 protected for results, 3-second
  pacing, preparation floor 2,000 provider-reported remaining.
* **Deferred:** REF-11 (only if testing justifies it); REF-12 (single-host SQLite
  acceptable as the proposed technical architecture for the supervised Beta
  exercise; hosting Q-07 and the D-39 interpretation open; no host selected, D-39
  not waived); REF-13 (not in the initial scope); REF-14 (no thin-week
  optimisation); REF-17 (all live-activation conditions retained).
* **Clarifications A–D** (multi-tick sweeps, readiness and store consistency,
  pacing and `Retry-After`, provider quota observations) resolved in
  `docs/architecture/phase6c6_stage_e1b_plan.md`; no migration requested.
* **Implementation not authorised**; no live API-Football call, provider-limit
  change, hosting selection, activation or deployment. Stage F and Stage G not
  authorised.

**Phase 6C.6 Stage E.1b design refinement authorised and delivered (22 Nov 2026):**
* **E.1b design refinement authorised** (design only; baseline `4612f46`). No
  application code, migration, provider-limit change, live API-Football call,
  automated refresh, hosting selection, webhook, Official activation, merge, tag,
  release or deployment. E.1b implementation, Stage F and Stage G not authorised.
* **Delivered for review:** `docs/architecture/phase6c6_stage_e1b_design.md`,
  decisions **REF-01 to REF-17** (proposals, not approvals). Recommended: Balanced
  schedule (daily sweep 04:15 UTC Tue–Thu; Friday 04:15 and 05:15; hourly during
  the grace while unpublished; stop at publication or grace end); budgets 20/tick,
  450/24 h total, non-essential ≤ 300 (maintenance ≤ 50), results reserve ≥ 150;
  pacing ≥ 3 s per request; preparation stops below 2,000 provider-reported daily
  remaining (results keep the existing 500 reserve); class-aware caps in the
  existing ledger; fetch-then-apply store writes; single host with the SQLite store
  for the Beta week (Q-07 and the D-39 ruling remain owner decisions).
* **Earlier provisional decisions preserved:** ADP-11/12/13/20 stand until the
  owner approves the corresponding REF entries (REF-01 would move the first
  publication refresh from 03:00 to 04:15 UTC because the provider's daily odds
  update arrives at about 02:00–03:30 UTC; REF-05 would replace the 60/24 h
  preparation sub-cap and the E.1a plan's Appendix A hypothesis). The advertised
  7,500/day allowance remains a ceiling, not an operating budget.

**Phase 6C.6 Stage E.1a formal acceptance and closure:**
* **Stage E.1a formally accepted and closed** (`3ed0301`, CI run 104: 1,835
  passed, 0 failed, 0 skipped, 13 browser tests; documentation `67433d9`, CI run
  105; Level 2 529 passed; head `app_0007`; fingerprint and configurations
  unchanged).
* Deviations accepted: preparation jobs added to the Stage D interrupted-job
  recovery registry; READY freshness = two readiness intervals + five minutes;
  readiness every 30 minutes from draft creation.
* **Next stage: E.1b — Automated API-Football Data Refresh**, beginning with a
  focused design review (existing ingestion and refresh functions; refresh timing
  relative to the Friday target; the advertised 7,500/day Pro allowance; realistic
  internal budgets and results-import reserve; per-minute pacing and rate limits;
  avoiding redundant requests; locking, crash recovery and request accounting;
  football-store access, concurrency and hosting; monitoring and intervention;
  tests and acceptance). The advertised allowance is not authorisation to raise
  internal scheduler limits. E.1b design refinement awaits separate authorisation;
  E.1b implementation, Stage F and Stage G are not authorised.

**Phase 6C.6 Stage E.1a implementation authorised and delivered (21 Nov 2026):**
* E.1a authorised on the approved plan (baseline `c47474f`); implemented at
  `3ed0301`, CI run 104 (1,835 passed, 0 skipped, 13 browser tests); awaiting owner
  acceptance. Owner safeguards: readiness starts only with enough tick time
  (measured cost, 2× margin, never past the abandonment threshold); read-only
  evaluations every 30 minutes once a draft exists, with monitoring quiet about an
  early NOT READY until the attention window. Deviation reported: the Stage D
  locking job list now includes the two preparation jobs (recovery coverage).
  E.1b, Stage F and Stage G not authorised.

**Phase 6C.6 Stage E.1 design approval and E.1a planning (21 Nov 2026):**
* **Design direction approved; two phases:** E.1a (automated Beta draft creation,
  readiness evaluation and monitoring, no new API-Football calls) and E.1b
  (automated API-Football refresh, after provider requirements, budgets and hosting
  are confirmed).
* **Approved in principle for E.1a:** ADP-01 to ADP-10, ADP-14 to ADP-19, ADP-21,
  ADP-22. **Provisional** where they concern automated refresh: ADP-11, ADP-12,
  ADP-13, ADP-20. The 78-hour lead (Tuesday 00:00 UTC to Friday 06:00 UTC) is
  consistent with the schedule. Week, window, publication rules, eligibility and
  configurations unchanged.
* **ADP-20 recorded:** API-Football Pro plan advertises 7,500 requests/day at
  $16/month; no hourly or per-minute limit stated in the pricing reviewed; subject
  to confirmation against the active subscription. Internal scheduler limits stay
  provisional (10/tick, 100/24 h) and are **not** raised to 7,500; E.1b budgets to
  be proposed with safety margins (preliminary figures in the E.1a plan, Appendix
  A). API-Football remains the sole provider; no FootyStats or fallback.
* **E.1a implementation plan** (`docs/architecture/phase6c6_stage_e1a_plan.md`)
  prepared; **implementation not authorised**. E.1b, Stage F and Stage G not
  authorised.

**Phase 6C.6 Stage E.1 design authorisation (21 Nov 2026):**
* **Design phase of Stage E.1 (automated draft preparation) authorised**; design
  only — no application code, migration, scheduler-permission change, automated
  draft creation, publication, live provider call or Official activation.
  Implementation needs a separate approval of the design and authorisation.
* Operating model for the initial Beta: automated data preparation → automated
  draft creation and validation → authenticated human publication approval →
  existing automated lifecycle. The scheduler never publishes; participants keep
  choosing their own nine picks; deterministic rules only (no AI- or model-driven
  fixture selection).
* **Provider clarification:** API-Football is the sole active football-data
  provider; FootyStats is not used (no FootyStats dependency, fallback or
  integration; any reference is legacy — none found in the repository).
* Design proposal: `docs/architecture/phase6c6_stage_e1_design.md` (decisions
  ADP-01 to ADP-22), at the owner checkpoint. Stages F and G not authorised.

**Phase 6C.6 Stage E formal acceptance and closure (21 Nov 2026):**
* **Stage E formally accepted and complete** (`c49de86`, CI run 99: 1,797 passed,
  0 failed, 0 skipped, all 13 browser tests; documentation `8ed731b`, CI run 100;
  head `app_0007`; fingerprint unchanged; configurations unchanged).
* `round readiness` remains password-free, including candidate fixture-pool
  information, under the verified data-exposure restrictions.
* Publication fingerprint safeguard accepted. **Standing requirement:** any future
  publication entry point (including Stage E.1 tooling) must publish exactly the
  validated and confirmed snapshot.
* **Next stage: Stage E.1 — Automated Draft Preparation**, starting with a
  separately authorised design (competition-week definition, fixture window,
  preparation schedule, provider requirements, duplicate prevention, failure
  handling, human publication approval). E.1 implementation, Stage F and Stage G
  are not authorised.

**Phase 6C.6 Stage E review decisions (21 Nov 2026):**
* **Publish confirmation approved:** the operator types the round code; the
  validated snapshot must be exactly the snapshot published (single build,
  immutable snapshot, approved fingerprint enforced by `publish_round`, every check
  repeated under the round lock).
* **`round readiness` without a password approved conditionally:** it may expose
  nothing sensitive beyond `round show` (verified and documented: round fields of
  `round show` plus public football-store data; no account, entry, audit or
  credential data).
* **Automated draft creation deferred from Stage E:** Diski 9 should progress
  towards fully automated weekly operation, with human publication approval during
  the initial Beta. Not implemented in Stage E.
* **Roadmap: Phase 6C.6 Stage E.1 — Automated Draft Preparation** is introduced
  immediately after Stage E and before Stage F. It begins with a separately
  approved design covering the competition-week definition, fixture window,
  scheduling, provider requirements and duplicate prevention; implementation needs
  a subsequent authorisation. Publication stays a human, authenticated approval.
* Neither Stage E.1 nor Stage F may begin until Stage E is formally accepted and
  each is separately authorised.

**Phase 6C.6 Stage D closure and Stage E authorisation (21 Nov 2026):**
* **Scheduler-locking remediation (R1–R6) formally accepted** (`0f3c0b1`, CI run 95:
  1,778 passed, 0 failed, 0 skipped, all 13 browser tests; documentation head
  `f5458a3`, CI run 96). **Stage D closed.** Accepted Stage D architecture is not
  reopened without a material defect. The 20-minute abandonment threshold must
  always exceed the maximum in-flight duration; changes to those limits need review.
* **Stage E (operational administration and remaining backlog) authorised:** backlog
  reconciliation and scope matrix first; administrative CLI usability, round
  investigation, documented recovery, S-07 account-command clarity, publication
  readiness assessment, operator guide. Any new privileged capability, new kind of
  competition-state change or security-boundary change is presented for approval
  first. Not authorised: force-finalise, emergency owner recovery or break-glass,
  autonomous publication, account deletion without an approved design, ML-01
  change without a focused authorisation, D-29 trial restart, Official activation,
  live provider calls, webhook activation, migrations, CI timeout change, Stages F–G.

**Phase 6C.6 Stage D acceptance and scheduler-locking remediation (21 Nov 2026):**
* **Stage D monitoring, alerts and recovery formally accepted** (`45faeac`, CI run
  92: 1,765 passed, 0 skipped; documentation head `f4e0447`, CI run 93).
* The demonstrated scheduler-locking defect must be remediated before Stage D is
  closed for operational readiness: **R1–R6 authorised** (session-level advisory
  lock on a dedicated connection outside a transaction; direct or session-mode
  connection required; ownership checks with a unique run identity; conservative
  abandonment; bounded tick duration and provider operations; predictable cleanup),
  plus crash- and concurrency-safe provider-budget accounting. No lease table or
  migration unless the approved approach proves unsuitable. Provider limits stay
  provisional and live calls stay off. Stage E not authorised.

**Phase 6C.5 Stage F4 closure and Stage G owner acceptance (21 Nov 2026) — Phase 6C.5 complete:**
* **F4 closed** at `f0ac3c2` (CI run 81; 1,682 passed, 0 failed, 0 skipped; 12
  journeys, 253 checks, 0 problems; Match Lab intermittent test corrected, 40/40
  under CPU saturation; head `app_0007`; fingerprint
  `88bcd717deca6c1c9b6bb7773126ac05ad109ca44291f9e700ac3467d047cec4`). Application
  code unchanged from the F3 baseline `c2583c3`; no rule, bucket or scoring change.
* **G-1 Functional acceptance:** the Phase 6C.5 functionality (weekly leaderboards,
  championship lifecycle, corrections, History, My Challenge and the supporting
  competition services) is accepted.
* **G-2 Performance limitations:** the signed-in Dash leaderboards page load above
  600 ms and the guest page-load variability around 600 ms are accepted limitations,
  not blockers. The targets and measured results are retained; missed targets are
  not reclassified as passes.
* **G-3 Match Lab defect ML-01:** the stale-adjustment race is accepted as a known
  low-severity defect for 6C.5 and **scheduled as a targeted maintenance fix, with
  regression coverage, before private beta testing with real users** (register:
  `weekly_challenge_phase6c_plan.md`, "Outstanding work accepted at the 6C.5
  closure"). Not implemented in Stage G.
* **G-4 Local versus hosted:** the local integration, performance, concurrency and
  integrity evidence is accepted; it does **not** establish production scalability,
  hosted Supabase readiness or deployment readiness.
* **G-5 Release gates remain open:** S-07 remediation is mandatory in 6C.6 and before
  any hosted deployment or Official activation; genuine Beta finalisation (deadline +
  24 h), D-29, D-36, D-38, hosted Supabase authentication acceptance and the relevant
  6C.3 backlog remain open. **No Official competition stream is authorised.**
* Unchanged: `broad60-432-v1` (Foundation 60–95 %, Balanced 40–<60 %, Challenger
  20–<40 %), picks 4/3/2, credits 40/30/20/10, `points-150-75-v2` and the
  championship rules, stream isolation.
* Not authorised: 6C.6 implementation, the ML-01 fix, merge or tag, deployment,
  Official activation.
* Record: [`docs/architecture/phase6c5_implementation.md`](../architecture/phase6c5_implementation.md) §9.9 and §10;
  acceptance record: [`docs/architecture/phase6c5_stage_g_handover.md`](../architecture/phase6c5_stage_g_handover.md).

**Phase 6C.5 Stage F4 (checkpoint, 21 Nov 2026; approved and closed — see the Stage G entry above):**
* F4 changed no application code and no business rule. The intermittent Match Lab
  browser test was a test-synchronisation fault (fixed; assertions unchanged).
* A low-severity Match Lab defect was found and **not** fixed (a late detail rebuild
  can restore a Match Lab adjustment after Reset or an edit); recorded as a known
  defect for the owner's decision.
* The guest Dash page load now measures at the 600 ms boundary; it is not claimed as
  a pass. The signed-in miss remains the accepted limitation.
* All release gates are carried forward unchanged (S-07, genuine Beta finalisation,
  D-29, D-36, D-38, hosted Supabase acceptance, the 6C.3 backlog).
* Record: [`docs/architecture/phase6c5_implementation.md`](../architecture/phase6c5_implementation.md) §9;
  handover: [`docs/architecture/phase6c5_stage_g_handover.md`](../architecture/phase6c5_stage_g_handover.md).

**Phase 6C.5 Stage F3 (owner approval and closure, 21 Nov 2026):**
* F3 (performance, scalability and concurrency) is approved and closed at `c2583c3`
  (CI run 79; 1,682 passed). No business rule changed. F4 (final regression,
  stability and handover) is authorised; Stage G closure and 6C.6 are not.
* The signed-in Dash leaderboard page load (653 ms against the 600 ms target) is an
  **accepted, documented limitation**; the target is unchanged and the result is not
  a pass. No Screener callback redesign in F4.
* The History shared-rank optimisation is deferred unless F4 finds a correctness
  issue or a material regression. The remaining F3 scalability limitations are
  accepted as documented; production performance is not established.
* **S-07 remains a mandatory Phase 6C.6 remediation and a release gate.**
* The Weekly Challenge buckets stay `broad60-432-v1` (Foundation 60–95%, Balanced
  40–<60%, Challenger 20–<40%); a proposal to raise Foundation to 65% was reviewed
  and not adopted.
* Record: [`docs/architecture/phase6c5_implementation.md`](../architecture/phase6c5_implementation.md) §8.13.

**Phase 6C.5 Stage F2 (owner approval and closure, 21 Nov 2026):**
* F2 (integration and security testing) is approved and closed at `7afc03b`. No
  business rule changed. F3 (performance and concurrency) is authorised; F4, Stage
  G and 6C.6 are not.
* **S-07 remediation is a mandatory Phase 6C.6 item and a release gate** before any
  hosted deployment or Official activation (implementation record §7.2).
* The genuine beta 24-hour finalisation window must be demonstrated in later
  acceptance; development time overrides do not prove it.
* Record: [`docs/architecture/phase6c5_implementation.md`](../architecture/phase6c5_implementation.md) §7.14.

**Phase 6C.5 Stage F1 (owner approval and closure, 21 Nov 2026):**
* F1 (development tooling and resumable development championships) is approved and
  closed at `8379606`. No business rule changed. F2 (integration and security
  testing) is authorised; F3, F4 and Stage G are not.
* Record: [`docs/architecture/phase6c5_implementation.md`](../architecture/phase6c5_implementation.md) §6.9.

**Phase 6C.5 Stage E (owner approval and closure, 21 Nov 2026):**
* Stage E (Leaderboards and Historical Performance UI) is approved and closed. No
  business rule changed.
* The owner added one presentation rule: each My Challenge History chart is shown
  only from **three eligible rounds**. The allocation chart counts the counted
  competitive rounds played in the scope; the points chart counts the counted rounds
  played in its one championship. Below three, a compact placeholder appears.
* Record: [`docs/architecture/phase6c5_stage_e_closure_handover.md`](../architecture/phase6c5_stage_e_closure_handover.md).
  Stage F needs separate authorisation.

**Phase 6C.4 Stage A review (owner approval, 19 Nov 2026):** decisions S-01 to S-11
below (the assessment's Q-1 to Q-13, as finally approved) and the amendment of
`settle/v1` to a completion-based cutoff. Detail and rationale:
[`docs/architecture/phase6c4_implementation.md`](../architecture/phase6c4_implementation.md).
Stages B–D authorised; the CLI wrapper (E), My Challenge results (F) and final
acceptance (G) wait for separate authorisation.

**Phase 6C.2 (owner brief):** architecture confirmed (Supabase Auth; Supabase-hosted
PostgreSQL for future production; local PostgreSQL and local Supabase for
development; hosting still undecided until Phase 10; no AWS). Implemented as
described in [`docs/authentication.md`](../authentication.md). The owner approved
T-14 to T-17 on 19 November 2026 (T-15 and T-16 with additional requirements, all
implemented and tested in Phase 6C.2 except the parts of T-15 that need persistent
portfolios, which belong to Phase 6C.3).

**Phase 6C.0/6C.1 approval (owner review):** D-01 (Supabase Auth), D-08
(`settle/v1`), D-29b (research collection activation), D-39 (football store stays
separate during 6C), D-40 (merge and v4.0.0 release), T-12 (session lifetimes) and
T-13 (automated testing) approved. D-29 validation and the D-36 final retention
policy remain outstanding.

**Phase 6C architecture finalisation (owner review):** approved D-03 (PostgreSQL
direction), D-04, D-05, D-06, D-11, D-12, D-32b-Q1, D-34, D-35, D-37, D-38,
T-09, T-10 and T-11; D-02 deferred to Phase 10 with hosting-independence
constraints; D-36 approved in principle (final retention policy before launch);
D-29 weekly research collection approved (activation needs schedule
confirmation; validation outstanding); D-08 accepted in principle pending the
exact definitions in [`settle/v1`](weekly_challenge_settle_v1.md); D-01 provider
recommendation in the [auth comparison](../architecture/auth_provider_comparison.md).
D-33 unchanged. Architecture: [technical architecture](../architecture/phase6c_architecture_considerations.md),
[database design](../architecture/phase6c_database_design.md),
[Phase 6C plan](weekly_challenge_phase6c_plan.md).

**Phase 6C preparation (owner review):** D-32b (round invalidation after
widespread voids) approved with clarifications; see the
[D-32b note](weekly_challenge_d32_round_invalidation.md). Its validation on real
pools is added to D-29. The remaining outstanding decisions, and new items found
during Phases 6A and 6B, are reviewed in the
[outstanding decision review](weekly_challenge_phase6c_decision_review.md); none
of them is approved by that review. Architecture questions for Phase 6C are in
[Phase 6C architecture considerations](../architecture/phase6c_architecture_considerations.md).

**Phase 6B close-out (owner review):** D-33 approved; D-32 settlement rules
approved; D-29 remains an open validation requirement with an approved approach.
The technical backlog for the next phases is in the implementation plan.

This register supersedes the Phase 5C register (`2e079ba`) and the Phase 6A.2
version (`6d5b47f`). IDs are kept, so history can be traced. Superseded items are
listed at the end.

**Legend:**
* **Approved:** decided by the owner.
* **Provisional (empirical):** supported by the Phase 6A.1/6A.2 synthetic
  simulations, still to be confirmed on 6–8 captured real round pools.
* **Proposed (technical):** Claude's recommendation for an implementation detail.
  It is adopted unless the owner objects.
* **Outstanding:** needs an owner decision before the named phase.

## Approved by the owner

| ID | Decision |
|---|---|
| C-01 | 100 virtual credits per completed round; 9 selections on 9 distinct fixtures; markets 1X2, BTTS and Over/Under 2.5 |
| C-06 | Goal Model 1.0 unchanged; existing strict consensus and eligibility (≥ 3 bookmaker groups, fresh within 24 h) |
| P8-06 | **Phase 8 CP1-6 (approved 27 Nov 2026; implemented in CP2A and accepted 27 Nov 2026, `270ed77`):** the independent Goal Model is **no longer required** for Weekly Challenge fixture eligibility, and market-implied Estimated Goals never become a requirement. Missing model values stay NULL and are never filled from market values. The bound schedule's `eligible_competitions` is enforced in pool construction and publication; the Champions League and Europa League never enter a pool. Shipped together with the C1-2-20 availability thresholds. A3 buckets, the 4-3-2 structure, credits, settlement, scoring, corrections, leaderboards, championships and rewards are unchanged. Historical rounds are untouched. Record: [`../architecture/phase8_implementation.md`](../architecture/phase8_implementation.md) |
| P8-OD3 | **Phase 8 OD-2/OD-3 (approved 27 Nov 2026; OD-3 implemented in CP2A and accepted; the market-implied Your View step and frozen fallback implemented in CP2B.1 and accepted 27 Nov 2026, §14–§15.1):** Weekly Challenge **Market** source = actual frozen consensus. **Diski 9** = per selection where a prediction exists; per bucket only when all of that bucket's selections have one; whole portfolio only with all nine; the missing count is stated; never market-substituted. **Your View** per selection: valid adjustment → Diski 9 → reliable market-implied (from the **frozen** snapshot, never live) → actual consensus, with a compact source summary. State C fixtures remain eligible. Market-only edge and EV restrictions are retained. Record: [`../architecture/phase8_implementation.md`](../architecture/phase8_implementation.md) §11 |
| P8-CP2B1 | **Phase 8 CP2B.1 formally accepted (owner, 27 Nov 2026; `7c7cf22`, CI run 173: 2,416 passed, 0 failed, 0 skipped).** The independent Goal Model's Your View identity is kept unchanged for historical compatibility (version, fixture, rounded estimated goals; the frozen path compares without the version field, as since Phase 6B.1). Requirement: any parameter or methodology change comes with a new Goal Model version. The stricter market-implied identity is retained. Record: [`../architecture/phase8_implementation.md`](../architecture/phase8_implementation.md) §15.1 |
| P8-FROZEN | **Frozen snapshot architecture retained (owner, 27 Nov 2026).** Dynamic pricing and submission-time analytical snapshots were considered and rejected. Odds, market probabilities, buckets and independent model estimates stay frozen at publication. Weekly Challenge market-implied estimates come only from the frozen snapshot. The domestic window, publication, deadline, A3, 4-3-2, credits, settlement, championship, points, badges and levels are unchanged. The seven-day window is closed for the current scope. Record: §15.2 |
| P8-EURO | **European football is analysis only (owner, 27 Nov 2026).** Champions League and Europa League main stage (no qualifying rounds, no Conference League) in a dedicated analysis-only list and the Match Lab. They use latest market data, States B/C only, no independent model, no edge or EV from market-implied estimates, and no frozen data. They are never in portfolios, eligibility, points, leaderboards, badges, levels or payouts. Subject to the 7 Dec technical verification and CP2B.2. European Bonus Challenges are a future enhancement only. Record: §15.3, §15.6 |
| P8-NAV | **Final navigation (owner, 27 Nov 2026; supersedes the OD-4 Challenge Mode toggle and the Match Lab picker).** Five tabs. Portfolio Build is the single fixture-selection entry point, with a two-card homepage (Domestic Weekly Challenge in teal; European Match Analysis in gold, hidden until CP2B.2 is accepted). Match Lab has no selectors: it restores the last valid fixture or shows an empty state. A "Use latest available data" toggle appears for published-challenge fixtures; frozen and latest Your View stay separate; inputs are never mixed. Snapshot transparency uses stored timestamps. International breaks stay data-driven. Record: §15.4–§15.5 |
| P8-CP3A | **CP3A plan approved with refinements (owner, 27 Nov 2026).** Competitive selection controls hidden in latest-data mode. A compact **Research only** toggle in the domestic card (label, switch and info icon grouped on the left) replaces the proposed research link. Approved status wording. ML-01 fixed in a separate checkpoint, CP3A-4B. The European card stays hidden until CP2B.2 is accepted. Toggle visibility follows the originating snapshot; restoration keeps round and snapshot identity; guest and signed-in testing. Learn is renamed **Training Ground** and Leaderboards **Leaderboard**, with Training Ground placed before Leaderboard (routes `/learn` and `/leaderboards` unchanged). Full CI at CP3A-4B and CP3A-5 only. CP3A 19–26 h; Phase 8 remaining 48–68 h. Record: §15.8 |
| P8-CP3A1 | **CP3A-1 accepted; Research only defaults (owner, 27 Nov 2026).** CP3A-1 accepted (`e7c2aae`, `951a33a`); CI 174 validated the pre-CP3A-1 baseline, full CI deferred to CP3A-4B. Research only starts OFF for open, locked and settling challenges and ON for upcoming and unavailable ones; an explicit change is kept for the browser session only; invalid competitive functionality is never exposed to honour a preference. Record: §15.9 |
| P8-CP3A2 | **CP3A-2 accepted; CP3A-3 (owner, 27 Nov 2026).** CP3A-2 accepted (`2bd1e4f`, `5d63f7a`); the homepage is final for the MVP. CP3A-3: Portfolio Build is the single selection entry point and the Match Lab analyses one match without selectors. Links name their context (challenge with round, or research); a frozen context is never replaced by latest data. The one **Minimum Market Probability** filter (actual consensus, inclusive, independent of ranking, default 0) replaces the model threshold; edge and EV consider only qualifying outcomes. Locked challenges stay viewable read-only. CP3A 21–29 h; Phase 8 baseline 50–71 h. Record: §15.11 |
| P8-CP3A3C | **CP3A-3 closure (owner, 27 Nov 2026).** The Match Lab keeps its own market selector (Match Result, BTTS, Over/Under 2.5); changing market keeps the fixture, context, snapshot and Your View and never changes picks. Each Match Lab resolution uses one published round-view and snapshot pair, so a round change can never mix two rounds; an invalid frozen context fails safely. Locked fixture cards read normally while staying read-only. Record: §15.11; plan §10.5 |
| P8-CP3A4 | **CP3A-3 accepted; CP3A-4 (owner, 27 Nov 2026).** CP3A-3 accepted (`4e08e71`, `1648381`). A challenge-origin match can be viewed with "Use latest available data" (default off, research only): its own context and Your View, no selection controls, Match Lab selection actions refused. Research matches never show the toggle. Each context states its own times; the Match Lab header shows no calculation time. Intermittent browser test carried to CP3A-4B. Record: §15.12; plan §10.6 |
| P8-CP3A4C | **CP3A-4 closure (owner, 27 Nov 2026).** In the frozen analysis the bookmaker reference shows only the snapshot's frozen consensus (odds, market probabilities, bookmaker groups, observation time); missing markets are unavailable, never filled from latest prices. Latest-data and research analysis keep the latest reference. Form, head-to-head and league positions stay latest data and are disclosed as supplementary in the frozen analysis. Record: §15.12; plan §10.7 |
| P8-CP3A4B | **CP3A-4 accepted; CP3A-4B (owner, 28 Nov 2026).** CP3A-4 accepted (`57d6bc9`, `8af420f`, `fb1873d`). ML-01 resolved: a rebuild of the Match Lab analysis can no longer restore an earlier Your View adjustment or save one to another match or context; a reset made during a rebuild is kept. Full local suite and CI run as the cumulative CP3A verification. Record: §15.13; plan §10.8 |
| P8-CP3A5 | **CP3A-4B accepted; CP3A-5 (owner, 28 Nov 2026).** CP3A-4B accepted (`1c68238`, docs `d06efac`) after independent review and verification of CI run #175 (2513 passed, 0 failed, 0 skipped), the accepted baseline. ML-01 closed as resolved. The unconfirmed cause of the second intermittent browser test is an accepted residual uncertainty, monitored in CP3A-5. CP3A-5: final integration and acceptance only (no new features), including the authorised one-line test warning fix; implemented with an integrated guest and signed-in acceptance test on real PostgreSQL and Supabase Auth, the legacy acceptance script routes and screenshots; two test-only CI failures (#177 F2 restore-refusal engine lifetime, #178 CP3A-1 navigation timing) corrected with owner approval; CI #179 green (2514 passed); the 390 px Your View box clipping deferred to CP3B; awaiting review. Record: §15.14; plan §10.9 |
| P8-CP3AR | **CP3A-5 accepted; CP3A closed; CP3A-R authorised (owner, 28 Nov 2026).** CP3A-1 to CP3A-5 formally accepted. Accepted baseline CI run #179 (`e3d77f9`; 2514 passed, 0 failed, 0 skipped, 0 warnings); #177 and #178 kept as failed history. CP3A-R: read-only reassessment of twelve simplification proposals. P8-FROZEN's rejection of dynamic pricing, dynamic buckets and submission-time snapshots is **reopened for investigation only** and remains the decision in force until the owner decides otherwise. Record: §15.15; findings `docs/architecture/phase8_cp3ar_reassessment.md` |
| P8-CP3AR1 | **CP3A-R owner decisions (owner, 28 Nov 2026; approved requirements, implementation not yet authorised).** Weekly Challenge: rolling Friday–Sunday participation; Friday–Sunday competitive universe (no Monday fixtures in future rounds); Friday 08:00 SAST opening (starting assumption); Saturday and Sunday entry subject to sufficient eligible fixtures and the final cutoff; 15-minute fixture buffer kept; latest available eligible market pricing; dynamic A3 buckets from margin-adjusted market probabilities; irrevocable final submission, one portfolio per participant per round, no withdrawal, replacement or resubmission; editable drafts; immutable submission-time analytical records including Your View estimates and adjustments; no individual operator refund or correction added for MVP; round-level invalidation, result corrections, finalisation and reopening kept. Goal Model 1.1 retained (`k_s` 12, `k_t` 96); 18/90 rejected; item 7 resolved. UX: remove Research only and the frozen/latest toggle for future rounds; automatic research or competitive experience; rename Portfolio Build tab to Home; two-card homepage (Monday–Thursday: Learn & Research; Friday–Sunday: Apply & Compete), side by side on desktop and stacked on small screens; Training Ground, My Challenge, Leaderboard available all week; European football research only. Option S not pursued. **This supersedes P8-FROZEN for future rounds once implemented; historical rounds keep their original terms.** Open: architecture (R or L), Sunday cutoff, research window, final wording. Record §15.16; refinement `docs/architecture/phase8_cp3ar1_refinement.md` |
| P8-CP3AR1C | **CP3A-R.1 decisions (owner, 28 Nov 2026).** Approved: D1 Architecture R (immutable price editions, built by the existing snapshot builder after each successful sweep; manual publication of edition 1); D6 fixed Sunday 14:00 SAST deadline; D7 rolling 7-day research window, no date picker. Supported subject to refinement §14: D2 automatic editions, D3 freshness (provider ≤ 24 h, observation ≤ 6 h from stored evidence), D4 3-hourly refresh through the whole entry window including overnight, D5 confirmation against one edition with a nine-selection review fingerprint, D8 round-keyed Your View with carry-forward rules and `submission_views`, D9 entry-level V3, D10 privacy until the final score set is published, D11 PSL per fixture, D12 dormant v4 plus immediate activation, D13 homepage matrix plus optional countdown, D14 legitimate test replacements only. Open: ±0.20 carry-forward threshold; countdown colours. Record §15.17 |
| P8-SCOPE | **MVP Weekly Challenge core scope: FROZEN (owner, 28 Nov 2026, on acceptance of CP3A-R.1; a product scope freeze, not an activation of the new methodology in any hosted database).** Your View item as revised by P8-YV (preservation of participant-defined absolute estimates); settlement allowance refined by P8-SC24 (24 h for rolling entry). Flexible Friday–Sunday participation; Friday–Sunday universe; scheduled Friday 08:00 SAST opening; Sunday 14:00 SAST deadline; 15-minute fixture cutoff; latest eligible market pricing; immutable price editions; dynamic A3 buckets; nine distinct selections 4-3-2; 100 virtual credits; editable drafts, irrevocable single final submission; immutable submission-time analytical records including Your View; privacy until settlement and results publication; rolling 7-day research window; two-card homepage; simplified navigation without toggles; Goal Model 1.1 unchanged; scoring, championships and rewards preserved. After the freeze, nonessential enhancements are deferred to the future enhancements register until real-participant feedback; defect, security and data-integrity changes remain permitted through the approval process |
| P8-CP3AR1-CLOSE | **CP3A-R.1 formally accepted and closed (owner, 28 Nov 2026; ChatGPT reviewed `d404b13` and refinement §14).** Approved: Architecture R and its pricing methodology; fixed Sunday 14:00 SAST deadline; rolling seven-day research window; every remaining CP3A-R.1 register decision (P8-CP3AR1C D2–D14) with the qualifications below. Implementation safeguards added to the checkpoint acceptance criteria (refinement §14.12): freshness is always decided by the underlying timestamps (one failed sweep is not assumed harmless; a successful build never extends the freshness of earlier observations); display precision may decide re-review but accepted values are stored at full storage precision and derived on the server from authoritative records; tests must show copied submission values match the authoritative edition (foreign keys alone are not enough); activation must precede creation of the relevant draft round, with the existing immediate, separately authorised migration (no future-dated framework). Record §15.18 |
| P8-YV | **Your View: preserve participant-defined absolute estimates (owner, 28 Nov 2026; supersedes the refinement §14.5 carry-forward table and the ±0.20 threshold).** For future rolling-entry rounds the participant's saved absolute estimated goals are preserved; deltas are never re-applied to a moving baseline; a saved estimate is not changed or invalidated because prices or compatible model estimates move; the latest model estimates are shown separately with a simple "baseline changed" notice; the participant may revise or reset (reset returns to the latest compatible baseline, unadjusted); market odds, probabilities and A3 buckets refresh independently; Your View probabilities come from the preserved estimates; genuine adjustments stay distinguishable from fallback; provenance kept (baseline at creation or last explicit revision, saved estimates, latest baseline at submission, resulting probabilities, source and methodology identity, adjusted or fallback); all relevant values frozen at confirmation. A change of model source, methodology version or availability never silently reinterprets a saved opinion; an exceptional incompatibility fails safe with an explanation. ML-01, fixture, participant and context isolation kept; historical rounds keep their identity rules. No event-history subsystem; no Personal Performance Analytics. Implemented in R3 (not R1) |
| P8-CD | **Countdown (owner, 28 Nov 2026).** Existing theme colours: upcoming blue #79A8FF, open teal #2DD4BF, closing soon amber #F2B84B; amber below two hours; simple browser-side minute updates. Final visual acceptance in R4; a desirable enhancement, not a release blocker. Not implemented in R1 **Superseded in part (28 Nov 2026, P8-R4AB-REFINE): amber whenever open; no two-hour colour change.** |
| P8-R1 | **R1 Rolling Challenge Lifecycle authorised (owner, 28 Nov 2026).** Version-aware lifecycle services against the existing single snapshot (edition 1): rules `rolling/v1`, SAST Friday–Sunday window, Friday 08:00 SAST scheduled (manual) publication, Sunday 14:00 SAST entry close, service-level 15-minute fixture cutoff, one irrevocable final submission (no replacement, withdrawal or resubmission), editable drafts, entry-level V3, provisional board private until results are published, historical compatibility. No schema migration (database-level rolling triggers in R2); no provider requests, protected database access or hosted activation. Implementation record §15.18 |
| P8-SC24 | **Settlement allowance 24 h for rolling-entry rounds (owner, 28 Nov 2026; explicit owner-approved refinement of the frozen scope P8-SCOPE, R1 review).** Settlement cutoff = later of the latest fixture kickoff and the entry close (Sunday 14:00 SAST), **plus 24 hours**; fixed once at publication (the existing set-once guard; editions never extend it). Held in the schedule's existing `settle_cutoff_hours` (24 for rolling entry; publication refuses a rolling schedule with any other value). The 24-hour correction window is unchanged, so the earliest finalisation is max(cutoff, last material change) + 24 h (for a Sunday 17:30 SAST last kickoff: Tuesday 17:30 SAST). Historical rounds keep latest kickoff + 48 h. Settlement, voiding, correction, reopening and finalisation mechanisms unchanged. Record §15.19 |
| P8-R1-ACCEPT | **R1 formally accepted and closed (owner, 28 Nov 2026; ChatGPT reviewed `24d7adb` and `ede294b`).** Accepted: version-aware rolling lifecycle, fixed Sunday 14:00 SAST close, fixture cutoff, irrevocable final submissions, entry-level V3, provisional privacy, historical compatibility, the V3-class settlement refinement, the 24-hour rolling settlement allowance (P8-SC24), malformed-schedule handling and the focused evidence. The authoritative submission timestamp remains an R2 obligation (refinement §14.12). **R2 Price Editions and Freshness authorised**, including the single consolidated migration (disposable databases only; no hosted execution or activation) and one intermediate full CI. Record §15.20 |
| P8-R2 | **R2 Price Editions and Freshness implemented (28 Nov 2026; awaiting review and acceptance).** Migration `app_0010` (editions, universe and edition guards, freshness evidence, actual-clock rolling submissions with database close, cutoff, current-edition and copied-value checks, `submission_views` for R3; safe downgrade). Atomic edition writer; consumers by edition 1 / current / own edition; 6 h observation and 24 h provider freshness from the oldest contributing timestamps at the actual time; pause and recovery; review fingerprint `review/v1`; competitive refresh of 19 slots with one edition step per closed sweep under the unchanged caps. Dormant in hosted environments. Your View end-to-end remains R3. Record §15.21 |
| P8-CI60 | **CI job timeout 40 → 60 min and pytest reporting `-v -rfEs --durations=25` (owner-approved, 28 Nov 2026).** Run #180 (`3d4dc9b`) was cancelled at 40 min with pytest at 97%. No test was removed, skipped or shortened. A report header records the CPU and the OpenBLAS kernel. Record §15.22.1 |
| P8-CPU (finding) | **CP2B.1 market-implied convergence depends on the CPU's OpenBLAS kernel (confirmed 28 Nov 2026; pre-existing, not R2).** The CI #180 failure `test_reconciles_with_the_accepted_cp1_fits` reproduces under every non-AVX-512 kernel: CP1 snapshot 53 becomes "not converged" (rejected). This fails safe and does not affect scoring. A correction is **proposed, awaiting owner approval** (gradient-based convergence, cross-CPU tolerances, both kernels tested). Record §15.22.1 |
| P8-MEMBER | **Freeze fixture membership, not fixture eligibility (owner, 28 Nov 2026).** Edition 1 of a rolling-entry round includes every scheduled upcoming domestic fixture in the window and scope, including those without qualifying prices. Later editions may make such fixtures available as coverage qualifies, and may make them unavailable again. No new fixtures after publication; all safeguards unchanged; no feasibility guarantee until the close. Implemented with `build_live_snapshot(include_unpriced=True)` for rolling rounds only (no migration). Record §15.22.5 |
| P8-FP-BASE | **Review fingerprint baseline identity completed to §14.4 (R2 closure, 28 Nov 2026).** `goal_model` (model version, estimated goals 2 dp, model probability), `market_implied` (fit version and input identity, fitted goals 2 dp, fitted probability) or `none`, using the existing `market_fit.frozen_fit`. Your View `view` slot in R3. Record §15.22.3 |
| P8-WEEK | **Fixed Monday–Sunday research window and unified fixture experience (owner, 28 Nov 2026; R4).** The window runs Monday 00:00 to Monday 00:00 SAST. Monday–Thursday is for research; the challenge opens Friday 08:00 (subject to publication) and closes Sunday 14:00. Research continues after the close; the window resets Monday; started fixtures are removed. No Monday snapshot. One upcoming list with automatic states (research, open, temporarily unavailable, submitted, closed, none) and the countdown retained; research-only fixtures (including European) clearly marked. Replaces the rolling seven-day research window. Record §15.22.6 |
| P8-YV-CONT | **Your View research-to-competition continuity (owner, 28 Nov 2026; R3).** Personal estimates saved during the week carry into the open challenge without being redone, under the absolute-estimate and provenance safeguards (P8-YV). Record §15.22.6 |
| P8-CRP | **Credit Recovery Probability tracker (owner, 28 Nov 2026; R4).** A compact circular indicator in the portfolio sidebar showing P(recover ≥ 100 credits), reusing the Portfolio Analyser calculation (market probabilities by default). It updates live, shows a neutral placeholder until the portfolio is valid, is labelled, and reconciles with the Analyser. It is a presentation enhancement only: no new model, risk classes or provider requests. Record §15.22.6 |
| P8-ALLOC | **Refinement allocation (proposed by the owner, 28 Nov 2026; confirmed appropriate).** R2: membership and eligibility. R3: Your View persistence, provenance and continuity. R4: Monday–Sunday window, unified list, states, countdown, tracker. R5: lifecycle, recovery, reconciliation and regression. Refinements add 9–14 h. Record §15.22.7 |
| P8-R2-ACCEPT | **R2 accepted and closed (owner, 28 Nov 2026)** at `4e3de12` (+ docs `7746e4f`): price editions, freshness, database integrity, fingerprint source identity, missed-slot recovery, Friday fixture membership. Limitation carried into R5: a fixture with **no Screener payload** is still left out of the snapshot; it needs a focused R5 verification and no builder redesign. Allocation P8-ALLOC confirmed. R3 starts only after the CP2B.1 correction is accepted. Record §15.23 |
| P8-CPU-FIX | **CP2B.1 convergence correction approved by the owner (28 Nov 2026); stopped before implementation for a decision.** Evidence: CP1 snapshot 55 ("not converged") is a proper minimum. Its projected gradient (1.9e-8) is the same size as snapshot 53's on non-AVX-512 kernels (1.4e-8), the independent optimiser agrees, and the Hessian is positive definite. So a gradient criterion cannot keep 55 rejected while accepting 53. Options: A (recommended: gradient ≤ 1e-6 plus positive-definite Hessian; counts 101/30/0 on all kernels; `FIT_VERSION` 1.1), B (no change), C (pin the kernel). **Awaiting owner decision.** Record §15.24 |
| P8-FIT-1.1 | **Market-implied fit version 1.1 implemented (owner-approved Option A, 28 Nov 2026; awaiting independent review and acceptance).** Converged = L-BFGS-B success, or an abnormal line-search stop at a proven strict interior minimum: exact replay of the prototype's multi-start, projected gradient ≤ 1e-6 (central differences, step 1e-6), Hessian positive definite with minimum eigenvalue ≥ 1e-6 (step 1e-4). Iteration limit, other stops, large gradient, non-finite evidence, non-positive-definite Hessian and boundary points are rejected; all other safeguards unchanged; no fixture exceptions. `FIT_VERSION` 1.1, with the rule and parameters in the methodology fingerprint (new cache, input and stamp identities). The earlier snapshot-55 requirement is withdrawn. Revised CP1 counts for this dataset only: 101 good / 30 approximate / 0 rejected on both AVX-512 and non-AVX-512 kernels (cross-CPU tolerance 1e-6). The ML-01 notice names the methodology change. Prototype and research evidence unchanged. Record §15.25 |
| P8-FIT-1.1-ACCEPT | **CP2B.1 Market-implied fit version 1.1 accepted and closed (owner, 28 Nov 2026)** at `7989977` and `6b44a4a`. CP1 reconciliation of 101 good / 30 approximate / 0 rejected accepted for the historical 131-snapshot dataset only. Focused verification sufficient; no further full CI. R3 authorised. Record §15.26 |
| P8-R3 | **R3 implemented (28 Nov 2026; accepted, P8-R3-ACCEPT).** Saved Your View = absolute estimated goals (stamp baseline + adjustments, identical to the Match Lab breakdown). Preserved, never rebased and with no threshold, across editions, prices, Goal Model or market-implied (1.1) baseline and methodology changes in research and rolling rounds. The latest baseline comes from the current edition and is shown separately. Revise = explicit save; reset = latest baseline unadjusted. Research view carried into the rolling round when no round row exists (origin recorded). `incompatible` only for invalid contexts; historical rounds keep their identity rule. Review fingerprint `view` slot (personal vs fallback) completes `review/v1`. `submission_views` written atomically at confirmation (original baseline, adjustment, time, origin, saved goals, latest baseline, personal or fallback probability), insert-only. No migration. Rolling-round interface in R4. Record §15.27 |
| P8-R3-ACCEPT | **R3 accepted and closed (owner, 28 Nov 2026)** at `44e91d5` and `0443b94`, after independent review of the refinements. The four review defects (zero effective adjustment kept as a personal view; unchanged inputs do not overwrite provenance; limits never alter saved absolute estimates; one consistent edition for review and confirmation) are satisfactorily addressed. Focused regression of 504 passed and 1 Supabase-dependent skip accepted; no further full CI at this stage. R4 plan requested before coding. Record §15.28 |
| P8-R4-PLAN | **R4 sequence approved (owner, 28 Nov 2026).** R4-A + R4-B (stop: visual acceptance), R4-C (stop: functional acceptance), R4-D (stop: final). 18–26 h. Decisions: the frozen/latest toggle is retired for rolling rounds (historical rounds stay frozen); one interface for v3 and v4 but each round's own rules (no retrospective rolling rules); the sidebar tracker always shows the market-based P(≥ 100 credits), equal to the Analyser's market figure and unaffected by its Your View switch. Clarifications: latest edition for competitive selections, latest research for research-only fixtures, research never restricted to the universe; a countdown at the opening time never implies publication (one refresh, actual state shown) and the backend enforces the close; unavailability never silently discards drafts or Your View; the research week is separate from the round lifecycle. Record §15.29 |
| P8-R4AB | **R4-A and R4-B implemented (28 Nov 2026; accepted P8-R4AB-ACCEPT).** One state resolver for every round (each round's own rules; rolling pause reasons from the latest edition), the fixed Monday–Sunday research week, Home with two cards and §8 actions, the client-side countdown with one refresh at zero, and one list (challenge fixtures, "Not currently eligible" universe fixtures for rolling rounds, "Research only" fixtures; started fixtures removed). Research only toggle, universe selector and date picker removed; tab renamed Home. No migration. Record §15.30 |
| P8-R4AB-REFINE | **R4-A/R4-B review refinements (owner, 28 Nov 2026).** Countdown: blue before opening, **amber whenever open** (supersedes P8-CD's two-hour colour change only), static outlined clock icon in the same colour; larger, bolder status sentence and countdown; larger card headings and Home introduction; compact, aligned cards; one permanent collapsed How to play beneath the cards in every state (removed from the card and the builder); "Research available throughout the week." with a distinct fixture count including the challenge's own fixtures; research-only cards show the research table's D9 and Mkt probabilities (no fitting, no provider request); Match Result outcomes on one row on phones. Demonstration-round action and awaiting-publication wording approved. A previous weekend's round never sets the new week's state. Record §15.31 **Countdown colour superseded by P8-R4AB-FINAL (amber in every state).** |
| P8-R4AB-FINAL | **R4-A/R4-B final presentation refinements (owner, 28 Nov 2026).** Introduction at full content width. Both Home cards informational only (no buttons or links): Learn & Research adds "Explore matches in the Match Lab and develop your skills in the Training Ground."; Apply & Compete keeps its status content. Natural heights; equal side by side. Every former destination verified reachable (list below Home, navigation tabs); the demonstration round, whose only Home route was the card, moves inside How to play (same action and conditions). **Countdown amber (#F2B84B) in every state, clock in the same colour; supersedes the blue scheduled-opening colour.** Record §15.32 |
| P8-R4AB-ACCEPT | **R4-A and R4-B accepted and closed (owner, 28 Nov 2026)** at `682529e` + `4bef6f4` after independent review; focused regression 655 passed, 1 skipped (real Supabase Auth). Removal of the additional redundant card links approved; homepage presentation final. R4-C authorised (approved R4 plan); R4-D and R5 not authorised. Record §15.33 |
| P8-R4C | **R4-C implemented (28 Nov 2026; accepted P8-R4C-ACCEPT).** Rolling rounds only: one cached latest edition for Home, list, builder, Match Lab and review (Home's count equals the builder's); open until the fixed Sunday close; drafts keep every selection across editions (changed prices, temporary unavailability and passed cutoffs listed; held selections saved, never confirmable; new unoffered picks refused); per-fixture cutoff labels and Closed matches; universe fixtures dropped by an edition shown as not currently eligible; no round codes, frozen wording or frozen/latest switch; saved absolute Your View kept (research carried); review shows the basis per position and sends the reviewed digests, a change in between names the affected matches; final submission (no withdraw). Historical rounds unchanged. No migration. Record §15.34 |
| P8-R4C-REFINE | **R4-C refinement (owner and independent review, 29 Nov 2026; accepted P8-R4C-ACCEPT).** Mobile fixture card: the cutoff wraps to its own line on phones. Research count also includes published fixtures a later edition no longer prices; competitive fixtures are always within the research week (the earlier 13/19 was synthetic). Weekly windows verified (research Monday-Monday, competition Friday-Monday, close Sunday 14:00, cutoff 15 min; the Sat-Tue window was the test helper's). Rolling view never falls back to historical behaviour on an edition change or failed read. Saved picks that return in another bucket no longer block saves (incremental repair). **Owner-approved amber branding (#F2B84B):** hero shield icon, tagline, navbar brand, active navigation item only. Accepted limitations recorded; Match Lab browser journey moved to R5. Record §15.35 |
| P8-R4C-ACCEPT | **R4-C accepted and closed (owner, 29 Nov 2026)** at `60aa87f` + `9fdf647` + `840da38` + `9dc5287`, with its documented limitations. **Amber branding (#F2B84B: shield, tagline, navbar brand, active navigation) is the product design baseline**; teal and blue functional accents unchanged. R4-D authorised: the tracker follows the existing Market / Diski 9 / Your View selector (Market by default), **superseding R4 decision 3** (always Market). R5 items carried forward (including the Match Lab browser journey). Record §15.36 |
| P8-R4D | **R4-D implemented (29 Nov 2026; accepted P8-R4D-ACCEPT).** Credit Recovery Probability tracker in the portfolio sidebar: compact circular gauge (teal on existing surfaces, recycle icon), P(100+ credits back) from the Portfolio Analyser's own evaluation for the selected basis (Market default; Diski 9; Your View); neutral "—" until a complete, valid portfolio and when Diski 9 is unavailable (Analyser rules); follows the latest rolling edition. Exactly reconciled with the Analyser and an independent 2^9 enumeration. No new engine, callback, dependency or migration. Record §15.37 |
| P8-R4D-ACCEPT | **R4-D accepted; R4 closed (owner, 29 Nov 2026)** at `bdb2887` + `dfa279d`, with its documented limitations. The teal Credit Recovery tracker is the product design baseline (no further cosmetic changes); it follows the Market / Diski 9 / Your View selector, Market by default. **R5 authorised:** integrated verification and consolidation (simulated week, Match Lab browser journey, universe and availability, integrated portfolio verification, unreachable frozen paths). No full CI until the focused results are reviewed. Record §15.38 |
| P8-R5 | **R5 implemented (29 Nov 2026; refined P8-R5-REFINE; accepted P8-R5-ACCEPT).** Integrated verification: simulated week (calendar on the real rules; lifecycle from research to finalisation on the real services, settlement reconciled independently) replacing CP3A-5 as the integrated check; Match Lab browser journey (absolute Your View carried from research, revision, editions, submission, phones and tablets). Corrections: a universe fixture no longer listed twice; the tracker is neutral for a rolling draft that cannot be submitted; **a fixture with no Screener payload at publication joins a rolling round's universe unpriced and is priced later (approved, P8-R5-PAYLOAD)**. Unreachable frozen Screener paths removed (`results_payload` challenge view and helpers). 100.0% fits the ring. No migration. Record §15.39 |
| P8-R5-PAYLOAD | **Approved (owner, 29 Nov 2026).** Known scheduled fixtures without a Screener payload are included in a rolling round's initial competitive universe (freeze membership, not prices or eligibility). They stay unselectable until the required data and qualifying offers are available. Competition scope, fixture window, freshness, market completeness, eligibility and kickoff safeguards are unchanged; fixtures outside the initial published universe stay excluded; historical rounds are unchanged. Record §15.40.1 |
| P8-R5-REFINE | **R5 review refinement (29 Nov 2026; accepted P8-R5-ACCEPT).** The Match Lab journey uses the approved window with the round's own kick-offs and names (the Monday kick-off came solely from the test helper and template data); research is saved before the round exists in the browser journey and the simulated week (timestamps asserted); the closed-selection tracker check is deterministic; no recovery estimate when rolling availability cannot be read; privacy evidence referenced (R1 tests, three entrants); documentation distinguishes calendar, compressed-time, chronological and browser verification. Record §15.40 |
| P8-R5-ACCEPT | **R5 accepted (owner, 29 Nov 2026)** at `e021446` + `d8de9c2`, documentation `ed0db72` + `ef02478`, with its documented limitations; missing-payload behaviour confirmed; amber branding and teal tracker remain the design baseline. **R1–R5 rolling competition redesign closed, subject to a successful integrated CI regression** (one full run authorised; existing configuration; nothing reduced, weakened or skipped). Next: CP3B after the regression is accepted. Record §15.41 |
| P8-CI182 | **CI run 182 (29 Nov 2026): 3 failed, 2,716 passed; corrections approved, applied and accepted (P8-CI182-ACCEPT).** No R5 regression. (1) Home's day ranges are derived from the approved window rule instead of naming weekdays in app code (wording unchanged; the weekday test is untouched). (2) CP3A-5 step 5 passes the locked round's code and its own match (R4-A/B test-update errors). (3) The test-user factory retries only anonymous-alias collisions, at most 5 times (intermittent since 6C.1). Focused: 779 passed, 1 skipped. R1–R5 integrated closure remains conditional on the next full CI run (not yet authorised). Record §15.42 |
| P8-CI182-ACCEPT | **CI run 182 corrections accepted (owner, 29 Nov 2026)** at `f44da58` + `8f3aef7`, including the CP3A-5 locked-round match correction. One full CI regression authorised (expected 2,723 tests; existing configuration). R1–R5 integrated closure remains conditional on it. Record §15.43 |
| P8-CI183 | **CI run 183 (29 Nov 2026): 1 failed, 2,722 passed; correction accepted (P8-CI183-ACCEPT).** All run 182 corrections, the four new tests, the ten R5 tests and the market-implied reconciliation passed; CP3A-5 steps 1–5 passed with real Supabase Auth. Step 6 found an empty research list on a Sunday: a calendar dependency in the test data (R4 research week), not a product defect. Correction (test only): one upcoming match is prepared just before the final journey, inside the current research week (waiting for Monday in the week's last five minutes); its analysis is calculated then; existing odds are untouched. Verified at seven representative times (10 tests). R1–R5 integrated closure remains conditional on the next full run (not yet authorised). Record §15.44 |
| P8-CI183-ACCEPT | **CP3A-5 calendar correction accepted (owner, 29 Nov 2026)** at `3e677d4` + `654ff94`, with its documented limitations. One full CI regression authorised (expected 2,733 passed, 0 failed, 0 skipped, 0 errors; existing configuration). The R1–R5 integrated gate closes only after review and acceptance of that run. Record §15.45 |
| P8-R1R5-CLOSE | **R1–R5 integrated regression gate and rolling competition redesign closed (owner, 29 Nov 2026).** CI run 184 (run ID 46244132708) on `f7daf8de2d05dac5d175f1fdfdbd227adfcecbd9`: **2,733 passed, 0 failed, 0 skipped, 0 errors** (39 min 48 s); all six CP3A-5 journeys with real Supabase Auth; the ten calendar tests; the ten R5 tests; earlier corrections; market-implied reconciliation under both maths backends; historical and rolling regression. **Engineering acceptance only:** hosted operational acceptance and production readiness are not established (schedule v4 activation migration, hosted deployment and scheduler, provider verification, hosted Screener refresh outstanding). Accepted limitations carried. CP3B planning authorised; implementation not. Record §15.46 |
| P8-CP3B | **CP3B approved as the planning baseline (owner, 29 Nov 2026).** Four checkpoints, each separately reviewed and accepted: CP3B-0 diversification research (9–13 h), CP3B-1 Training Ground (8–11 h), CP3B-2 Match Lab education (6–8 h), CP3B-3 integrated verification (3–4 h); total 26–36 h. Approved: fixed examples; one Training Ground page with expandable cards and anchors; progressive disclosure; seven topics in order (How Diski 9 works; Why diversify?; Understanding odds and probabilities; Combining predictions; Understanding credit recovery; Understanding Estimated Goals; From goals to match probabilities); a 0–5 scoreline matrix with explicit outside-the-grid probability reconciling to production totals; the 390 px Your View fix; the exclusions and deferrals. The illustrative 15% Challenger pick is valid under A3 (a high-risk underdog). Only CP3B-0 is authorised. Record §15.47 |
| P8-CP3B0 | **CP3B-0 diversification research implemented (29 Nov 2026; awaiting review and acceptance).** Research only; no production code, configuration or allocation changed. Portfolios A/B/C/B2/D plus savings benchmarks E/F (hypothetical 10% a year). Exact 512-state analysis, Gaussian-copula and estimation-error sensitivity, and a 50-week, 5,000-credit, 100,000-history Monte Carlo with common random numbers. Historical work is a feasibility memo only (not feasible). Findings: B pays and recovers far more often and swings far less than the nine-fold; splitting creates no positive expectation; the expected-return gap is a pricing effect; exposure scales magnitudes, not probabilities; both savings benchmarks exceed every prediction strategy's median year. Report `docs/research/portfolio_diversification.md`; script `tools/research/cp3b0/diversification.py`; 40 tests. Record §15.47 |
| P8-CP3B0-CONTENT | **CP3B-0 review refinements and Training Ground content decision (owner, 29 Nov 2026).** Six minor review points addressed through documentation, terminology and the Chart 2 annotation only (results unchanged): payout against full recovery (B at 5%: 21.81 weeks with some payout against 7.83 with full recovery, of 50); the dependence reversal conditional on the assumed structure and fixed independence-based odds; exact scaling before rounding against settlement-rounding boundary effects; peak-to-trough drawdown against cumulative loss relative to the start; the Chart 2 explanation of the collapsed bands. **Owner decision:** savings findings are communicated plainly, not downplayed: keeping or saving (hypothetical 10%) beat the median prediction year of every strategy. Five approved messages. Preferred CP3B-1 design: a simple median year-end comparison of all seven scenarios, with full distributions via progressive disclosure; charts retained. CP3B-1 not authorised. Record §15.48 |
| P8-CP3B0-EXT | **CP3B-0 extension: edge and savings combinations (owner-authorised, 29 Nov 2026; awaiting review).** Research only. Adds a hypothetical genuine +5% EV per selection (odds 1.05 / p) beside −5% and fair, and mixed strategies G (Diski 9 at 50 plus 50 saved) and H (Diski 9 at 10 plus 90 saved) at the hypothetical 10% rate, with prediction returns kept and not reinvested. Terms checked against production: EV formula identical; production edge is against the margin-adjusted market probability, not break-even. Findings: positive EV does not make losing years rare (+5%: B loses in 41.1% of years; A, highest EV, in 92.5%); H = B2 + 208.33 interest every year and finished ahead in 85% even at −5%, but below full saving except at +5%; B, G and H have identical chances of beating full saving; a 3-point overestimate turns a perceived +5% into a loss. Report §14; Chart 5; 50 tests. No production change. Record §15.49 |
| P8-CP3B0-ACCEPT | **CP3B-0 formally accepted and closed (owner, 29 Nov 2026)** at `cfaaaee`, `1d8e1dd` and `c2b5f30`, plus the closure documentation. Three final clarifications: the saving conclusion holds with fair odds or a pricing disadvantage, while under the hypothetical +5% EV the medians of B, G and H exceed keeping and weekly saving (by under 2 credits) but not the lump sum; the B/G/H identity is exact only under exact scaling (observed identical to the reported precision); analytical expected and simulated mean year-end balances are labelled consistently. All assumptions, limitations and conclusions carried. The quantitative research is complete. Record §15.50 |
| P8-CP3B-LEVELS | **Training Ground simplicity and three levels of educational material (owner, 29 Nov 2026).** Level 1, Training Ground: simple fundamentals only; include something only if it materially helps a typical football fan; simplicity over comprehensiveness. Level 2, a future YouTube channel: depth (Monte Carlo, alternative portfolios, EV scenarios, dependence, savings, opportunity cost); no creation authorised. Level 3, internal research: the full CP3B-0 evidence base, kept in full. Approved direction: diversification shown as A against B only, with payout separated from recovery; edge introduced intuitively, then EV, with production definitions unchanged; a concise responsible-decision message, with a savings comparison only if simple. CP3B-1 planning (read-only) authorised; implementation not. Record §15.50 |
| P8-CP3B1 | **CP3B-1 Training Ground implemented (29 Nov 2026; awaiting review and acceptance).** Approved: the revised topic order; edge and EV at the end of topic 7 (production definitions, 1.90 example); no numerical savings comparison (a short responsible-decision message only); the Portfolio Build methodology expander unchanged until CP3B-2; number and word limits as guidelines. One page at `/learn`: seven numbered chips, collapsed cards with one-line takeaways, direct-link anchors, CSS bars, amber key ideas, optional More detail. Worked numbers come from production code and reconcile with the accepted research. Home entry: the How to play expander only (Home cards stay link-free under P8-R4AB-FINAL). No Plotly, no new callbacks or data access. Record §15.51 |
| P8-CP3B1-REFINE | **CP3B-1 review refinements (owner, 29 Nov 2026; awaiting acceptance).** Topic 4: qualified takeaway (more frequent returns and smaller swings in the example, no guaranteed profit); bars in percentages from production (0.15% / 43.6% any payout; 0.15% / 15.7% full recovery); the assumptions stated; the nine example probabilities in More detail; B keeps a smaller nine-fold rather than giving it up; "would pay". Topic 5: partial recovery (98.28, −1.72), conceptual break-even (100) and positive return (207.85, +107.85); full recovery ≥ 100. Topic 7: EV as the expected average gain or loss per credit; pp explained; new key idea; the error effect is larger at higher odds. Topics 2 and 3: the three probabilities distinguished; independence qualified. Home cards stay informational (owner-accepted). Related suites: 172 passed. Record §15.52 |
| P8-CP3B1-ACCEPT | **CP3B-1 Training Ground formally accepted and closed (owner, 29 Nov 2026)** at `36fa2a8` and `7ea179f` after independent review (no material concerns). Validation: 9 focused and 172 related-suite tests passed; clean lint. Design, branding and content kept as accepted. CP3B-2 read-only planning authorised; implementation not. Record §15.53 |
| P8-CP3B2 | **CP3B-2 Match Lab education implemented (29 Nov 2026; awaiting review and acceptance).** Approved: the methodology expander kept with a link to Training Ground topics 6–7; the scoreline grid for independent-model matches only (market-implied unchanged); the grid shows the labelled Diski 9 model baseline only (no Your View grid, no callbacks); a fixed 0–5 grid with all other scores shown separately (never truncated or renormalised). Added: the grid and the market reconciliation (grid part + other-scores part = production `goal_model.markets`), Training Ground links, the EV wording aligned, and the 390 px Your View value-box fix. Independently validated (cell probabilities, classification, tail per outcome, totals). Also corrects a CP3B-1 CSS rule caught by `test_ui_polish`. Record §15.54 |
| P8-CP3B2-REFINE | **CP3B-2 review refinements (owner, 29 Nov 2026; awaiting acceptance).** The `test_ui_polish` methodology assertion now forbids any `max-width` on `.methodology` rules (its confirmed original intent, from `6a4acf8`) instead of every 860px rule app-wide; the Training Ground keeps 54rem. Corrected a reporting error: Your View at 3.00 against 0.51 is 86.59% / 9.64% / 3.77% (not 88.6%); no calculation changed. The test classification is now independent of `scoreline.OUTCOMES`. Added the rounding note beneath the market table, and the revised 0.0% sentence. Record §15.55 |
| P8-CP3B2-ACCEPT | **CP3B-2 Match Lab education formally accepted and closed (owner, 29 Nov 2026)** at `5f2279e` and `cc52565` after independent review. Validation: 24 focused tests and 46 combined affected-suite tests; clean lint. Limitations carried: the grid shows the model baseline only, no grid for market-implied matches, and the other-scores line covers higher scores. The broader related-suite regression is deferred to CP3B-3. CP3B-3 read-only planning authorised. Record §15.56 |
| P8-CP3B3-CAL | **CP3B-3 calendar correction, test-only (owner-authorised, 29 Nov 2026).** Root cause of the CI run 186 failures: the R4-AB and R4-C browser tests chose an absolute Sunday 14:00 SAST close, while `publish_rolling` built the round window around "now". The production rule (first close at or after the window start) therefore refused publication from Sunday 14:00 to Thursday evening SAST, and used a different close between Sunday 11:00 and 14:00. Correction in `tests/backend/` only: `weekend_close` follows the production rule; `round_window` keeps the window consistent with the close (no-op for relative closes); `publish_rolling` accepts `close_at` and asserts the intended deadline; `close_rule` converts to UTC. No production, window, deadline, CI, assertion or skip change. 4 deterministic calendar tests added. Expected CI count 2,820. CP3B-3 and CP3B remain open. Record §15.58 |
| P8-CP3B-ACCEPT | **CP3B formally accepted and closed (owner, 29 Nov 2026)** after independent review: CP3B-0 research, CP3B-1 Training Ground, CP3B-2 Match Lab education, CP3B-3 integrated verification, the calendar correction `c208990` and the CI evidence `0a191b7`. Full CI run 187 (46278231999) on `c208990`: 2,820 passed, 0 failed, 0 skipped, 0 errors, 40 min 21 s. Documented limitations accepted, including the R4-C minimum 10-minute allowance. Research, educational decisions and future enhancement records are retained. Next: read-only planning for page and navigation icons; implementation not authorised. Record §15.59 |
| P8-ICONS | **Page and navigation icons (owner-approved after CP3B closure, 29 Nov 2026; awaiting acceptance).** Home shield (existing), Match Lab tactics board, My Challenge goal and net, Training Ground cone, Leaderboard trophy (existing). Existing icon system, Lucide-style outlines; no new dependencies or external assets. Navigation icons are 16 px with a 6 px gap, muted when inactive and amber when active. Page-heading icons are 26 px amber beside white titles. Icons are decorative (`aria-hidden`). Home hero unchanged. **Owner decision during implementation:** navigation icons hidden at 481–1023 px (approved as 481–900), because signed-out navigation wrapped at 901–975 px in the running app; heading icons show at every width. Approved narrow amendment to the heading-consistency test, plus 3 new icon tests. Live check: 100 page states with navigation height identical to the baseline. No full CI (part of the CP4 regression). Record §15.60 |
| P8-ICONS-ACCEPT | **Page and navigation icons formally accepted and closed (owner, 29 Nov 2026)** after independent review of `2cff872`: five icons, amber heading icons, existing navigation colours, the 481–1023 px breakpoint, the test amendment, 203 focused tests, 100 browser page states and the limitations. Longest-username check (24 × "W") at 480 / 481 / 1023 / 1024 / 1280 px: navigation height identical to the pre-icon baseline. A 24-character wide username already wraps at 1023–1024 px without icons (pre-existing). Covered by the CP4 integrated regression. Record §15.61 |
| P8-CP2B2 | **CP2B.2 European research coverage implemented for review (owner-authorised, 29 Nov 2026; CP2B.2 open).** Champions League and Europa League are research only: a separate registry outside `COMPETITIONS`; main stage only by exact provider names (League Stage 1–8, Round of 32, Round of 16, Quarter-finals, Semi-finals, Final; qualifying, August Play-offs, unknown names and the Conference League excluded); UCL / UEL research-only rows in the existing unified list, counted in Learn & Research (no European card, no third card; supersedes §15.4's gold card, consistent with P8-WEEK and P8-R4AB-FINAL); the existing Match Lab States B and C, Your View only from a reliable market-implied starting point, no edge or EV, no frozen data; European finals stored as neutral venues (designation only); approved wording corrections. Weekly Challenge exclusion in three tested layers (domestic-only pool builder, schedule `eligible_competitions` at publication, draft and edition refusals), whatever the odds. Synthetic and recorded data only. Record §15.62 |
| P8-EURO-VIS | **Per-competition European research switch (owner, 29 Nov 2026).** `research_enabled` on each European registry entry, **both off** until the owner accepts a competition after the provider validation (a reviewed one-line change each); checked when building the research cache and when the research list and Match Lab load, so ingested or cached data alone never makes a competition visible, and each competition is independent. No interface, migration or flag service. Record §15.62 |
| P8-CP2B2-DEFECTS | **Two pre-existing defects corrected (owner-approved, 29 Nov 2026).** (1) Signed-in State C research match (no model, no reliable fit) failed to open (`KeyError`; domestic and European; on `8e6e0bc`): `lab_context.service_context` now returns no saved-view context without a starting point, so nothing is loaded or saved and Your View stays unavailable; regression tests failed before and pass after; State A/B unchanged. (2) 18 px horizontal overflow at 390 px in the State B comparison table (domestic and European; since CP2B.1): its row labels may wrap at ≤ 480 px; measured 18 → 0 px, wider screens unchanged; overflow assertion unchanged. Record §15.62 |
| P8-EURO-OPS | **Hosted European refresh deferred (owner, 29 Nov 2026)** to the Phase 6 resumption or Phase 10 operational checkpoint: the Appendix B cadence (about 116 requests in a European week, none otherwise). **Requires an active API-Football subscription** (current plan ends 14 Dec 2026, no auto-renewal). Must be part of hosted operational acceptance. Record §15.46 item 6, §15.62 |
| P8-EURO-D4 | **Amendment to P8-EURO by P9-D4 (CP9.7 Stage 2b, implemented 13 Dec 2026, awaiting owner acceptance).** Eligible European State B fixtures (UCL and UEL main stage) now receive the approved State B Your View value check in the Match Lab, exactly as domestic State B: when Your View changes the estimated goals, Your View fair odds, Your View Probability Difference (against the actual margin-adjusted market probability) and Your View Estimated EV (at consensus reference odds), with fit quality, the subjective-assessment note and the subtraction-only split; nothing for an unadjusted view. Still no independent model, no Model Edge or Model EV, latest data only, no frozen data, and never in portfolios, eligibility, points, leaderboards, badges, levels or payouts; competition switches, ingestion and API-Football usage unchanged. Record: phase9_cp97/cp97_stage2b_record.md |
| P8-CP2B2-CAL | **CP2B.2 follow-up (owner, 29 Nov 2026).** R4-A/B browser test failed every Sunday 20:00–24:00 SAST (its research match kicked off at now + 4 h, next week): test-only correction with the existing CP3A-5 `research_kickoff` / `add_research_fixture` helpers, 3/3 passed inside the window. The CP2B.2 browser test's last-five-minutes skip is replaced by the CP3A-5 wait. CP3A-5 signed-in journey: skipped locally (needs real Supabase Auth), runs in CI and CP4. Research has **no minimum fixture count** (international breaks: remaining matches stay available; Weekly Challenge safeguards separate; empty state kept). CP4 scenarios recorded: State C → B for one match; a European match across the Sunday → Monday boundary. Validation review points answered before any change. Record §15.63 |
| P8-CP2B2-VAL | **Calendar corrections accepted; validation refinements (owner, 29 Nov 2026).** Both test-only calendar corrections accepted (review of `4e45120`). Validation module: coverage by the 18 recorded matchday identities (exactly 18 or refused; missing, unexpected and changed kick-offs listed separately; unexpected fixtures never counted in coverage, fresh Match Result or State B); excluded-stage check only with the competition enabled in the disposable process (otherwise not run and failing); `challenge_eligible` kept as reliable fresh consensus (fresh, ≥ 3 groups), display-level (≥ 1 group) reported for information. Thresholds unchanged; switches off. 24 focused tests pass. Record §15.64 |
| P8-SUN-LATE | **Late Sunday domestic fixtures (read-only finding, 29 Nov 2026).** Already accommodated: window to Monday 00:00 SAST exclusive (Sunday 22:00 / 22:05 eligible); no Sunday 20:00 restriction exists; association by fixture identity; settlement cutoff = later of latest kick-off and close + 24 h (Sunday 22:00 → Monday 22:00), finalisation ≥ cutoff + 24 h correction window; unresolved matches stay pending to the cutoff; hourly results import while locked (hosted scheduler dependency). No change; no Monday 02:00 buffer. CP4 candidate: an explicit Sunday 22:05 kick-off check. Record §15.65 |
| P8-CP2B2-LIVE1 | **CP2B.2 early live validation (owner-authorised, 29 Nov 2026, 18:51 UTC; CP2B.2 open).** Refinements (§15.64) and late-Sunday findings (§15.65) accepted; no production change; no Monday 02:00 buffer. Requests: 6 counted (2 fixtures, 4 odds pages; hard maximum 12), 2 quota-free status checks; Pro plan to 14 Dec. Matchday 6: expected identities 18/18 both, none missing, unexpected or moved; reliable fresh Match Result 0/18 and State B 0/18 both (no matchday-6 odds published yet; `/odds` returned only matchday 5's last pre-match odds, which show ≥ 3 groups for all three markets on every fixture); excluded stages 0 visible of 90 / 80 examined; 0 in any Weekly Challenge pool. Real-data Match Lab State C correct; State B not demonstrable. Neither competition meets the market thresholds yet; switches stay off; 7 Dec fallback recommended, subject to separate approval. Record §15.66 |
| P8-CP4-SEQ | **Revised CP4 sequencing approved (owner, 29 Nov 2026).** Early validation findings accepted; switches off; CP2B.2 open until the 7 Dec validation; thresholds retained. CP4A (independent integration work, synthetic data; tests, evidence and docs only) → STOP → intermediate full CI (separate authorisation) → CP4B (7 Dec live validation, separate approval, hard maximum 12 counted requests; per-competition decision; any enablement, correction or test amendment separately approved) → CP4C (final integrated CI, closure, Phase 8 acceptance). No separate `tools/e2e_p7` journey (R5 week is the integrated journey). Loading time an observation, not a defect; hosted checks stay F3. Estimates: CP4A 7–10 h, CP4B 2–3 h (+2–4 with fixes), CP4C 3–5 h; CP4 12–18 h (≤ 22 h). Record §15.67 |
| P8-CP4A | **CP4A implemented (29 Nov 2026; awaiting review).** `tests/test_phase8_cp4a.py` (8): Sunday → Monday research-week boundary on the list, Home rows and count (removal at kick-off, even from a reused snapshot; no early incoming week; reset at Monday 00:00 SAST; European the same when enabled in-test, absent when off; excluded stage never listed); no minimum and empty state; State C → B for a domestic and a European match through the production odds writer, data service and state resolution; Sunday 22:05 kick-off (window, pool, cutoffs). Plus `tests/backend/test_backend_phase8_cp4a.py` (1): the late match through the real services (cutoff stored, lock, pending leg, settlement, finalisation after the correction window). Loading-time observation: production reuse < 1 s first visit, ~0.6 s later; the earlier ~7 s came from a harness with reuse disabled. Evidence map `docs/architecture/phase8_acceptance_evidence.md`. **Owner-approved corrections:** "Achievements" → "Rewards" in user-facing strings only; genuinely empty research week: "No upcoming fixtures are available for research this week. Please check back later." (filtered message kept, without the obsolete date-range advice); R5 calendar-dependent test corrected with the CP3A-5 `research_kickoff` helper (test only). Intermittent CP3A-1 browser timeout (one local full-run failure, passed alone): no change, watched in the intermediate CI. Record §15.67 |
| P8-CP4A-ACCEPT | **CP4A formally accepted (owner, 29 Nov 2026)** after independent review of `11f3369`: the 9 CP4A tests (8 root items, 1 PostgreSQL), the approved corrections ("Rewards" wording, empty research-week message, R5 calendar test), the loading-time observation and the evidence map. **Separate gates remain:** intermediate full CI (authorised; expected 2,861 = 2,820 run 187 + 3 icons + 29 CP2B.2 + 9 CP4A), the CP2B.2 live European gate (CP4B, 7 Dec, separate approval; switches off), and CP4C (final CI, closure, final Phase 8 acceptance). Record §15.68 |
| P8-CI188 | **Intermediate CI run 188 failed; test-only calendar corrections (owner-approved, 30 Nov 2026).** Run `46319005218` on `c8fa317`, Monday 00:40–01:25 SAST: 2,861 collected, 2,850 passed, 10 failed, 1 skipped (existing AVX-512 hardware skip; the AVX2 variant passed). All 9 CP4A tests, the CP3A-1 browser test, R5, icons, CP2B.2 safeguards, Rewards and empty-state checks passed. Failures: (A) synthetic round windows began a day before the first kick-off, i.e. the previous research week on Mondays, so Home correctly showed no current round (8 tests: 4 reproduced directly, 3 attributed by the same mechanism, the CP3A-5 signed-in journey inferred); (B) CP2B.2 European browser matches sorted onto page 2 on Mondays (2 tests, reproduced). Corrections: `svc_helpers.this_week` (window from Monday 00:00 SAST via `home.research_week`) in `publish_dev` / `publish_rolling`; `european_kickoffs` (`research_kickoff`, capped at 12 h; Europa League never past the week's end). Calendar audit: 3 deterministic sweep checks; no further issue. No production change. Next full CI expected 2,864. Record §15.69 |
| P8-CI188-ACCEPT | **CI run 188 corrections formally accepted (owner, 30 Nov 2026)** after independent review of `b1093ba`: both test-only corrections, the Europa League week-end boundary correction, the calendar reliability audit and the local verification. Evidence clarified: 6 failures reproduced directly, 3 attributed to cause A, 1 inferred (CP3A-5). One new intermediate full CI run authorised (unchanged workflow; expected 2,864; only the existing AVX-512 hardware skip acceptable). Record §15.70 |
| P8-CI189 | **CI run 189: 2,863 passed, 1 failed (owner, 30 Nov 2026).** Run 188's calendar failures fixed. One CP3A-5 signed-in journey failure, reproduced naturally 3/3 with the local real Supabase Auth v2.198.0 build on Monday's 4-page list. Cause: test weaknesses only (a Back to Home wait matching the Match Lab back link; a page search in `openLabFor` and `pickIn` that could not return to page 1; a persistence assertion hard-coding "Page 2 of 2"). Approved test-only corrections in `test_backend_phase8_cp3a5.py`: `homeReady`, one shared `findOnPages`, and the persistence assertion checking page 2 of N ≥ 2, the identical label and 3/9. Verified: 54/54 deterministic cases; 3/3 consecutive real-Auth journey runs; the file, research and calendar tests. Expected next CI 2,864; switches `False`; next CI needs separate authorisation. Record §15.71 |
| P8-CI189-ACCEPT | **CI run 189 corrections formally accepted (owner, 30 Nov 2026)** after independent review of `6d0559e`: the four Back to Home waits, the shared deterministic page search with synchronisation and missing-target termination, the revised page-persistence assertion (page 2 of N ≥ 2, identical label), the preserved 3/9 and other journey assertions, the local real-Auth verification and the documentation. One new intermediate full CI run authorised (unchanged workflow; 2,864 collected; acceptable: 2,864 passed, or 2,863 passed plus only the AVX-512 hardware skip with the AVX2 variant passing). Gate stays open until reviewed and accepted. Record §15.72 |
| P8-CI190-ACCEPT | **Intermediate CI gate CLOSED and ACCEPTED (owner, 30 Nov 2026).** CI run 190 (ID 46351129511, commit `9862884f53bdd4ab5cbe91fef006ddb7565fecf4`, code identical to `6d0559e`, workflow unchanged): 2,864 collected, 2,864 passed, 0 failed, 0 skipped, 0 errors (both the AVX-512 and AVX2 variants ran). All required areas passed, including real Supabase Auth and Chromium. Only non-blocking platform deprecation notices. Runs 188 (10 failed) and 189 (1 failed) are kept as failed historical evidence. Still open: CP4B (European live gate, 7 Dec) and CP4C (final CI and Phase 8 closure). Switches `False`. Record §15.73 |
| P8-CP5 | **Phase 8 CP5: Championship Milestones (owner, 1 Dec 2026).** Personal milestones derived from authoritative championship points. Fixed cumulative per-championship thresholds, inclusive, reset each championship; private; award nothing; never a measure of profitability or skill; official corrections may change them; Dev, Beta and Official isolation preserved. No new storage, jobs or dependencies; scoring, rankings, credits, rewards and achievements unchanged. Lucy remains a research assistant only and never competes. Sequence CP5.0–CP5.4, then intermediate full CI before the Phase 9 branch. Record §15.74 |
| P8-CP5-RES | **CP5.0 research accepted (owner, 1 Dec 2026).** Simulated, not observed, attainment under production scoring (`docs/research/championship_milestones.md`). Includes the reconciliation of 15.66% with about 29%, a conservative reference portfolio, pricing terminology, incomplete-championship treatment, and the five-participant finding recorded for Phase 6 F5 (a provisional 10–15 invited participants; no rule change). The research recommended 150 / 300 / 500 / 750, superseded by P8-CP5-MS. Record §15.74 |
| P8-CP5-MS | **Final Championship Milestones (owner, 1 Dec 2026):** I 150 Terrace Thinker, II 300 Stadium Strategist, III 500 Touchline Tactician (inclusive). History, all on 1 Dec 2026: the research recommended 150 / 300 / 500 / 750 with other names; the owner adopted three football-themed milestones at 200 / 400 / 600; then lowered them to 150 / 300 / 500, same names, for attainability by occasional and midway participants. Simulated reach at a 5% disadvantage (full participation): 87 / 60 / 31% at 10 entrants, 82 / 38 / 5% at 100. Below 150 the default display title is **Armchair Analyst** (muted; not a milestone or achievement). Versioned in code by the immutable `championships.start_date` (v1 from `date.min`), starting title included; future versions apply prospectively. Record §15.74 |
| P8-CP5-UI | **CP5.1 design accepted (owner, 1 Dec 2026).** A compact milestone strip in My Challenge → Current's championship card: existing award icon, numerals I–III, brand amber, a 0–500 track with markers at 150, 300 and 500, visually capped (points unaltered), markers distinguished by fill and check mark as well as colour, no component before a championship starts, the final milestone for completed championships, and the last-published behaviour under review. The milestone appears beside each championship in History. No Leaderboard, Home or Rewards display, colours, animations or navigation. Record §15.74; design `docs/architecture/phase8_cp5_design.md` |
| P8-CP5-LB | **No cumulative leaderboard (owner, 1 Dec 2026).** The ten-round championship is the premier longer-term competition, a fresh start each time. Retained: weekly and championship leaderboards, previous championship standings, personal lifetime statistics, History's "All championships" view, and lifetime Rewards and Achievements. No overall cumulative competitive leaderboard is required for the MVP. The app already has none, so nothing is removed. "How points work" gains: "Championship milestones are personal achievements shown in My Challenge. They do not award additional points or affect rankings." Record §15.74 |
| P8-CP5-LB-FINAL | **Leaderboard: final MVP decision (owner, 1 Dec 2026).** After inspecting screenshots of the real Leaderboard page (§15.78), the existing implementation is accepted **without modification**. Retained: the Weekly Leaderboard, the current and historical Championship Leaderboards, personal lifetime statistics and the "All championships" filter in My Challenge → History, historical championship standings, Championship Milestones, and Rewards and Achievements. **No overall, cumulative, all-time or cross-championship competitive leaderboard** will be introduced: each championship is a fresh competitive opportunity, like a new football season. **Nothing was removed:** an overall competitive leaderboard never existed in the app or its services. No production or UI change. Record §15.78 |
| P8-CP5-CLOSED | **CP5 Championship Milestones formally closed (owner, 1 Dec 2026).** Accepted consolidated CI 193 (ID 46629712079, tested commit `43ad88689941d6db7d6059f6687e4409c3836bf3`): 2,966 collected, 2,966 passed, 0 failed, 0 skipped, 0 errors (47 min 25 s). CI 191 and CI 192 are kept as historical evidence. Final structure: 0–149 Armchair Analyst (default title), 150–299 Terrace Thinker (I), 300–499 Stadium Strategist (II), 500+ Touchline Tactician (III). Rules unchanged: published standings, corrections recalculated, prospective versioning by `start_date`, private, no points or prizes. Leaderboard per P8-CP5-LB-FINAL. Calendar: with no published round, Home shows Upcoming until Friday publication (also after 08:00 while pending), No challenge from Saturday 00:00 SAST, and a new week from Tuesday 00:00 UTC. Remaining Phase 8 gates: CP4B (7 Dec) and CP4C. Record §15.81 |
| P8-CP6 | **CP6.0 Achievement Notifications and Celebrations accepted (owner, 1 Dec 2026).** One consolidated private celebration for A (positive championship points), B (new badges), C (promotion to Semi-Pro or Pro) and D (milestones I–III; never Armchair Analyst). Existing achievement calculations reused; one acknowledgement table `app.celebration_acks` (`app_0011`); CSS-only confetti; no ledger, inbox, push, email, jobs, polling or new dependency. Decisions: no re-celebration of a regained level or milestone; latest round in full, earlier ones summarised; one confetti per card; floating desktop card and mobile bottom panel, never obstructing critical workflows; silent baseline for existing accounts (accepted limitation); `app_0011` approved with refinements A–F. No competition rule changes. Record §15.82 |
| P8-CP6-UI | **Final celebration card design (owner, 1 Dec 2026; implemented in CP6.2).** A bold celebratory header with compact supporting information: large centred gold star, large bold gold "Congratulations!", centred subheading and round caption; three compact centred metrics; concise earlier-round summary; new badge types once each as compact coloured chips (no quantities); one card for several types with one confetti; "View in My Challenge" and "Dismiss"; reduced motion, polite announcement, keyboard dismissal, adequate touch targets, no sound. Supersedes the CP6.0 visual proposal. Record §15.82 |
| P8-CP6.1 | **CP6.1 backend implemented (1 Dec 2026; awaiting review and owner acceptance).** `app_0011` (merge-only: no DELETE for the runtime role; `ON DELETE CASCADE` with the account; pending baseline rows for existing accounts) and `services/celebrations.py`. Badges acknowledged per (round, badge) using the existing per-round badge results, so a genuinely new badge after a retraction is celebrated and a restored one is not (refinement C). Under-review rounds and championships are held, including aggregates. Acknowledgement records only what was presented and is still valid, merged by union and maximum under a row lock. Record §15.83 |
| P8-CP6.1-R | **CP6.1 review findings resolved (1 Dec 2026; awaiting acceptance).** (1) Presentation tokens are signed with the existing keyed HMAC (`auth.crypto.derive`, application secret) over participant, stream and the exact presented achievements; edited, foreign or unsigned tokens are refused, so an achievement that arrived after presentation cannot be acknowledged. No new table or token store. (2) Badge and level eligibility is Phase 7's, independent of championship assignment and points; only the points section needs positive counted points (report wording corrected, tests added). (3) Existing table privileges unchanged; the table is in the whole-database `pg_dump` backup; regression total corrected to 265 collected. Record §15.84 |
| P8-CP6.1-ACCEPTED | **CP6.1 formally accepted (owner, 1 Dec 2026)** after independent review of `67c8818`: signed presentation tokens, binding and revalidation, per-round badge acknowledgement, monotonic and concurrent acknowledgement, migration, privilege, backup and recovery evidence, corrected badge eligibility. No further CP6.1 refinement. Record §15.85 |
| P8-CP6.2 | **CP6.2 celebration card implemented (1 Dec 2026; awaiting owner visual acceptance).** One consolidated card per page session from the accepted service: bold gold star and "Congratulations!", compact metrics (Credits returned, Weekly rank, Points earned), earlier-round summary, badge chips once each without quantities, level emblem, milestones; one CSS confetti animation (30 pieces, 1.5 s; none under reduced motion). Home outside Portfolio Build first; My Challenge, Leaderboard, Training Ground as fallback; never Portfolio Build, review, confirmation or the Match Lab. Dismiss, ×, Escape and View in My Challenge acknowledge the signed token; failures are reported honestly. Decisions for review: Match Lab excluded; Home during an open challenge is Portfolio Build; stream as the Current championship card. Record §15.86 |
| P8-CP6.2-VIS | **CP6.2 visual design approved; one milestone displayed (owner, 1 Dec 2026).** Star, heading, compact information, chips, placement, buttons and consolidation approved; the six §15.86 decisions accepted. The card now shows a single milestone: the highest newly reached, the most recent championship on equal levels (authoritative ordinal order); the announcement follows. Presentation only: the signed token still acknowledges every pending milestone. CP6.3 adds a real browser check of suppression during an open Portfolio Build workflow. Record §15.87 |
| P8-CP6.2-ACCEPTED | **CP6.2 formally accepted (owner, 1 Dec 2026)** after independent review of `e549a99`: the visual design is final (single milestone, consistent announcements, all pending milestones acknowledged, layouts and all approved decisions). Record §15.88 |
| P8-CP6.3 | **CP6.3 final verification (1 Dec 2026; awaiting owner acceptance).** Real browser check of an open Portfolio Build (build, review, confirmation): no card, nothing acknowledged, the card then appears on the fallback page; a card already open is hidden on Portfolio Build and shown again. Integrated CP6 coverage reconciled; remaining limitations are accepted MVP limitations. Expected full suite 3,054 (CI 193's 2,966 + 88 CP6 tests). Record §15.89 |
| P8-CP6-CLOSED | **CP6 Achievement Notifications and Celebrations formally closed (owner, 2 Dec 2026).** CP6.3 accepted after independent review of `d62bece` and the CI 194 logs. New accepted full-CI baseline: CI 194 (ID 46710574790, tested commit `d62bece3844c7b4bb75a65c02aba7842db9dd755`): 3,054 collected, 3,054 passed, 0 failed, 0 skipped, 0 errors. All CP6 decisions and accepted MVP limitations preserved. Record §15.90 |
| P8-CP7-PROPOSED | **Next proposed priority: CP7 Computer Opponents and Strategy Benchmarking (proposed, not approved; owner, 2 Dec 2026).** About 20 permanent computer participants with genuine eligible portfolios through the existing infrastructure, identified on a shared Leaderboard; participation operator-configurable, no reduction as humans grow (amended 2 Dec 2026, P8-CP7.0); possible post-close portfolio visibility (humans subject to privacy and consent); no LLM calls; Lucy never a participant. Qualification, minimum participants, points, rewards, privacy, historical integrity, strategies, consistency and effort to be settled in CP7.0. Sequence: CP7, then Phase 9; CP4B (7 Dec) separate; CP4C final and incorporating approved CP7 work. Record §15.90 |
| P8-CP7-DECISIONS | **CP7 product decisions approved (owner, 2 Dec 2026).** 20 permanent computer opponents (Conservatives, Analysts, Risk Takers, Market Specialists, Unpredictables; approved names); identities separate from strategy configuration; shared Weekly and Championship leaderboards with clear identification; opponents count towards the five-entry minimum; bot-only rounds and championships allowed; opponents may win; same scoring, badges, levels, milestones and A3 rules; genuine portfolios settled on real results; one common entry point; immutable portfolios; never bypass validation; never counted for F5 human acceptance; stream isolation; portfolios hidden until entries close; opponents always visible after close; human sharing opt-in, off by default, revocable including history; no LLM or AI cost; no avatars, profile pages, dashboards, self-learning, retirement or automatic thresholds; Lucy never competes. Participation: simplicity first (B preferred, A acceptable, C only if negligible); no reduction as human participation grows. Record §15.91 |
| P8-CP7.0 | **CP7.0 research and design delivered (2 Dec 2026; awaiting review and owner acceptance).** One shared weighted-random engine (`opponents-v1`), production-valid by construction (10,000 of 10,000; 0 `selection_blocks` mismatches; no identical portfolios; overlap 0.019); results only from selections and simulated outcomes (no historical odds exist). Recommended: `computer` identities on the F1 pattern, ordinary entry services, one reconciler step and CLI, T = max(publication + 60 min, Fri 10:00 SAST) with a 24 h catch-up; participation option B by configuration with a championship-boundary rule (no schema, no UI; C deferred); CP7.2 migration `profiles.portfolio_sharing`; server-side portfolio service, signed-in viewers, from published results. Estimate about 31–38 h. Design `docs/architecture/phase8_cp7_design.md`; record §15.91 |
| P8-CP7.0-REFINED | **CP7.0 owner decisions and refined design (2 Dec 2026; awaiting independent review and formal acceptance).** Signed-in portfolio access; visibility immediately after the entire round closes (also during play, after results and in history); human sharing opt-in, off by default, checked at read time and revocable. Beta now, Official only with its activation (code-gated), Development in development environments. Submission T = max(Friday 10:00 SAST on the window-start date, publication + 60 min); catch-up until min(T + 24 h, entry close); no attempt if T ≥ close; skip and report. **Option A:** all 20 always active, with no toggle or membership logic (supersedes option B and the boundary rule; collective and individual controls are future enhancements only). "Computer" chip with a robot icon; opponents may hold any points position; `opponents-v1` accepted subject to verification; South African names with stable keys `opp01`–`opp20` (strategies unchanged). Retries: an unchanged pool fingerprint reproduces the same portfolio, a stale snapshot legitimately regenerates, and there is no re-roll. Missing model uses neutral constants, never market values. No CP7.1 schema change; CP7.2 adds `app_0012`. **Open:** "Rusk & Research", "Pap & Points" and "Sho't Left Sindi" fail the username rule; recommended registry display names (design §3.2). Estimate about 35–44 h. Design: `docs/architecture/phase8_cp7_design.md`; record §15.92. |
| P8-CP7.0-FINAL | **CP7.0 final design clarifications (2 Dec 2026; awaiting independent review and formal acceptance).** **Names: option 1 approved:** stored "Rusk and Research", "Pap and Points" and "Shot Left Sindi", displayed "Rusk & Research", "Pap & Points" and "Sho't Left Sindi" via the registry and `leaderboard_names`; both skeletons reserved; human conflicts reported, never modified; no username migration. **`opponents-v1` accepted** (missing-model neutral rule retained). Simulated recovery: about 28–43% under market truth, about 24–38% under model truth (not observed). **A:** portfolios visible only when database now ≥ the set-once deadline (draft and postponed excluded); the deadline is immutable and enforced by a submission trigger, reopening is settlement-only, so there is no copying path and no new state. **B:** F = SHA-256(`snapshot_id`, existing `RoundSnapshot.fingerprint`, open fixtures, version); canonical candidate order; one PCG64 `random()` per slot; identical inputs give the identical portfolio; regeneration only for unconfirmed opponents. **C:** write-ahead `computer_entry.intent` and `computer_entry.outcome` audit records in separate committed transactions via `record_audit`; no attempt table. Checkpoints CP7.1–CP7.3 retained; CP7.3 keeps the full-CI gate. Estimate about 35–44 h. Design `phase8_cp7_design.md`; record §15.93. |
| P8-CP7.0-ACCEPTED | **CP7.0 formally accepted and closed (owner, 2 Dec 2026).** ChatGPT reviewed `57b4056..584994d` (four documented files only). The final design, research evidence, `opponents-v1` and all product decisions are accepted; no further research, calibration or design checkpoint is needed. The accepted design is `phase8_cp7_design.md` at `584994d`. **CP7.1 authorised** (the backend: identities and registry, shared engine, automated entry, timing and retries with audit, lifecycle verification), with no migration and without CP7.2 or CP7.3 and full CI. Record §15.94. |
| P8-CP7.1 | **CP7.1 computer opponents backend implemented (2 Dec 2026; awaiting independent review and owner acceptance).** Registry `opp01`–`opp20` (approved names, personalities and strategies; stored usernames "Rusk and Research", "Pap and Points", "Shot Left Sindi"); 22 reserved skeletons; idempotent audited provisioning with human name conflicts reported, never modified; `computer` identity only (no sign-in); `computer_principal` refuses humans. One pure engine (`opponents-v1`, production `selection_blocks`, canonical order, PCG64, neutral missing-model values, typed infeasible result; about 1.1 s per 20-opponent pass). Entries only through draft, review and `confirm_entry` (`replace=False`, key `cpu:<round>:<key>`). Window T/E; reconciler step `computer_entries`; CLI `diski9 opponents ensure|enter|status`. Official code-gated. Pool fingerprint = edition plus existing snapshot fingerprint plus actual eligible set (cutoffs and freshness); reproduction on an unchanged pool, regeneration only when it changes, unexpected/infeasible held. Committed intent and separate outcome audit records correlated by attempt id; failures surface as `retryable_failure` job runs. F5 counts exclude computer identities. No migration or dependency. Research mapping corrected (`the_wall`). Record §15.95. |
| P8-CP7.1-REVIEW | **CP7.1 review refinements (2 Dec 2026; awaiting formal acceptance).** (1) The computer catch-up deadline is now re-checked with the database clock before each opponent and immediately before each confirmation; a delayed runner no longer submits after E while human entries stay open (boundary tests fail on `8039094`, pass now). (2) F5: no F5 reporting exists; `participation_counts` and `human_entry_user_ids` are available but unused; the mandatory human-only F5 requirement (at least five valid human entries) is recorded in `phase6c6_implementation.md` §13.16, with an F4 interaction flagged for the owner. (3) Lifecycle standings scoped to the championship equal exactly the users with ranked results; the achievements check is made robust to the refund target. (4) CP7.3 outstanding: real operator CLI auth and execution, integrated scheduler tick, real Supabase Auth regression, full CI, combined computer and human lifecycle. Record §15.96. |
| P8-CP7.1-ACCEPTED | **CP7.1 formally accepted and closed (owner, 2 Dec 2026).** ChatGPT inspected `c380869` (catch-up window safeguards, F5 documentation, lifecycle tests). The residual interval between the computer window check and the confirmation transaction is accepted as an MVP operational limitation (the entry deadline stays enforced in the confirmation transaction). `8039094` and `c380869` preserved; CP7.3 integrated verification retained. F4 deferred to Phase 6 (preference: supervised practice without starting the genuine Beta championship); F5 human entries must be genuine invited Beta participants. **CP7.2 authorised in full** (work packages A–G; `app_0012` consent migration only; no full CI). |
| P8-CP7.2 | **CP7.2 implemented (2 Dec 2026; awaiting independent review, visual review and owner acceptance).** Computer label (robot icon) and approved names from the server-side identity; separate human and computer counts on Weekly and Championship boards; `services/portfolios.py` authorises every request (signed-in active viewer, immutable deadline on the database clock, draft and postponed excluded, eligibility and consent read per request, suspended and deleted never shown, keyed round-scoped references, stream and Development isolation, results only from the published score set); `app_0012` consent (off by default, audited, revocable, hides history); unranked alphabetical Confirmed portfolios list after the deadline; read-only portfolio card with strategy, personality and the fixed statement; links on published boards. No other schema change; no full CI (CP7.3). |
| P8-CP7.2-REVIEW | **CP7.2 review refinements (2 Dec 2026; awaiting formal acceptance).** Counts "23 entries · 3 humans · 20 computers" and "23 ranked participants · 3 humans · 20 computers" (plurals; humans never called "participants"); mobile Confirmed portfolios behind a collapsed "Show N confirmed portfolios" expander (desktop three columns kept); a selected portfolio is scrolled into view after an explicit selection only (reduced motion respected; replaced, never added); refund wording neutral unless the published verdicts show all nine void (verified: `void_refunded` arises only from D-33 today); declared-void rounds no longer described as unpublished; "Sho't Left Sindi" kept; future strategy versions must preserve historical attribution (recorded, not implemented); revocation refuses every later request, an already rendered card may stay until refreshed (MVP limitation). No schema, settlement or scoring change. |
| P8-CP7.2-VISUAL | **CP7.2 final visual consistency (2 Dec 2026; awaiting formal acceptance).** Gold now marks only the name whose portfolio is displayed (it moves with each selection; a round change clears it; hover no longer turns gold). "You" is a compact teal badge after the name, like the Computer label, on Weekly, Championship, the Confirmed portfolios list (desktop and mobile) and podium cards. The mobile expander reads "Show N confirmed portfolios" or "Hide confirmed portfolios" (native details state, CSS only). Published void-round PostgreSQL scenario added to the CP7.3 verification. |
| P8-CP7.2-ACCEPTED | **CP7.2 formally accepted and closed (owner, 2 Dec 2026).** ChatGPT reviewed `247c987` and its screenshots; all visual refinements accepted; `4cbe1e0`, `f8714c1` and `247c987` preserved. Accepted MVP limitations: no separate close button for a displayed portfolio; a portfolio already rendered stays visible until refreshed or replaced after consent revocation; the published void-round PostgreSQL verification moves to CP7.3. **CP7.3 authorised in full** (integrated verification and one complete CI run; no new features, migrations or dependencies). |
| P8-CP7.2-FINAL | **Final CP7.2 visual refinement accepted (owner, 2 Dec 2026).** `bd2cbda`: person icon in the teal YOU badge after the signed-in participant's name (Weekly, Championship, podium, both Confirmed portfolios lists). Closure `e20b35e` preserved. CP7.3 resumes. |
| P8-CP7.3 | **CP7.3 integrated verification (2 Dec 2026; awaiting full CI, independent review and formal CP7.3 and CP7 acceptance).** Existing CP7.1 and CP7.2 evidence reused; new `test_backend_cp7_integration.py`: real operator CLI authentication and execution, `jobs tick` computer_entries step, computer-only championship (competitive with zero humans: F5 human evidence stays zero), mixed round with an identical late-joining human (shared position, equal points), published void round, Dash callback authorisation. Fix: manual `opponents enter` attempts now record the operator (`requested_by`); CLI status wording "humans, computers". No migration, dependency or feature. |
| P8-CP7-CLOSED | **CP7.3 formally accepted; CP7 closed in its entirety (owner, 2 Dec 2026).** CI 196, its raw logs and the commits independently reviewed. **Accepted full-CI baseline: CI 196** (`46841124933`, commit `171bb38`): 3,218 of 3,218 passed, 0 failed, 0 skipped, 0 errors (supersedes CI 194). Preserved: CI 195 (cancelled at the 60-minute limit, no failures) and the owner-approved 75-minute CI limit. All CP7 acceptance criteria satisfied; no mandatory CP7 engineering work remains. Deferred: historical strategy attribution for future strategy versions, optional participation controls, F5 human reporting and the F4 decision (Phase 6). Remaining Phase 8: CP4B and CP4C (separately authorised). |
| P8-CP4B-EARLY | **Accelerated CP4B European validation (owner-authorised, 4 Dec 2026, 23:10 UTC; evidence preserved).** Accepted CP2B.2 procedure and thresholds unchanged (`research/european_validation.py`): 6 counted API-Football requests of a hard maximum of 12 (fixtures 2, odds 4 pages), retries 0, no status calls; transactionally consistent disposable store; source stores unchanged. Matchday 6, both competitions: coverage 18/18, reliable fresh Match Result 18/18, State B 18/18 (Champions League 13 good + 5 approximate; Europa League 15 + 3), all three markets fresh on every fixture, 8-9 independent groups, 0 excluded stages visible (90 / 80 examined), 0 in any Weekly Challenge pool: **both pass**. Provider record times 4 Dec 03:06-03:08 UTC. Switches remain off pending separate enablement approval (CP4C), which also needs the approved amendment of `test_phase8_cp2b2.py`'s switches-off assertion. | CP4B early |
| P8-CP4R-DESIGN | **Baseline availability and freshness design accepted (owner, 5 Dec 2026).** Separate concepts: baseline availability (State A / B / C), baseline freshness (fresh / historical), market-fit quality (good / approximate / rejected) and current market eligibility (fresh and eligible only; the only basis for anything actionable). State A: the independent Goal Model, unchanged. State B: a reliable market-implied fit, **fresh** (today's consensus) or **historical** (the most recent qualifying pre-kickoff snapshot). State C: neither a valid statistical nor a reliable market-implied baseline. Time alone never removes a reliable State B. Unchanged: the dual 24-hour freshness rules, fit quality, independent bookmaker groups, Weekly Challenge eligibility, competition stages, the CP4B gates (fresh-only `live_fit`). Decisions: (1) stamp continuity across freshness-only changes (fixture, fit version, input identity, live/frozen context); (2) on-demand reconstruction, no migration; (3) the existing conservative historical provider-time rule (no fixture-level substitution); (4) no extra maximum historical age (genuine pre-kickoff provenance only); (5) Lucy historical methodology later under CP9.5-D; (6) fit-specific price provenance in the Match Lab, latest reference prices kept separately; (7) European enablement after CP4R acceptance, under CP4C; (8) a controlled test clock for deterministic historical browser replay only; (9) revised live evaluation (State A, fresh B, historical B, genuine C); (10) sequence CP4R -> CP4C -> branch integration -> CP9.5-D. | CP4R |
| P8-CP4R | **CP4R implemented (5 Dec 2026; awaiting owner review).** `screener/market_baseline.py`: `resolve` prefers the unchanged fresh `live_fit`; otherwise reconstructs, newest first over the fixture's own pre-kickoff retrievals (at most `LIMIT` = 500), the point-in-time consensus of **all** markets at one retrieval (`fixture_consensus`) and applies the **same** R-3 rule and fit as a live fit at that time; the first reliable fit is the historical State B (live context: unchanged input identity and stamp). Unavailable reasons distinguished: `no_odds`, `no_reliable_fit` (with the latest specific reason), `history_uncertain`, `search_limit` (not proof of absence), `fixture_started`; invalid data still raises. Match Lab: 'Historical' tag and note (seen by Diski 9, age, 'Current prices may differ.'), 'Prices behind this estimate' (fit-specific consensus odds, groups, both timestamps) separate from the latest reference prices; bookmaker card 'seen by Diski 9' / provider update with the provider-time caveat. Screener, ranking, value cells, challenge consensus, frozen fits, `live_fit` and `european_validation` unchanged; `with_live_starting_point` (fresh-only) kept for callers not yet adopting CP4R (Phase 9 research). Approved test amendment: `test_state_c_with_the_production_reasons` no longer lists the 40-hour-old fixture as State C; it is covered as historical State B. Record: `docs/architecture/phase8_cp4r_baseline_freshness.md`. | CP4R |
| P8-CP4R-REPRO | **Historical reconstruction: what the stored history establishes (5 Dec 2026).** No look-ahead (nothing recorded after a snapshot enters it; tested). Exact at a retrieval that was the latest observation of every quote in it, in particular the most recent retrieval. Conservative, and possibly unconfirmable, at an older retrieval for an episode that stayed unchanged afterwards while its provider time moved (only first and last provider times are kept; the accepted rule judges by the first). Such a snapshot is never treated as qualifying: when re-evaluation with the most favourable provider time the history allows would have produced a reliable fit, the result is `history_uncertain` (State C, explained) or, when an older snapshot qualifies exactly, that older fit with `newer_uncertain` flagged. Measured: 0 uncertain outcomes across 143 real fixtures with odds (CP4B store, three evaluation times). | CP4R |
| P9-CP95D-CARRY | **CP9.5-D carry-forward requirements (owner, 5 Dec 2026; not implemented).** Lucy distinguishes the historical market snapshot from the current, unknown market; does not assume information published or confirmed after the observation window was unanticipated; distinguishes genuinely new developments, later confirmation of anticipated developments and newly published information about an older event; keeps evidence timing, source quality, double-counting safeguards and uncertainty about market incorporation; makes no unsupported claims about current market reactions; preserves the original observation window and distinguishes baseline age from evidence freshness. Fresh and historical contexts are not reuse-equivalent where methodology or relevant observation context differs; assess whether `age_hours_at_request` is volatile metadata to exclude from reuse equivalence without excluding material freshness or provenance changes. Historical seals and revision chains preserved; research market isolation and trusted post-seal comparison retained. INTEGRITY-REVIEW-1 to be resolved explicitly before CP9.7. | CP9.5-D |
| P9-CP95C2-REVISED | **Revised CP9.5-C2 live evaluation structure (owner, 5 Dec 2026).** Part 1: 5 State A investigations + 4 fact-checks. Part 2: 2 fresh State B + 2 historical State B + 4 fact-checks. Part 3: 3 genuine State C investigations. Fresh State B evaluation must be scheduled against the actual remaining eligibility window under **both** the observation and the provider-update 24-hour requirements (correction: the 4 Dec European prices stop being fresh at 03:06-03:08 UTC on 5 Dec, the provider times + 24 h, not 23:10 UTC). Naturally expired prices never manufacture State C. If genuine State C candidates are unavailable, that part is formally deferred until suitable fixtures arise; subject to satisfactory scripted coverage and owner acceptance it need not block CP9.6, but remains an explicit obligation before final Phase 9 acceptance. No live research, collection or expenditure authorised. | C2 |
| P8-CP4R-ACCEPT | **CP4R formally accepted (owner, 5 Dec 2026).** Implementation `5292d67`, browser evidence `eb03930`; P8-CP4R-DESIGN, P8-CP4R, P8-CP4R-REPRO; `docs/architecture/phase8_cp4r_baseline_freshness.md`. Accepted: fresh and historical State B; separation of baseline availability, freshness, market quality and current eligibility; historical reconstruction with the existing consensus and fit rules; the 500-snapshot search bound; distinct `history_uncertain` and `search_limit` diagnostics (neither is proof that no reliable historical fit ever existed); retained estimated goals, probabilities and Your View; fit-specific price provenance; observation and provider-update timestamps; unchanged Weekly Challenge and actionable market-value restrictions; no migration. **Owner-approved test amendment:** `test_phase8_cp2b2.py` expects historical State B (not State C) for the 40-hour-old fixture, an intentional product-behaviour change. The fresh-only CP4B validation requirements are unchanged. Possible Phase 10 enhancement, only on performance or reproducibility evidence: persisting accepted market fits (no persistence or migration authorised). | CP4R |
| P8-CP4R-INTEGRITY | **CP4R targeted verification and scoped corrections (CP4C, 5 Dec 2026).** Freshness, kick-off and status are re-judged on every call before any cached search result is used; the cache holds only the immutable search inputs and result (fixture, latest retrieval, kick-off, last fixture change, rules, limit, methodology). Two scoped corrections: (1) a market-implied baseline is offered only for scheduled fixtures (status NS or TBD; otherwise `fixture_not_scheduled`); (2) after a provider-reported change to an upcoming fixture following its first ingestion (`fixtures.updated_at` later than `first_seen_at`: kick-off, status, venue, round...), snapshots observed before the change are not reused (`fixture_changed`). Limitation: no kick-off history is stored, so any such change retires earlier snapshots conservatively, and a change ingested late may retire snapshots that already priced the new details. Tests: `test_phase8_cp4r.py` cache and fixture-integrity cases. | CP4C |
| P8-CP4B-ACCEPT | **Accelerated CP4B validation formally accepted for both competitions (owner, 5 Dec 2026).** Original thresholds and evidence preserved (P8-CP4B-EARLY): each competition 18/18 matchday-6 identities, 18/18 reliable fresh Match Result, 8-9 independent bookmaker groups (Champions League 9/9/9, Europa League 8/9/9 min/median/max), State B 18/18 (Champions League 13 good + 5 approximate, Europa League 15 good + 3 approximate), 0 rejected fits, 0 excluded stages visible in the isolated validation, 0 European Weekly Challenge fixtures. Freshness was established at the validation observation time (4 Dec 23:10 UTC); provider-update freshness then expired at about 03:06-03:08 UTC on 5 Dec (not 23:10 UTC), which does not invalidate the successful validation. | CP4B |
| P8-CP4C-ENABLE | **Champions League and Europa League enabled for research (owner-authorised, 5 Dec 2026).** `research_enabled=True` for both registry entries (`leagues.py`), research only. Unchanged: main-stage allowlist, Weekly Challenge exclusion (separate registry, domestic pool builder, schedule `eligible_competitions`, draft and edition refusals), market-quality and fit-acceptance requirements, dual 24-hour freshness, market-value restrictions, frozen editions. Approved test amendment: the switches-off assertion now asserts both enabled; the acceptance-gate tests switch competitions off explicitly so the gate itself stays tested. | CP4C |
| P8-CI205 | **Final integrated Phase 8 CI: run 205 (5 Dec 2026; owner acceptance pending).** ID 47474934992, tested commit `f6316b4` (CP4R + CP4C): workflow and job `success`; **3,244 collected, 3,243 passed, 1 skipped, 0 failed, 0 errors**; test step 58 min 34 s (03:45:51-04:44:28 UTC), job 59 min 37 s, inside the 75-minute limit. Lint, formatting and the competition schema migration check passed; real PostgreSQL, real Supabase Auth and Chromium browser tests ran. Runner: GitHub-hosted ubuntu-24.04, AMD EPYC 9V74, OpenBLAS kernel Haswell (no AVX512F). The one skip: `tests/test_cp2b1_fit_v11.py:72` (the SkylakeX-AVX512F variant of the CP1 reconciliation; this CPU cannot run that kernel; the Haswell variant ran and passed). +26 since run 196 (the CP4R tests). Warning: platform notice that Node.js 20 actions are forced to Node.js 24. | CI run 205 |
| P8-OPT1B-DESIGN | **Option 1B: historical baseline retention with fixture-change disclosure (owner-approved, 5 Dec 2026; supersedes the CP4C blanket `fixture_changed` retirement, P8-CP4R-INTEGRITY correction 2).** A reliable market-implied estimate is retained through temporal expiry and kick-off, venue and cosmetic fixture changes, provided the underlying matchup identity is verified; stale prices do not imply that the market moved, and retention does not imply the prices are current. Decision 1 (Option A): one additive football-store migration (`fixture_versions`), narrowly scoped recording of fixture versions, historical matchup identity verification, fixture-change disclosures. Decision 2: prices observed before a recorded fixture change are not actionable (no current edge, EV, ranking, shortlist or new Weekly Challenge eligibility; `display_consensus`/`challenge_consensus` and downstream) until a retrieval after the change; the numerical starting point is not removed; frozen editions and historical records unchanged. CP4R/CP4B acceptance and CI 205 remain valid evidence for the earlier baseline. | Option 1B |
| P8-OPT1B | **Option 1B implemented (Phase 8 branch).** Migration 0005: append-only `fixture_versions` (fixture, recorded time, origin, competition, season, home and away teams, kick-off, venue id and name, status, content hash), written by database triggers in the same statement as each fixture insert and content change (atomic; no duplicates for unchanged retrievals; immutable; ordered by recorded time then id); truthful initialisation (`migration_unchanged` at first sighting, `migration_changed` at the last change, earlier history unverifiable). Resolver: only observations strictly after the start of the latest unbroken run of the current matchup identity contribute (oldest contributing observation per market checked; a return to an earlier configuration never bridges an intervening one); otherwise `matchup_unverified` (cause `identity_changed` or `history_unrecorded`); fit input identity carries the matchup only when the identity history starts late, so existing stamps are unchanged and equal numbers from another matchup never share a Your View stamp. Disclosure `fixture_changed` (kick-off/venue named only when the versions establish it; change time = when Diski 9 recorded it). Actionability: `DisplayedMarket.pre_change`/`actionable`; Screener value cell "Fixture changed · Not ranked"; Match Lab comparisons indicative with a note; round sheet exclusion `observed_before_fixture_change`. CP4C test assertions changed by the approved design: `test_phase8_cp4r.py::test_kickoff_change_retires_snapshots_observed_before_it` (now `test_kickoff_change_keeps_the_historical_fit_with_a_disclosure`) and the final rescheduling assertion of `test_started_and_unscheduled_matches_have_no_market_baseline`; `test_f2_backup_restore.py` store version 0004 to 0005; `test_screener_never_ranks_stale_prices` strengthened (it never exercised its loop). New: `tests/test_phase8_option1b.py`. Record: `docs/architecture/phase8_option1b_fixture_versions.md`. | Option 1B |
| P9-CP95D-OPT1B | **CP9.5-D carry-forward from Option 1B (record only; no Phase 9 change).** Lucy's historical State B research input must carry the verified matchup identity and its start, the original observation window, the baseline freshness, `fixture_changed`/`change_recorded_at`/`changed_fields`, and the separation of temporal freshness from current-market actionability. A recorded change time is when Diski 9 learned of it, never proof of when the market knew. Lucy must not adjust merely because prices are stale, assume the market moved or reacted, assume a later publication proves information was unanticipated, treat change ingestion time as market awareness, or present historical comparisons as current value; she may investigate a recorded change (for example a neutral venue) relative to the historical starting point, distinguishing new developments, later confirmation, newly published information about older events and information that may already be priced. No raw prices, bookmakers, EV or edge in original research; all accepted CP9.5-D requirements and INTEGRITY-REVIEW-1 (before CP9.7) remain. | Option 1B |
| P8-CI206 | **Integrated Phase 8 CI for Option 1B: run 206** (ID 47495335025, tested commit `529a264dddb976fc3183ed5be4b01ce2676620a1`, 5 Dec 2026): success. 3,268 collected, 3,267 passed, 1 skipped (`tests/test_cp2b1_fit_v11.py:72`, SkylakeX-AVX512F variant: the runner has no AVX512F; the Haswell variant passed), 0 failed, 0 errors; test step 61 min 19 s, job 62 min 25 s (75-minute limit). Runner GitHub-hosted ubuntu-24.04, AMD EPYC 7763, OpenBLAS kernel Haswell. Lint, formatting, app migration check, real PostgreSQL, real Supabase Auth and browser tests ran. Count reconciliation: 3,244 (CI 205) + 24 (`test_phase8_option1b.py`); the amended CP4R tests keep their count (26). Warnings: Node.js 20 actions forced to Node.js 24 (platform notice). Proposed corrected Phase 8 closing baseline, pending owner acceptance; CI 205 remains the evidence for the earlier baseline. | Option 1B |
| P8-IDENT-DECISIONS | **Identity correction and State A enhancement (owner, 5 Dec 2026; supersedes the State A deferral to INTEGRITY-REVIEW-1).** Decision 1: a saved Your View is never applied to an incompatible or unverifiable matchup (State A and State B): kept, not re-expressed, not used in probabilities, edge, EV, rankings, selections or portfolios, explicit action to save a new view. Decision 2: State A matchup identity enhancement brought into Phase 8. Decision 3: the identity, fixture-identity and saved-view parts of INTEGRITY-REVIEW-1 brought forward; the Lucy-specific verification remains before CP9.7. Decision 4: closure, main fast-forward, Phase 9 reconciliation and integrated CI after a successful corrective Phase 8 CI. Same-matchup R3 preserved. | P8-IDENT |
| P8-IDENT | **Identity correction implemented (Phase 8 branch; no migration, schema, grant or stored-record change).** Shared module `diski9/matchup.py`: the matchup marker (`sha256(identity tag)[:10]`, the Option 1B tag, period start included) appended to the method field of State A and State B Your View context stamps only when the fixture's identity history starts late (`1.1~<m>\|f\|h\|a`, `mi1.1:<id>~<m>\|f\|h\|a`); unchanged fixtures keep byte-identical stamps; existing validation patterns unchanged; market-fit stamps unchanged. Compatibility = equal markers in a context that records identity; numerical equality never establishes it. `FixtureHistory.marker/periods/context`; Match Lab session path, account service (`INCOMPATIBLE`, estimate for display), rolling-round carry, portfolio probabilities and review all apply it; wording from recorded periods (teams, reversal, competition, season, return, unverified). Cached Screener payloads computed for another matchup are left out (Screener, edition builder, mirror) until the next refresh. New editions record `matchup_markers` in their existing metadata (not fingerprinted); earlier editions untouched and handled conservatively. Review `methodology` excludes the marker. Amended: `test_phase8_option1b.py::test_your_view_continues_through_a_kickoff_change_but_not_to_another_matchup` (it asserted the rejected R3 carry-over). New: `tests/test_phase8_identity.py`, `tests/backend/test_backend_phase8_identity.py`. Record: `docs/architecture/phase8_identity_architecture.md`. | P8-IDENT |
| INTEGRITY-REVIEW-1-SCOPE | **INTEGRITY-REVIEW-1 split (owner decision 3, 5 Dec 2026).** Completed in P8-IDENT: matchup, State A/B baseline, model version/parameter hash, market-fit input, saved Your View and frozen edition identity, and their relationships (integration completes the research provenance/input/reuse/seal part). Remaining, mandatory before CP9.7: Lucy's proposed adjustment application, explicit owner approval, live and frozen context compatibility and prevention of silent rebasing. | P8-IDENT |
| P8-CI207 | **Corrective Phase 8 CI: run 207** (ID 47527770350, tested commit `8be1399888162a8de867ade6be78ceae2c582917`, 5 Dec 2026): success. **3,315 collected, 3,315 passed, 0 skipped, 0 failed, 0 errors**; pytest 3,194.16 s (53 min 14 s); test step 53 min 16 s; job 54 min 39 s (75-minute limit). Runner GitHub-hosted ubuntu-24.04, Intel Xeon 6975P-C, OpenBLAS kernel SkylakeX (AVX512F present, so the SkylakeX fit variant ran and nothing was skipped; CI 206 skipped it on an AMD EPYC 7763). Lint, formatting, football-store migrations from empty (0001-0005), app migrations, real PostgreSQL, real Supabase Auth and browser tests ran. Count reconciliation: 3,268 (CI 206) + 36 (`tests/test_phase8_identity.py`) + 11 (`tests/backend/test_backend_phase8_identity.py`) = 3,315; amended tests keep their counts. Warnings: Node.js 20 actions forced to Node.js 24; Node `punycode`/`url.parse` deprecation notices from tooling. **Revised Phase 8 closing baseline**; CI 205 and CI 206 remain valid historical evidence. | P8-IDENT |
| P8-CLOSE | **Formal Phase 8 acceptance and closure (5 Dec 2026, under owner decision 4).** Accepted: CP4R historical baseline retention; CP4B European odds validation; CP4C European research enablement; Option 1B fixture-version architecture and football-store migration 0005; State A matchup identity enhancement; State B matchup identity protection; permanent Your View compatibility correction; same-matchup R3 preservation; fixture-change disclosures; current market-actionability restrictions; frozen edition preservation; CI 207 as the closing baseline. Closure conditions verified: no incompatible saved estimate can enter active calculations (session, account, rolling rounds, portfolio, review; mutation-checked); State A and State B identities distinguish incompatible matchups, including identical numbers and returns to earlier pairings; newly saved views carry the current period and keep same-matchup R3; no historical record changed; legacy uncertainty documented (`phase8_identity_architecture.md` section 9); no unapproved migration or architectural change. Not completed by this closure and preserved: Phase 6 infrastructure pause and hosted F3 checks; hosted European odds refresh (P8-EURO-OPS); deferred strategy attribution and participation controls; Phase 10 participant-dependent work (F5, F6, Stage G); possible historical market-fit persistence; pre-migration fixture-history limits; fixture-change recording delays; CP9.5-D; CP9.5-C2 and genuine State C live evaluation; CP9.6-CP9.10; the Lucy-specific integrity verification before CP9.7 (INTEGRITY-REVIEW-1-SCOPE). | Phase 8 |
| C-07 | Weekly leaderboard by net virtual credits; no real money, prizes, affiliate links or staking advice |
| C-08 | "Your Payout Probability" chart kept: cumulative step view plus exact-payout view; the 100-credit value equals the summary; the nine-fold only in the all-win state; credits, never percentages, on the x axis |
| C-09 | **Broad-60 buckets by margin-adjusted market probability at full precision:** A Foundation 60–95% inclusive; B Balanced 40% to < 60%; C Challenger 20% to < 40%. Outcomes outside 20–95% are not eligible |
| C-10 | **Strict structure:** exactly 4 A, 3 B and 2 C picks, plus the nine-fold "The Diski 9"; no flexible counts |
| C-11 | **Fixed credits:** 40 / 30 / 20 / 10; no adjustable stakes |
| C-12 | Configuration is versioned (`broad60-432-v1`); a change means a new version, never an in-place edit |
| C-13 | No 280 groupings, no efficient frontier, no recommendation. The Phase 6A engine is kept as a baseline and generalised |
| C-14 | Eight-state maths and D-15 rounding kept; market-based and model-based estimates shown separately, never mixed |
| C-15 | Bucket tracker: Foundation X/4, Balanced X/3, Challenger X/2, Total X/9 |
| C-16 | Permanent "Explore Your Bucket Risk" feature with hypothetical probabilities and fair odds, never linked to the participant's portfolio |
| C-17 | Incomplete portfolios show only completed-bucket figures, clearly distinguished; portfolio analytics only at 9/9 |
| C-18 | No championship or season explorer |
| C-19 | **Championships:** exactly 10 completed rounds, then reset; join any time; every round counts; nothing carries forward |
| C-20 | **Recovery-gated weekly points:** gross ≥ 100.00 (inclusive) is required for any points; gross < 100 or no entry scores 0; points are non-additive; maximum 150 per round. "No recovery, no championship points." The schedule itself is D-31 |
| C-21 | **Weekly ranking** by realised net (equivalently settled gross); **championship ranking** by cumulative championship points |
| D-26 | **Weekly ties (approved Phase 6A.2.1): standard competition ranking.** Rank = 1 + the number of entrants with a strictly greater settled gross (exact, 0.01). Tied entrants share the rank and **each receives that rank's full points**; later ranks are skipped (350, 350, 290 → 1, 1, 3 → 150, 150, 125). More than ten entrants may receive top-ten points. No averaging; no timestamp, ID or other tie-breaks. Tied entrants below 100.00 get 0. Points are whole numbers |
| D-27 | **Championship ties (approved):** total points → successful recoveries → qualifying top-ten finishes (rank ≤ 10, gross ≥ 100.00, championship-eligible round) → joint position under standard competition ranking (joint champions allowed). Cumulative gross or net credits are never a tie-break |
| D-28 | **Operational thresholds (approved):** a round opens only with ≥ 15 eligible fixtures, ≥ 3 eligible leagues and an exact strict 4/3/2 feasibility check (existing freshness and ≥ 3 bookmaker-group rules unchanged). A round counts toward the championship only with **≥ 5 valid entries** (distinct participants with a locked, complete, valid final submission at the deadline; resubmissions count once). Otherwise it is a **practice round**: it settles, shows results and a weekly table, awards no points, doesn't affect tie-breakers and doesn't advance the counter. Practice results are kept separately **Clarified at the 6C.3 checkpoint:** five or more valid entries make a round *competitively classified* (stored as the legacy designation value `championship`); this alone never makes a round count toward an official championship, which also needs the official series and a started Official Championship 1 (D-38). Unofficial competitive beta rounds are expected before then |
| D-30 | **Championship continuation (approved):** a championship is always ten completed championship-eligible rounds, independent of league seasons and calendar quarters. Breaks, end of season or unavailable pools **pause** it with points preserved; it is never shortened and no champion is crowned early. After ten rounds: finalise, archive, record the champion(s), reset. Join any time; all ten rounds count; history and lifetime statistics kept *Exception approved 20 Nov 2026: **D-30a** (a completed championship whose successor has commenced may keep fewer than ten rounds after a later invalidation).* |
| D-31 | **Approved for the MVP (Phase 6A.3): Scenario D, `points-150-75-v2`.** Ranks 1–10 earn 150/135/125/120/115/110/105/100/95/90, any other recovery 75, no recovery 0; D-26 ties; maximum 150 per round and 1,500 per championship. Implemented in `diski9.challenge.scoring`. The incentive evidence is simulated (D-29); approval does not claim real-world incentives are eliminated |
| D-30a | **Exceptional historical correction (approved 20 Nov 2026, Q-11):** a championship normally requires ten valid competitive rounds for completion and must not be deliberately shortened. If a previously counted round is subsequently invalidated after the next championship has officially commenced, the affected historical championship may exceptionally retain fewer than ten valid competitive rounds. Its original identity, start date, name and membership boundaries are preserved, its standings are recalculated and the correction is transparently disclosed; subsequent championships are unaffected. Where the next championship has not yet commenced, the approved reopening and replacement-round method applies (L-33). This is an exceptional rule; it does not replace the normal ten-round requirement (D-30). Commencement = the next championship's first associated round (CH-03) |
| CH-01 | **Competition streams (approved 20 Nov 2026, Q-1):** three isolated streams: development (synthetic testing, hidden from public users), beta (genuine pre-launch, clearly labelled Beta, same mechanics as official) and official (after launch; D-38 unchanged; D-29 gates the official series only). Beta history stays visible to its participants; beta points, standings and titles never carry over into the official series |
| CH-02 | **Championship membership (approved with clarification, Q-2):** rounds are assigned in deadline order, never by settlement completion order; a round is assigned when all earlier rounds of the stream are assigned and its championship is determined (normally at publication; a round whose championship depends on unresolved earlier rounds waits); membership is immutable from assignment; a later round may publish its weekly results first, its championship contribution waiting where necessary. Practice and invalidated rounds are members that never count, never advance the counter and never rename. Detail: specification §8.3 |
| CH-03 | **Championship naming (approved with amendment, Q-3):** display name "Championship MMM-YY" from the SAST publication date of the **first associated round** (even if that round later becomes practice or void), established when the championship is created at that round's assignment; immutable identity, start date and name; same-month collisions get " (2)", " (3)", … |
| CH-04 | **Review does not block (approved with clarification, Q-4):** a completed championship under review never prevents the next championship from commencing or progressing; corrections stay within the affected championship; an active championship is complete only with ten published valid competitive rounds |
| CH-05 | **Restored rounds (approved with safeguards, Q-5):** a round restored to valid republishes its weekly results, keeps its championship and counts only within remaining capacity (counted + pending < 10); it never displaces a counted round, never moves, never exceeds ten; otherwise its weekly result is published without championship points, with an explanation; competing restored rounds take capacity in deadline order; audited. Verified: D-32b voids can be restored through the existing owner reopening; operator invalidations cannot (no 6C.4 path; documented limitation) |
| CH-06 | **Under Review (approved, Q-6):** an indicator, not a state; lifecycle Upcoming, In Progress, Completed; Corrected and D-30a historical-correction indicators explained in words (never an unexplained "Short") |
| CH-07 | **Championship display names (approved, Q-7):** the name at lock of the participant's latest counted entry; weekly results keep each entry's name at lock; immutable internal identifiers; retroactive anonymity and pseudonymisation take precedence, including in historical versions |
| CH-08 | **Refunded-only participants (approved, Q-8):** not in official standings; their summary explains why; rankable participants without recovery stay listed with zero points; refunded entries are neither successful nor unsuccessful recoveries |
| CH-09 | **Guest access (approved, Q-9):** public weekly and championship standings, including history, as approved in 6C.2; beta clearly identified; no personal summaries, history, settlement details, predictions, portfolios, account data or development rounds and championships |
| CH-10 | **My Challenge during review (approved, Q-10):** shows the last published return, weekly rank and championship points and the current settlement, clearly distinguished; published points stay until the corrected round is finalised; no provisional championship points |
| CH-12 | **Practice-round leaderboards (approved, Q-12):** a valid practice round has a weekly leaderboard labelled Practice Round, ineligible for points, never advancing the counter or entering standings or competitive recovery statistics; invalidated practice rounds show no results table |
| D-15 | Settlement precision: each accumulator rounded half-up to 0.01; state gross = sum; recovery = gross ≥ 100.00 (approved in Phase 6A) |
| D-32 | **Partially voided portfolios (approved, Phase 6B close-out):** a voided prediction settles at decimal odds 1.00; all other predictions settle normally; a bucket containing an incorrect, non-voided prediction pays 0; bucket payouts, including The Diski 9, are recalculated with the adjusted odds; the approved payout rounding (D-15) is retained; an entry recovering at least 100.00 credits stays eligible for championship points in a competitive round, except a fully voided entry (D-33); no replacement predictions after the submission deadline. Whole-round invalidation is D-32b |
| D-33 | **Entire portfolio voided (approved, Phase 6B close-out):** when all nine predictions of a confirmed portfolio are void: gross returned 100.00; net 0.00; championship points 0; excluded from the weekly ranking (other entrants ranked as if it were absent); no successful recovery and no qualifying top-ten finish recorded; settlement status "Void — Refunded"; the entry counts toward the five-valid-entry minimum assessed at the deadline, subject to the round-invalidation rule (D-32b); the portfolio and its settlement record are retained for history and audit. The participant is neither penalised nor rewarded for predictions that were never tested. Implemented in the scoring engine as `AllVoidPolicy.REFUND_UNRANKED` (the default of `points-150-75-v2`) |
| D-32b | **Round invalidation after widespread voids (approved, Phase 6C preparation):** a round remains competitive only when, at final settlement, **(1)** strictly more than 50% of all predictions belonging to the valid confirmed entries locked at the deadline were settled on played results (exactly 50% fails), and **(2)** at least five entries remain eligible for the weekly ranking (not "Void — Refunded"). Otherwise the whole round is void: every confirmed participant gets the original 100 credits back; net 0; no championship points, recoveries, qualifying top-ten finishes or competitive weekly ranking; the championship counter does not advance; submissions, results, provisional settlement calculations and the invalidation reason are retained. Clarifications: the authoritative locked entry set is used; prediction instances are counted, not unique fixtures; played predictions count whether correct or incorrect; pending fixtures never invalidate a round (the rule is evaluated only when every prediction has a final verdict, and the settlement cutoff bounds the wait); evaluation is deterministic and provisional until the R-14 correction window ends; an exceptional operator invalidation needs the operator permission, an explicit reason and an audit trail; a result correction triggers an auditable reassessment that can never duplicate points or advance the counter twice. Validation on real pools is part of D-29, keeping observed voids separate from simulated cancellations. Detail: [D-32b note](weekly_challenge_d32_round_invalidation.md). Practice rounds: D-32b-Q1 (approved) |
| D-03 | **Database (approved direction, Phase 6C architecture finalisation):** PostgreSQL for the new competition backend, locally through Docker Compose and in production; SQLAlchemy 2 and Alembic; production compatibility and concurrency tests run against real PostgreSQL. The existing SQLite football store stays separate during Phase 6C and is recommended for migration to PostgreSQL before hosted deployment (database design §12; timing D-39) |
| D-02 | **Hosting (deferred to Phase 10):** provider selection waits until Phase 10. Until then the application stays container-compatible and hosting-independent (configuration from the environment, no essential local file state for the competition backend, jobs as CLI commands, health check) |
| D-04 | **Leaderboard privacy (approved):** public leaderboards show chosen usernames, never personal names or email addresses. Participants may choose anonymous participation: their rows show a stable, randomly generated alias (for example "Anonymous 4821") that is unique, not derived from any account data, and can be regenerated on request; the alias keeps anonymous entries distinguishable in rankings, ties and championship tables without revealing the account |
| D-05 | **Usernames (approved):** 3–24 characters; case-insensitive uniqueness; validation of the character set and a blocklist (including names imitating staff or Diski 9); at most one change every 30 days; auditable name history; operator rename with a reason. Historical anonymity preferences are respected: a leaderboard shows the name or alias recorded at lock; anonymity can be applied retroactively but is never removed retroactively |
| D-06 | **Deadline buffer (approved):** 15 minutes before the earliest eligible kickoff, stored per round and enforced on the server (database clock inside the write transaction) |
| D-11 | **Round calendar (approved):** weekend rounds and Thursday publication at 08:00 SAST initially. Round calendars, eligible leagues, publication times, deadlines and settlement windows are configurable (versioned round schedules) to support future Champions League and other midweek rounds **Revised 19 Nov 2026 (6C.3 checkpoint):** the standard weekend publication target is **Friday 08:00 SAST** (Africa/Johannesburg), stored as weekend schedule version 2 (version 1, Thursday, is kept for rounds published under it). It is a target, not a guarantee: a round opens only when every opening rule passes. The round window, the 15-minute common deadline, the 48-hour settlement cutoff and all eligibility rules are unchanged; Friday fixtures are not excluded. Automated publication remains Phase 6C.6 |
| D-12 | **PSL coverage (approved):** current PSL odds coverage limitations are accepted; missing coverage is explained transparently in the UI during Phase 6D |
| D-32b-Q1 | **Practice rounds (approved):** the majority-played requirement applies to practice rounds, but not the five-ranked-entry minimum. A practice round with 50% or fewer played predictions becomes void. Practice and void rounds earn no championship points and do not advance the championship |
| D-34 | **Roles and entitlements (approved):** participant, operator and owner roles, with independent feature entitlements (initially `lucy.research`, `lucy.voice`, `lucy.presenter`, held only by the owner). Identity, roles and entitlements are separate. All permissions are checked server-side; hiding UI elements is never the control. A future premium participant may receive specific entitlements without operator or owner permissions. Lucy, payments, billing and premium features are not implemented in Phase 6C |
| D-35 | **Result corrections (approved):** authorised operators may correct results; each correction requires an explicit reason and records the original and corrected values, the actor's identity and timestamps in an immutable audit record |
| D-36 | **Account deletion (approved in principle):** deletion removes or anonymises personal information while retaining necessary non-identifying historical competition records; covers deletion at the authentication provider, research records (which hold no user data), logs and backups, and applicable privacy requirements. The final retention policy requires review before launch |
| D-37 | **Eligibility and terms (approved as the proposed launch policy):** 18+ self-declaration and versioned terms acceptance, subject to applicable legal requirements; the schema records the declaration and each accepted terms version |
| D-38 | **First official championship (approved):** beta rounds are unofficial; Official Championship 1 begins only after D-29 validation and formal launch approval |
| D-29a | **Weekly research collection (approved approach):** a separate weekly collection after the odds trial ends: all eight leagues, one complete fixture and odds snapshot each Thursday at 08:00 SAST, results collected and rechecked until final, raw and normalised data with provider and capture timestamps, existing consensus, freshness and eligibility rules, feasibility recorded, at least six to eight qualifying pools, D-32b validation with observed and simulated voids kept apart, and no ability to modify production competition records. Activation requires the owner's confirmation of the schedule ([proposal](../research/weekly_pool_collection_proposal.md)) |
| D-01 | **Authentication (approved, Phase 6C.0/6C.1 approval):** Supabase Auth. Develop and test locally; no paid cloud infrastructure yet; use Supabase's supported authentication interfaces for Python, Flask and Dash (to be confirmed in Phase 6C.2) rather than assuming generic OIDC compatibility; keep independent Diski 9 user identities, roles and entitlements and provider-independent competition services; no passwords in the application database; plan for verified email, secure account recovery, session revocation and future social sign-in. Implementation in Phase 6C.2 |
| D-08 | **Settlement rules `settle/v1` (approved):** as defined in [`settle/v1`](weekly_challenge_settle_v1.md): the fixed cutoff of 48 hours after the latest scheduled kickoff recorded at publication, the V1–V5 rules and the verdict priority. Additional requirements: completion at or before the cutoff is eligible for normal settlement subject to higher-priority void rules; actual match-completion time is distinguished from provider result-receipt time; delayed result notifications use the approved correction process; original provider statuses, raw results and normalised verdicts are preserved; all timestamps in UTC; the settlement-policy version is recorded against each published round; later kickoff changes cannot silently modify the published cutoff; tests cover conflicting provider statuses, exact cutoff boundaries and repeated deliveries; where reliable evidence is insufficient the operator is alerted rather than completion times or results being invented. Implementation in Phase 6C.4. **Amended 19 Nov 2026 (S-03):** the cutoff is completion-based throughout `settle/v1` |
| D-29b | **Weekly research collection (approved and activated):** branch `research/weekly-pools`; capture Thursdays 08:00 SAST from 26 November 2026; results daily 09:15 SAST after the first capture. Implemented in Phase 6C.0 |
| D-39 | **Football store (approved):** the SQLite football database stays separate throughout Phase 6C; the competition backend consumes it through defined integration boundaries and copies required data into immutable round snapshots and result records; migration to PostgreSQL is a separate approved task before hosted deployment |
| D-39a | **Football store for Stage F (owner ruling, 22 Nov 2026; amends D-39):** A private, access-restricted, single-host environment used exclusively for supervised Phase 6C.6 Stage F testing may retain the SQLite football store, provided the application and scheduler are co-located, verified off-host backups are maintained, and the environment is not publicly accessible. The PostgreSQL football-store migration remains mandatory before public or production deployment. (Decision SF-04; does not authorise or waive the migration for public launch) |
| D-40 | **Merge and release (approved, done):** `feature/weekly-challenge-final-polish` merged to `main` (`d12ddff`) and released as v4.0.0 (`0286fa8`), described as an accepted functional prototype with browser-session persistence |
| D-41 | **Match Lab qualitative inputs (approved, 19 Nov 2026):** the free-text adjustment reason (Section B) and per-factor research notes (Section C) are removed and replaced by static guidance per factor ([factor guidance](match_lab_factor_guidance.md)); no reason field on the manual adjustment; Your View holds numbers only. **Deferred** until real-user feedback: historical adjustment reasons, adjustment versioning, prediction journals, qualitative-factor performance attribution, personal prediction dashboards, research-note collection for model training and related consent flows; no historical adjustment tables or note fields. Phase 6C.3 still persists the current numerical Your View across devices (T-10). Phase 7 Lucy will research factors within the same framework and suggest adjustments that the user explicitly accepts or rejects |
| S-01 | **Results collection (approved 19 Nov 2026, Q-1):** a competition-specific by-ID results fetch through the existing provider client and normalisation; existing football ingestion behaviour preserved; raw provider evidence and normalised values stored as immutable, versioned observations in PostgreSQL with provenance, receipt times, ordering and idempotency; batched fixture IDs; no polling of distant or unrelated fixtures; no automated scheduling in 6C.4 |
| S-02 | **Correction window and finalisation (approved, Q-2):** earliest finalisation = max(fixed cutoff, last material settlement change) + 24 hours (database clock), and only with every relevant prediction (valid locked entry set) resolved, no unresolved settlement-blocking alert and all settlement and round-validity checks complete. **Material** = any change across the locked round to a prediction verdict, void reason or rule, accumulator outcome or return, entry gross or net, entry completeness, recovery classification, rank eligibility or D-33 classification, D-32b validity or designation, or an authorised round invalidation. A 90-minute score correction that changes none of these is recorded and shown but does not restart the window; metadata changes and repeated identical observations never do. Unselected fixtures never block. **Blocking alerts:** unknown or unsupported status; final-played without a valid 90-minute score; conflicting material scores; regression from final to not-started; conflicting kickoff or rescheduling evidence; unverified evidence of early commencement; possible late completion or delayed notification. Blocking alerts need an audited resolution; informational alerts never block |
| S-03 | **Completion-based cutoff (approved, Q-3):** normal settlement needs reliable evidence that the match genuinely completed at or before the fixed cutoff (48 hours after the latest scheduled kickoff in the published snapshot), subject to higher-priority void rules; a match that starts before the cutoff but completes after it is void; no grace period. A final-played observation we recorded at or before the cutoff establishes completion; a result first received after the cutoff does not: it is preserved, the cutoff-based void stands, a blocking alert is raised, and an audited correction (reliable evidence of completion by the cutoff) or an audited confirmation of the void resolves it. No completion time is manufactured. The cutoff never moves. `settle/v1` §2, rule 3 and the consequential wording amended accordingly; no new void code |
| S-04 | **Early commencement and rescheduling (approved, Q-4/Q-11):** V3 keeps two independently recorded branches: *started* (reliable actual event evidence, or our timestamped observation of an in-play or final state before the deadline) and *rescheduled* (a reliable, consistent revised scheduled kickoff earlier than the deadline, applied automatically). A revised schedule is never proof of commencement. Contradictory schedule observations are kept and raise a blocking alert. The provider's `periods.first` is supporting evidence only: alone it never decides V3; a suggested breach without corroboration raises a blocking alert. Actual kickoff is never filled from a scheduled kickoff. Ordinary matches without kickoff evidence need no manual review |
| S-05 | **Conflicting results (approved, Q-5):** every material observation is kept, including a return to an earlier state (A → B → A); identical repeated deliveries are idempotent; an older fetch committing late never overrides newer evidence; material conflicts are resolved through the correction process, not by silently replacing verdicts |
| S-06 | **Finalised rounds (approved, Q-6/Q-7):** routine imports never reopen a finalised round; material changes detected afterwards raise an alert. Only the owner may reopen, with verified identity, recent authentication (T-14), supporting evidence, a mandatory reason, an impact preview and explicit confirmation, an immutable audit record, transactional recalculation and a new settlement version; the original final settlement and all versions are kept. Operators may make audited provisional corrections. Championship recalculation is 6C.5 |
| S-07 | **Operator authentication (approved, Q-8):** interactive CLI password authentication through Supabase Auth, exposed in Stage E. Database credentials are never proof of operator authority; identity and application roles are verified independently of provider metadata; sensitive operations need recent authentication (T-14); credentials never appear in shell history, arguments, logs or audit payloads; human operator actions are distinguished from future explicitly authorised scheduled operations; no general authorisation bypass. *Implemented in Stage E (20 Nov 2026) for every settlement command (`docs/operator_settlement_cli.md`); the 6C.3 `round create/publish/lock/dev-open` commands are unchanged (open item for 6C.6). *Assessed in 6C.5 F2 (21 Nov 2026; implementation record §7.2): the email-identified `round` and `account` commands give no capability beyond the application database credential they need, have no web path and no production database exists, so deferral to 6C.6 is safe; it is a release gate before Phase 10 hosting or D-38 activation (current exposure low, medium before deployment)* |
| S-08 | **Development result modes (approved, Q-9):** a development round has an explicit, frozen result mode, `synthetic` or `real`. Synthetic mode never falls back to real results; real mode never reads synthetic observations; synthetic evidence is scoped to its development round, protected at the database and service layers; development-only time overrides with safeguards; production and genuine rounds refuse synthetic evidence and time overrides; existing development rounds need an explicit mode before settlement. Deterministic scenario builders in Stage C; CLI in Stage E |
| S-09 | **Settlement finalisation in 6C.4 (approved, Q-10):** state transitions, authoritative settlement versions, correction-window calculation and audited reopening in 6C.4; weekly ranks, points, leaderboards and championship progression consume them in 6C.5 |
| S-10 | **Migration `app_0006` (approved in principle, Q-12):** repeated historical observation states, scoped synthetic observations, operator observations with provenance, frozen correction-window configuration, explicit development result mode, verdict rule and evidence references, settlement-run evidence and timing, authoritative settlement version references and lifecycle integrity. No grace-window column. Existing records, constraints, account isolation and append-only protections preserved |
| S-11 | **Participant settlement presentation (approved for Stage F, Q-13):** pending predictions never shown as incorrect; unresolved accumulator payouts never shown as zero (an accumulator with an incorrect leg may be shown as unsuccessful); settled-so-far returns clearly separated from completed settlement; no definitive recovery before the entry and round-validity checks complete; frozen odds and predictions kept; no new tabs or probability charts |
| T-12 | **Session lifetimes (approved):** participant idle expiry 14 days; absolute lifetime 30 days; operator authentication recency at most 12 hours; additional recent authentication for sensitive operations (changing roles or entitlements, overriding results, invalidating competitive rounds, reopening frozen championships); secure server-side sessions with rotation, revocation, CSRF protection and appropriate cookies. The exact sensitive-operation policy is proposed in Phase 6C.2 |
| T-13 | **Automated testing (approved):** repository checks with a real PostgreSQL service (implemented in Phase 6C.1: `.github/workflows/ci.yml`) |
| T-14 | **Sensitive-operation re-authentication (approved 19 Nov 2026):** the password must have been entered within 15 minutes for changing roles or entitlements, overriding results, invalidating rounds, reopening frozen championships, suspending accounts and changing the password. The approved participant session lifetimes and 12-hour operator recency (T-12) are unchanged. Implemented in Phase 6C.2 (`permissions.SENSITIVE`, `authorize()`, `/auth/reauthenticate`) |
| T-15 | **Guest drafts at authentication transitions (approved 19 Nov 2026):** guests build and analyse temporary portfolios without registering; after sign-in or registration a person with guest work in the tab is offered an explicit choice to keep or discard it; an existing authenticated portfolio is never silently overwritten; an adopted draft is revalidated against the current eligible round and frozen snapshot and never submitted automatically; private browser-session data is cleared at sign-out and on account switching; a previous account's portfolio or private Your View adjustments are never exposed to another account or a guest. **Phase 6C.2 (done):** the keep/discard choice for the browser tab (keeping leaves the work in the tab only, nothing saved or submitted), clearing at sign-out (`Clear-Site-Data` plus script) and on account switching (opaque owner marker). **Phase 6C.3:** saving a kept draft to the account (adoption), the no-overwrite rule against a stored portfolio, revalidation against the current round and snapshot, and server-side Your View storage (T-10) **Extended at the 6C.3 checkpoint:** the keep/discard choice also covers the guest's compatible numerical Your View adjustments (live and frozen contexts), revalidated on the server; adoption is explicit, never automatic; differing saved account work is replaced only after a clear choice; incompatible or wrong-round work is listed with the reason and not adopted |
| T-16 | **Provider revocation delay (approved with safeguards, 19 Nov 2026):** a revocation made at Supabase (for example a ban or a sign-out elsewhere) reaches ordinary participant browsing at the next provider refresh, within about an hour. Safeguards, all implemented and tested: local sign-out invalidates the application session immediately; application-level suspension takes effect on the next request; role and entitlement revocations apply to the next protected operation (permissions are loaded from the database on every request); privileged operations check the provider first and fail closed, and sensitive ones also require T-14. The distinction between provider-side and application-side revocation is documented in `docs/authentication.md` §5 |
| T-17 | **Email links with a confirm button (approved 19 Nov 2026):** confirmation and recovery links open a page with a button; loading or scanning the page consumes nothing, only the deliberate button press uses the single-use token. Implemented and tested in Phase 6C.2, including against a real Supabase Auth server |
| T-18 | **Snapshot construction age (approved 19 Nov 2026, 6C.3 checkpoint):** a snapshot is published only if it was constructed no more than one hour before publication by the database clock and not after it (server configuration `DISKI9_SNAPSHOT_MAX_AGE_MINUTES`, 1–180, default 60; not a participant setting). This is separate from, and never replaces, the odds rules: every eligible quote must still be verified within 24 hours before the snapshot with at least three independent bookmaker groups, and every opening rule must pass. A published snapshot never expires or changes |
| T-19 | **Frozen versus latest information in the pages (approved 19 Nov 2026, 6C.3 checkpoint):** Weekly Challenge views show the round's actual stored snapshot (frozen) time, the deadline and the round status, with a short note that all participants use the same frozen odds and baseline estimates; All Upcoming Fixtures shows the latest available information with real update times where reliable (never called live or real-time). The snapshot time is not presented as the time of every bookmaker quote. Times are shown in SAST |
| T-20 | **Most recent locked entry (approved 19 Nov 2026, 6C.3 Stage G):** My Challenge keeps the current-round experience and, when another round is current, also shows the participant's most recent confirmed entry in a round whose deadline has passed: a compact read-only card with the round identity and true status (**Deadline passed** while the lock has not run, then **Locked**), the nine confirmed predictions with frozen odds and the fixed credits, read from the stored immutable submission. Withdrawn entries are not shown; the current round is never duplicated; no results or payouts before settlement. Not a history interface (full history, search, results and analytics remain deferred) |
| T-21 | **Your View now on My Challenge (approved 19 Nov 2026, Option A):** the confirmed-portfolio card shows, for the signed-in participant only, a third estimate card "Your View" (tagged "now"), the same size as Market and Diski 9, calculated on each page load from the frozen-context Your View currently saved for the round, applied to the confirmed nine predictions (unadjusted matches use the Diski 9 baseline). It is labelled private and not part of the entry, is never stored with the submission and never used for scoring; it changes if the participant changes their view. Freezing Your View at confirmation (Option B) is not built: it would make entries read private analysis and record past adjustments, which needs a separate decision (D-41) |

## Provisional (empirical) — synthetic evidence, to confirm on real pools

Evidence: [championship scoring research](../research/weekly_challenge_championship_scoring.md)
and [risk-structure research](../research/weekly_challenge_risk_structure.md).

| ID | Finding | Status |
|---|---|---|
| P-01 | Under the preferred schedule (D-31), championship points track **recoveries** (Spearman 0.94–0.99 from 5 to 1,000 entrants); the champion's best round is 14–21% of their total | Provisional (6A.2.1) |
| P-02 | Recovery-focused selection is favoured at every field size (1.56–2.97× its share); lowest-in-band never exceeds proportional (max 1.04 ± 0.16 at 100 entrants) | Provisional (6A.2.1) |
| P-03 | Cumulative net is close to a lottery; F1-style rewards variance in large fields; percentile rewards low-variance finishes without recovery (Phase 6A.2) | Provisional |
| P-04 | The old 50-floor schedule rewarded high variance at 50–100 entrants (lowest-in-band 1.43–1.86×). The 75 floor removes this; the compressed top ten adds a further gain at 10–25 entrants. Paired (CRN) reductions are significant from 10 to 500 entrants | Provisional (6A.2.1) |
| P-05 | The weekly tie rule has a negligible effect on incentives (paired differences within Monte Carlo error). Ties crossing the top-ten boundary occur in 4–11% of rounds at 50+ entrants; first-place ties in ~1% | Provisional (6A.2.1) |
| P-06 | The real weekend pool passes every opening check; 15-fixture random sub-pools open 99.75% of the time (Phase 6A.2) | Provisional |
| P-07 | Points are never negative, so skipping a round can never help; late joiners finish lower on average, as intended (Phase 6A.2) | Provisional |
| P-08 | Full-points ties are **duplication-neutral**: a duplicated portfolio earns what it would earn if entered once; average-points ties penalised duplicates. Duplicated portfolios almost never win championships | Provisional (6A.2.1) |
| P-09 | A trailing participant gains nothing significant by switching to high variance in rounds 8–10 under the preferred schedule (it did at 100 entrants under the old one) | Provisional (6A.2.1) |
| P-10 | Joint champions become common in very large fields under the 75 floor (19% at 500, 27% at 1,000 entrants), driven by the floor, not the tie rule | Provisional (6A.2.1) |

## Proposed (technical) — adopted unless you object

| ID | Proposal | Rationale |
|---|---|---|
| T-01 | Generalised engine `ChallengeConfig` (bands, sizes, stakes, classification source); the 6A 3/3/3 config kept as a legacy regression vector | Reuses tested 6A code; one source of truth |
| T-02 | Bucket derived server-side from the stored full-precision `market_prob`; the client never sends a bucket | Integrity; no boundary disputes from display rounding |
| T-05 | Points stored as integers; championship standings computed by aggregation, plus a frozen snapshot at completion (replaces the fraction storage needed only by the superseded average-points rule) | Corrections re-score automatically |
| T-07 | Round **designation** fixed at the deadline: `championship` / `practice` / `postponed` / `void`. Afterwards a round can become void only through the approved D-32b rule at final settlement (which depends on which predictions were tested, never on results) or an audited operator action | Designation must not depend on match results |
| T-08 | **Void round:** a round cancelled or invalidated as a whole after the deadline returns every stake and does not count (no points, counter unchanged). Partial voids settle normally under D-32; widespread voids invalidate a round under the approved D-32b rule | Prevents an all-void round handing every entrant 100.00, a recovery and a shared first place (150 points each) |
| T-06 | Any settlement correction re-scores the whole round; after a championship is frozen, only the audited `--reopen` path | Positions depend on all entrants |
| R-01 | Common deadline: earliest eligible kickoff minus 15 minutes | Unchanged from 5C |
| R-02 | Round sheet frozen at publish | Unchanged |
| R-03 | Picker lists only eligible outcomes, with a count of the hidden fixtures | Unchanged |
| R-04 | One entry per user per round, resubmittable until the deadline | Unchanged |
| R-06 | Dependency-free production maths with exact decimals | Unchanged |
| R-07 | Settle on the 90-minute score | Unchanged |
| R-08 | Void selection = odds 1.00; an all-void bucket returns its own stake (40 / 30 / 20); a fully void portfolio follows D-33 (refunded, unranked, not a recovery) | Updated for unequal stakes; consistent with D-32 and D-33 |
| R-09 | Same as D-15 | Unchanged |
| R-11 | Routes `/challenge`, `/challenge/learn`, `/challenge/me`, `/leaderboards` | Adds the learn page |
| R-14 | 24-hour correction window before a round is final | Unchanged. **Defined 19 Nov 2026 (S-02)** |
| T-09 | **(Approved, Phase 6C architecture finalisation)** **Server-side withdrawal (new):** only before the deadline; an insert-only withdrawal record; a withdrawn entry is not in the locked set (does not count for D-28 or D-32b); the participant may submit again before the deadline. *Clarified by the owner on 20 Nov 2026: a withdrawal also clears the participant's saved predictions for that round (a fresh start, as in the browser-only flow); the withdrawn submission stays in the entry history* | The prototype withdrawal is a browser note only |
| T-10 | **(Approved, Phase 6C architecture finalisation)** **Your View storage (new):** private per user and fixture, with the Phase 6B.3 model-context stamp; never used for submission, settlement or scoring; deleted with the account | Keeps Your View educational and separate from the competition **Refined at the 6C.3 checkpoint:** one current numerical state per user, fixture and analytical context: the live Match Lab context, and each published round's frozen snapshot context (identified by the snapshot, determined on the server). Saving or resetting one context never changes another; no history is kept (D-41) |
| T-11 | **(Approved, Phase 6C architecture finalisation)** **Designation history and derived counters (new):** designations are insert-only records with a basis (`deadline`, `d32b`, `operator`) and reason; the latest is current. Championship round numbers, the counter, points and standings are derived from current designations and settlements | D-32b reassessments and corrections can never duplicate points or advance the counter twice |

## Outstanding — owner decision needed

A recommendation is not an approval. Options and rationale: the
[outstanding decision review](weekly_challenge_phase6c_decision_review.md) and the
documents linked below.

| ID | Question | Recommendation | Needed |
|---|---|---|---|
| D-29 | **Championship scoring validation (open validation requirement):** validate `points-150-75-v2` and D-32b on six to eight qualifying real weekly pools (observed voids separate from simulated scenarios). Retain D-31 unless the evidence is compelling | Run as pools accumulate | Before the first official championship |
| D-36 | Final data-retention policy | Pseudonymisation as in the database design §11; log retention 30 days; backups per provider schedule; legal review | Before launch |

## Superseded Phase 5C items

| Old ID | Old decision | Superseded by |
|---|---|---|
| C-02 | 3 buckets × 3 picks; 30/30/30/10 | C-09, C-10, C-11 |
| C-03 | All 280 arrangements shown; dominated ones disabled | C-13 |
| C-04 | Frontier chart (recovery × expected return) | C-13 |
| C-05 | Recommended = efficient with the highest recovery | C-13 |
| R-05 | Store all 280 points per submission | Design §4.3: inputs plus 8 states only |
| R-10 | Weekly ties share a rank, net only | D-26 (shared position plus averaged points) |
| R-12 | Market probability shown only in tooltips | C-09 (market probability decides the bucket and is always shown) |
| R-13 | Frontier marker and tie rules | C-13 |
| R-15 | Payout chart under the selected grouping | C-08 (kept, under the complete portfolio) |
| D-07 | Edit policy | Folded into R-04 (unchanged) |
| **D-09** | Season scoring: average net per round entered, with a qualification threshold | **C-19, C-20, D-27:** 10-round championships with recovery-gated points |
| D-10 | Market-implied expected return omitted from the MVP | C-14 (market and model shown separately) |
| D-13 | Season definition (Aug–May) | C-19 (championships of 10 completed rounds) |
| C-20 (6A.2 schedule) | 150/135/120/110/100/95/90/85/80/75, 50 outside the top ten | D-31 (`points-150-75-v2`), approved Phase 6A.3 |
| D-26 (6A.2 proposal) | Average-points weekly ties with exact fractions (e.g. 63.75) | D-26 approved: standard competition ranking, full points, integers |
| T-03, T-04 (6A.2) | Proposed opening checks and 5-entrant minimum | D-28 approved |
| T-05 (6A.2) | Points stored as exact fractions | T-05 revised: integers |
| D-28 (6A.2) | "Confirm D-26, D-27, T-03 and T-04" | D-26, D-27, D-28 approved |
| D-30 (6A.2) | Copy for a championship cut short | D-30 approved: pause, never shorten |
| D-14 | Merge Phase 5B research | Not needed: 6A.1/6A.2 research is stdlib-only and self-contained |
