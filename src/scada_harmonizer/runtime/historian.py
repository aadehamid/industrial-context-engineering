"""Phase 3 OT Historian consumer, N9/N10/N11 invariants, and N20 ISA-18.2 alarm engine.

Implements charter §8 Phase 3 and §14.2–14.3 N9, N10, N11, N20:
- Idempotent telemetry ingestion (`UNIQUE (ts, metric_id) ON CONFLICT DO NOTHING`, N9).
- Monotonic live `current_state` updates skipping `is_historical=True` store-and-forward replays
  so historical backfills never overwrite current state or trigger live alerts (N9, N12).
- Sparkplug 3.0.0 `NDEATH` / `DDEATH` handling that transitions every active metric of a dead
  edge node (or device) to `Quality.STALE` (`reason="NDEATH"` / `"DDEATH"`, N10).
- Per-metric step (`locf`) vs linear (`interpolate`) gap-fill series queries over `Good` samples
  only (N10, N11).
- Minimal ISA-18.2 / IEC 62682 alarm state machine (`Normal`, `Unack-Alarm`, `Acked`, `RTN-Unack`)
  with deadband, on-delay/off-delay chattering guard, and EEMUA-191 10-minute flood rate KPI (N20).
"""

from __future__ import annotations

import json
import threading
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal, Protocol

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from pydantic import BaseModel, ConfigDict, Field

from scada_harmonizer.datagen.plc_mapping.models import InterpolationType, UneceUnitCode
from scada_harmonizer.datagen.records import Quality
from scada_harmonizer.datagen.sparkplug.contracts import (
    RetainedUnsTopicContract,
    SparkplugEdgeSessionContract,
    SparkplugMessageType,
    SparkplugMetricContract,
)
from scada_harmonizer.runtime.mqtt_broker import MqttBrokerConfig

AlarmPriority = Literal["Critical", "High", "Medium", "Low"]


class AlarmState(StrEnum):
    """Charter §14 N20 ISA-18.2 / IEC 62682 four-state alarm model."""

    NORMAL = "Normal"
    UNACK_ALARM = "Unack-Alarm"
    ACKED = "Acked"
    RTN_UNACK = "RTN-Unack"


class HistorianRecord(BaseModel):
    """One append-only telemetry sample written to `ts_historian.telemetry` (N9/N10)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ts_utc_ms: int = Field(ge=0)
    metric_id: str = Field(min_length=1)
    value: float | None = None
    unece_unit: UneceUnitCode
    quality: Quality
    quality_reason: str | None = None
    is_historical: bool = False
    source_group_id: str = Field(min_length=1)
    source_node_id: str = Field(min_length=1)
    source_device_id: str = Field(min_length=1)
    bd_seq: int | None = Field(default=None, ge=0, le=255)


class CurrentMetricState(BaseModel):
    """Latest live state row in `ts_historian.current_state`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    metric_id: str = Field(min_length=1)
    ts_utc_ms: int = Field(ge=0)
    value: float | None = None
    unece_unit: UneceUnitCode
    quality: Quality
    quality_reason: str | None = None
    source_group_id: str = Field(min_length=1)
    source_node_id: str = Field(min_length=1)
    source_device_id: str = Field(min_length=1)


class AlarmRule(BaseModel):
    """High-limit ISA-18.2 alarm rule with deadband and on/off-delay chattering guard (N20)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rule_id: str = Field(min_length=1)
    metric_id: str = Field(min_length=1)
    priority: AlarmPriority = "High"
    high_limit: float
    deadband: float = Field(default=0.0, ge=0.0)
    on_delay_ms: int = Field(default=0, ge=0)
    off_delay_ms: int = Field(default=0, ge=0)


class AlarmEvent(BaseModel):
    """One recorded ISA-18.2 alarm transition row (`ts_historian.events`, N20)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    ts_utc_ms: int = Field(ge=0)
    metric_id: str = Field(min_length=1)
    priority: AlarmPriority
    alarm_state: AlarmState
    source_rule: str = Field(min_length=1)
    value: float | None = None
    detail: str | None = None


@dataclass(frozen=True)
class GapFillPoint:
    """One bucketed point returned by an N11 gap-fill query."""

    bucket_utc_ms: int
    value: float | None
    interpolation_type: InterpolationType


@dataclass(frozen=True)
class StaleSources:
    """Persisted N10 dead-node/dead-device latches and device ownership from `current_state`."""

    dead_nodes: frozenset[tuple[str, str]]
    dead_devices: frozenset[tuple[str, str, str]]
    device_owners: dict[tuple[str, str], str]


class HistorianSink(Protocol):
    """Storage interface for `ts_historian` (in-memory deterministic sink or TimescaleDB SQL)."""

    def insert_telemetry(self, record: HistorianRecord) -> bool: ...

    def mark_node_stale(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        ts_utc_ms: int,
        reason: str = "NDEATH",
    ) -> int: ...

    def mark_device_stale(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        source_device_id: str,
        ts_utc_ms: int,
        reason: str = "DDEATH",
    ) -> int: ...

    def clear_node_death_latch(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
    ) -> int: ...

    def clear_device_death_latch(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        source_device_id: str,
    ) -> int: ...

    def record_alarm_event(self, event: AlarmEvent) -> None: ...

    def stale_sources(self) -> StaleSources: ...


