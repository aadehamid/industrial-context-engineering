"""Formal verification & live tests for N22 Mosquitto ACLs and Phase 3 OT historian/alerting."""

from __future__ import annotations

import itertools
import json
import os
import random
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
import pytest
import yaml
from paho.mqtt.enums import CallbackAPIVersion

from scada_harmonizer.datagen.plc_mapping.models import (
    CONTRACT_RELEASE,
    GovernanceMetadata,
    InterpolationType,
    MappingTable,
    MetricMapping,
    QualityMap,
    SiteBinding,
    UneceUnitCode,
    load_units_yaml,
)
from scada_harmonizer.datagen.records import Quality
from scada_harmonizer.datagen.sparkplug.contracts import (
    SparkplugControlMetricContract,
    SparkplugDataType,
    SparkplugEdgeSessionContract,
    SparkplugHostStateContract,
    SparkplugMessageType,
    SparkplugMetricContract,
)
from scada_harmonizer.runtime import (
    AlarmRule,
    AlarmState,
    HarmonizationPipeline,
    HistorianRecord,
    InMemoryHistorianSink,
    Isa182AlarmEngine,
    LiveMqttHistorianRunner,
    MqttBrokerConfig,
    PahoMqttTransport,
    RawSiteObservation,
    SparkplugHistorianConsumer,
    SparkplugUnsPublisher,
    TimescaleDbHistorianSink,
    format_timescale_upsert_sql,
    load_mosquitto_acl,
    mqtt_pattern_subset_of,
    mqtt_topic_matches,
    parse_mosquitto_acl,
    stream_observations_to_broker,
    verify_n22_invariants,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DOCKER_DIR = REPO_ROOT / "docker"
ACL_PATH = DOCKER_DIR / "mosquitto" / "acl.conf"
MOSQUITTO_CONF_PATH = DOCKER_DIR / "mosquitto" / "mosquitto.conf"
COMPOSE_PATH = DOCKER_DIR / "docker-compose.yml"
TIMESCALE_INIT_PATH = DOCKER_DIR / "timescaledb" / "init.sql"
GRAFANA_DS_PATH = DOCKER_DIR / "grafana" / "provisioning" / "datasources" / "timescaledb.yaml"
GRAFANA_DASH_PATH = DOCKER_DIR / "grafana" / "provisioning" / "dashboards" / "ice_ot_historian.json"
UNITS_YAML = REPO_ROOT / "config" / "mappings" / "units.yaml"


def _two_site_mapping() -> MappingTable:
    """Enterprise-agnostic two-site mapping fixture exercising site_a and site_b ACL scopes."""
    return MappingTable(
        schema_version="1.0.0",
        contract_release=CONTRACT_RELEASE,
        metrics=[
            MetricMapping(
                friendly_name="reactor_pressure",
                source_dataset="synthetic_plant",
                drawing_tag="PT-101",
                parent_equipment="R-101",
                drawing_provenance="drawing",
                enterprise="enterprise",
                area="area-1",
                production_unit="unit-1",
                equipment_class="reactor",
                equipment_id="R-101",
                sparkplug_metric_path="R-101/Pressure",
                unit=UneceUnitCode.KPA,
                interpolation_type=InterpolationType.LINEAR,
                source_cadence="60s",
                governance=GovernanceMetadata(
                    owner="ot-platform",
                    definition="Reactor R-101 pressure conformed to canonical kPa.",
                    lineage="synthetic_plant#reactor_pressure",
                ),
                sites=[
                    SiteBinding(
                        site_id="site_a",
                        plc_vendor="opc-ua",
                        plc_tag="SITEA.R101.PT101.PV",
                        raw_representation="eu_float",
                        source_unit=UneceUnitCode.BAR,
                        quality_map=QualityMap(
                            protocol="opcua",
                            status_map={
                                "0": Quality.GOOD,
                                "1": Quality.UNCERTAIN,
                                "2": Quality.BAD,
                                "3": Quality.STALE,
                            },
                        ),
                    ),
                    SiteBinding(
                        site_id="site_b",
                        plc_vendor="siemens",
                        plc_tag="SITEB.R101.PT101.PV",
                        raw_representation="eu_float",
                        source_unit=UneceUnitCode.KPA,
                        quality_map=QualityMap(
                            protocol="opcua",
                            status_map={
                                "0": Quality.GOOD,
                                "1": Quality.UNCERTAIN,
                                "2": Quality.BAD,
                                "3": Quality.STALE,
                            },
                        ),
                    ),
                ],
            )
        ],
    )


def test_formal_n22_acl_policy_verifies_committed_acl_and_rejects_mutations() -> None:
    """Exhaustive check of charter §14 N22 least-privilege invariants on acl.conf."""
    policy = load_mosquitto_acl(ACL_PATH)
    edges = {"edge_site_a": ("enterprise", "site_a"), "edge_site_b": ("enterprise", "site_b")}
    assert verify_n22_invariants(policy, edge_publishers=edges) == []

    # MQTT 3.1.1 §4.7.2 `$`-prefix rule: `#` must not match `$SYS/...`, explicit `$SYS` must.
    assert mqtt_topic_matches("#", "$SYS/broker/version") is False
    assert mqtt_topic_matches("$SYS/broker/version", "$SYS/broker/version") is True
    assert policy.allows("historian_consumer", "read", "$SYS/broker/version") is True
    assert policy.allows("historian_consumer", "write", "$SYS/broker/version") is False

    # Negative formal mutations: every broken policy must be rejected.
    base_text = ACL_PATH.read_text(encoding="utf-8")

    # 1. Anonymous global topic rule fails closed at parse time.
    with pytest.raises(ValueError, match="global anonymous"):
        parse_mosquitto_acl("topic read #\n" + base_text)

    # 2. Granting edge_site_a write on spBv1.0/STATE/# must be caught.
    bad_state = parse_mosquitto_acl(
        base_text.replace("user edge_site_a\n", "user edge_site_a\ntopic write spBv1.0/STATE/#\n")
    )
    assert any("STATE" in v for v in verify_n22_invariants(bad_state, edge_publishers=edges))

    # 3. Granting historian_consumer any write must be caught.
    bad_hist = parse_mosquitto_acl(
        base_text.replace(
            "user historian_consumer\n",
            "user historian_consumer\ntopic write enterprise/site_a/#\n",
        )
    )
    assert any(
        "historian_consumer" in v for v in verify_n22_invariants(bad_hist, edge_publishers=edges)
    )

    # 4. Granting edge_site_a write to site_b or DCMD must be caught.
    bad_cross = parse_mosquitto_acl(
        base_text.replace(
            "user edge_site_a\n",
            "user edge_site_a\ntopic write spBv1.0/enterprise:site_b/DDATA/#\n"
            "topic write spBv1.0/enterprise:site_a/DCMD/#\n",
        )
    )
    cross_violations = verify_n22_invariants(bad_cross, edge_publishers=edges)
    assert any("command" in v for v in cross_violations)
    assert any("foreign" in v for v in cross_violations)

    # 5. Rule-level containment catches arbitrary out-of-scope write grants (`untested/secret/#`).
    assert mqtt_pattern_subset_of("spBv1.0/STATE/host-1", "spBv1.0/STATE/#") is True
    assert mqtt_pattern_subset_of("untested/secret/#", "spBv1.0/STATE/#") is False
    bad_secret_hist = parse_mosquitto_acl(
        base_text.replace(
            "user historian_consumer\n",
            "user historian_consumer\ntopic write untested/secret/#\n",
        )
    )
    assert any(
        "untested/secret/#" in v
        for v in verify_n22_invariants(bad_secret_hist, edge_publishers=edges)
    )
    bad_secret_edge = parse_mosquitto_acl(
        base_text.replace(
            "user edge_site_a\n",
            "user edge_site_a\ntopic write untested/secret/#\n",
        )
    )
    assert any(
        "untested/secret/#" in v
        for v in verify_n22_invariants(bad_secret_edge, edge_publishers=edges)
    )


def test_formal_historian_n9_n10_n11_invariants_across_random_and_exhaustive_traces() -> None:
    """Property-based verification of N9 idempotency/monotonicity, N10 NDEATH, and N11 gap-fill."""
    rng = random.Random(20261202)
    sink = InMemoryHistorianSink()
    sink.register_interpolation("m_linear", InterpolationType.LINEAR)
    sink.register_interpolation("m_step", InterpolationType.STEP)

    # Generate 200 mixed live + historical + duplicate + out-of-order deliveries across two nodes.
    expected_unique_keys: set[tuple[int, str]] = set()
    max_live_ts: dict[str, int] = {}

    for step in range(200):
        metric_id = "m_linear" if step % 2 == 0 else "m_step"
        node_id = "node-a" if metric_id == "m_linear" else "node-b"
        ts = 1_764_460_800_000 + rng.randint(0, 25) * 60_000
        is_hist = rng.random() < 0.35
        quality = rng.choice([Quality.GOOD, Quality.GOOD, Quality.GOOD, Quality.UNCERTAIN])
        rec = HistorianRecord(
            ts_utc_ms=ts,
            metric_id=metric_id,
            value=100.0 + (step % 17),
            unece_unit=UneceUnitCode.KPA,
            quality=quality,
            is_historical=is_hist,
            source_group_id="enterprise:site_a",
            source_node_id=node_id,
            source_device_id="R-101",
            bd_seq=0,
        )
        first = sink.insert_telemetry(rec)
        # Re-delivering exact duplicate must ALWAYS return False (N9 idempotency).
        second = sink.insert_telemetry(rec)
        assert second is False
        assert first == ((ts, metric_id) not in expected_unique_keys)
        expected_unique_keys.add((ts, metric_id))

        if first and not is_hist:
            prev = max_live_ts.get(metric_id, -1)
            if ts >= prev:
                max_live_ts[metric_id] = ts

        # Invariant: current_state ts NEVER regresses and NEVER reflects historical-only rows.
        if metric_id in max_live_ts:
            assert sink.current_state[metric_id].ts_utc_ms == max_live_ts[metric_id]

    assert sink.telemetry_count == len(expected_unique_keys)

    # N10 NDEATH invariant: node-a death marks ONLY node-a metrics STALE; node-b stays untouched.
    node_b_before = sink.current_state["m_step"]
    stale_count = sink.mark_node_stale(
        source_group_id="enterprise:site_a",
        source_node_id="node-a",
        ts_utc_ms=1_764_465_000_000,
    )
    assert stale_count == 1
    assert sink.current_state["m_linear"].quality == Quality.STALE
    assert sink.current_state["m_linear"].quality_reason == "NDEATH"
    assert sink.current_state["m_step"] == node_b_before

    # N11 gap-fill exact check: step (locf) vs linear (interpolate) over Good samples only.
    gf_sink = InMemoryHistorianSink()
    gf_sink.register_interpolation("lin", InterpolationType.LINEAR)
    gf_sink.register_interpolation("stp", InterpolationType.STEP)
    t0 = 1_764_460_800_000
    for mid in ("lin", "stp"):
        gf_sink.insert_telemetry(
            HistorianRecord(
                ts_utc_ms=t0,
                metric_id=mid,
                value=10.0,
                unece_unit=UneceUnitCode.KPA,
                quality=Quality.GOOD,
                source_group_id="g",
                source_node_id="n",
                source_device_id="d",
            )
        )
        # Bad sample in middle bucket MUST be excluded from Good-only gapfill (N10).
        gf_sink.insert_telemetry(
            HistorianRecord(
                ts_utc_ms=t0 + 60_000,
                metric_id=mid,
                value=9999.0,
                unece_unit=UneceUnitCode.KPA,
                quality=Quality.BAD,
                source_group_id="g",
                source_node_id="n",
                source_device_id="d",
            )
        )
        gf_sink.insert_telemetry(
            HistorianRecord(
                ts_utc_ms=t0 + 120_000,
                metric_id=mid,
                value=30.0,
                unece_unit=UneceUnitCode.KPA,
                quality=Quality.GOOD,
                source_group_id="g",
                source_node_id="n",
                source_device_id="d",
            )
        )

    lin_pts = gf_sink.gapfill_series("lin", start_utc_ms=t0, end_utc_ms=t0 + 180_000)
    stp_pts = gf_sink.gapfill_series("stp", start_utc_ms=t0, end_utc_ms=t0 + 180_000)
    assert [p.value for p in lin_pts] == [
        pytest.approx(10.0),
        pytest.approx(20.0),
        pytest.approx(30.0),
    ]
    assert [p.value for p in stp_pts] == [
        pytest.approx(10.0),
        pytest.approx(10.0),
        pytest.approx(30.0),
    ]

    # SQL helper emits parameterized ON CONFLICT (ts, metric_id) DO NOTHING.
    sql, params = format_timescale_upsert_sql(gf_sink.telemetry_records[0])
    assert "ON CONFLICT (ts, metric_id) DO NOTHING" in sql
    assert len(params) == 11


def test_formal_isa182_alarm_state_machine_and_chattering_guard() -> None:
    """Exhaustively verify ISA-18.2 4-state transitions, deadband, delays, and N9/N10 guards."""
    rule = AlarmRule(
        rule_id="R101_HI_PRESS",
        metric_id="enterprise:site_a/R-101/R-101/Pressure",
        priority="High",
        high_limit=1500.0,
        deadband=50.0,  # clears at <= 1450.0
        on_delay_ms=10_000,
        off_delay_ms=10_000,
    )
    engine = Isa182AlarmEngine([rule])
    t0 = 1_764_460_800_000

    def _rec(
        offset_ms: int,
        val: float,
        *,
        quality: Quality = Quality.GOOD,
        is_historical: bool = False,
    ) -> HistorianRecord:
        return HistorianRecord(
            ts_utc_ms=t0 + offset_ms,
            metric_id=rule.metric_id,
            value=val,
            unece_unit=UneceUnitCode.KPA,
            quality=quality,
            is_historical=is_historical,
            source_group_id="enterprise:site_a",
            source_node_id="node-a",
            source_device_id="R-101",
        )

    # Historical and non-Good spikes must NEVER trigger alarms (N9/N10).
    assert engine.evaluate(_rec(0, 2000.0, is_historical=True)) == []
    assert engine.evaluate(_rec(20_000, 2000.0, is_historical=True)) == []
    assert engine.evaluate(_rec(25_000, 2000.0, quality=Quality.STALE)) == []
    assert engine.evaluate(_rec(40_000, 2000.0, quality=Quality.BAD)) == []
    assert engine.state_of(rule.rule_id) == AlarmState.NORMAL

    # Brief spike shorter than on_delay_ms (5s < 10s) must be suppressed by chattering guard.
    assert engine.evaluate(_rec(50_000, 1550.0)) == []
    assert engine.evaluate(_rec(55_000, 1400.0)) == []
    assert engine.state_of(rule.rule_id) == AlarmState.NORMAL

    # Sustained high >= 10s activates Normal -> Unack-Alarm.
    assert engine.evaluate(_rec(60_000, 1510.0)) == []
    evs = engine.evaluate(_rec(70_000, 1520.0))
    assert len(evs) == 1 and evs[0].alarm_state == AlarmState.UNACK_ALARM
    assert engine.state_of(rule.rule_id) == AlarmState.UNACK_ALARM

    # Value inside deadband (1475 > 1450) does NOT clear.
    assert engine.evaluate(_rec(80_000, 1475.0)) == []
    assert engine.evaluate(_rec(95_000, 1460.0)) == []
    assert engine.state_of(rule.rule_id) == AlarmState.UNACK_ALARM

    # Clear sustained >= 10s while unacked transitions Unack-Alarm -> RTN-Unack.
    assert engine.evaluate(_rec(100_000, 1440.0)) == []
    evs = engine.evaluate(_rec(110_000, 1430.0))
    assert len(evs) == 1 and evs[0].alarm_state == AlarmState.RTN_UNACK

    # Operator ack on RTN-Unack transitions RTN-Unack -> Normal.
    ack_ev = engine.acknowledge(rule.rule_id, ts_utc_ms=115_000)
    assert ack_ev.alarm_state == AlarmState.NORMAL
    assert engine.state_of(rule.rule_id) == AlarmState.NORMAL

    # Second cycle: Normal -> Unack-Alarm -> Acked -> Normal.
    assert engine.evaluate(_rec(120_000, 1600.0)) == []
    assert len(engine.evaluate(_rec(130_000, 1600.0))) == 1
    assert engine.acknowledge(rule.rule_id, ts_utc_ms=t0 + 135_000).alarm_state == AlarmState.ACKED
    assert engine.evaluate(_rec(140_000, 1400.0)) == []
    clear_evs = engine.evaluate(_rec(150_000, 1400.0))
    assert len(clear_evs) == 1 and clear_evs[0].alarm_state == AlarmState.NORMAL

    # EEMUA-191 10-minute alarm rate counts both Unack-Alarm activations in the window.
    assert engine.eemua_191_alarm_rate_10m(as_of_utc_ms=t0 + 160_000) == 2

    # Exhaustive check over all 4 states x {high, clear, ack}: no illegal transition ever occurs.
    allowed_edges = {
        (AlarmState.NORMAL, AlarmState.UNACK_ALARM),
        (AlarmState.UNACK_ALARM, AlarmState.ACKED),
        (AlarmState.UNACK_ALARM, AlarmState.RTN_UNACK),
        (AlarmState.ACKED, AlarmState.NORMAL),
        (AlarmState.RTN_UNACK, AlarmState.NORMAL),
        (AlarmState.RTN_UNACK, AlarmState.UNACK_ALARM),
    }
    fast_rule = AlarmRule(
        rule_id="FAST", metric_id="m", high_limit=10.0, deadband=2.0, on_delay_ms=0, off_delay_ms=0
    )
    for actions in itertools.product(("high", "clear", "ack"), repeat=4):
        eng = Isa182AlarmEngine([fast_rule])
        t = 1000
        for act in actions:
            prev = eng.state_of("FAST")
            t += 1000
            if act == "high":
                eng.evaluate(
                    HistorianRecord(
                        ts_utc_ms=t,
                        metric_id="m",
                        value=12.0,
                        unece_unit=UneceUnitCode.KPA,
                        quality=Quality.GOOD,
                        source_group_id="g",
                        source_node_id="n",
                        source_device_id="d",
                    )
                )
            elif act == "clear":
                eng.evaluate(
                    HistorianRecord(
                        ts_utc_ms=t,
                        metric_id="m",
                        value=5.0,
                        unece_unit=UneceUnitCode.KPA,
                        quality=Quality.GOOD,
                        source_group_id="g",
                        source_node_id="n",
                        source_device_id="d",
                    )
                )
            else:
                if prev in (AlarmState.UNACK_ALARM, AlarmState.RTN_UNACK):
                    eng.acknowledge("FAST", ts_utc_ms=t)
                else:
                    with pytest.raises(ValueError):
                        eng.acknowledge("FAST", ts_utc_ms=t)
            nxt = eng.state_of("FAST")
            if nxt != prev:
                assert (prev, nxt) in allowed_edges


def test_docker_compose_timescaledb_and_grafana_n22_n11_structure() -> None:
    """Validate Docker Compose ot-core profile, zone labels, loopback ports, SQL DDL, & Grafana."""
    compose = yaml.safe_load(COMPOSE_PATH.read_text(encoding="utf-8"))
    services = compose["services"]
    assert set(services.keys()) == {"mosquitto", "timescaledb", "grafana"}

    for name, svc in services.items():
        assert svc["profiles"] == ["ot-core"], f"{name} must belong to ot-core profile"
        assert "mem_limit" in svc, f"{name} must declare mem_limit"
        assert "lab.zone" in svc["labels"], f"{name} must declare lab.zone label (N21)"
        for mapping in svc["ports"]:
            assert str(mapping).startswith("127.0.0.1:"), f"{name} port must bind loopback only"

    mosq_conf = MOSQUITTO_CONF_PATH.read_text(encoding="utf-8")
    assert "allow_anonymous false" in mosq_conf
    assert "password_file" in mosq_conf
    assert "acl_file" in mosq_conf

    sql = TIMESCALE_INIT_PATH.read_text(encoding="utf-8")
    for required in (
        "CREATE EXTENSION IF NOT EXISTS timescaledb",
        "CREATE SCHEMA IF NOT EXISTS ts_historian",
        "PRIMARY KEY (ts, metric_id)",
        "create_hypertable",
        "add_compression_policy",
        "ts_historian.telemetry_1m",
        "time_bucket_gapfill",
        "locf(",
        "interpolate(",
        "Unack-Alarm",
    ):
        assert required in sql, f"init.sql missing charter requirement: {required}"

    ds = yaml.safe_load(GRAFANA_DS_PATH.read_text(encoding="utf-8"))
    assert ds["datasources"][0]["uid"] == "ice-timescaledb"
    assert ds["datasources"][0]["jsonData"]["timescaledb"] is True

    dash = json.loads(GRAFANA_DASH_PATH.read_text(encoding="utf-8"))
    assert len(dash["panels"]) == 4
    sql_panels = [p["targets"][0]["rawSql"] for p in dash["panels"]]
    assert any("gapfilled_series" in s and "ts_historian.current_state" in s for s in sql_panels)
    assert any("alarms_per_10m" in s for s in sql_panels)

    # Verify docker/mosquitto/entrypoint.sh fails closed when required env vars are absent.
    entrypoint = DOCKER_DIR / "mosquitto" / "entrypoint.sh"
    res = subprocess.run(
        ["/bin/sh", str(entrypoint)],
        env={"PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode != 0
    assert "must be set" in res.stderr


def test_timescaledb_sink_sql_historical_replay_boundary_gapfill_and_alarm_shelving() -> None:
    """Verify TimescaleDbHistorianSink SQL, N9 replay guards, N11 boundaries, and N20 shelving."""

    class _FakeCursor:
        def __init__(
            self,
            log: list[tuple[str, tuple[Any, ...]]],
            next_row: tuple[Any, ...] | None,
            rows: list[tuple[Any, ...]],
        ) -> None:
            self._log = log
            self._next_row = next_row
            self._rows = rows
            self.rowcount = 2

        def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
            self._log.append((query, params))

        def fetchone(self) -> tuple[Any, ...] | None:
            return self._next_row

        def fetchall(self) -> list[tuple[Any, ...]]:
            return list(self._rows)

        def __enter__(self) -> _FakeCursor:
            return self

        def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
            return None

    class _FakeConn:
        def __init__(self) -> None:
            self.log: list[tuple[str, tuple[Any, ...]]] = []
            self.commits = 0
            self.next_row: tuple[Any, ...] | None = (1,)
            self.stale_rows: list[tuple[Any, ...]] = []

        def cursor(self) -> _FakeCursor:
            return _FakeCursor(self.log, self.next_row, self.stale_rows)

        def commit(self) -> None:
            self.commits += 1

    conn = _FakeConn()
    ts_sink = TimescaleDbHistorianSink(conn)
    m = "enterprise/site_a/area-1/unit-1/reactor/R-101/pressure"
    live_rec = HistorianRecord(
        ts_utc_ms=10_000,
        metric_id=m,
        value=1250.0,
        unece_unit=UneceUnitCode.KPA,
        quality=Quality.GOOD,
        is_historical=False,
        source_group_id="enterprise:site_a",
        source_node_id="site_a-edge",
        source_device_id="R-101",
        bd_seq=0,
    )
    assert ts_sink.insert_telemetry(live_rec) is True
    assert any("ON CONFLICT (ts, metric_id) DO NOTHING RETURNING 1" in q for q, _ in conn.log)
    assert any("ts_historian.current_state" in q for q, _ in conn.log)

    # Historical backfill writes telemetry only and never updates current_state.
    conn.log.clear()
    hist_rec = live_rec.model_copy(update={"ts_utc_ms": 5_000, "is_historical": True})
    assert ts_sink.insert_telemetry(hist_rec) is True
    assert not any("ts_historian.current_state" in q for q, _ in conn.log)

    # Duplicate telemetry returns False (ON CONFLICT DO NOTHING) and must not touch current_state.
    conn.log.clear()
    conn.next_row = None
    assert ts_sink.insert_telemetry(live_rec.model_copy(update={"value": 9999.0})) is False
    assert not any("ts_historian.current_state" in q for q, _ in conn.log)
    assert (
        ts_sink.mark_node_stale(
            source_group_id="enterprise:site_a", source_node_id="site_a-edge", ts_utc_ms=20_000
        )
        == 2
    )
    assert (
        ts_sink.mark_device_stale(
            source_group_id="enterprise:site_a",
            source_node_id="site_a-edge",
            source_device_id="R-101",
            ts_utc_ms=20_000,
        )
        == 2
    )
    assert any("NDEATH+DDEATH" in q for q, _ in conn.log)

    # Consumer N9 guard: duplicate (ts, metric) and is_historical=True replays never fire alarms.
    mem = InMemoryHistorianSink()
    mem.register_interpolation(m, InterpolationType.LINEAR)
    mem.register_interpolation("m_step", InterpolationType.STEP)
    rule = AlarmRule(rule_id="HI", metric_id=m, priority="High", high_limit=100.0, deadband=10.0)
    eng = Isa182AlarmEngine([rule])
    consumer = SparkplugHistorianConsumer(sink=mem, alarm_engine=eng)

    hist_payload = json.dumps(
        {
            "value": 150.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 500,
            "is_historical": True,
        }
    ).encode("utf-8")
    assert consumer.process_mqtt_frame(m, hist_payload) == 1
    assert m not in mem.current_state
    assert mem.events == []

    live_hi = json.dumps(
        {
            "value": 120.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 1000,
            "is_historical": False,
        }
    ).encode("utf-8")
    live_lo = json.dumps(
        {
            "value": 50.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 2000,
            "is_historical": False,
        }
    ).encode("utf-8")
    dup_ts_hi = json.dumps(
        {
            "value": 120.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 2000,
            "is_historical": False,
        }
    ).encode("utf-8")
    assert consumer.process_mqtt_frame(m, live_hi) == 1
    assert consumer.process_mqtt_frame(m, live_lo) == 1
    # Duplicate (ts=2000, m) is dropped idempotently without mutating current_state or alarms!
    assert consumer.process_mqtt_frame(m, dup_ts_hi) == 0
    assert mem.current_state[m].value == pytest.approx(50.0)
    assert [e.alarm_state for e in mem.events] == [AlarmState.UNACK_ALARM, AlarmState.RTN_UNACK]

    # N11 boundary lookback/lookahead on empty windows (change-only data).
    t0 = 60_000
    mem.insert_telemetry(
        HistorianRecord(
            ts_utc_ms=0,
            metric_id="m_step",
            value=1.0,
            unece_unit=UneceUnitCode.P1,
            quality=Quality.GOOD,
            source_group_id="g",
            source_node_id="n",
            source_device_id="d",
        )
    )
    step_pts = mem.gapfill_series(
        "m_step", start_utc_ms=t0, end_utc_ms=t0 + 180_000, bucket_ms=60_000
    )
    assert [p.value for p in step_pts] == [1.0, 1.0, 1.0]

    mem.register_interpolation("m_lin_boundary", InterpolationType.LINEAR)
    mem.insert_telemetry(
        HistorianRecord(
            ts_utc_ms=0,
            metric_id="m_lin_boundary",
            value=10.0,
            unece_unit=UneceUnitCode.KPA,
            quality=Quality.GOOD,
            source_group_id="g",
            source_node_id="n",
            source_device_id="d",
        )
    )
    mem.insert_telemetry(
        HistorianRecord(
            ts_utc_ms=240_000,
            metric_id="m_lin_boundary",
            value=50.0,
            unece_unit=UneceUnitCode.KPA,
            quality=Quality.GOOD,
            source_group_id="g",
            source_node_id="n",
            source_device_id="d",
        )
    )
    lin_pts = mem.gapfill_series(
        "m_lin_boundary", start_utc_ms=60_000, end_utc_ms=180_000, bucket_ms=60_000
    )
    assert [p.value for p in lin_pts] == pytest.approx([20.0, 30.0])

    # N20 ISA-18.2 shelving suppresses alarm activations during shelf and resumes after expiry.
    eng2 = Isa182AlarmEngine(
        [AlarmRule(rule_id="S1", metric_id="m_sh", high_limit=100.0, deadband=10.0)]
    )
    eng2.shelve("S1", ts_utc_ms=10_000, duration_ms=60_000, operator="op-1", reason="sensor swap")
    assert eng2.is_shelved("S1", as_of_utc_ms=30_000) is True
    assert (
        eng2.evaluate(
            HistorianRecord(
                ts_utc_ms=30_000,
                metric_id="m_sh",
                value=200.0,
                unece_unit=UneceUnitCode.KPA,
                quality=Quality.GOOD,
                source_group_id="g",
                source_node_id="n",
                source_device_id="d",
            )
        )
        == []
    )
    assert eng2.eemua_191_alarm_rate_10m(as_of_utc_ms=30_000) == 0
    # After shelf expiry (70_000 >= 10_000 + 60_000), high sample activates alarm normally.
    assert eng2.is_shelved("S1", as_of_utc_ms=70_000) is False
    ev_after = eng2.evaluate(
        HistorianRecord(
            ts_utc_ms=70_000,
            metric_id="m_sh",
            value=200.0,
            unece_unit=UneceUnitCode.KPA,
            quality=Quality.GOOD,
            source_group_id="g",
            source_node_id="n",
            source_device_id="d",
        )
    )
    assert len(ev_after) == 1
    assert ev_after[0].alarm_state == AlarmState.UNACK_ALARM
    ts_sink.record_alarm_event(ev_after[0])
    assert any("INSERT INTO ts_historian.events" in q for q, _ in conn.log)

    # N10 regression 1 & 2: retained UNS carries edge_node_id across historian restart,
    # and NDEATH/DDEATH latches Stale until a fresh NBIRTH/DBIRTH clears the offline latch.
    restarted_sink = InMemoryHistorianSink()
    restarted_eng = Isa182AlarmEngine([AlarmRule(rule_id="R1", metric_id=m, high_limit=100.0)])
    restarted_consumer = SparkplugHistorianConsumer(sink=restarted_sink, alarm_engine=restarted_eng)

    retained_uns_after_restart = json.dumps(
        {
            "value": 80.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 10_000,
            "is_historical": False,
            "edge_node_id": "edge-01",
        }
    ).encode("utf-8")
    assert restarted_consumer.process_mqtt_frame(m, retained_uns_after_restart) == 1
    assert restarted_sink.current_state[m].source_node_id == "edge-01"
    assert restarted_sink.current_state[m].quality == Quality.GOOD

    ndeath = SparkplugEdgeSessionContract(
        group_id="enterprise:site_a",
        edge_node_id="edge-01",
        msg_type=SparkplugMessageType.NDEATH,
        bd_seq=0,
        seq=None,
        metrics=[],
    )
    restarted_consumer.process_mqtt_frame(ndeath.topic, ndeath.model_dump_json().encode("utf-8"))
    assert restarted_sink.current_state[m].quality == Quality.STALE
    assert restarted_sink.current_state[m].quality_reason == "NDEATH"

    # A UNS frame arriving after NDEATH with no new NBIRTH must NOT clear Stale or fire alarms.
    post_death_uns = json.dumps(
        {
            "value": 250.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 20_000,
            "is_historical": False,
            "edge_node_id": "edge-01",
        }
    ).encode("utf-8")
    restarted_consumer.process_mqtt_frame(m, post_death_uns)
    assert restarted_sink.current_state[m].quality == Quality.STALE
    assert restarted_sink.current_state[m].quality_reason == "NDEATH"
    assert restarted_sink.events == []

    # Fresh NBIRTH clears the NDEATH latch, allowing subsequent live Good frames to recover.
    nbirth = SparkplugEdgeSessionContract(
        group_id="enterprise:site_a",
        edge_node_id="edge-01",
        msg_type=SparkplugMessageType.NBIRTH,
        bd_seq=1,
        seq=0,
        metrics=[SparkplugControlMetricContract(kind="control", timestamp_utc_ms=25_000)],
    )
    restarted_consumer.process_mqtt_frame(nbirth.topic, nbirth.model_dump_json().encode("utf-8"))
    post_rebirth_uns = json.dumps(
        {
            "value": 85.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 30_000,
            "is_historical": False,
            "edge_node_id": "edge-01",
        }
    ).encode("utf-8")
    restarted_consumer.process_mqtt_frame(m, post_rebirth_uns)
    assert restarted_sink.current_state[m].quality == Quality.GOOD
    assert restarted_sink.current_state[m].value == pytest.approx(85.0)


def test_live_mosquitto_n22_auth_acl_enforcement_and_historian_consumer(tmp_path: Path) -> None:
    """Live broker proof: N22 auth rejection, ACL drop of rogue writes, & historian ingest."""
    mosquitto_bin = shutil.which("mosquitto")
    for candidate in ("/usr/sbin/mosquitto", "/opt/homebrew/sbin/mosquitto"):
        if mosquitto_bin is None and Path(candidate).is_file():
            mosquitto_bin = candidate
    assert mosquitto_bin is not None, "mosquitto binary must be installed"

    passwd_bin = shutil.which("mosquitto_passwd")
    for candidate in (
        "/usr/bin/mosquitto_passwd",
        "/usr/sbin/mosquitto_passwd",
        "/opt/homebrew/sbin/mosquitto_passwd",
        "/opt/homebrew/bin/mosquitto_passwd",
    ):
        if passwd_bin is None and Path(candidate).is_file():
            passwd_bin = candidate
    assert passwd_bin is not None, "mosquitto_passwd binary must be installed"

    passwd_file = tmp_path / "mosquitto.passwd"
    passwd_file.write_text("", encoding="utf-8")
    creds = {
        "primary_host": "host-secret-01",
        "historian_consumer": "hist-secret-02",
        "hitl_console": "hitl-secret-03",
        "edge_site_a": "sitea-secret-04",
        "edge_site_b": "siteb-secret-05",
    }
    for user, pw in creds.items():
        subprocess.run([passwd_bin, "-b", str(passwd_file), user, pw], check=True)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])

    conf = tmp_path / "mosquitto.conf"
    # In root-owned Linux CI containers, pytest tmp_path is 0700 root:root; keep mosquitto
    # running as root so it can read the ephemeral password_file created inside tmp_path.
    user_line = "user root\n" if hasattr(os, "geteuid") and os.geteuid() == 0 else ""
    conf.write_text(
        f"{user_line}"
        f"listener {port} 127.0.0.1\n"
        "allow_anonymous false\n"
        f"password_file {passwd_file}\n"
        f"acl_file {ACL_PATH}\n"
        "persistence false\n",
        encoding="utf-8",
    )
    proc = subprocess.Popen(
        [mosquitto_bin, "-c", str(conf)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)
        else:
            raise TimeoutError(f"mosquitto failed to listen on 127.0.0.1:{port}")

        # 1. Anonymous connection MUST be rejected.
        with pytest.raises(ConnectionError):
            PahoMqttTransport(
                MqttBrokerConfig(host="127.0.0.1", port=port, client_id="anon-attacker")
            ).connect()

        # 2. Wrong password MUST be rejected.
        with pytest.raises(ConnectionError):
            PahoMqttTransport(
                MqttBrokerConfig(
                    host="127.0.0.1",
                    port=port,
                    client_id="bad-pw-client",
                    username="edge_site_a",
                    password="wrong-password",
                )
            ).connect()

        # 3. Start authenticated historian_consumer + observer subscribing to `#`.
        sink = InMemoryHistorianSink()
        mid = "enterprise/site_a/area-1/unit-1/reactor/R-101/pressure"
        rule = AlarmRule(
            rule_id="R101_HIGH",
            metric_id=mid,
            priority="High",
            high_limit=1500.0,
            deadband=50.0,
        )
        alarm_engine = Isa182AlarmEngine([rule])
        consumer = SparkplugHistorianConsumer(sink=sink, alarm_engine=alarm_engine)

        observed_topics: list[str] = []
        obs_lock = threading.Lock()
        obs_subbed = threading.Event()
        obs_client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="n22-audit-observer",
            protocol=mqtt.MQTTv311,
        )
        obs_client.username_pw_set("primary_host", creds["primary_host"])
        obs_client.on_connect = lambda c, *_a: c.subscribe("#", qos=1)
        obs_client.on_subscribe = lambda *_a: obs_subbed.set()

        def _on_obs_msg(_c: Any, _ud: Any, msg: Any) -> None:
            with obs_lock:
                observed_topics.append(msg.topic)

        obs_client.on_message = _on_obs_msg
        obs_client.connect("127.0.0.1", port, keepalive=30)
        obs_client.loop_start()
        assert obs_subbed.wait(timeout=5.0)

        try:
            with LiveMqttHistorianRunner(
                config=MqttBrokerConfig(
                    host="127.0.0.1",
                    port=port,
                    client_id="ice-historian-sub",
                    username="historian_consumer",
                    password=creds["historian_consumer"],
                ),
                consumer=consumer,
            ) as runner:
                # 4. primary_host publishes retained STATE online.
                host_transport = PahoMqttTransport(
                    MqttBrokerConfig(
                        host="127.0.0.1",
                        port=port,
                        client_id="ice-primary-host",
                        username="primary_host",
                        password=creds["primary_host"],
                    )
                )
                with host_transport:
                    st = SparkplugHostStateContract(
                        host_id="ice-host", online=True, timestamp=1_764_460_800_000
                    )
                    host_transport.publish(
                        st.topic,
                        json.dumps(st.json_payload, sort_keys=True).encode("utf-8"),
                        qos=1,
                        retain=True,
                    )

                # 5. edge_site_a publishes authorized telemetry (16 bar -> 1600 kPa >= 1500),
                #    tries forbidden writes (STATE, site_b, DCMD), then aborts for LWT NDEATH.
                pipeline = HarmonizationPipeline(_two_site_mapping(), load_units_yaml(UNITS_YAML))
                holder: dict[str, SparkplugUnsPublisher] = {}
                edge_transport = PahoMqttTransport(
                    MqttBrokerConfig(
                        host="127.0.0.1",
                        port=port,
                        client_id="ice-edge-site-a",
                        username="edge_site_a",
                        password=creds["edge_site_a"],
                    ),
                    lwt_frame_provider=lambda: holder["pub"].lwt_ndeath_frame(),
                )
                pub = SparkplugUnsPublisher(
                    enterprise="enterprise",
                    site="site_a",
                    edge_node_id="edge-01",
                    host_id="ice-host",
                    transport=edge_transport,
                )
                holder["pub"] = pub

                edge_transport.connect()
                pub.on_host_state(
                    SparkplugHostStateContract(
                        host_id="ice-host", online=True, timestamp=1_764_460_800_000
                    )
                )
                summary = stream_observations_to_broker(
                    pipeline=pipeline,
                    publisher=pub,
                    observations=[
                        RawSiteObservation(
                            site_id="site_a",
                            plc_tag="SITEA.R101.PT101.PV",
                            raw_value=16.0,  # 16 bar -> 1600 kPa -> triggers High alarm
                            raw_status="0",
                            timestamp_utc_ms=1_764_460_860_000,
                        )
                    ],
                )
                assert summary.published_count == 1

                # Forbidden N22 writes by edge_site_a must be dropped by Mosquitto ACL.
                forbidden_topics = [
                    "spBv1.0/STATE/hijacked-host",
                    "spBv1.0/enterprise:site_b/DDATA/edge-01/R-101",
                    "spBv1.0/enterprise:site_a/DCMD/edge-01/R-101",
                    "enterprise/site_b/area-1/unit-1/reactor/R-101/pressure",
                ]
                for ft in forbidden_topics:
                    edge_transport.publish(ft, b'{"rogue":true}', qos=0, retain=False)

                # Wait for authorized telemetry & alarm to land in historian before aborting.
                t_wait = time.monotonic() + 5.0
                while time.monotonic() < t_wait:
                    if sink.telemetry_count >= 1 and len(sink.events) >= 1:
                        break
                    time.sleep(0.05)

                assert sink.telemetry_count == 1
                assert sink.current_state[mid].value == pytest.approx(1600.0)
                assert sink.current_state[mid].quality == Quality.GOOD
                assert len(sink.events) == 1
                assert sink.events[0].alarm_state == AlarmState.UNACK_ALARM

                # Abrupt disconnect triggers Mosquitto LWT NDEATH -> historian marks metric STALE!
                edge_transport.abort()
                t_stale = time.monotonic() + 5.0
                while time.monotonic() < t_stale:
                    if sink.current_state[mid].quality == Quality.STALE:
                        break
                    time.sleep(0.05)

                assert sink.current_state[mid].quality == Quality.STALE
                assert sink.current_state[mid].quality_reason == "NDEATH"
                assert runner.errors == []

            # Confirm zero forbidden topics were ever delivered on the broker.
            time.sleep(0.15)
            with obs_lock:
                for ft in forbidden_topics:
                    assert ft not in observed_topics, f"Mosquitto ACL failed to block {ft}"
        finally:
            obs_client.disconnect()
            obs_client.loop_stop()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)


