"""Production research provider transport (Phase 9 CP9.5-B).

``openai_responses`` is the OpenAI Responses API adapter (optional ``lucy`` extra; the
``openai`` package is imported lazily, only when a real client is built). ``workers``
bounds and supervises provider calls (deadline, cancellation, stream closure).
``pricing`` is the versioned price table. No retries happen anywhere in this package.
"""
