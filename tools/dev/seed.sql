-- Test data for tools/. Fixed times (UTC), 2026-12-23 00:00 to 06:00.
-- Story: a deploy at 03:55 slows ingestion from 04:00 to 05:00, and the
-- 04:30 ETL run fails.
SET timezone = 'UTC';

CREATE TABLE scan_events (
  event_id    BIGINT PRIMARY KEY,
  package_id  TEXT NOT NULL,
  hub_id      TEXT NOT NULL,
  event_type  TEXT NOT NULL,
  event_ts    TIMESTAMPTZ NOT NULL,
  ingested_ts TIMESTAMPTZ NOT NULL
);
CREATE TABLE shipments (
  package_id   TEXT PRIMARY KEY,
  origin_hub   TEXT NOT NULL,
  dest_hub     TEXT NOT NULL,
  promised_ts  TIMESTAMPTZ NOT NULL,
  eta_ts       TIMESTAMPTZ,
  delivered_ts TIMESTAMPTZ
);
CREATE TABLE etl_runs (
  run_id         BIGINT PRIMARY KEY,
  started_ts     TIMESTAMPTZ NOT NULL,
  finished_ts    TIMESTAMPTZ,
  status         TEXT NOT NULL,
  rows_processed INTEGER,
  error          TEXT
);

-- 360 shipments, one delivered per minute. Every 10th is 30 minutes late.
INSERT INTO shipments
SELECT 'PKG' || lpad(n::text, 6, '0'),
       (ARRAY['MAA','DEL','BOM','BLR'])[n % 4 + 1],
       (ARRAY['BLR','MAA','DEL','BOM'])[n % 4 + 1],
       d.ts + CASE WHEN n % 10 = 0 THEN interval '-30 minutes' ELSE interval '1 hour' END,
       d.ts, d.ts
FROM generate_series(0, 359) AS n
CROSS JOIN LATERAL (SELECT timestamptz '2026-12-23 00:00Z' + n * interval '1 minute' AS ts) AS d;

-- One package that was promised at 05:02 and never delivered.
INSERT INTO shipments VALUES
  ('PKG000360', 'MAA', 'BLR', '2026-12-23 05:02Z', '2026-12-23 07:00Z', NULL);

-- 2160 scans, one every 10 seconds. Lag is 5 s, or 300 s from 04:00 to 05:00.
INSERT INTO scan_events
SELECT n + 1, 'PKG' || lpad((n % 360)::text, 6, '0'),
       (ARRAY['MAA','DEL','BOM','BLR'])[n % 4 + 1],
       (ARRAY['PICKUP','ARRIVED','DEPARTED','DELIVERED'])[n % 4 + 1],
       e.ts,
       e.ts + CASE WHEN e.ts >= '2026-12-23 04:00Z' AND e.ts < '2026-12-23 05:00Z'
                   THEN interval '300 seconds' ELSE interval '5 seconds' END
FROM generate_series(0, 2159) AS n
CROSS JOIN LATERAL (SELECT timestamptz '2026-12-23 00:00Z' + n * interval '10 seconds' AS ts) AS e;

-- One ETL run every 30 minutes. The error holds fake secrets to test masking.
INSERT INTO etl_runs
SELECT n + 1, r.ts, r.ts + interval '2 minutes',
       CASE WHEN n = 9 THEN 'failed' ELSE 'success' END,
       CASE WHEN n = 9 THEN 0 ELSE 180 END,
       CASE WHEN n = 9 THEN 'timeout waiting for fresh scans via '
         || 'postgresql://etl_user:Sup3rFake@db:5432/traceroute; contact oncall@example.com' END
FROM generate_series(0, 11) AS n
CROSS JOIN LATERAL (SELECT timestamptz '2026-12-23 00:00Z' + n * interval '30 minutes' AS ts) AS r;

CREATE ROLE app_writer LOGIN PASSWORD 'dev_writer_password';
CREATE ROLE agent_reader LOGIN PASSWORD 'dev_reader_password';
REVOKE TEMPORARY ON DATABASE traceroute FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO app_writer, agent_reader;
GRANT SELECT, INSERT, UPDATE, DELETE ON scan_events, shipments, etl_runs TO app_writer;
GRANT SELECT ON scan_events, shipments, etl_runs TO agent_reader;
