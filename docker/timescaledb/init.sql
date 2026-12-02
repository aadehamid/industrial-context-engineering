-- OT-side TimescaleDB historian schema (charter §4, §14 N9, N10, N11, N16, N20).
-- Zone placement: OT L3 historian (strictly separate from IT-side ods_core per N16).

CREATE EXTENSION IF NOT EXISTS timescaledb;

CREATE SCHEMA IF NOT EXISTS ts_historian;

-- Canonical metric registry metadata needed for N11 gap-fill and Grafana drilldowns.
CREATE TABLE IF NOT EXISTS ts_historian.metric_registry (
    metric_id TEXT PRIMARY KEY,
    enterprise TEXT NOT NULL,
    site TEXT NOT NULL,
    area TEXT NOT NULL,
    production_unit TEXT NOT NULL,
    equipment_class TEXT NOT NULL,
    equipment_id TEXT NOT NULL,
    metric_name TEXT NOT NULL,
    uns_topic TEXT NOT NULL UNIQUE,
    unece_unit TEXT NOT NULL,
    interpolation_type TEXT NOT NULL CHECK (interpolation_type IN ('step', 'linear')),
    source_cadence_seconds INTEGER NOT NULL CHECK (source_cadence_seconds > 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- N9: idempotent append-only hypertable with UNIQUE (ts, metric_id) for ON CONFLICT DO NOTHING.
-- N10: canonical four-state quality enum (Good / Uncertain / Bad / Stale + reason).
CREATE TABLE IF NOT EXISTS ts_historian.telemetry (
    ts TIMESTAMPTZ NOT NULL,
    metric_id TEXT NOT NULL,
    value DOUBLE PRECISION,
    unece_unit TEXT NOT NULL,
    quality TEXT NOT NULL CHECK (quality IN ('Good', 'Uncertain', 'Bad', 'Stale')),
    quality_reason TEXT,
    is_historical BOOLEAN NOT NULL DEFAULT FALSE,
    source_group_id TEXT NOT NULL,
    source_node_id TEXT NOT NULL,
    source_device_id TEXT NOT NULL,
    bd_seq INTEGER,
    PRIMARY KEY (ts, metric_id)
);

SELECT create_hypertable(
    'ts_historian.telemetry',
    'ts',
    chunk_time_interval => INTERVAL '1 day',
    if_not_exists => TRUE
);

-- N11: compression policy with delay (7 days) exceeding the 24-hour store-and-forward outage drill (N12).
ALTER TABLE ts_historian.telemetry SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'metric_id',
    timescaledb.compress_orderby = 'ts DESC'
);

SELECT add_compression_policy('ts_historian.telemetry', INTERVAL '7 days', if_not_exists => TRUE);
SELECT add_retention_policy('ts_historian.telemetry', INTERVAL '90 days', if_not_exists => TRUE);

-- Latest live non-historical state per metric (N9 ignores replays; N10 flips to Stale on NDEATH).
CREATE TABLE IF NOT EXISTS ts_historian.current_state (
    metric_id TEXT PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL,
    value DOUBLE PRECISION,
    unece_unit TEXT NOT NULL,
    quality TEXT NOT NULL CHECK (quality IN ('Good', 'Uncertain', 'Bad', 'Stale')),
    quality_reason TEXT,
    source_group_id TEXT NOT NULL,
    source_node_id TEXT NOT NULL,
    source_device_id TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- N20: ISA-18.2 / IEC 62682 alarm and event history.
CREATE TABLE IF NOT EXISTS ts_historian.events (
    event_id BIGSERIAL,
    ts TIMESTAMPTZ NOT NULL,
    metric_id TEXT NOT NULL,
    priority TEXT NOT NULL CHECK (priority IN ('Critical', 'High', 'Medium', 'Low')),
    alarm_state TEXT NOT NULL CHECK (alarm_state IN ('Normal', 'Unack-Alarm', 'Acked', 'RTN-Unack')),
    source_rule TEXT NOT NULL,
    value DOUBLE PRECISION,
    detail TEXT,
    PRIMARY KEY (ts, event_id)
);

SELECT create_hypertable(
    'ts_historian.events',
    'ts',
    chunk_time_interval => INTERVAL '7 days',
    if_not_exists => TRUE
);

-- N10 & N11: 1-minute continuous aggregate over Good samples only (dashboards/SPC query rollups).
CREATE MATERIALIZED VIEW IF NOT EXISTS ts_historian.telemetry_1m
WITH (timescaledb.continuous) AS
SELECT
    time_bucket(INTERVAL '1 minute', ts) AS bucket,
    metric_id,
    AVG(value) AS avg_value,
    MIN(value) AS min_value,
    MAX(value) AS max_value,
    COUNT(*) AS sample_count
FROM ts_historian.telemetry
WHERE quality = 'Good'
GROUP BY bucket, metric_id
WITH NO DATA;

SELECT add_continuous_aggregate_policy(
    'ts_historian.telemetry_1m',
    start_offset => INTERVAL '1 day',
    end_offset => INTERVAL '1 minute',
    schedule_interval => INTERVAL '1 minute',
    if_not_exists => TRUE
);

SELECT add_retention_policy('ts_historian.telemetry_1m', INTERVAL '365 days', if_not_exists => TRUE);

-- N11: documented gap-fill query helper honoring per-metric step (locf) vs linear (interpolate) semantics.
CREATE OR REPLACE FUNCTION ts_historian.gapfilled_series(
    p_metric_id TEXT,
    p_start TIMESTAMPTZ,
    p_end TIMESTAMPTZ,
    p_bucket INTERVAL DEFAULT INTERVAL '1 minute'
)
RETURNS TABLE (
    bucket TIMESTAMPTZ,
    value DOUBLE PRECISION,
    interpolation_mode TEXT
)
LANGUAGE plpgsql
STABLE
AS $$
DECLARE
    v_mode TEXT;
BEGIN
    SELECT COALESCE(interpolation_type, 'linear')
      INTO v_mode
      FROM ts_historian.metric_registry
     WHERE metric_id = p_metric_id;

    IF v_mode IS NULL THEN
        v_mode := 'linear';
    END IF;

    IF v_mode = 'step' THEN
        RETURN QUERY
        SELECT
            time_bucket_gapfill(p_bucket, t.ts, p_start, p_end) AS bucket,
            locf(
                AVG(t.value),
                (
                    SELECT prev.value
                    FROM ts_historian.telemetry prev
                    WHERE prev.metric_id = p_metric_id
                      AND prev.quality = 'Good'
                      AND prev.value IS NOT NULL
                      AND prev.ts < p_start
                    ORDER BY prev.ts DESC
                    LIMIT 1
                )
            ) AS value,
            v_mode AS interpolation_mode
        FROM ts_historian.telemetry t
        WHERE t.metric_id = p_metric_id
          AND t.quality = 'Good'
          AND t.ts >= p_start
          AND t.ts < p_end
        GROUP BY 1
        ORDER BY 1;
    ELSE
        RETURN QUERY
        SELECT
            time_bucket_gapfill(p_bucket, t.ts, p_start, p_end) AS bucket,
            interpolate(
                AVG(t.value),
                (
                    SELECT (prev.ts, prev.value)
                    FROM ts_historian.telemetry prev
                    WHERE prev.metric_id = p_metric_id
                      AND prev.quality = 'Good'
                      AND prev.value IS NOT NULL
                      AND prev.ts < p_start
                    ORDER BY prev.ts DESC
                    LIMIT 1
                ),
                (
                    SELECT (nxt.ts, nxt.value)
                    FROM ts_historian.telemetry nxt
                    WHERE nxt.metric_id = p_metric_id
                      AND nxt.quality = 'Good'
                      AND nxt.value IS NOT NULL
                      AND nxt.ts >= p_end
                    ORDER BY nxt.ts ASC
                    LIMIT 1
                )
            ) AS value,
            v_mode AS interpolation_mode
        FROM ts_historian.telemetry t
        WHERE t.metric_id = p_metric_id
          AND t.quality = 'Good'
          AND t.ts >= p_start
          AND t.ts < p_end
        GROUP BY 1
        ORDER BY 1;
    END IF;
END;
$$;