class InMemoryHistorianSink:
    """Deterministic in-memory `ts_historian` implementing exact N9/N10/N11 SQL semantics."""

    def __init__(self) -> None:
        self._telemetry: dict[tuple[int, str], HistorianRecord] = {}
        self._current_state: dict[str, CurrentMetricState] = {}
        self._events: list[AlarmEvent] = []
        self._interpolation: dict[str, InterpolationType] = {}

    def register_interpolation(self, metric_id: str, interpolation_type: InterpolationType) -> None:
        self._interpolation[metric_id] = interpolation_type

    @property
    def telemetry_count(self) -> int:
        return len(self._telemetry)

    @property
    def telemetry_records(self) -> list[HistorianRecord]:
        return [self._telemetry[k] for k in sorted(self._telemetry.keys())]

    @property
    def current_state(self) -> dict[str, CurrentMetricState]:
        return dict(self._current_state)

    @property
    def events(self) -> list[AlarmEvent]:
        return list(self._events)

    def insert_telemetry(self, record: HistorianRecord) -> bool:
        """Insert idempotently (`PRIMARY KEY (ts, metric_id) ON CONFLICT DO NOTHING`, N9).

        Returns True if inserted as a new row, False if dropped as an idempotent duplicate.
        Live (`not is_historical`) samples monotonically update `current_state`.
        """
        key = (record.ts_utc_ms, record.metric_id)
        inserted = False
        if key not in self._telemetry:
            self._telemetry[key] = record
            inserted = True

        # Charter §14 N9/N12: `current_state` ignores duplicate and historical replays.
        if inserted and not record.is_historical:
            existing = self._current_state.get(record.metric_id)
            if existing is None or record.ts_utc_ms >= existing.ts_utc_ms:
                self._current_state[record.metric_id] = CurrentMetricState(
                    metric_id=record.metric_id,
                    ts_utc_ms=record.ts_utc_ms,
                    value=record.value,
                    unece_unit=record.unece_unit,
                    quality=record.quality,
                    quality_reason=record.quality_reason,
                    source_group_id=record.source_group_id,
                    source_node_id=record.source_node_id,
                    source_device_id=record.source_device_id,
                )
        return inserted

    def mark_node_stale(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        ts_utc_ms: int,
        reason: str = "NDEATH",
    ) -> int:
        """Mark every metric belonging to `(source_group_id, source_node_id)` STALE (N10)."""
        updated = 0
        for metric_id, state in list(self._current_state.items()):
            if state.source_group_id == source_group_id and state.source_node_id == source_node_id:
                new_ts = max(state.ts_utc_ms, ts_utc_ms)
                next_reason = (
                    "NDEATH+DDEATH"
                    if reason == "NDEATH"
                    and state.quality == Quality.STALE
                    and state.quality_reason in ("DDEATH", "NDEATH+DDEATH")
                    else reason
                )
                self._current_state[metric_id] = state.model_copy(
                    update={
                        "ts_utc_ms": new_ts,
                        "quality": Quality.STALE,
                        "quality_reason": next_reason,
                    }
                )
                updated += 1
        return updated

    def mark_device_stale(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        source_device_id: str,
        ts_utc_ms: int,
        reason: str = "DDEATH",
    ) -> int:
        """Mark every metric belonging to one Sparkplug device STALE on DDEATH (N10)."""
        updated = 0
        for metric_id, state in list(self._current_state.items()):
            if (
                state.source_group_id == source_group_id
                and state.source_node_id == source_node_id
                and state.source_device_id == source_device_id
            ):
                new_ts = max(state.ts_utc_ms, ts_utc_ms)
                next_reason = (
                    "NDEATH+DDEATH"
                    if reason == "DDEATH"
                    and state.quality == Quality.STALE
                    and state.quality_reason in ("NDEATH", "NDEATH+DDEATH")
                    else reason
                )
                self._current_state[metric_id] = state.model_copy(
                    update={
                        "ts_utc_ms": new_ts,
                        "quality": Quality.STALE,
                        "quality_reason": next_reason,
                    }
                )
                updated += 1
        return updated

    def clear_node_death_latch(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
    ) -> int:
        """Clear persisted `NDEATH` reason on NBIRTH while preserving any active `DDEATH` latch."""
        updated = 0
        for metric_id, state in list(self._current_state.items()):
            if (
                state.source_group_id == source_group_id
                and state.source_node_id == source_node_id
                and state.quality == Quality.STALE
                and state.quality_reason in ("NDEATH", "NDEATH+DDEATH")
            ):
                next_reason = (
                    "DDEATH" if state.quality_reason == "NDEATH+DDEATH" else "NBIRTH_PENDING_DATA"
                )
                self._current_state[metric_id] = state.model_copy(
                    update={"quality_reason": next_reason}
                )
                updated += 1
        return updated

    def clear_device_death_latch(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        source_device_id: str,
    ) -> int:
        """Clear persisted `DDEATH` reason on DBIRTH while preserving any active `NDEATH` latch."""
        updated = 0
        for metric_id, state in list(self._current_state.items()):
            if (
                state.source_group_id == source_group_id
                and state.source_node_id == source_node_id
                and state.source_device_id == source_device_id
                and state.quality == Quality.STALE
                and state.quality_reason in ("DDEATH", "NDEATH+DDEATH")
            ):
                next_reason = (
                    "NDEATH" if state.quality_reason == "NDEATH+DDEATH" else "DBIRTH_PENDING_DATA"
                )
                self._current_state[metric_id] = state.model_copy(
                    update={"quality_reason": next_reason}
                )
                updated += 1
        return updated

    def record_alarm_event(self, event: AlarmEvent) -> None:
        self._events.append(event)

    def stale_sources(self) -> StaleSources:
        """Return latched dead nodes, dead devices, and device owners from `current_state`."""
        dead_nodes: set[tuple[str, str]] = set()
        dead_devices: set[tuple[str, str, str]] = set()
        device_owners: dict[tuple[str, str], str] = {}
        for state in self._current_state.values():
            if state.quality != Quality.STALE:
                continue
            if state.quality_reason in ("NDEATH", "NDEATH+DDEATH"):
                device_owners[(state.source_group_id, state.source_device_id)] = (
                    state.source_node_id
                )
                dead_nodes.add((state.source_group_id, state.source_node_id))
            if state.quality_reason in ("DDEATH", "NDEATH+DDEATH"):
                device_owners[(state.source_group_id, state.source_device_id)] = (
                    state.source_node_id
                )
                dead_devices.add(
                    (state.source_group_id, state.source_node_id, state.source_device_id)
                )
        return StaleSources(
            dead_nodes=frozenset(dead_nodes),
            dead_devices=frozenset(dead_devices),
            device_owners=device_owners,
        )

    def gapfill_series(
        self,
        metric_id: str,
        *,
        start_utc_ms: int,
        end_utc_ms: int,
        bucket_ms: int = 60_000,
    ) -> list[GapFillPoint]:
        """Mirror `ts_historian.gapfilled_series()` (`locf` for step, `interpolate` for linear).

        Consumes `Quality.GOOD` samples only (charter §14 N10/N11), including boundary lookback
        before `start_utc_ms` (and lookahead at/after `end_utc_ms` for linear interpolation) so
        change-only intervals with no in-window samples still recover held or interpolated values.
        """
        if bucket_ms <= 0 or end_utc_ms <= start_utc_ms:
            raise ValueError("bucket_ms must be > 0 and end_utc_ms must exceed start_utc_ms")

        mode = self._interpolation.get(metric_id, InterpolationType.LINEAR)
        bucket_sums: dict[int, list[float]] = {}
        prev_sample: tuple[int, float] | None = None
        next_sample: tuple[int, float] | None = None

        for rec in self._telemetry.values():
            if rec.metric_id != metric_id or rec.quality != Quality.GOOD or rec.value is None:
                continue
            if rec.ts_utc_ms < start_utc_ms:
                if prev_sample is None or rec.ts_utc_ms > prev_sample[0]:
                    prev_sample = (rec.ts_utc_ms, rec.value)
            elif rec.ts_utc_ms >= end_utc_ms:
                if next_sample is None or rec.ts_utc_ms < next_sample[0]:
                    next_sample = (rec.ts_utc_ms, rec.value)
            else:
                b = start_utc_ms + ((rec.ts_utc_ms - start_utc_ms) // bucket_ms) * bucket_ms
                bucket_sums.setdefault(b, []).append(rec.value)

        bucket_avgs: dict[int, float] = {
            b: sum(vals) / len(vals) for b, vals in bucket_sums.items()
        }
        buckets = list(range(start_utc_ms, end_utc_ms, bucket_ms))

        if mode == InterpolationType.STEP:
            out: list[GapFillPoint] = []
            last_val: float | None = prev_sample[1] if prev_sample is not None else None
            for b in buckets:
                if b in bucket_avgs:
                    last_val = bucket_avgs[b]
                out.append(GapFillPoint(bucket_utc_ms=b, value=last_val, interpolation_type=mode))
            return out

        # Linear interpolation across known in-window buckets plus boundary anchors.
        anchors: dict[int, float] = dict(bucket_avgs)
        if prev_sample is not None:
            anchors[prev_sample[0]] = prev_sample[1]
        if next_sample is not None:
            anchors[next_sample[0]] = next_sample[1]
        known = sorted(anchors.keys())
        out_lin: list[GapFillPoint] = []
        for b in buckets:
            if b in bucket_avgs:
                val: float | None = bucket_avgs[b]
            else:
                prev_b = max((k for k in known if k < b), default=None)
                next_b = min((k for k in known if k > b), default=None)
                if prev_b is not None and next_b is not None:
                    frac = (b - prev_b) / (next_b - prev_b)
                    val = anchors[prev_b] + frac * (anchors[next_b] - anchors[prev_b])
                else:
                    val = None
            out_lin.append(GapFillPoint(bucket_utc_ms=b, value=val, interpolation_type=mode))
        return out_lin


class _DbCursorProtocol(Protocol):
    def execute(self, query: str, params: tuple[Any, ...] = ...) -> Any: ...
    def fetchone(self) -> tuple[Any, ...] | None: ...
    def fetchall(self) -> list[tuple[Any, ...]]: ...
    @property
    def rowcount(self) -> int: ...
    def __enter__(self) -> _DbCursorProtocol: ...
    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> Any: ...


class _DbConnectionProtocol(Protocol):
    def cursor(self) -> _DbCursorProtocol: ...
    def commit(self) -> None: ...


class TimescaleDbHistorianSink:
    """PEP-249 TimescaleDB storage sink executing real parameterized `ts_historian` SQL."""

    def __init__(self, conn: _DbConnectionProtocol) -> None:
        self._conn = conn

    def insert_telemetry(self, record: HistorianRecord) -> bool:
        sql, params = format_timescale_upsert_sql(record)
        sql_returning = f"{sql} RETURNING 1"
        with self._conn.cursor() as cur:
            cur.execute(sql_returning, params)
            inserted = cur.fetchone() is not None
            if inserted and not record.is_historical:
                cur.execute(
                    "INSERT INTO ts_historian.current_state "
                    "(metric_id, ts, value, unece_unit, quality, quality_reason, "
                    "source_group_id, source_node_id, source_device_id) "
                    "VALUES (%s, to_timestamp(%s / 1000.0), %s, %s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (metric_id) DO UPDATE SET "
                    "ts = EXCLUDED.ts, value = EXCLUDED.value, unece_unit = EXCLUDED.unece_unit, "
                    "quality = EXCLUDED.quality, quality_reason = EXCLUDED.quality_reason, "
                    "source_group_id = EXCLUDED.source_group_id, "
                    "source_node_id = EXCLUDED.source_node_id, "
                    "source_device_id = EXCLUDED.source_device_id, updated_at = NOW() "
                    "WHERE EXCLUDED.ts >= ts_historian.current_state.ts",
                    (
                        record.metric_id,
                        record.ts_utc_ms,
                        record.value,
                        record.unece_unit.value,
                        record.quality.value,
                        record.quality_reason,
                        record.source_group_id,
                        record.source_node_id,
                        record.source_device_id,
                    ),
                )
        self._conn.commit()
        return inserted

    def mark_node_stale(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        ts_utc_ms: int,
        reason: str = "NDEATH",
    ) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "UPDATE ts_historian.current_state "
                "SET quality = 'Stale', "
                "quality_reason = CASE "
                "WHEN %s = 'NDEATH' AND quality = 'Stale' "
                "AND quality_reason IN ('DDEATH', 'NDEATH+DDEATH') "
                "THEN 'NDEATH+DDEATH' ELSE %s END, "
                "ts = GREATEST(ts, to_timestamp(%s / 1000.0)), updated_at = NOW() "
                "WHERE source_group_id = %s AND source_node_id = %s",
                (reason, reason, ts_utc_ms, source_group_id, source_node_id),
            )
            updated = max(0, int(cur.rowcount))
        self._conn.commit()
        return updated

    def mark_device_stale(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        source_device_id: str,
        ts_utc_ms: int,
        reason: str = "DDEATH",
    ) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "UPDATE ts_historian.current_state "
                "SET quality = 'Stale', "
                "quality_reason = CASE "
                "WHEN %s = 'DDEATH' AND quality = 'Stale' "
                "AND quality_reason IN ('NDEATH', 'NDEATH+DDEATH') "
                "THEN 'NDEATH+DDEATH' ELSE %s END, "
                "ts = GREATEST(ts, to_timestamp(%s / 1000.0)), updated_at = NOW() "
                "WHERE source_group_id = %s AND source_node_id = %s AND source_device_id = %s",
                (reason, reason, ts_utc_ms, source_group_id, source_node_id, source_device_id),
            )
            updated = max(0, int(cur.rowcount))
        self._conn.commit()
        return updated

    def clear_node_death_latch(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
    ) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "UPDATE ts_historian.current_state "
                "SET quality_reason = CASE "
                "WHEN quality_reason = 'NDEATH+DDEATH' THEN 'DDEATH' "
                "ELSE 'NBIRTH_PENDING_DATA' END, updated_at = NOW() "
                "WHERE source_group_id = %s AND source_node_id = %s "
                "AND quality = 'Stale' AND quality_reason IN ('NDEATH', 'NDEATH+DDEATH')",
                (source_group_id, source_node_id),
            )
            updated = max(0, int(cur.rowcount))
        self._conn.commit()
        return updated

    def clear_device_death_latch(
        self,
        *,
        source_group_id: str,
        source_node_id: str,
        source_device_id: str,
    ) -> int:
        with self._conn.cursor() as cur:
            cur.execute(
                "UPDATE ts_historian.current_state "
                "SET quality_reason = CASE "
                "WHEN quality_reason = 'NDEATH+DDEATH' THEN 'NDEATH' "
                "ELSE 'DBIRTH_PENDING_DATA' END, updated_at = NOW() "
                "WHERE source_group_id = %s AND source_node_id = %s "
                "AND source_device_id = %s "
                "AND quality = 'Stale' AND quality_reason IN ('DDEATH', 'NDEATH+DDEATH')",
                (source_group_id, source_node_id, source_device_id),
            )
            updated = max(0, int(cur.rowcount))
        self._conn.commit()
        return updated

    def record_alarm_event(self, event: AlarmEvent) -> None:
        with self._conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ts_historian.events "
                "(ts, metric_id, priority, alarm_state, source_rule, value, detail) "
                "VALUES (to_timestamp(%s / 1000.0), %s, %s, %s, %s, %s, %s)",
                (
                    event.ts_utc_ms,
                    event.metric_id,
                    event.priority,
                    event.alarm_state.value,
                    event.source_rule,
                    event.value,
                    event.detail,
                ),
            )
        self._conn.commit()

    def stale_sources(self) -> StaleSources:
        """Reconstruct dead nodes, dead devices, and owners from `ts_historian.current_state`."""
        dead_nodes: set[tuple[str, str]] = set()
        dead_devices: set[tuple[str, str, str]] = set()
        device_owners: dict[tuple[str, str], str] = {}
        with self._conn.cursor() as cur:
            cur.execute(
                "SELECT DISTINCT source_group_id, source_node_id, source_device_id, quality_reason "
                "FROM ts_historian.current_state "
                "WHERE quality = 'Stale' "
                "AND quality_reason IN ('NDEATH', 'DDEATH', 'NDEATH+DDEATH')"
            )
            rows = cur.fetchall()
        self._conn.commit()
        for row in rows:
            group_id, node_id, device_id, reason = (
                str(row[0]),
                str(row[1]),
                str(row[2]),
                None if row[3] is None else str(row[3]),
            )
            if reason in ("NDEATH", "NDEATH+DDEATH"):
                device_owners[(group_id, device_id)] = node_id
                dead_nodes.add((group_id, node_id))
            if reason in ("DDEATH", "NDEATH+DDEATH"):
                device_owners[(group_id, device_id)] = node_id
                dead_devices.add((group_id, node_id, device_id))
        return StaleSources(
            dead_nodes=frozenset(dead_nodes),
            dead_devices=frozenset(dead_devices),
            device_owners=device_owners,
        )


