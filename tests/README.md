# tests — executable understanding

Small, targeted pytest suites that encode what was learned and can't go stale (AGENTS.md
learning practice #4). The centerpiece arrives at Phase 4a: the **cross-source equivalence
suite** — the same physical event replayed through ≥2 divergent sites must yield identical
canonical UNS output.

Phase 1 blocking unit tests live in `tests/test_phase1_l0_contract.py` (schema, melt,
cadence, golden-slice hash, two-process, augmentation, mixed cadence, replay identity /
clock). The Hamid-lock end-to-end path is `tests/test_phase1_e2e.py`: ingest the
committed wide slice → cache JSONL → augment (seed 42) → replay identity, in one test.
The 1 s machine stream is `tests/test_phase1_machine_stream.py` (generate → ingest as
`iiot` → cache → augment → replay; `{machine_id}/{pv}` names; raw 1 s cadence).
All three use `tests/fixtures/datagen/` — no network, no full-dataset CI.
Unit 100 Rev B is `tests/test_unit100_pid.py` (PDF pin + 59 plant-data names).
Phase 0 mapping-table spine tests live in `tests/test_phase0_mapping.py` (one analog `xmeas_7` / `PT-101` across four sites, §14 columns, `scale_linear`, CSV join parity, and exported JSON Schema sync).
Sparkplug B 3.0 / retained ISA-95 UNS contract and SHA-256 manifest tests live in `tests/test_sparkplug_uns_contract.py` (eight unit tests covering `ice-contracts-v1.2.0`).
Phase 2 declarative mapping execution, cross-source equivalence, UNECE flow-rate conversion, Sparkplug B 3.0 / retained ISA-95 UNS publisher, and live Mosquitto MQTT broker transport tests live in `tests/test_phase2_runtime.py` (seven tests).
Phase 3a N22 Mosquitto ACL rule-level formal verification, N9/N10/N11/N20 historian and ISA-18.2 alarm/shelving invariants, `TimescaleDbHistorianSink` SQL checks, Docker Compose/TimescaleDB/Grafana structural checks, and live authenticated Mosquitto broker verification live in `tests/test_phase3_n22_and_historian.py` (eight tests).
The reader of a pinned world bundle is tested in `tests/test_world_bundle.py`. `tests/test_world_bundle_controls.py` takes one of its guards away at a time and shows that a test notices.
`uv run pytest` is **275 passed**. The count comes from `scripts/facts.py tests`.

Run with `uv run pytest`.
