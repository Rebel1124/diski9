"""Trusted server-side research workflows (Phase 9 CP9.5-B).

``investigate`` (full match research) and ``fact_check`` (bounded factual lookup) are
the only production paths that make paid provider calls, and both pass through the
per-owner budget reservation first. ``reuse`` offers sealed research as an explicit
option, never as a silent replacement.

Boundaries (F, D-5B, CP9.6 preserved): the caller supplies a ``TrustedOwner`` built
from the server-established session, never from model output; original research uses
only the market-free input from the read-only football store and the provider; it never
constructs or receives ``ResearchAnalytics``, ``OwnerTools`` or market comparison;
post-seal analytics and the market reveal remain separate trusted workflows. CP9.6
provides authenticated dispatch, conversation routing and credential provisioning.
Paid research is disabled unless explicitly enabled with a configured key.
"""
