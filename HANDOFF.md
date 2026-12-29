# Project Handoff

**Purpose:** let any agent (or human) pick up this project without re-deriving context.
**Last updated:** 2026-12-28 UTC (reader for the OT slice of a PPC World Model v2 bundle, issue #81; see section 2). Before that, 2026-12-03 UTC (Generalized ICE contract package `ice-contracts-v1.2.0`, Phase 2 N22 Mosquitto Docker Compose + rule-level ACL formal verifier, and Phase 3a OT TimescaleDB historian schema, `TimescaleDbHistorianSink`, Grafana provisioning, and in-process MQTT historian/ISA-18.2 alerting runtime ready: `docker/docker-compose.yml` `--profile ot-core` (`mosquitto` N22 auth/ACLs, `timescaledb` `ts_historian` hypertables + `1m` continuous aggregate + boundary-aware `gapfilled_series`, `grafana` provisioned datasource/4-panel dashboard including EEMUA-191 10-minute rate KPI), and `src/scada_harmonizer/runtime/` (`mapper.py`, `sparkplug_publisher.py`, `mqtt_broker.py`, `n22_acl.py`, `historian.py`) with `202` passing tests. Containerized historian consumer daemon deployment, 24 h store-and-forward drill, and Phase 4a central EMQX site-forwarder remain next. Run `scripts/facts.py main` for the tip.)

Read section 2 for current status and section 3 for the next build slice.
The [master index](docs/LSC-000_Master_Index.md) maps each subject to its owner.

---

## 1. Project authority

[The project charter](docs/LSC-001_Problem_Statement_and_Project_Charter.md)
defines the project. This file owns continuity and current status.

## 2. Current status (2026-12-28)

World bundle reader (2026-12-26, issue #81): `src/scada_harmonizer/world_bundle/`
reads the OT slice of a pinned bundle of PPC's World Model v2 and gives each
native tag name one meaning and one unit, or none. That bundle has another format
than the `WorldExportBundle` v1/v2 artifacts named below, and PPC has not
released one. `config/world_bundle.lock.json` therefore pins none, and the reader
opens nothing without a digest. Nothing else in this repository uses the reader yet. The next step is to pin the first released bundle with the steps in the
[package README](src/scada_harmonizer/world_bundle/README.md).

Ecosystem alignment (2026-12-02): `README.md`, `LSC-REF-001`, `LSC-003`, and
`LSC-REG-002` now align around the unified five-repository model (`EPM -> PPC ->
{ICE, EDI, ECE}`). `EPM` owns the company-agnostic downstream refining ontology
(`ds-business-process/1.0`, pending upstream release), `PPC` owns the single
canonical synthetic Refinery A world model and publishes `WorldExportBundle`
v1/v2 `observable/` OT streams to `pearland-petroleum-corp` (isolating hidden
truth in `pearland-petroleum-hidden` and retiring `lagos-chem-l0` on 2026-11-27
under `ADR-0057`), and `PPC` adopted approved `ice-contracts-v1.2.0` across all
22 Refinery A frozen OT tags over live Mosquitto transport. `ICE` remains
enterprise-agnostic; in-repo Phase 1 `LSC` and `TEP` fixtures stay strictly as
fast unit-test and historical home-lab fixtures.

Dagger v1.0.0-beta.25 wraps the unchanged
`scripts/check.sh`. Run `./scripts/dagger.sh check --progress plain`.
Local success, cache reuse, failure invalidation, and private-input filtering
were verified, then repeated for the beta after the owner approved it.
A real native Cloud run rejected stable v0.21.11 because this account requires
v1.0.0-beta.19 or later. The beta project check passed on the PR merge commit
for `5c0cf72`; native Cloud Checks now replaces the duplicate Actions workflow.
PR #61 carries this setup; run `gh pr view 61` for its live review and merge state.
See [the development guide](docs/DEVELOPMENT.md#dagger-checks) for setup and limits.

Local tooling: `.pi/` joins the ignored agent folders. This clone's ignored
`.entire/settings.local.json` sets `strategy_options.push_sessions` to `false`.
Entire recording remains enabled; automatic checkpoint uploads are off.
This setting is local and does not configure other clones.
The ignore rule landed in PR #60; the mapping slice below is unchanged.

**Decided 2026-11-08, merged via PR #62** (docs-only): charter §14.7 adds N36 (`identity_map.match_rule`
vocabulary = SKOS mapping relations minus `skos:relatedMatch`, plus the local `unresolved` state;
refines N15, no new column) and
N37 (competency questions gate the first `config/ontology/*.ttl`; anchors §12 #13's
ontology-authoring role; carried in the §8.1 Phase 5b.1 exit criterion). Owner-approved
2026-11-08; the owner's recorded words and the agent refinement are in the session log.
Adapted from the Intentional Arrangement / Ontology Pipeline resource catalog (Jessica Talisman).
Merged at head `af59e2a` with all checks green (Dagger, Bugbot, three Cursor agents) and the
reviewer's MERGE on that head; independent review ran on Kimi/K3.1 Pro (two rounds).

Also merged 2026-11-08: PR #63 (this file's post-merge fix, merged at `b62d0ea` 06:12 UTC via
the owner's session) and PR #64 (Brick Schema assessed in LSC-REF-001 as a reference, not
adopted — owner-approved in-session; two Kimi review rounds, then Cursor bot inline comments
(three claims across two comments: subsystem list, point-class pattern claim, SHACL citation)
fixed
in `54500d7`; the bot cleared the fixed head ("Clean on `54500d72`", COMMENTED 07:09:15Z) and
`cursor[bot]` merged at 07:09:23Z).

> **This section is the only place the current status lives.** `README.md` and
> `AGENTS.md` point here rather than restating it, because three copies drifted:
> they quoted `main` at two different commits while the truth was a third.

**Phase: `ice-contracts-v1.2.0` and Phase 2 runtime (`mapper.py`, `sparkplug_publisher.py`, `mqtt_broker.py`) are on `main`; Phase 1 L0 code remains on `main` as standalone unit-test code (historical R2 bucket `lagos-chem-l0` was retired on 2026-11-27 under PPC `ADR-0057`). 1 s machine
stream landed (#33). Unit 100 Rev B one-pager + 59-row tag list landed (#35). The figures tool
landed (#46). PR #57 merged: charter §12 #13 amendment splits Plane 3 into three roles
(catalog = OpenMetadata 2.x; ontology authoring = RDF/OWL + SHACL validated by Apache-2.0
`pyshacl`; runtime graph = Neo4j fed from the SHACL-validated TTL via BSD-3-Clause `rdflib`
→ Cypher `MERGE`). Generalized mapping + Sparkplug/UNS contracts (`ice-contracts-v1.2.0`, 13 UNECE Rec 20 units) and live loopback Mosquitto transport landed (#75, #76); Docker Compose Mosquitto N22 ACLs and the Phase 3a OT TimescaleDB historian foundation (`n22_acl.py`, `historian.py`, `docker/{docker-compose.yml,mosquitto/,timescaledb/,grafana/}`) are now in place, while the containerized historian daemon (Phase 3b) and Phase 4a+ consumers stay staged. Walkthrough is a parallel
path, not a gate. Cursor remains at §0.2.**

**The `main` tip is deliberately not pinned in this file.** It moves on every merge, and a pin here
went stale twice — once while this very section was being written. The table below gives the
command that reports it instead: `scripts/facts.py main`, which answers "what is on main" and not
"what am I on". `scripts/facts.py status` lists every place a document still claims a commit, so a
new one is easy to find and remove.

**Do not confuse the two leftovers (Hamid, 2026-08-20).** L0 *data* for Unit 100 is
done. The unfinished P&ID work is a *drawing book* + a later *DEXPI graph*, not
ingestion. The mapping table consumes the 59 L0 names already in
`tests/fixtures/datagen/pid/tag_schedule.csv`. Extra sheets do not unlock
Sparkplug. DEXPI does not unblock Phase 0. See §2.1 and §3.

**Hamid lock (2026-08-18, via Chief Architect; status refreshed 2026-08-19).** Pack the
Diagram 1 v2 L0 cuts as a written note in this file. Do not copy or edit the original
Eraser file `MgnB91QGOhX8xWiKeaAK`. Do not build a second full cloud-architecture canvas
now. The original stays the walkthrough lock target (cursor still §0.2 Purdue). A copy
gets the L0 seat/caption fixes only after the walkthrough is ready to lock. The N8
fast-class hole landed as `#33` (`generate_machine_stream`, P-101 / K-201). Not the
landed Kaggle IIoT file as a 1 s process stream. Not interpolated TEP. Still no mapping
YAML, no Sparkplug, no second plant. The Unit 100 Rev B one-pager landed on `#35` after
this lock (same Phase 1 TEP/IIoT keys). Extra P&ID pages are not drawn. N8 is not rewritten.

**Packed Diagram 1 v2 L0 cuts (Thread B, L0 to PLC). Packed, not drawn. For a later copy only.**

Musts:
1. Split IIoT off the TEP Replay → Sensors → PLC path. Snapshot-per-machine. Do not mix streams.
2. Scan classes are P1 / mapping `source_cadence`, not L0 warehouse. Drop "slower scan classes"
   from TEP and "~1s fast class" from IIoT. N8 fast class = extras + later machine stream.
   Do not rewrite N8.
3. Replay metadata seat (not Sensors): TEP `faultNumber` / `simulationRun` / split; IIoT
   `Machine_ID` / `Machine_Type`.
4. L0 join key: `(source_dataset, source_column)` → `metric_registry`. Poller raw-counts is
   L1 disguise.

Shoulds: R2 `lagos-chem-l0` as Replay upstream (wide Parquet, melt-on-read), distinct from
L4 MinIO; TEP splits are partitions not boxes; "4 sites re-skin" is TEP-only; Sensors
caption so vibration/power are not TEP PVs; HITL "L0 Shadow" (N30) vs Purdue L0.

Design + charter complete; **all infrastructure decisions resolved**. Phase 1 L0
(ingestion / generation / augmentation / replay) is on `main` (PRs #28 + #29 + #31 + #33).
The first locked mapping-table slice (`config/mappings/unit100_pt101.yaml` + `units.yaml` +
Pydantic contract models in `src/scada_harmonizer/datagen/plc_mapping/models.py`) is implemented
and is **not gated** on the walkthrough (owner lock 2026-08-19). Hamid runs Diagram 1 independently. Hand-built Eraser **Diagram 1 v2** is
still the walkthrough + lock target for Diagrams 2 & 3. Those diagrams stay just-in-time.

**Repo snapshot:**

| Fact | Reality |
|------|---------|
| `main` HEAD | Run `scripts/facts.py main` — not `head`, which reports the branch you are on. Not pinned here: it moves on every merge |
| Runtime | Python 3.13 + **polars + pydantic** (`uv`; no pandas) |
| Warehouse | Historical R2 `lagos-chem-l0` bucket (18 objects, `2,744,948,808` bytes) was inventoried and retired on 2026-11-27 under PPC `ADR-0057`; observable PPC Refinery A exports live in `pearland-petroleum-corp` |
| R2 object I/O | Historical R2 `lagos-chem-l0` retired (`ADR-0057`). No package R2 reader yet; future observable OT reads target consumer observable buckets (for PPC, `pearland-petroleum-corp`), never hidden-truth buckets |
| Tests | **275 tests** — from `scripts/facts.py tests`, never counted by hand. No external network (live MQTT tests use loopback `127.0.0.1` Mosquitto), no full warehouse |
| Phase 1 code | `datagen/{generation,ingestion,augmentation,replay}` + `records.py` / `pipeline.py` (pre-PPC synthetic data superseded as enterprise truth per 2026-11-30 owner ruling; kept as unit-test code) |
| Reusable contracts (`ice-contracts-v1.2.0`) & Phase 2–3a runtime | `config/mappings/{mapping-table.schema.json,sparkplug-uns-contract.schema.json,units.yaml,ice-contract-manifest.json}`, `datagen/plc_mapping/models.py`, `datagen/sparkplug/contracts.py`, `runtime/{mapper.py,sparkplug_publisher.py,mqtt_broker.py,n22_acl.py,historian.py}`, `docker/{docker-compose.yml,mosquitto/,timescaledb/,grafana/}` |
| 1 s class | `generate_machine_stream` — P-101 / K-201; `friendly_name` = `{machine_id}/{pv}` |
| Goldens | TEP `f5b9d1cf…e6d33516` (unit-test pin); machine stream `84b9f088…2159f0` |
| Unit 100 L0 join | Rev B PDF + 59-row CSV. **Done for ingestion.** Extra pages + DEXPI are other tracks (§2.1) |
| Not in repo | Phase 3b containerized historian consumer daemon & 24 h store-and-forward drill; Phase 4a central EMQX + Python site-forwarder + N23 TLS; Phase 5+ IT ODS/CDC/Neo4j consumers; DEXPI / `book.py`; Marimo notebooks; R2 melt client |
| Open PRs | Run `gh pr list --state open`. Not listed here, for the same reason |
| Walkthrough | **parallel, not a build gate.** §0.1 done; Hamid resumes §0.2 Purdue |

**Exact cursor:** `docs/LSC-009_Walkthrough_Progress.md` (surface-independent bookmark). §0.1 ISA-95 is
**done**; **§0.2 Purdue is next**; then §0.3 IEC 62443, then Threads B → C → A, then cross-cutting.

**Phase 1 record:** `docs/LSC-005_Phase_1_Data_Record.md` (HTML twin + assets).
**Datasheet:** `docs/LSC-006_Phase_1_Datasheet.md`. Do not copy that write-up into this file.

### 2.1 Two leftover tracks — do not mix them

**Track A — L0 / ingestion (DONE).** Generate → melt → augment → replay is on
`main` (retained as standalone unit-test code; the historical `lagos-chem-l0` R2
bucket was retired on 2026-11-27 under PPC `ADR-0057`). The 59 `plant_data_name`s in
`tests/fixtures/datagen/pid/tag_schedule.csv` **are** the L0 names
(`xmeas_*`, `xmv_*`, `P-101/…`, `K-201/…`, `xv_feed`). CI pins the PDF hash
and the 59-name set. You can continue the OT build without more drawings.

**Track B — drawing book + DEXPI (NOT done; not the next build slice; now in scope
for Phase 5b.1, §12 #20).**

| Missing | Kind | When to pick it up |
|---------|------|--------------------|
| Index + analyzer (print AT-201..AT-219) + legend | Extra PDF pages. Architect lock: these **before** more process sheets. Titles become sheet N of N, not “1 of 1”. Caption: “1 second machine stream on P-101 and K-201”. | Owner-triggered drawing lap. Packet: `docs/LSC-007_Unit_100_Engineering_Record.md` → Extra pages. Do not invent a second factory. |
| `models/unit100_dexpi.json`, `tag_schedule.py`, `book.py` | Grok Bot pack. Lost. Graph of equipment / nozzles / lines. | **Phase 5b.1** (engineering graph — the ET leg is now in scope, §12 #20). Do **not** rebuild to unblock mapping or Sparkplug. |
| `data/tag_schedule.parquet` | Drawing note 2. | Issued join is the CSV. Do not recreate parquet as a second pin. |

`provenance=drawing` vs `reconstructed` in the CSV is honest: most
instrument↔TEP pairings were rebuilt after the Grok Bot pack was lost.
That is good enough for mapping-table join keys. Pipe/stream cells are
list columns, not a second naming system.

### Documentation reorganization

The documentation batch is tracked in
[PR #54](https://github.com/aadehamid/scada_harmonization/pull/54).
It used `docs/reorganize-project-documents`, initially based on PR #53.
Cursor merged #53 at 2026-10-08 04:56:35 UTC, and #54 was retargeted to main.
Use `gh pr view 54` for its current review and merge state.

The [master index](docs/LSC-000_Master_Index.md) owns navigation. Working rules
are in [working conventions](docs/WORKING_CONVENTIONS.md), and dated sessions
are in [session history](docs/history/SESSION_LOG.md). The charter remains the
governing design. Two new records fill source/interface and technology-reuse gaps;
redundant subject guides were omitted after an overlap audit.

The [batch record](docs/DOCUMENTATION_REORGANIZATION.md) and
[running log](docs/REORGANIZATION_LOG.tsv) hold authorization, evidence, and
review history. The separate gpt-6-sol reviewer first cleared `ffc2c00` against
PR #53's then-head `0b7a5a2`. Later exact-commit verdicts are posted on #54.
Checks and the pre-push hook passed; a planted incorrect schedule figure also
proved hook rejection before restoration.

PR #53's reviewed Git-ignore fix is on main. Cursor merged PR #52 at 2026-10-08
05:06:14 UTC. Its reviewed session note is preserved in session history. The PR
reviewer owns merging. The documentation author watches reviews and pushes checked fixes.

### Retrospective follow-up (2026-10-08)

The documentation checks now include local links, assets, heading targets, and
whole-file migration-map consistency through `scripts/facts.py links`. The
development guide defines the supported markup and limits. The historical-source
review rule remains in `REVIEW_STANDARDS.md`. The mapping slice in section 3
remains the next build task. This follow-up uses PR #55; run `gh pr view 55`
for its live review and merge state.

### Decision authority

Existing decision identifiers and qualifications live in charter sections 12,
13, and 14. Use [the decision index](docs/LSC-REG-001_Decision_Index.md) to find
them. This handoff does not maintain a second decision ledger.

---

## 3. What's next — Phase 3b containerized historian daemon and Phase 4a central EMQX

### Completed contract package (`ice-contracts-v1.2.0`), Phase 2 N22 broker, and Phase 3a OT historian foundation

Both generalized reusable ICE contract schemas (supporting arbitrary enterprise/site IDs and 13 UNECE Rec 20 units including `J62` `bbl/h -> MQH` and `L71` `t/day -> KGS`) are published and pinned by SHA-256 in `config/mappings/ice-contract-manifest.json`, alongside the Phase 2–3a runtime and `ot-core` Docker Compose stack:
1. Declarative tag-to-ISA-95 mapping contract (`config/mappings/mapping-table.schema.json`, `config/mappings/units.yaml`, `src/scada_harmonizer/datagen/plc_mapping/models.py`).
2. Declarative Sparkplug B 3.0 and retained ISA-95 UNS publication contract (`config/mappings/sparkplug-uns-contract.schema.json`, `src/scada_harmonizer/datagen/sparkplug/contracts.py`).
3. Phase 2–3a runtime: declarative harmonization mapper, Sparkplug B 3.0 / retained ISA-95 UNS publisher, live `paho-mqtt` broker transport (`runtime/{mapper.py,sparkplug_publisher.py,mqtt_broker.py}`), rule-level formal N22 ACL verifier (`runtime/n22_acl.py`), and Phase 3a OT historian consumer, `TimescaleDbHistorianSink`, boundary-aware N11 gap-fill, and ISA-18.2 alerting with shelving (`runtime/historian.py`).
4. Local `ot-core` Docker Compose infrastructure (`docker/docker-compose.yml`, `docker/mosquitto/`, `docker/timescaledb/init.sql`, `docker/grafana/provisioning/`): authenticated Mosquitto with N22 ACLs, TimescaleDB `ts_historian` hypertables (`PRIMARY KEY (ts, metric_id)` N9, 4-state quality N10, `telemetry_1m` continuous aggregate & boundary-aware `gapfilled_series` N11, `events` N20), and provisioned Grafana dashboard with gap-filled series and EEMUA-191 10-minute alarm rate KPI.

### Next build session — Phase 3b containerized historian daemon and Phase 4a central EMQX

Per the owner's 2026-11-30 ruling ("All the existing syntheic data in other repos are no longer valid since they were created before PPC world model"), do not expand or calibrate against legacy pre-PPC `lagos-chem-l0` R2 data. Next steps package the historian consumer as a containerized Compose service (with a live PostgreSQL driver and 24-hour store-and-forward outage drill, N12), then add Phase 4a central EMQX (`N23` TLS `:8883`), Python site-forwarder, and cross-source equivalence tests consuming observable OT streams exported by PPC's canonical Refinery A world model through `ice-contracts-v1.2.0` and `src/scada_harmonizer/runtime/`.

**Locked parameters carried forward from the first slice (2026-08-20):**

| Item | Value |
|------|--------|
| Format | **YAML** (TOML/JSON question closed) |
| Stage 1 | L0 `friendly_name` already stored: `xmeas_7`. Do not invent a second semantic alias. |
| Drawing join | `PT-101` → `xmeas_7` (CSV row; `provenance=reconstructed`) |
| Stage 3 Sparkplug | `R-101/Pressure` (asset path; Unit 100 / R-101) |
| Sites | Beaumont `N7:20` (AB **raw counts**, N17) · Geismar `DB1.DBD24` (Siemens) · Rotterdam `PT101_PV` (Ignition-style) · Corpus Christi `UNIT100.PT101.PV` (CygNet compound) |
| `source_cadence` | `180s` (TEP honest; do not rewrite N8) |
| `interpolation_type` | `linear` |
| UNECE `unit` | `KPA` (TEP reactor pressure is kPa) |
| Scale | Beaumont: `raw_min=6208` `raw_max=31208` (charter N17 4–20 mA counts) → `eu_min`/`eu_max` in kPa. Other three sites publish EU floats (`scale_linear` identity). Confirm EU span against Downs & Vogel / warehouse min-max in that session — do not guess a process limit in the YAML comment as if measured. |
| Quality | Clean rows `Good`. Per-site quality **map** column exists (N10); Beaumont integer status → Good/Uncertain/Bad/Stale can be a stub map. |
| Governance | owner / definition / lineage on the metric (catalog, not a comment) |
| Out of this slice | lots / work-order / material IDs (Phase 5); machine-stream PVs (already EU; later rows); R2 melt client |

**Shipped in the first mapping PR (`mapping-contracts-v1.0.0`):**

1. `config/mappings/unit100_pt101.yaml`, `config/mappings/units.yaml`, and exported `config/mappings/mapping-table.schema.json`.
2. Pydantic v2 models (`MappingTable`, `MetricMapping`, `SiteBinding`, `LinearScale`, `QualityMap`, `UnitsTable`, `scale_linear`) under `src/scada_harmonizer/datagen/plc_mapping/models.py`.
3. `tests/test_phase0_mapping.py` validating YAML, all four sites, §14 columns, `units.yaml`, CSV `PT-101` → `xmeas_7` join parity, and exported JSON Schema sync with no network calls.

### P&ID drawing lap — pickup when Hamid says so (not the default next)

**Kickoff prompt:**

> Read `docs/LSC-007_Unit_100_Engineering_Record.md` (Extra pages + domain locks) and
> `tests/fixtures/datagen/pid/`. One plant. Rev B process sheet stays. Draw
> index + analyzer (AT-201..AT-219) + legend **before** any new process page.
> Titles are sheet N of N. Say “1 second machine stream on P-101 and K-201”.
> Do not invent a second factory. Do not start Phase 5b.1 extraction. Do not
> change L0 names. Update the PDF pin + `docs/LSC-007_Unit_100_Engineering_Record.md` if the book
> hash changes.

### Walkthrough (Hamid, parallel — does not block build) — resume at §0.2 (Purdue)

Walkthrough remains a parallel path at §0.2. Cursor: `docs/LSC-009_Walkthrough_Progress.md`.
Original Eraser `MgnB91QGOhX8xWiKeaAK` stays the lock target. Packed L0 cuts live in
§2 of this file, not drawn. The N8 fast-class hole is closed (`#33`).

**Not now (unless Hamid redirects):** Diagram 1 lock, second plant,
DEXPI rebuild, extra P&ID pages, Eraser copy, R2 melt-on-read client in the
package. (Phase 2 N22 Mosquitto Compose stack and Phase 3 TimescaleDB/Grafana
historian are implemented; Phase 4a central EMQX site-forwarder + N23 TLS is next.)

Historical warehouse note (not the next piece): R2 `lagos-chem-l0` (wide
Parquet, melt-on-read) was inventoried and retired on 2026-11-27 under PPC
`ADR-0057`. Historical Phase 1 details remain in
`docs/LSC-005_Phase_1_Data_Record.md` and `docs/LSC-006_Phase_1_Datasheet.md`.

**Walkthrough kickoff (when that parallel session runs):** *"Read `docs/LSC-008_End_to_End_Walkthrough.md` (the script),
`docs/LSC-009_Walkthrough_Progress.md` (the cursor), and `docs/LSC-010_Learning_Log.md` (notes so far). We are
running the Diagram 1 v2 end-to-end teaching walkthrough. §0.1 ISA-95 is done. Continue from §0.2,
the Purdue model, using the five-beat cadence (problem tie-in, mechanism, web research with cited
sources, gap check against Diagram 1 v2, one-line teach-back), pausing for questions between
steps, and logging glossary terms to `docs/LSC-010_Learning_Log.md`. After Purdue, do §0.3 IEC 62443, then
Threads B, then C, then A."*

**Diagram URL (v2, 2026-07-06, the walkthrough + lock target):**
https://app.eraser.io/workspace/MgnB91QGOhX8xWiKeaAK?diagram=133RhOiN_-G6Ko5kaTj8&layout=canvas
*(2026-06-23 original kept for history:
https://app.eraser.io/workspace/6Ng61sTaot9VjtU87bEY?diagram=vheRVPpajwodCEDwqnBZ&layout=canvas)*

Cadence, block order, and the §14 gap checklist live in
`docs/LSC-008_End_to_End_Walkthrough.md`. Do not copy them here.

**Walkthrough complete → Diagram 1 locked as the template for Diagrams 2 & 3.**
That lock does **not** unblock the mapping table — the table was never waiting
on it after 2026-08-19. The uv skeleton already landed (PR #22). Diagrams 2 & 3
stay just-in-time (Diagram 2 = UMH Core, §12 #16; Diagram 3 before Phase 6).

---

## 4. Working method

Follow [working conventions](docs/WORKING_CONVENTIONS.md) for the learning
cadence, Git workflow, diagrams, and handoff discipline. Follow
[the development guide](docs/DEVELOPMENT.md) for checks and tools.

## 5. Document map

Use [the master index](docs/LSC-000_Master_Index.md). Historical session notes
are in [the session log](docs/history/SESSION_LOG.md).

## 6. Implementation gates

The first mapping slice still needs an engineering-unit span supported by the
source or warehouse evidence. See section 3. Later phase gates and exit criteria
are in charter section 8.1. This documentation reorganization does not select the
Phase 5b.1 extraction toolchain or close implementation gates.