def test_n10_dead_latch_hydrates_from_sink_across_consumer_restart() -> None:
    """N10 restart proof: pre-restart NDEATH/DDEATH latches survive into a fresh consumer."""
    m_node = "enterprise/site_a/area-1/unit-1/reactor/R-101/pressure"
    m_dev = "enterprise/site_a/area-1/unit-1/pump/P-202/flow"

    # 1. Consumer 1 ingests Good telemetry, then receives NDEATH on edge-01 and DDEATH on P-202.
    shared_sink = InMemoryHistorianSink()
    c1 = SparkplugHistorianConsumer(sink=shared_sink)
    for topic, node_id in ((m_node, "edge-01"), (m_dev, "edge-02")):
        frame = json.dumps(
            {
                "value": 80.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 10_000,
                "is_historical": False,
                "edge_node_id": node_id,
            }
        ).encode("utf-8")
        assert c1.process_mqtt_frame(topic, frame) == 1

    ndeath = SparkplugEdgeSessionContract(
        group_id="enterprise:site_a",
        edge_node_id="edge-01",
        msg_type=SparkplugMessageType.NDEATH,
        bd_seq=0,
        seq=None,
        metrics=[],
    )
    ddeath = SparkplugEdgeSessionContract(
        group_id="enterprise:site_a",
        edge_node_id="edge-02",
        device_id="P-202",
        msg_type=SparkplugMessageType.DDEATH,
        bd_seq=0,
        seq=1,
        metrics=[],
    )
    c1.process_mqtt_frame(ndeath.topic, ndeath.model_dump_json().encode("utf-8"))
    c1.process_mqtt_frame(ddeath.topic, ddeath.model_dump_json().encode("utf-8"))
    assert shared_sink.current_state[m_node].quality == Quality.STALE
    assert shared_sink.current_state[m_dev].quality == Quality.STALE

    # 2. Consumer 2 starts fresh against the same sink with ZERO new NDEATH/DDEATH frames.
    #    Startup hydration restores latches and ownership even when UNS omits edge_node_id.
    c2_alarms = Isa182AlarmEngine(
        [
            AlarmRule(rule_id="R-NODE", metric_id=m_node, high_limit=100.0),
            AlarmRule(rule_id="R-DEV", metric_id=m_dev, high_limit=100.0),
        ]
    )
    c2 = SparkplugHistorianConsumer(sink=shared_sink, alarm_engine=c2_alarms)

    zombie_node_uns = json.dumps(
        {
            "value": 250.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 20_000,
            "is_historical": False,
        }
    ).encode("utf-8")
    zombie_dev_uns = json.dumps(
        {
            "value": 250.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 20_000,
            "is_historical": False,
            "edge_node_id": "edge-02",
        }
    ).encode("utf-8")
    assert c2.process_mqtt_frame(m_node, zombie_node_uns) == 1
    assert c2.process_mqtt_frame(m_dev, zombie_dev_uns) == 1
    assert shared_sink.current_state[m_node].quality == Quality.STALE
    assert shared_sink.current_state[m_node].quality_reason == "NDEATH"
    assert shared_sink.current_state[m_dev].quality == Quality.STALE
    assert shared_sink.current_state[m_dev].quality_reason == "DDEATH"
    assert shared_sink.events == []

    # 3. Fresh NBIRTH / DBIRTH clears the hydrated latches so live Good frames recover.
    nbirth = SparkplugEdgeSessionContract(
        group_id="enterprise:site_a",
        edge_node_id="edge-01",
        msg_type=SparkplugMessageType.NBIRTH,
        bd_seq=1,
        seq=0,
        metrics=[SparkplugControlMetricContract(kind="control", timestamp_utc_ms=25_000)],
    )
    dbirth = SparkplugEdgeSessionContract(
        group_id="enterprise:site_a",
        edge_node_id="edge-02",
        device_id="P-202",
        msg_type=SparkplugMessageType.DBIRTH,
        bd_seq=1,
        seq=1,
        metrics=[
            SparkplugMetricContract(
                kind="process",
                name="flow",
                alias=1,
                datatype=SparkplugDataType.DOUBLE,
                unit=UneceUnitCode.KPA,
                quality=Quality.GOOD,
                timestamp_utc_ms=25_000,
                is_historical=False,
            )
        ],
    )
    c2.process_mqtt_frame(nbirth.topic, nbirth.model_dump_json().encode("utf-8"))
    c2.process_mqtt_frame(dbirth.topic, dbirth.model_dump_json().encode("utf-8"))
    # Even if the consumer restarts right after NBIRTH/DBIRTH before new data arrives,
    # cleared death latches must NOT revive (rows stay Stale with *_PENDING_DATA until data).
    assert shared_sink.current_state[m_node].quality == Quality.STALE
    assert shared_sink.current_state[m_node].quality_reason == "NBIRTH_PENDING_DATA"
    assert shared_sink.current_state[m_dev].quality == Quality.STALE
    assert shared_sink.current_state[m_dev].quality_reason == "DBIRTH_PENDING_DATA"
    c3 = SparkplugHistorianConsumer(sink=shared_sink, alarm_engine=c2_alarms)
    for topic, node_id in ((m_node, "edge-01"), (m_dev, "edge-02")):
        ok_uns = json.dumps(
            {
                "value": 90.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 30_000,
                "is_historical": False,
                "edge_node_id": node_id,
            }
        ).encode("utf-8")
        assert c3.process_mqtt_frame(topic, ok_uns) == 1
    assert shared_sink.current_state[m_node].quality == Quality.GOOD
    assert shared_sink.current_state[m_dev].quality == Quality.GOOD

    # 4. TimescaleDbHistorianSink startup hydration queries current_state WHERE quality = 'Stale'.
    class _HydrateCursor:
        def __init__(
            self, log: list[tuple[str, tuple[Any, ...]]], rows: list[tuple[Any, ...]]
        ) -> None:
            self._log = log
            self._rows = rows
            self.rowcount = 1

        def execute(self, query: str, params: tuple[Any, ...] = ()) -> None:
            self._log.append((query, params))

        def fetchone(self) -> tuple[Any, ...] | None:
            return (1,)

        def fetchall(self) -> list[tuple[Any, ...]]:
            return list(self._rows)

        def __enter__(self) -> _HydrateCursor:
            return self

        def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
            return None

    class _HydrateConn:
        def __init__(self, rows: list[tuple[Any, ...]]) -> None:
            self.log: list[tuple[str, tuple[Any, ...]]] = []
            self.commits = 0
            self._rows = rows

        def cursor(self) -> _HydrateCursor:
            return _HydrateCursor(self.log, self._rows)

        def commit(self) -> None:
            self.commits += 1

    db_conn = _HydrateConn(
        [
            ("enterprise:site_a", "edge-01", "R-101", "NDEATH"),
            ("enterprise:site_a", "edge-02", "P-202", "DDEATH"),
        ]
    )
    ts_sink = TimescaleDbHistorianSink(db_conn)
    c_db = SparkplugHistorianConsumer(sink=ts_sink)
    assert db_conn.commits == 1
    assert any(
        "FROM ts_historian.current_state" in q and "quality = 'Stale'" in q for q, _ in db_conn.log
    )
    db_conn.log.clear()
    c_db.process_mqtt_frame(m_node, zombie_node_uns)
    # Parameterized INSERT into telemetry must record quality='Stale', quality_reason='NDEATH'.
    insert_params = [p for q, p in db_conn.log if "INSERT INTO ts_historian.telemetry" in q]
    assert len(insert_params) == 1
    assert insert_params[0][4] == "Stale"
    assert insert_params[0][5] == "NDEATH"

    # 5. Regression: non-death Stale (sensor timeout) must NOT create a DDEATH latch on restart.
    timeout_sink = InMemoryHistorianSink()
    timeout_c1 = SparkplugHistorianConsumer(sink=timeout_sink)
    timeout_m = "enterprise/site_a/area-1/unit-1/sensor/T-301/temp"
    timeout_frame = json.dumps(
        {
            "value": 45.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Stale",
            "quality_reason": "sensor timeout",
            "timestamp_utc_ms": 10_000,
            "is_historical": False,
            "edge_node_id": "edge-03",
        }
    ).encode("utf-8")
    assert timeout_c1.process_mqtt_frame(timeout_m, timeout_frame) == 1
    assert timeout_sink.current_state[timeout_m].quality == Quality.STALE
    timeout_c2 = SparkplugHistorianConsumer(sink=timeout_sink)
    good_after_timeout = json.dumps(
        {
            "value": 46.0,
            "unit": UneceUnitCode.KPA.value,
            "quality": "Good",
            "timestamp_utc_ms": 20_000,
            "is_historical": False,
            "edge_node_id": "edge-03",
        }
    ).encode("utf-8")
    assert timeout_c2.process_mqtt_frame(timeout_m, good_after_timeout) == 1
    assert timeout_sink.current_state[timeout_m].quality == Quality.GOOD
    assert timeout_sink.current_state[timeout_m].value == pytest.approx(46.0)

    # 6. Regression: NDEATH followed by DDEATH on a node's only device must keep NDEATH persisted,
    #    so after restart another device on that dead node still stays Stale (NDEATH).
    nd_dd_sink = InMemoryHistorianSink()
    nd_dd_c1 = SparkplugHistorianConsumer(sink=nd_dd_sink)
    m_dev1 = "enterprise/site_a/area-1/unit-1/reactor/R-101/pressure"
    m_dev2 = "enterprise/site_a/area-1/unit-1/reactor/R-102/pressure"
    nd_dd_c1.process_mqtt_frame(
        m_dev1,
        json.dumps(
            {
                "value": 75.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 10_000,
                "is_historical": False,
                "edge_node_id": "edge-04",
            }
        ).encode("utf-8"),
    )
    nd_dd_c1.process_mqtt_frame(
        SparkplugEdgeSessionContract(
            group_id="enterprise:site_a",
            edge_node_id="edge-04",
            msg_type=SparkplugMessageType.NDEATH,
            bd_seq=0,
            seq=None,
            metrics=[],
        ).topic,
        SparkplugEdgeSessionContract(
            group_id="enterprise:site_a",
            edge_node_id="edge-04",
            msg_type=SparkplugMessageType.NDEATH,
            bd_seq=0,
            seq=None,
            metrics=[],
        )
        .model_dump_json()
        .encode("utf-8"),
    )
    nd_dd_c1.process_mqtt_frame(
        SparkplugEdgeSessionContract(
            group_id="enterprise:site_a",
            edge_node_id="edge-04",
            device_id="R-101",
            msg_type=SparkplugMessageType.DDEATH,
            bd_seq=0,
            seq=1,
            metrics=[],
        ).topic,
        SparkplugEdgeSessionContract(
            group_id="enterprise:site_a",
            edge_node_id="edge-04",
            device_id="R-101",
            msg_type=SparkplugMessageType.DDEATH,
            bd_seq=0,
            seq=1,
            metrics=[],
        )
        .model_dump_json()
        .encode("utf-8"),
    )
    assert nd_dd_sink.current_state[m_dev1].quality_reason == "NDEATH+DDEATH"
    nd_dd_c2 = SparkplugHistorianConsumer(sink=nd_dd_sink)
    nd_dd_c2.process_mqtt_frame(
        m_dev2,
        json.dumps(
            {
                "value": 80.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 20_000,
                "is_historical": False,
                "edge_node_id": "edge-04",
            }
        ).encode("utf-8"),
    )
    assert nd_dd_sink.current_state[m_dev2].quality == Quality.STALE
    assert nd_dd_sink.current_state[m_dev2].quality_reason == "NDEATH"
    # NBIRTH on edge-04 clears the node latch (m_dev2 -> NBIRTH_PENDING_DATA) while preserving
    # R-101's active DDEATH latch across a subsequent restart before DBIRTH.
    edge04_nbirth = SparkplugEdgeSessionContract(
        group_id="enterprise:site_a",
        edge_node_id="edge-04",
        msg_type=SparkplugMessageType.NBIRTH,
        bd_seq=1,
        seq=0,
        metrics=[SparkplugControlMetricContract(kind="control", timestamp_utc_ms=25_000)],
    )
    nd_dd_c2.process_mqtt_frame(
        edge04_nbirth.topic, edge04_nbirth.model_dump_json().encode("utf-8")
    )
    assert nd_dd_sink.current_state[m_dev1].quality_reason == "DDEATH"
    assert nd_dd_sink.current_state[m_dev2].quality_reason == "NBIRTH_PENDING_DATA"
    nd_dd_c3 = SparkplugHistorianConsumer(sink=nd_dd_sink)
    # After restart, zombie Good UNS on R-101 stays Stale (DDEATH), while R-102 recovers to Good.
    nd_dd_c3.process_mqtt_frame(
        m_dev1,
        json.dumps(
            {
                "value": 99.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 30_000,
                "is_historical": False,
                "edge_node_id": "edge-04",
            }
        ).encode("utf-8"),
    )
    nd_dd_c3.process_mqtt_frame(
        m_dev2,
        json.dumps(
            {
                "value": 81.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 30_000,
                "is_historical": False,
                "edge_node_id": "edge-04",
            }
        ).encode("utf-8"),
    )
    assert nd_dd_sink.current_state[m_dev1].quality == Quality.STALE
    assert nd_dd_sink.current_state[m_dev1].quality_reason == "DDEATH"
    assert nd_dd_sink.current_state[m_dev2].quality == Quality.GOOD

    # 7. Regression: DDEATH -> NDEATH -> NBIRTH -> restart keeps device DDEATH latch intact.
    dd_nd_sink = InMemoryHistorianSink()
    dd_nd_c1 = SparkplugHistorianConsumer(sink=dd_nd_sink)
    dd_nd_c1.process_mqtt_frame(
        m_dev1,
        json.dumps(
            {
                "value": 70.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 10_000,
                "is_historical": False,
                "edge_node_id": "edge-05",
            }
        ).encode("utf-8"),
    )
    for ev in (
        SparkplugEdgeSessionContract(
            group_id="enterprise:site_a",
            edge_node_id="edge-05",
            device_id="R-101",
            msg_type=SparkplugMessageType.DDEATH,
            bd_seq=0,
            seq=1,
            metrics=[],
        ),
        SparkplugEdgeSessionContract(
            group_id="enterprise:site_a",
            edge_node_id="edge-05",
            msg_type=SparkplugMessageType.NDEATH,
            bd_seq=0,
            seq=None,
            metrics=[],
        ),
        SparkplugEdgeSessionContract(
            group_id="enterprise:site_a",
            edge_node_id="edge-05",
            msg_type=SparkplugMessageType.NBIRTH,
            bd_seq=1,
            seq=0,
            metrics=[SparkplugControlMetricContract(kind="control", timestamp_utc_ms=20_000)],
        ),
    ):
        dd_nd_c1.process_mqtt_frame(ev.topic, ev.model_dump_json().encode("utf-8"))
    assert dd_nd_sink.current_state[m_dev1].quality_reason == "DDEATH"
    dd_nd_c2 = SparkplugHistorianConsumer(sink=dd_nd_sink)
    dd_nd_c2.process_mqtt_frame(
        m_dev1,
        json.dumps(
            {
                "value": 72.0,
                "unit": UneceUnitCode.KPA.value,
                "quality": "Good",
                "timestamp_utc_ms": 30_000,
                "is_historical": False,
                "edge_node_id": "edge-05",
            }
        ).encode("utf-8"),
    )
    assert dd_nd_sink.current_state[m_dev1].quality == Quality.STALE
    assert dd_nd_sink.current_state[m_dev1].quality_reason == "DDEATH"


