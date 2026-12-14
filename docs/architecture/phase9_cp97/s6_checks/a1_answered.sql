-- CP9.7 Stage 4F (C4): has the waiting point been answered IN THIS SESSION, on THIS match's
-- sealed research? Scoped to the owner, the fixture, the sealed run (record hash), the
-- point id and the session start. Corrects the S5V false PASS, which matched an "A1"
-- assessment from an unrelated, older discussion.
-- psql variables: owner (uuid), fixture (id), sealed (record hash), point (e.g. A1),
-- since (session start, timestamptz). Read-only.
SELECT CASE WHEN count(*) >= 1
            THEN 'PASS  point ' || :'point' || ' answered by an assessment in this session'
            ELSE 'NONE  no assessment answered point ' || :'point' || ' in this session' END
  FROM match_research.judgement_rounds j
  JOIN match_research.judgement_threads t ON t.id = j.thread_id
  JOIN match_research.runs r ON r.id = t.run_id
 WHERE t.user_id = CAST(:'owner' AS uuid)
   AND r.user_id = CAST(:'owner' AS uuid)
   AND r.fixture_id = CAST(:'fixture' AS bigint)
   AND r.record_hash = :'sealed'
   AND j.kind = 'assessment'
   AND j.content->>'argument_id' = :'point'
   AND j.created_at >= CAST(:'since' AS timestamptz);