@dataclass
class _RuleRuntimeState:
    state: AlarmState = AlarmState.NORMAL
    pending_high_since_ms: int | None = None
    pending_clear_since_ms: int | None = None
    shelved_until_ms: int | None = None
    shelve_reason: str | None = None


class Isa182AlarmEngine:
    """Minimal ISA-18.2 / IEC 62682 alerting node (charter §14 N20).

    - Evaluates live (`not is_historical`), `Quality.GOOD` samples only (N9, N10).
    - Enforces deadband (`clear_threshold = high_limit - deadband`) plus on-delay and
      off-delay chattering suppression.
    - Tracks transitions across `Normal`, `Unack-Alarm`, `Acked`, and `RTN-Unack`.
    - Computes EEMUA-191 10-minute alarm rate (flood threshold: `> 10` alarms / 10 min).
    """

    def __init__(self, rules: Sequence[AlarmRule]) -> None:
        self._rules_by_id: dict[str, AlarmRule] = {}
        self._rules_by_metric: dict[str, list[AlarmRule]] = {}
        self._states: dict[str, _RuleRuntimeState] = {}
        self._events: list[AlarmEvent] = []
        for rule in rules:
            if rule.rule_id in self._rules_by_id:
                raise ValueError(f"duplicate alarm rule_id: {rule.rule_id}")
            self._rules_by_id[rule.rule_id] = rule
            self._rules_by_metric.setdefault(rule.metric_id, []).append(rule)
            self._states[rule.rule_id] = _RuleRuntimeState()

    def state_of(self, rule_id: str) -> AlarmState:
        return self._states[rule_id].state

    @property
    def events(self) -> list[AlarmEvent]:
        return list(self._events)

    def evaluate(self, record: HistorianRecord) -> list[AlarmEvent]:
        """Evaluate one telemetry record against registered rules and return new alarm events."""
        # Charter §14 N9/N10: alerting skips historical replays and non-Good samples.
        if record.is_historical or record.quality != Quality.GOOD or record.value is None:
            return []

        emitted: list[AlarmEvent] = []
        for rule in self._rules_by_metric.get(record.metric_id, ()):
            rt = self._states[rule.rule_id]
            if self.is_shelved(rule.rule_id, as_of_utc_ms=record.ts_utc_ms):
                rt.pending_high_since_ms = None
                continue
            clear_limit = rule.high_limit - rule.deadband
            in_alarm_cond = record.value >= rule.high_limit
            in_clear_cond = record.value <= clear_limit

            if rt.state in (AlarmState.NORMAL, AlarmState.RTN_UNACK):
                rt.pending_clear_since_ms = None
                if in_alarm_cond:
                    if rt.pending_high_since_ms is None:
                        rt.pending_high_since_ms = record.ts_utc_ms
                    if record.ts_utc_ms - rt.pending_high_since_ms >= rule.on_delay_ms:
                        rt.state = AlarmState.UNACK_ALARM
                        rt.pending_high_since_ms = None
                        ev = AlarmEvent(
                            ts_utc_ms=record.ts_utc_ms,
                            metric_id=record.metric_id,
                            priority=rule.priority,
                            alarm_state=rt.state,
                            source_rule=rule.rule_id,
                            value=record.value,
                            detail=f"value {record.value} >= high_limit {rule.high_limit}",
                        )
                        self._events.append(ev)
                        emitted.append(ev)
                else:
                    rt.pending_high_since_ms = None

            elif rt.state in (AlarmState.UNACK_ALARM, AlarmState.ACKED):
                rt.pending_high_since_ms = None
                if in_clear_cond:
                    if rt.pending_clear_since_ms is None:
                        rt.pending_clear_since_ms = record.ts_utc_ms
                    if record.ts_utc_ms - rt.pending_clear_since_ms >= rule.off_delay_ms:
                        next_state = (
                            AlarmState.RTN_UNACK
                            if rt.state == AlarmState.UNACK_ALARM
                            else AlarmState.NORMAL
                        )
                        rt.state = next_state
                        rt.pending_clear_since_ms = None
                        ev = AlarmEvent(
                            ts_utc_ms=record.ts_utc_ms,
                            metric_id=record.metric_id,
                            priority=rule.priority,
                            alarm_state=rt.state,
                            source_rule=rule.rule_id,
                            value=record.value,
                            detail=f"returned to normal <= {clear_limit}",
                        )
                        self._events.append(ev)
                        emitted.append(ev)
                else:
                    rt.pending_clear_since_ms = None

        return emitted

    def acknowledge(
        self, rule_id: str, *, ts_utc_ms: int, operator: str = "operator"
    ) -> AlarmEvent:
        """Operator ack transitioning `Unack-Alarm -> Acked` or `RTN-Unack -> Normal`."""
        rule = self._rules_by_id[rule_id]
        rt = self._states[rule_id]
        if rt.state == AlarmState.UNACK_ALARM:
            rt.state = AlarmState.ACKED
        elif rt.state == AlarmState.RTN_UNACK:
            rt.state = AlarmState.NORMAL
        else:
            raise ValueError(f"cannot acknowledge rule {rule_id!r} in state {rt.state.value}")

        ev = AlarmEvent(
            ts_utc_ms=ts_utc_ms,
            metric_id=rule.metric_id,
            priority=rule.priority,
            alarm_state=rt.state,
            source_rule=rule.rule_id,
            value=None,
            detail=f"acknowledged by {operator}",
        )
        self._events.append(ev)
        return ev

    def shelve(
        self,
        rule_id: str,
        *,
        ts_utc_ms: int,
        duration_ms: int,
        operator: str = "operator",
        reason: str = "maintenance",
    ) -> None:
        """Shelve an alarm rule for `duration_ms` to suppress chattering/floods (N20)."""
        if duration_ms <= 0:
            raise ValueError("shelve duration_ms must be > 0")
        rt = self._states[rule_id]
        rt.shelved_until_ms = ts_utc_ms + duration_ms
        rt.shelve_reason = f"{reason} (by {operator})"
        rt.pending_high_since_ms = None

    def unshelve(self, rule_id: str) -> None:
        """Manually clear an active shelf on `rule_id` (N20)."""
        rt = self._states[rule_id]
        rt.shelved_until_ms = None
        rt.shelve_reason = None

    def is_shelved(self, rule_id: str, *, as_of_utc_ms: int) -> bool:
        """Return True iff `rule_id` is actively shelved at `as_of_utc_ms`."""
        rt = self._states[rule_id]
        if rt.shelved_until_ms is None:
            return False
        if as_of_utc_ms >= rt.shelved_until_ms:
            rt.shelved_until_ms = None
            rt.shelve_reason = None
            return False
        return True

    def eemua_191_alarm_rate_10m(self, *, as_of_utc_ms: int) -> int:
        """Count new `Unack-Alarm` activations in the trailing 10-minute window (flood > 10)."""
        window_start = as_of_utc_ms - 600_000
        return sum(
            1
            for ev in self._events
            if ev.alarm_state == AlarmState.UNACK_ALARM
            and window_start < ev.ts_utc_ms <= as_of_utc_ms
        )


