"""Offline research evaluation (Phase 9 CP9.5-C1).

Reuses the CP9.2 contracts and validator, the CP9.4 tools and the CP9.5-B workflow; it is
not another research framework, validator or model. Everything here is offline:

* ``cases`` - curated scripted research cases on a clearly synthetic fixture, each with
  its expected deterministic outcome and the analytical distinctions an owner reviews;
* ``report`` - the readable evaluation report for one sealed run;
* ``dry_run`` - the production workflow driven by a scripted client (no live client, no
  credentials, no paid call), plus the C2 programme and budget simulator;
* ``survey`` - read-only classification of stored upcoming fixtures by baseline state;
* ``explanations`` - golden owner-tool explanation cases (run in CP9.6).

Scripted outputs test the validator and workflow, never live model behaviour: passing
deterministic validation establishes neither factual correctness nor the right size of
a qualitative adjustment, and these cases make no claim about predictive accuracy.
"""
