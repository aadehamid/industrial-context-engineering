# docker — infrastructure as a learning artifact

Compose files and per-service configs land here one phase at a time as each service
begins (charter §4, §8.2, §13.8, §14 N9–N11, N16, N20–N22).

## Active profile: `ot-core` (Phase 2 N22 broker + Phase 3 OT historian)

Start the authenticated Mosquitto broker, OT-side TimescaleDB historian, and Grafana OSS:

```sh
docker compose --env-file docker/.env.example -f docker/docker-compose.yml --profile ot-core up -d
```

Services in `ot-core` (all bound strictly to `127.0.0.1` on `ot_edge_net`, `lab.zone=ot-l3`):

- `mosquitto` (`eclipse-mosquitto:2.0.21`, `128m`, port `${ICE_MOSQUITTO_PORT:-1883}`):
  enforces charter §14 N22 authentication (`allow_anonymous false`, password file
  generated at container boot by `docker/mosquitto/entrypoint.sh`) and least-privilege
  topic ACLs (`docker/mosquitto/acl.conf`).
- `timescaledb` (`timescale/timescaledb:2.17.2-pg16`, `512m`, port `${ICE_TIMESCALE_PORT:-5433}`):
  OT-side historian (`ts_historian` schema initialized by `docker/timescaledb/init.sql`)
  with `UNIQUE (ts, metric_id)` hypertable idempotency (N9), canonical four-state
  quality enum (N10), 1-minute `Good`-only continuous aggregate and `time_bucket_gapfill()`
  helper (N11), and ISA-18.2 `events` table (N20).
- `grafana` (`grafana/grafana-oss:11.4.0`, `256m`, port `${ICE_GRAFANA_PORT:-3001}`):
  provisioned with the `ICE TimescaleDB` datasource and the
  `ICE OT Historian & ISA-18.2 Alarm Overview` dashboard (`docker/grafana/provisioning/`).

Later profiles (`streaming`, `analytics`, `enterprise`, `ml`) remain staged until their
corresponding phases begin.
