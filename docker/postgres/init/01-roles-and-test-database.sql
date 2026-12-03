-- Runs once, when the local volume is first created (docker compose up).
-- Creates the separate test database and the runtime role that receives the
-- restricted privileges granted by the competition migrations.
CREATE DATABASE diski9_test;

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'diski9_app') THEN
    -- NOLOGIN: local development connects as the owner; deployments create a
    -- login user and GRANT diski9_app to it (docs/backend.md).
    CREATE ROLE diski9_app NOLOGIN;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'diski9_research') THEN
    -- the research worker's privileges on the match_research schema (Phase 9 CP9.2-C);
    -- deployments create its login user under the Phase 6 approvals
    CREATE ROLE diski9_research NOLOGIN;
  END IF;
END $$;