def test_live_mosquitto_deny_wins_regardless_of_rule_order(tmp_path: Path) -> None:
    """Live broker proof: Mosquitto `topic deny` overrides `topic write` in either rule order."""
    mosquitto_bin = shutil.which("mosquitto")
    for candidate in ("/usr/sbin/mosquitto", "/opt/homebrew/sbin/mosquitto"):
        if mosquitto_bin is None and Path(candidate).is_file():
            mosquitto_bin = candidate
    assert mosquitto_bin is not None

    passwd_bin = shutil.which("mosquitto_passwd")
    for candidate in (
        "/usr/bin/mosquitto_passwd",
        "/usr/sbin/mosquitto_passwd",
        "/opt/homebrew/sbin/mosquitto_passwd",
        "/opt/homebrew/bin/mosquitto_passwd",
    ):
        if passwd_bin is None and Path(candidate).is_file():
            passwd_bin = candidate
    assert passwd_bin is not None

    pw_file = tmp_path / "pw"
    pw_file.write_text("", encoding="utf-8")
    for user, pw in (("obs", "obs-pw"), ("deny_first", "w1-pw"), ("write_first", "w2-pw")):
        subprocess.run([passwd_bin, "-b", str(pw_file), user, pw], check=True)

    acl_file = tmp_path / "acl.conf"
    acl_file.write_text(
        "user obs\n"
        "topic read #\n\n"
        "user deny_first\n"
        "topic deny enterprise/site_a/secret/#\n"
        "topic write enterprise/site_a/#\n\n"
        "user write_first\n"
        "topic write enterprise/site_a/#\n"
        "topic deny enterprise/site_a/secret/#\n",
        encoding="utf-8",
    )

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        port = int(sock.getsockname()[1])

    user_line = "user root\n" if hasattr(os, "geteuid") and os.geteuid() == 0 else ""
    conf = tmp_path / "mosquitto.conf"
    conf.write_text(
        f"{user_line}"
        f"listener {port} 127.0.0.1\n"
        "allow_anonymous false\n"
        f"password_file {pw_file}\n"
        f"acl_file {acl_file}\n",
        encoding="utf-8",
    )

    proc = subprocess.Popen(
        [mosquitto_bin, "-c", str(conf)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                    break
            except OSError:
                time.sleep(0.05)

        seen: list[tuple[str, str]] = []
        subbed = threading.Event()
        obs = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id="deny-order-obs",
            protocol=mqtt.MQTTv311,
        )
        obs.username_pw_set("obs", "obs-pw")
        obs.on_connect = lambda c, *_a: c.subscribe("#", qos=1)
        obs.on_subscribe = lambda *_a: subbed.set()
        obs.on_message = lambda _c, _u, msg: seen.append((msg.topic, msg.payload.decode("utf-8")))
        obs.connect("127.0.0.1", port, keepalive=30)
        obs.loop_start()
        assert subbed.wait(timeout=5.0)
        try:
            for user, pw in (("deny_first", "w1-pw"), ("write_first", "w2-pw")):
                cl = mqtt.Client(
                    callback_api_version=CallbackAPIVersion.VERSION2,
                    client_id=f"client-{user}",
                    protocol=mqtt.MQTTv311,
                )
                cl.username_pw_set(user, pw)
                cl.connect("127.0.0.1", port, keepalive=30)
                cl.loop_start()
                cl.publish("enterprise/site_a/ok", user, qos=1).wait_for_publish(timeout=3.0)
                cl.publish("enterprise/site_a/secret/blocked", user, qos=0).wait_for_publish(
                    timeout=3.0
                )
                # Publish a second QoS 1 sentinel on the same TCP connection so delivery proves
                # Mosquitto processed and dropped the preceding forbidden publish.
                cl.publish("enterprise/site_a/after_secret", user, qos=1).wait_for_publish(
                    timeout=3.0
                )
                cl.disconnect()
                cl.loop_stop()

            t_wait = time.monotonic() + 3.0
            while time.monotonic() < t_wait and len(seen) < 4:
                time.sleep(0.05)
            assert ("enterprise/site_a/ok", "deny_first") in seen
            assert ("enterprise/site_a/after_secret", "deny_first") in seen
            assert ("enterprise/site_a/ok", "write_first") in seen
            assert ("enterprise/site_a/after_secret", "write_first") in seen
            assert not any("secret/blocked" in topic for topic, _ in seen)
        finally:
            obs.disconnect()
            obs.loop_stop()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5.0)