class SparkplugHistorianConsumer:
    """Stateful Sparkplug B 3.0 & ISA-95 UNS consumer routing frames to historian & alarms."""

    def __init__(
        self,
        *,
        sink: HistorianSink,
        alarm_engine: Isa182AlarmEngine | None = None,
    ) -> None:
        self._sink = sink
        self._alarm_engine = alarm_engine
        # Track active bdSeq per (group_id, edge_node_id) so stale/old-session NDEATH is ignored.
        self._active_bd_seq: dict[tuple[str, str], int] = {}
        # Latch offline nodes/devices on NDEATH/DDEATH until a fresh NBIRTH/DBIRTH arrives (N10).
        self._dead_nodes: set[tuple[str, str]] = set()
        self._dead_devices: set[tuple[str, str, str]] = set()
        # Map (group_id, device_id) -> owning edge_node_id from Sparkplug DBIRTH/DDATA.
        self._device_owner: dict[tuple[str, str], str] = {}
        # Track declared metric aliases per (group_id, edge_node_id, device_id).
        self._aliases: dict[tuple[str, str, str], dict[int, str]] = {}
        # Track historical flags announced on Sparkplug DBIRTH/DDATA frames per (group, device, ts).
        self._historical_markers: set[tuple[str, str, int]] = set()
        # Reconstruct pre-restart N10 dead-node/device latches from persisted current_state.
        self.hydrate_dead_state_from_sink()

    def hydrate_dead_state_from_sink(self) -> None:
        """Populate dead-node/device latches and device owners from persisted `Stale` rows."""
        stale = self._sink.stale_sources()
        self._dead_nodes.update(stale.dead_nodes)
        self._dead_devices.update(stale.dead_devices)
        self._device_owner.update(stale.device_owners)

    def process_mqtt_frame(self, topic: str, payload: bytes) -> int:
        """Decode one Sparkplug B 3.0 or 7-level ISA-95 UNS frame; return telemetry write count."""
        if topic.startswith("$SYS/") or topic.startswith("spBv1.0/STATE/"):
            return 0
        if topic.startswith("spBv1.0/"):
            return self._process_sparkplug_frame(payload)
        return self._process_uns_frame(topic, payload)

    def _process_sparkplug_frame(self, payload: bytes) -> int:
        frame = SparkplugEdgeSessionContract.model_validate_json(payload)
        node_key = (frame.group_id, frame.edge_node_id)

        if frame.msg_type == SparkplugMessageType.NBIRTH:
            self._active_bd_seq[node_key] = frame.bd_seq
            self._dead_nodes.discard(node_key)
            self._sink.clear_node_death_latch(
                source_group_id=frame.group_id,
                source_node_id=frame.edge_node_id,
            )
            return 0

        if frame.msg_type == SparkplugMessageType.NDEATH:
            active_bd = self._active_bd_seq.get(node_key)
            if active_bd is None or active_bd == frame.bd_seq:
                self._dead_nodes.add(node_key)
                self._sink.mark_node_stale(
                    source_group_id=frame.group_id,
                    source_node_id=frame.edge_node_id,
                    ts_utc_ms=0,
                    reason="NDEATH",
                )
            return 0

        if frame.msg_type == SparkplugMessageType.DDEATH:
            if frame.device_id is not None:
                self._dead_devices.add((frame.group_id, frame.edge_node_id, frame.device_id))
                self._sink.mark_device_stale(
                    source_group_id=frame.group_id,
                    source_node_id=frame.edge_node_id,
                    source_device_id=frame.device_id,
                    ts_utc_ms=0,
                    reason="DDEATH",
                )
            return 0

        if frame.msg_type not in (SparkplugMessageType.DBIRTH, SparkplugMessageType.DDATA):
            return 0

        device_id = frame.device_id or frame.edge_node_id
        self._device_owner[(frame.group_id, device_id)] = frame.edge_node_id
        dev_key = (frame.group_id, frame.edge_node_id, device_id)
        if frame.msg_type == SparkplugMessageType.DBIRTH:
            self._dead_devices.discard(dev_key)
            self._sink.clear_device_death_latch(
                source_group_id=frame.group_id,
                source_node_id=frame.edge_node_id,
                source_device_id=device_id,
            )
        alias_map = self._aliases.setdefault(dev_key, {})

        for item in frame.metrics:
            if not isinstance(item, SparkplugMetricContract):
                continue
            if item.is_historical:
                self._historical_markers.add((frame.group_id, device_id, item.timestamp_utc_ms))
            if frame.msg_type == SparkplugMessageType.DBIRTH:
                alias_map[item.alias] = item.name
            elif item.alias not in alias_map and not item.name:
                raise ValueError(
                    f"unresolved Sparkplug alias {item.alias} for {frame.group_id}/{device_id}"
                )
        return 0

    def _process_uns_frame(self, topic: str, payload: bytes) -> int:
        parts = topic.split("/")
        if len(parts) != 7:
            return 0
        uns = RetainedUnsTopicContract(
            enterprise=parts[0],
            site=parts[1],
            area=parts[2],
            production_unit=parts[3],
            equipment_class=parts[4],
            equipment_id=parts[5],
            metric=parts[6],
        )
        raw = json.loads(payload.decode("utf-8"))
        group_id = f"{uns.enterprise}:{uns.site}"
        raw_node_id = raw.get("edge_node_id")
        if isinstance(raw_node_id, str) and raw_node_id:
            edge_node_id = raw_node_id
            self._device_owner[(group_id, uns.equipment_id)] = edge_node_id
        else:
            edge_node_id = self._device_owner.get((group_id, uns.equipment_id), f"{uns.site}-edge")
        bd_seq = self._active_bd_seq.get((group_id, edge_node_id))
        ts_utc_ms = int(raw["timestamp_utc_ms"])
        raw_val = raw.get("value")
        numeric_val = float(raw_val) if isinstance(raw_val, (int, float)) else None
        is_hist = bool(raw.get("is_historical", False)) or (
            (group_id, uns.equipment_id, ts_utc_ms) in self._historical_markers
        )
        quality = Quality(raw["quality"])
        quality_reason = raw.get("quality_reason")
        # Charter §14 N10: while an edge node or device is latched dead (after NDEATH/DDEATH
        # and before a new NBIRTH/DBIRTH), live UNS frames stay Stale and out of the Good path.
        if not is_hist:
            node_dead = (group_id, edge_node_id) in self._dead_nodes
            dev_dead = (group_id, edge_node_id, uns.equipment_id) in self._dead_devices
            if node_dead and dev_dead:
                quality = Quality.STALE
                quality_reason = "NDEATH+DDEATH"
            elif node_dead:
                quality = Quality.STALE
                quality_reason = "NDEATH"
            elif dev_dead:
                quality = Quality.STALE
                quality_reason = "DDEATH"
        rec = HistorianRecord(
            ts_utc_ms=ts_utc_ms,
            metric_id=uns.topic,
            value=numeric_val,
            unece_unit=UneceUnitCode(raw["unit"]),
            quality=quality,
            quality_reason=quality_reason,
            is_historical=is_hist,
            source_group_id=group_id,
            source_node_id=edge_node_id,
            source_device_id=uns.equipment_id,
            bd_seq=bd_seq,
        )
        written = 1 if self._sink.insert_telemetry(rec) else 0
        # Only newly accepted live records may trigger ISA-18.2 alarm transitions (N9/N20).
        if written == 1 and not rec.is_historical and self._alarm_engine is not None:
            for ev in self._alarm_engine.evaluate(rec):
                self._sink.record_alarm_event(ev)
        return written


