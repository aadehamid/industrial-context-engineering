"""Live MQTT broker transport (paho-mqtt) and observable stream publisher (Phase 2 runtime).

Bridges the transport-agnostic `HarmonizationPipeline` and `SparkplugUnsPublisher` onto a real
MQTT v3.1.1 broker (such as Eclipse Mosquitto), including Sparkplug 3.0.0 Last Will and Testament
(`NDEATH`) registration and deterministic delivery confirmation.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion, MQTTErrorCode
from pydantic import BaseModel, ConfigDict, Field

from scada_harmonizer.runtime.mapper import HarmonizationPipeline, RawSiteObservation
from scada_harmonizer.runtime.sparkplug_publisher import SparkplugUnsPublisher


@dataclass(frozen=True)
class MqttBrokerConfig:
    """Connection parameters for a live MQTT v3.1.1 broker."""

    host: str = "127.0.0.1"
    port: int = 1883
    client_id: str = "ice-sparkplug-edge"
    keepalive_seconds: int = 60
    connect_timeout_seconds: float = 5.0
    publish_timeout_seconds: float = 5.0


class StreamPublishSummary(BaseModel):
    """Structured summary returned after replaying observations through pipeline and publisher."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    total_observations: int = Field(ge=0)
    published_count: int = Field(ge=0)
    buffered_count: int = Field(ge=0)
    unique_uns_topics: list[str] = Field(default_factory=list)


class PahoMqttTransport:
    """`MqttTransport` backed by `paho.mqtt.client.Client` with optional Sparkplug LWT."""

    def __init__(
        self,
        config: MqttBrokerConfig,
        *,
        lwt_frame: tuple[str, bytes, bool] | None = None,
        client_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._config = config
        self._lwt_frame = lwt_frame
        self._client_factory = client_factory
        self._client: Any | None = None
        self._connected = False

    @property
    def connected(self) -> bool:
        return self._connected

    def connect(self) -> None:
        if self._connected:
            return
        client = (
            self._client_factory()
            if self._client_factory is not None
            else mqtt.Client(
                callback_api_version=CallbackAPIVersion.VERSION2,
                client_id=self._config.client_id,
                protocol=mqtt.MQTTv311,
            )
        )
        if self._lwt_frame is not None:
            lwt_topic, lwt_payload, lwt_retain = self._lwt_frame
            if lwt_retain:
                raise ValueError("Sparkplug 3.0.0 NDEATH LWT must never set retain=True")
            client.will_set(lwt_topic, payload=lwt_payload, qos=1, retain=False)

        connect_event = threading.Event()
        connect_result: dict[str, Any] = {"reason_code": None}

        def _on_connect(
            _client: Any,
            _userdata: Any,
            _flags: Any,
            reason_code: Any,
            _properties: Any = None,
        ) -> None:
            connect_result["reason_code"] = reason_code
            connect_event.set()

        client.on_connect = _on_connect
        client.connect(
            self._config.host, self._config.port, keepalive=self._config.keepalive_seconds
        )
        client.loop_start()
        if not connect_event.wait(timeout=self._config.connect_timeout_seconds):
            client.disconnect()
            client.loop_stop()
            raise TimeoutError(
                f"timed out connecting to MQTT broker at {self._config.host}:{self._config.port}"
            )
        reason_code = connect_result["reason_code"]
        is_failure = bool(getattr(reason_code, "is_failure", reason_code != 0))
        if is_failure:
            client.disconnect()
            client.loop_stop()
            raise ConnectionError(f"MQTT broker rejected connection: {reason_code}")

        self._client = client
        self._connected = True

    def publish(self, topic: str, payload: bytes, *, qos: int = 0, retain: bool = False) -> None:
        if not self._connected or self._client is None:
            raise RuntimeError("PahoMqttTransport.connect() must be called before publish()")
        info = self._client.publish(topic, payload=payload, qos=qos, retain=retain)
        if info.rc != MQTTErrorCode.MQTT_ERR_SUCCESS:
            raise RuntimeError(f"MQTT publish to {topic!r} failed with rc={info.rc}")
        info.wait_for_publish(timeout=self._config.publish_timeout_seconds)
        if not info.is_published():
            raise TimeoutError(f"MQTT publish to {topic!r} did not complete before timeout")

    def close(self) -> None:
        if self._client is not None:
            try:
                self._client.disconnect()
            finally:
                self._client.loop_stop()
                self._client = None
                self._connected = False

    def __enter__(self) -> PahoMqttTransport:
        self.connect()
        return self

    def __exit__(self, _exc_type: Any, _exc: Any, _tb: Any) -> None:
        self.close()


def stream_observations_to_broker(
    *,
    pipeline: HarmonizationPipeline,
    publisher: SparkplugUnsPublisher,
    observations: Iterable[RawSiteObservation],
    host_online_timestamp_utc_ms: int | None = None,
    emit_death_on_complete: bool = False,
) -> StreamPublishSummary:
    """Conform raw observations through `pipeline` and publish them through `publisher`."""
    if host_online_timestamp_utc_ms is not None and not publisher.host_online:
        publisher.publish_host_state(online=True, timestamp_utc_ms=host_online_timestamp_utc_ms)

    total = 0
    published = 0
    buffered = 0
    seen_topics: list[str] = []
    seen_set: set[str] = set()

    for raw_obs in observations:
        total += 1
        conformed = pipeline.conform(raw_obs)
        if conformed.uns_topic not in seen_set:
            seen_set.add(conformed.uns_topic)
            seen_topics.append(conformed.uns_topic)
        if publisher.publish_observation(conformed):
            published += 1
        else:
            buffered += 1

    if emit_death_on_complete:
        publisher.death()

    return StreamPublishSummary(
        total_observations=total,
        published_count=published,
        buffered_count=buffered,
        unique_uns_topics=seen_topics,
    )