class LiveMqttHistorianRunner:
    """Subscribe to an authenticated N22 MQTT broker and feed `SparkplugHistorianConsumer`."""

    def __init__(
        self,
        *,
        config: MqttBrokerConfig,
        consumer: SparkplugHistorianConsumer,
        subscribe_filter: str = "#",
    ) -> None:
        self._config = config
        self._consumer = consumer
        self._subscribe_filter = subscribe_filter
        self._client: mqtt.Client | None = None
        self._lock = threading.Lock()
        self.frames_processed = 0
        self.errors: list[str] = []

    def start(self) -> None:
        client = mqtt.Client(
            callback_api_version=CallbackAPIVersion.VERSION2,
            client_id=self._config.client_id,
            protocol=mqtt.MQTTv311,
        )
        if self._config.username is not None:
            client.username_pw_set(self._config.username, self._config.password)

        connected = threading.Event()
        subscribed = threading.Event()
        connect_rc: dict[str, Any] = {"rc": None}

        def _on_connect(
            c: mqtt.Client, _ud: Any, _flags: Any, reason_code: Any, _props: Any = None
        ) -> None:
            connect_rc["rc"] = reason_code
            is_fail = bool(getattr(reason_code, "is_failure", reason_code != 0))
            connected.set()
            if not is_fail:
                c.subscribe(self._subscribe_filter, qos=1)

        def _on_subscribe(
            _c: mqtt.Client, _ud: Any, _mid: Any, _rcs: Any, _props: Any = None
        ) -> None:
            subscribed.set()

        def _on_message(_c: mqtt.Client, _ud: Any, msg: mqtt.MQTTMessage) -> None:
            with self._lock:
                try:
                    self._consumer.process_mqtt_frame(msg.topic, bytes(msg.payload))
                    self.frames_processed += 1
                except Exception as exc:
                    self.errors.append(f"{msg.topic}: {exc}")

        client.on_connect = _on_connect
        client.on_subscribe = _on_subscribe
        client.on_message = _on_message
        client.connect(
            self._config.host, self._config.port, keepalive=self._config.keepalive_seconds
        )
        client.loop_start()
        if not connected.wait(timeout=self._config.connect_timeout_seconds):
            client.disconnect()
            client.loop_stop()
            raise TimeoutError("timed out connecting historian consumer to MQTT broker")
        rc = connect_rc["rc"]
        if bool(getattr(rc, "is_failure", rc != 0)):
            client.disconnect()
            client.loop_stop()
            raise ConnectionError(f"historian consumer MQTT auth/connect failed: {rc}")
        if not subscribed.wait(timeout=self._config.connect_timeout_seconds):
            client.disconnect()
            client.loop_stop()
            raise TimeoutError("timed out waiting for historian consumer SUBACK")
        self._client = client

    def stop(self) -> None:
        if self._client is not None:
            try:
                self._client.disconnect()
            finally:
                self._client.loop_stop()
                self._client = None

    def __enter__(self) -> LiveMqttHistorianRunner:
        self.start()
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        self.stop()


def format_timescale_upsert_sql(record: HistorianRecord) -> tuple[str, tuple[Any, ...]]:
    """Return parameterized SQL for idempotent N9 TimescaleDB telemetry insert."""
    sql = (
        "INSERT INTO ts_historian.telemetry "
        "(ts, metric_id, value, unece_unit, quality, quality_reason, is_historical, "
        "source_group_id, source_node_id, source_device_id, bd_seq) "
        "VALUES (to_timestamp(%s / 1000.0), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "ON CONFLICT (ts, metric_id) DO NOTHING"
    )
    params = (
        record.ts_utc_ms,
        record.metric_id,
        record.value,
        record.unece_unit.value,
        record.quality.value,
        record.quality_reason,
        record.is_historical,
        record.source_group_id,
        record.source_node_id,
        record.source_device_id,
        record.bd_seq,
    )
    return sql, params
