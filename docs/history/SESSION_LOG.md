# Session history

Historical sessions and selected excerpts relocated from the previous `HANDOFF.md`.
Dated session bodies retain their original wording. Later excerpts include old
sections 2 through 6; they are historical context, not current instructions.
Dates and Git state describe the original sessions. Historical paths in code
spans name the original checkout; Markdown links provide current navigation.
Use the [path map](../DOCUMENT_PATHS.md) to find relocated files. Current status
and the next build slice are in [HANDOFF.md](../../HANDOFF.md).

### 2026-12-01: `ice-contracts-v1.2.0` UNECE flow-rate units and live Mosquitto MQTT broker transport

Added official UNECE Rec 20 flow-rate codes `J62` (`bbl/h -> MQH`, factor `0.158987294928`) and
`L71` (`t/day -> KGS`, factor `1000/86400 = 0.011574074074074073`) to
`src/scada_harmonizer/datagen/plc_mapping/models.py` and `config/mappings/units.yaml` (13 total
units), bumped the contract package to `ice-contracts-v1.2.0` (`mapping-contracts-v1.2.0`), and
regenerated `mapping-table.schema.json`, `sparkplug-uns-contract.schema.json`, and
`ice-contract-manifest.json`. Added `lwt_ndeath_frame()` to `SparkplugUnsPublisher` and built
`src/scada_harmonizer/runtime/mqtt_broker.py` (`PahoMqttTransport` with `paho-mqtt>=2.1.0`,
Sparkplug 3.0.0 LWT registration, delivery confirmation, and `stream_observations_to_broker`), plus
three new unit and live Mosquitto broker integration tests in `tests/test_phase2_runtime.py`
(total 194 tests).

### 2026-11-30: `ice-contracts-v1.1.0` generalized mapping contract and Phase 2 runtime

Generalized `SiteBinding.site_id` and `MetricMapping.source_dataset` in
`src/scada_harmonizer/datagen/plc_mapping/models.py` (removing the four-site
Phase-0 benchmark lock so any enterprise/site such as `refinery_a` validates
natively), added optional per-site `source_unit` with 11 verified UNECE Rec 20
units in `config/mappings/units.yaml`, and bumped the contract release to
`ice-contracts-v1.1.0` (`mapping-contracts-v1.1.0`). Added the transport-agnostic
Phase 2 runtime under `src/scada_harmonizer/runtime/` (`HarmonizationPipeline`
declarative mapper and `SparkplugUnsPublisher` enforcing Sparkplug 3.0.0 TCK
`STATE`, `NBIRTH`/`DBIRTH`/`DDATA`/`NDEATH`, offline store-and-forward without
overwriting retained UNS current state, and `NCMD` rebirth) plus four unit and
cross-source equivalence tests in `tests/test_phase2_runtime.py` (total 191 tests).

### 2026-11-30: Sparkplug B UNS contract and `ice-contracts-v1.0.0` release manifest

Added declarative Sparkplug B 3.0 edge-session and retained ISA-95 UNS publication
contracts (`src/scada_harmonizer/datagen/sparkplug/contracts.py`,
`config/mappings/sparkplug-uns-contract.schema.json`), pinned both reusable schemas
and `units.yaml` by SHA-256 in `config/mappings/ice-contract-manifest.json`
(`ice-contracts-v1.0.0`), added eight unit tests in
`tests/test_sparkplug_uns_contract.py` (total 187 tests), and recorded the owner's
2026-11-30 ruling that pre-PPC synthetic data is superseded by PPC's canonical
world model (keeping `unit100_pt101.yaml` strictly as a unit-test fixture).

### 2026-11-30: Phase 0 mapping-table spine contract (`mapping-contracts-v1.0.0`)

Implemented the locked first mapping-table slice from `HANDOFF.md` §3 (`xmeas_7` /
drawing `PT-101` on `R-101`, Sparkplug `R-101/Pressure`, across Beaumont `N7:20`
raw counts `6208..31208`, Geismar `DB1.DBD24`, Rotterdam `PT101_PV`, and Corpus
Christi `UNIT100.PT101.PV`). Added Pydantic v2 contract models and `scale_linear`
under `src/scada_harmonizer/datagen/plc_mapping/models.py`, committed
`config/mappings/unit100_pt101.yaml`, `config/mappings/units.yaml`, and the exported
Draft 2020-12 schema `config/mappings/mapping-table.schema.json`, added seven unit
tests in `tests/test_phase0_mapping.py`, and kept Sparkplug B UNS publication out of
this slice per the owner lock.

### This session (2026-10-07 → 2026-10-08): the note below, rewritten so it can be true

Hamid asked for the open pull requests to be fixed, and that is the note below: #47, #48 and #51
here, #11 and #13 in `aadehamid/personal-agent-skills`, all merged. This session then rewrote the
note that recorded it, as **#50**, merged 2026-10-08 03:12 UTC in merge commit `6fad81c`. Its
branch was deleted local and remote.

The note reached `main` in #47's merge, at 2026-10-08 01:06:32 UTC, and names #47 as open — false
in that same instant, since that merge is what closed it. #48 was still open then, and #51 had not
been opened.

Its sentences went false as the session ran, and the review records carry a time for each.
The note at `92e2fb7` says, "Every finding from every review round on both branches is fixed,
or answered on the pull request, and the reply says which." That sentence went false at #48's
01:47:50 review, whose finding was answered at 02:15:00, and again at the 02:19:03 review,
answered at 02:38:35. The note also says, "Every review round so far deferred them to keep this
work to its own concern." That sentence went false at 02:14:33, when #51's own review took the guard change instead of
deferring it. The promise that the guard change would come as the next pull request once those two
had merged broke at #51's opening, 02:05:14, before #48 merged. And the merges that closed pull
requests the text still called open — `personal-agent-skills` #13 at 02:42:25, #48 at 02:45:51 —
landed after it, while the text stayed as written.

#50 put them in the past and gave the note one fixed cutoff: **2026-10-08 02:15 UTC**, commit
`f7b9455`, which is 2026-10-07 21:15 local. Merges after it carry their own UTC time.

GitHub's review records for #50 hold six submissions: four blocked on a finding, one approved, one
recorded nothing blocking. #50's body holds a table of the review rounds, which includes the
session's own adversarial runs; those leave no record on the pull request.

Each blocking finding names a commit and the moment it was false:

- **01:51:27** on `1630e53`: the findings sentence was unbounded, so a reader takes #48 as clear
  while #48 held a review from 01:47:50 that was answered only at 02:15:00.
- **02:26:29** on `f7b9455`: "Both were still open when the session ended" contradicts that note's
  own #47 bullet, "The owner merged it while this session ran". #47 merged at 01:06:32.
- **02:46:37** on `c9930e5`: "every review round so far had deferred" was false at the note's own
  last edit, because #51 had merged at 02:32:17.
- **02:59:20** on `ffb4555`: the same clause was false at the cutoff the note had named. #51 had
  opened at 02:05:14. Its two rounds that did not defer the change, at 02:14:33 and 02:15:07,
  preceded the cutoff of 02:15:27 at `f7b9455`. That review adds that naming the 02:32 merge does
  not repair the clause; `a66920a`
  names #47 as the pull request that deferred the change instead.

One defect runs through three records: a claim measured against a moment the sentence does not
name. The 02:46:37 finding is that defect by its own review's reading — the clause is "false at the
note's own last edit, and false on `main`" — and the note's last edit is a moment every commit to
the file moves. Two rows of #50's body are it again: `60eeeb7`, that "this note's last edit" moves
with every commit and #48's 02:45:51 merge had already falsified it; and `a66920a`, that the
opening pair was read against the cutoff when #47 had merged before it.
The other three findings stand alone. The 01:51:27 one was a live status claim, the defect
`REVIEW_STANDARDS.md` already separates from a record. The 02:26:29 one was a contradiction between
two sentences about the same past moment. The 02:59:20 one was false at the moment it named, so it
is not the moving-reference class. Each of the four ended in a fix, and #50's body names the commit
that closed it.

No rule in `REVIEW_STANDARDS.md` covered that moving reference point when #50 merged: the rule
there separates a status claim from a record, and does not reach a moment the document's own edits
move. The home for it — a rule there, or a check — was left to the retro on this session.

**Left open when #50 merged: the guard's environment.** The change is to run `scripts/check.sh`'s
gates under a fixed environment (`env -i` plus only what the checks need), in place of the drop
list of redirecting variables that the review rounds kept lengthening. #51's comment at 02:24:08
proposes it, with the measurement behind it. It says, "it also decides what a check can see",
and leaves the change to the owner's approval rather than making it inside that pull request.
It closes that proposal with "I have put it to him." The record holds the
proposal and that closing note; the approval itself is in the conversation, not on the record. By
03:12, when #50 merged, the four pull requests this session worked through — #47, #48, #50 and #51
— were all merged. The change decides what a check can see, so a CI run is what proves it.

### This session (2026-10-07, later): the open pull requests, and what they leave behind

This note reports that session as it stood at **2026-10-08 02:15 UTC** (2026-10-07 21:15 local,
commit `f7b9455`), this note's cutoff. Pull-request merges that came after it are named where they
happened, with their time.

Hamid asked for every open pull request to be fixed. Two were open here when he asked, both
waiting on him to merge:

- **#47 — status lives in `HANDOFF.md` §2.** It removed the copied status from `README.md` and
  `AGENTS.md`, stopped this file from pinning the `main` tip or listing open pull requests, and
  pointed the figures tool's test-count comparison at §2. It also hardened that tool against a
  caller's environment deciding which tests get counted: a `UV_WORKING_DIR`, a `.env` file's
  `addopts`, an inherited `PYTHONPATH`. Each was reproduced before it was fixed, and each fix was
  reviewed again. **The owner merged it while this session ran.**
- **#48 — `REVIEW_STANDARDS.md`.** The rules a reviewer applies that a script cannot, each with
  the incident that taught it. It was open at the cutoff, and merged at 2026-10-08 02:45 UTC.

Every finding from every review round on both branches was fixed, or answered on the pull request,
and the reply says which, as of the cutoff. #47 was merged by then and #48 was still open, and an
open pull request takes findings after the note that describes it. One check stayed unproven, and
#47 records it:
`PYTEST_DISABLE_PLUGIN_AUTOLOAD` changes nothing unless the environment installs a pytest plugin,
so no test could exercise it.

**The follow-up this session handed on: the guard in `scripts/check.sh`.** It had two holes of one
family. A path it could not read was skipped instead of aborting the comparison, so a change to
that path went unseen. And it compared the working tree while inheriting the caller's environment,
so a `GIT_DIR`, a `UV_WORKING_DIR` or a `PYTEST_ADDOPTS` set in the shell decided what it looked
at. The same file held both, so they belonged in one change. #47 named them as the next pull
request rather than folding them into its own, and that change was **#51**, opened before the
cutoff and merged at 2026-10-08 02:32 UTC. The next build is in §3.

Outside this repository, in `aadehamid/personal-agent-skills`: **#11**
(`docs/working-tree-guard-detail`) **merged** this session, keeping this project's detail on the
working-tree guard and that repo's wording for where the hook's install line goes. Its branch was
deleted, along with three other merged branches that were still in the local clone. **#13** opened
there before the cutoff, carrying two rules this session paid for: an incident in a standards file
is a claim about the past, so read the commit before writing it, and a conflict resolved by a
script is a conflict still there. It merged at 2026-10-08 02:42 UTC.

### This session (2026-10-07): ET leg in scope — drawing-to-graph build (docs only)

Hamid asked to fold the problem statement from a related **private** repo by the
same owner, `aadehamid/Engineering_Drawing_to_Graph`, into this repo's problem
statement. That project's reference organisation is LIONG (Lagos Integrated Oil
and Gas Company); it covers two routes to the same engineering model. Hamid's
framing: **the flat-file / scanned-drawing route is this lab's**, and that
project's **authoring-backend route is the addition**.

Decisions this session:

1. **Cross-reference only** — no build dependency, no coupling between repos.
2. **Keep both framings** — the anonymized industry-discovery patterns stay; the
   named companion project (private, same owner) joins them.
3. **Full build scope — a reversal.** The lab **builds the drawing-to-graph
   path**: extract equipment, instruments, valves, pipes, and connectivity from
   the Unit 100 P&ID (vector PDF first, then scanned variants) and publish an
   engineering graph with source evidence, stable identities, review status, and
   revision control. This **reverses** the document-extraction exclusion (§7,
   §13.3, §13.7 Tier 3). Reason: most LSC sites are brownfield or acquired, so
   the drawing is often the only engineering record. Recorded as **charter §12 #20**.
4. **Phase 5b split** into **5b.1 engineering graph** (the ET leg) and **5b.2
   context** (ERPNext + Neo4j + order-to-cash). New §8.1 exit criterion for 5b.1.

Charter §2 gains the ET problem (tag ≠ asset identity; intersecting lines ≠ pipe
connection; evidence vs. confirmed) and the change problem; §6 gains the ET data
subsection (staged: vector → raster → vision assist); §7, §13.2, §13.3, §13.7
Tier 3 updated; §8/§8.1 restructured; §12 #20 added. Mirrored into `README.md`,
`DOMAIN.md`, `AGENTS.md`, `reference/README.md`. Docs only — no code, no tests.
Branch `docs/et-problem-statement`.

**Not changed:** the next build is still the mapping-table spine (§3). Phase
5b.1 is far off. The extraction toolchain (parser, OCR, symbol detection, vision
model) is not selected — open within §12 #20.

**PR #43 review fixes (same day).** The review automation caught two real
problems, both fixed on the branch. (1) The companion repo is **private**, not
public — the diff had called it a public/open-source repo, linked it, and said
it superseded the EngiGraph folder. All of that is corrected: no links, no
"public" claim, and EngiGraph stays the in-tree ET reference. (2) The §13.3
out-of-scope list had lost **EDMS**, which §12 #20 does not adopt — restored.
Also fixed a leftover contradiction: §2 had said Plane 3 *consumes* the
companion's foundation, which conflicts with the build decision.

### This session (2026-08-21): charter §2 scale fold (docs only)

Hamid dropped an Energy & Chemicals / maintenance-reimagined problem statement.
Verdict: same disease, different organ. Folded **patterns** into charter §2
(contextualization + scalability; site-two / ~18-month redeploy; data products
as the scaling mechanism; contextualize-before-models; HITL atrophy). README +
`DOMAIN.md` mission sentence mirrored. Discarded: agentic SAP/PO/work-window
orchestration, AI auto-tag-mapping, MRO dollar figures, vendor name-drops.
Plane 4 flagship stays yield / production-leakage. Mapping-table spine is still
the next **build**. Walkthrough cursor untouched.

### This session (2026-08-20): pick mapping spine; document the fork

Hamid asked where to continue given unfinished P&ID feelings after the
Grok Bot loss. Decision: **next build is the mapping-table spine**
(Phase 0 exit). P&ID extra pages stay an owner-triggered drawing lap
(§2.1 Track B) — not abandoned, not a gate. YAML vs TOML/JSON closed:
**YAML**. First row locked: `xmeas_7` / `PT-101`. R2 object list/get/put
verified from Cursor Cloud secrets; probe object deleted; no package
reader added. Walkthrough cursor untouched.

### This session (2026-08-18): Hamid lock via Chief Architect (docs only)

Hamid locked the order: pack Diagram 1 v2 L0 cuts here; do not touch Eraser
`MgnB91QGOhX8xWiKeaAK`; no second architecture canvas; next work at lock
time was the N8 fast-class hole (later closed by `#33`). Walkthrough cursor
untouched. N8 untouched. One-line pointer in `design/LEARNING_LOG.md`.

### This session (2026-08-18): R2 persist and #31 merged

Hamid persisted L0 on Cloudflare R2 bucket `lagos-chem-l0` (ENAM). Warehouse is wide
Parquet compressed with zstd, including the 9,600,000-row Faulty Testing native.
Raw stays on R2 (1,419,880,076 bytes, no csv). The 58,661,861,866-byte history JSONL
was deleted. 96 GiB was an estimate, never the warehouse. Polars PR #31 merged.
`main` is `7da1621`. Walkthrough stays parallel at §0.2. Datasheet:
`design/PHASE1_DATASHEET.md`. Do not copy the write-up here.

### This session (2026-08-19): merge `origin/main` (`e2c7ff3`) into #32

Fetched `main` and merged. All conflicts were unions (R2 warehouse + datasheet
from this branch; 1 s machine stream #33 and Unit 100 #35 from `main`).
Intent-timing only: the 2026-08-18 lock said next was the N8 hole; `#33`
and `#35` later landed on `main`. Resolution keeps packed L0 cuts + R2
persist, marks the N8 hole done, keeps Unit 100, leaves extra P&ID pages
undrawn. Charter N8 and §8.1 table untouched. Walkthrough cursor untouched.

### This session (2026-08-19): walkthrough parallel + Unit 100 one-pager

Hamid lock: the Diagram 1 walkthrough **runs in parallel** and **does not
block build**. Mapping-table YAML can start when the build needs it. #34
merged (`2003cbb`); leftover docs branch deleted. Recovered the Rev B PDF
from Hamid's upload and landed it under `tests/fixtures/datagen/pid/` with a
59-row reconstructed tag list (1:1 drawing name → existing L0 names). Grok
Bot DEXPI / `tag_schedule.py` pack was not recovered — `provenance` column
says so. Extra pages not this lap. Do not invent a second factory. Do not
stack on #32.

### This session (2026-08-19): git cleanup after #33 merge

`main` is `7b6cdd5` (PR #33 squash-merged). Local leftover
`cursor/phase1-1s-machine-stream-7d33` deleted (`-D` after squash). Remote
already gone; pruned stale `origin/cursor/pandas-to-polars-8a59` (#31) and
`origin/cursor/phase1-1s-machine-stream-7d33`. PR #32 left open. Unit 100
P&ID Rev B was not in the repo at that cleanup (PDF only). Landed later
the same day — see the session note above. Do not invent a second factory.
This pass syncs README, AGENTS, charter §8 reality note, Phase 1 record +
HTML twin, learning log, synthetic-data notes, `tests/README.md`, and the
archived Python-centric banner to `7b6cdd5` / 34 tests. Charter N8 text
untouched. PR **#34** was that docs-only branch (now merged).

### This session (2026-08-18): N8 1 s machine stream (PR #33)

Charter §14 N8 fast class was a hole: Kaggle IIoT is a snapshot, TEP is 180 s,
extras inherited the host grid. Added `generate_machine_stream` — seeded wide
Polars frame at native 1 s UTC, ingested as `SourceDataset.IIOT`. Machine
identity is stream metadata, not an L0 PV (`METADATA_COLUMNS`). Extras ride
that 1 s grid. Golden slice 2×20 s×3 PVs. TEP 180 s and Kaggle-snapshot tests
stay green. Charter N8 text and Phase 0 `source_cadence` untouched. Walkthrough
cursor untouched. Do not stack on PR #32. Follow-up: P1 fix — ingest qualifies
`friendly_name` as `{machine_id}/{pv}` so two machines at the same tick do not
collapse. Raw same-name cadence is 1 s. Machine-stream golden regenerated;
TEP golden SHA unchanged.

### This session (2026-08-18): Hamid lock — pandas → Polars

Polars is the runtime for every tabular job we would have used pandas for. pandas
removed from runtime deps. Golden SHA unchanged. Walkthrough cursor untouched.

### This session (2026-08-18): Phase 1 write-up + status refresh (docs only)

Hamid asked for the Phase 1 synthetic-data record and a refresh of stale status docs after
#28/#29 landed. No product code. Persist rules are Hamid's (keep raw 1.35 GiB; full L0 cache
330,920,000 rows / 54.63 GiB written then deleted; Full Faulty Testing never written). IIoT
Kaggle file is snapshot-per-machine, not 1 s. Walkthrough cursor untouched.

### This session (2026-08-18): pandas, Phase 1 package wiring, ty

Wiring PR **#28 merged** (`8564fed`, 12:34 AM CT). pandas was the first runtime dependency
(superseded: Polars is now the tabular runtime):
ingestion melts wide TEP to long L0 rows; augmentation/replay operate on tabular L0 frames.
`scada_harmonizer.datagen` plus ingestion/augmentation/replay are importable packages.
ty is in the dev group and CI (`uv run ty check` after ruff). Generators followed in PR #29.

### This session (2026-08-17) — docs hygiene (no design change)

Owner asked for a full-repo review, then to land the changes that make sense. **No domain code,
no mapping table, no walkthrough progress.** Fixes:

- `AGENTS.md` still said "pre-implementation / no source code yet" (the 2026-07-27 sweep missed it).
- Heading **"The three planes"** → **"The four planes"** (charter §3, README, AGENTS) — four
  architecture planes; "three source domains" and "three feature planes" are different things.
- Charter §8 Phase 3 still parked `ods_core` in the Timescale instance — contradicts §14 N16.
- Charter §8 sequencing still said "Phase 0 begins after Diagram 1 is locked" — skeleton already
  landed; only the mapping table is gated.
- `DOMAIN.md` + living `synthetic_data_generation_notes.md` still said ISA-88 **batches**; N13 is
  lots. Synthetic notes also stripped leftover `[cite:N]` scrap and marked PySparkplug as candidate.
- README claimed MIT with no `LICENSE` file; added one. Thin CI (`ruff` + pytest smoke).
- Document maps (README, charter §11, this file) now list the walkthrough cursor + learning log.

**Follow-up (same day):** PR #24 merged (`8646a62`); branch `cursor/docs-hygiene-e236` deleted
local + remote. This file's git-state block still said #24 was outstanding — fixed here.

### This session (2026-08-17): Phase 1 L0 contract

Phase 1 L0 contract landed at `design/PHASE1_L0_CONTRACT.md`. Spec holes closed.
Implementation not started. Walkthrough cursor unchanged. Docs-only PR #27.

### This session (2026-08-17): Phase 1 exit lock

Phase 1 exit is replay-only (deterministic sequence + N8 clock). It no longer includes P1 classification or mapping-table `source_cadence`. The L0 cache stores the friendly L0 name. `source_column` is side metadata. Physical meaning waits for the mapping table. Lots, work-order, and material IDs stay Phase 5. Docs-only PR #26.

### This session (2026-07-27) — doc staleness sweep

No design or build work; **synced the stale status docs** to reality after a ~2-week gap. `HANDOFF.md`
still claimed "pre-implementation / no source code yet" and "Phase 0 deferred until Diagrams 1–3 are
complete" — both false since PR #22. Corrected here, in `README.md` (§Status), in `AGENTS.md` (build
tooling section, which explicitly asked to be updated once `pyproject.toml` landed), and with a
one-line reality note in charter §8. `design/WALKTHROUGH_PROGRESS.md` was already current — untouched.

### Sessions 2026-07-07 → 2026-07-11 — Phase 0 skeleton + walkthrough §0.1

**Phase 0 foundation merged (PR #22, `937f40f`) — structure only, deliberately no code stubs.**
- **Part A — Python skeleton:** `pyproject.toml` via `uv init --lib` (src layout), **Python pinned
  3.13** (`.python-version` committed — it is uv's pin), `uv.lock` committed, **zero runtime
  dependencies** (added per-phase with justification, per AGENTS.md). Dev group = **ruff** (E/W/F/I/
  UP/B, 100 cols) + **pytest** (`testpaths = ["tests"]`). `tests/test_package_imports.py` is the
  single smoke test; `notebooks/` reserved as the Marimo learning surface.
- **Part B — full directory structure** mirroring the real project shape, README-only placeholders
  (YAGNI; each README states what lands there and in which phase):
  `src/scada_harmonizer/datagen/{ingestion,augmentation,plc_mapping,sparkplug,context_export,replay}`
  (the 6-layer synthetic pipeline) + the four planes `{harmonize,record,contextualize,apply}`;
  `config/mappings/` (**the three-stage table spine — folder reserved, CONTENT GATED on the
  walkthrough**) + `config/sites/{beaumont,geismar,rotterdam,corpus_christi}` per charter §6;
  `docker/` (compose lands service-by-service from Phase 2, profiles per §8.2); `data/{raw,cache}`
  (payloads gitignored, structure tracked via READMEs).
- ⚠️ **Phase 0 is NOT done.** Its exit criterion (charter §8.1) is the **mapping-table YAML validating
  via Pydantic with the §14 columns** (scaling N17, quality N10, `source_cadence` N8,
  `interpolation_type` N11, UNECE units N18), one measurement across all 4 sites. None of that exists.

**Walkthrough checkpoint (`7b6b468`, direct to `main`).** §0.1 **ISA-95 / IEC 62264** taught and
landed as durable notes in `design/LEARNING_LOG.md` (Concepts + glossary), and
**`design/WALKTHROUGH_PROGRESS.md`** created as a resumable cursor so the walkthrough survives
switching agents/surfaces. It also fixes the walkthrough ownership rule: the walkthrough session owns
`HANDOFF.md` / `WALKTHROUGH_PROGRESS.md` / `LEARNING_LOG.md`; a parallel Phase-0 agent must not edit them.

### This session (2026-07-06) — IT/OT best-practice review adopted (charter §14 + §4.1)

Ran a deep multi-lens best-practice review (UNS/Sparkplug · IEC 62443/Purdue zoning · ISA-95/-88
modeling · streaming/lakehouse · historian ops · industrial-ML safety · tool fact-check · plan
integrity; all web-verified) of every design doc. **The architecture was validated** (forwarder-not-
bridge, EMQX-in-iDMZ, Z3/Z4 zoning, P8, graded HITL all match or exceed published practice); the
genuine gaps were adopted as **charter §14 (ledger N1–N35)**. Highlights:

- **N1/N2 — Sparkplug↔ISA-95 namespace encoding decided** (the §6 `lagos-chem/...` root vs Sparkplug's
  fixed `spBv1.0/...` topics were incompatible as written): site tier = pure Sparkplug
  (`group_id=lagos-chem:<site>`); enterprise tier = retained plain-MQTT ISA-95 republish on EMQX.
- **N3–N5** — forwarder = compliant Edge Node per site (bdSeq/seq/alias remap/NCMD Rebirth/
  `is_historical` flush); Primary Host named per tier; closed-loop commands are **NCMD/DCMD**, not
  "setpoint topics" (L6.5 amended).
- **N8–N12** — replay clock decided (TEP is 3-minute data → re-classed; simulated clock w/ rebasing);
  at-least-once + idempotent sinks; **quality model** (Good/Uncertain/Bad/Stale = 5th divergence
  dimension); historian lifecycle; store-and-forward semantics.
- **N13–N20** — **lot-based MES** (continuous process; ISA-88 out, ISA-106 in; `mes.production_lot` +
  material model); identity_map survivorship; **`ods_core` split to an IT-side Postgres** (zone fix,
  amends #7); Beaumont raw-counts scaling; UNECE units; ISA-18.2 alarm model.
- **N21–N25** — conduit inventory + "no IT-initiated connections into OT" rule; broker authn +
  per-branch ACLs; TLS on forwarder→EMQX; `command_audit`; **SIS/GuardLogix conflation corrected**
  (BPCS-level guard; IEC 61511 note).
- **N26–N35** — Apicurio schema registry (5a.2); Bronze immutable-raw; dead-letter redrive; CDC ops
  specifics; **L0 Shadow HITL rung**; ML drift monitoring + delayed-label eval; recommendation TTL;
  **multivariate SPC (PCA T²/SPE)**; dataset versioning + model cards; feature single-sourcing.
- **Tool/version reality (charter §4.1 pinned stack):** EMQX ≥5.9 **BSL 1.1 single-node** (the old
  "EMQX OSS bridges+clustering" justification was factually wrong); PySparkplug 0.6.x downgraded to
  *candidate* (Pre-Alpha); TimescaleDB Community ≥2.26 / TigerData; **UMH pivoted to UMH Core** (new
  open decision §12 #16 — re-validate before Diagram 2); Redis 8 AGPLv3; ERPNext v15/16; Ignition
  Maker 8.3 gotchas; floci fallback.
- **Follow-up (same session): §12 #16 RESOLVED — UMH Core adopted** as the abstraction target
  (Apache-2.0 umh-core + benthos-umh; embedded Redpanda source-available/free; Management Console =
  optional SaaS, lab runs standalone YAML; Core replaces forwarders/bridges/streaming — Timescale +
  Grafana stay hand-built).
- **Follow-up (same session, post-merge): deck coverage check + two decisions.** Owner supplied an
  external "Enterprise IT vs Manufacturing/OT" slide deck (now local-only in
  `reference/enterprise_it_ot_deck/`, gitignored) and asked whether the lab can cover/describe it.
  Verdict: ~85% covered natively; gaps = L4 business breadth + the demand→floor direction. Resolved:
  **§12 #18 order-to-cash thin thread** (ERPNext SO → MRP → Work Order → lot → Delivery Note +
  Invoice, Phase 5b) and **§12 #19 no separate WMS** (ERPNext stock moves + `material_lot` events).
  Created **`design/E2E_WALKTHROUGH.md`** — the end-to-end walkthrough guide: Thread A (order thread,
  from the deck) + Thread B (telemetry up) + Thread C (decision/control back — both absent from the
  deck) + cross-cutting narratives + a describe-anyway table for every consciously-omitted system
  (CRM, WMS, PLM, EMS/BMS, batch execution, robotics/vision, SIS, low-code, middleware).
- **Follow-up (same session, later): Diagram 1 reviewed against §14 → Diagram 1 v2 created.**
  Review verdict: bones excellent (zoning, forwarder pattern, command hops); 28 findings where the
  2026-06-23 drawing predated §14 (EMQX "cluster", GuardLogix label, IT-side Redis feeding edge,
  MLflow push-to-edge, iDMZ alerting node, golden-batch label, "command topic" language, single
  cross-zone Prometheus, floci straddling zones, P7 validation point, missing Ignition / UNS→Kafka
  bridge / command_audit / DDATA read-back / ET leg / order-to-cash flows). All applied in a **new
  dated diagram — Diagram 1 v2 (2026-07-06)**, same "SCADA Harmonization" folder:
  https://app.eraser.io/workspace/MgnB91QGOhX8xWiKeaAK?diagram=133RhOiN_-G6Ko5kaTj8&layout=canvas
  (June-23 original kept for history). The review also caught two charter gaps, now fixed: **C6**
  order-to-cash schedule-down conduit added to §14 N21, and the **L6.4 sourcing rule** (cloud
  training reads the OT-historian plane from the lakehouse — no direct OT reads; edge computes
  online features locally). **MinIO** added to §4.1 (hand-built object store). ⚠️ Eraser export API
  returned empty PNGs for this large diagram — verify visually in the app canvas; DSL is confirmed
  stored.
- **Follow-up (same session, final): Diagram 1 v2 layout corrected + OWNER-APPROVED.** The iDMZ
  initially rendered at the far right; fixed purely in DSL across four render-verified experiments
  after discovering Eraser's layout rule (connection **operand order = left-right rank** — see the
  Eraser gotchas). Geometry is now **OT | iDMZ | IT** (Purdue). Owner confirmed *"diagram looks
  good"*; all **four sites verified present** (Beaumont/Geismar are dense because they are the
  real-protocol sites; Rotterdam/Corpus Christi are lean Python-modeled chains, and repeated
  cross-site flows use the "(all sites, shown once)" convention at Beaumont). **No further diagram
  edits planned before the walkthrough** — v2 is the walkthrough surface.
- **Plan:** Phase 4 split into **4a/4b/4c**; per-phase **exit criteria** (§8.1); **risk register**
  (§8.2 — incl. the 16–24 GB RAM reality → compose profiles per phase); staleness sweep (Geismar
  OPC-UA drift, archived-note banners, stray `</content>`/`DOCEOF` artifacts); `LEARNING_LOG.md`
  seeded.

### This session (2026-06-22) — Eraser architecture diagrams (hand-built #1, in progress)

Eraser MCP authenticated in Claude; began the three §13.4 implementation-variant diagrams.

- **Diagram 1 of 3 — Hand-built / Python-centric** created in the Eraser folder **"SCADA Harmonization"**
  (the project's existing folder; the convention's `scada_harmonization`). **URL:**
  https://app.eraser.io/workspace/6Ng61sTaot9VjtU87bEY?diagram=vheRVPpajwodCEDwqnBZ&layout=canvas
  Built to **reference-level density**: Level 0 device layer (synthetic TEP+IIoT replay, sensors,
  actuators) → L1/L2 PLC (OpenPLC/OPC-UA/Python) → two-tier brokers (4 Mosquitto edge + 1 EMQX cluster)
  + Python site-forwarders (store-and-forward + cross-site conforming = harmonization) → DMZ/Docker
  boundary → OT consumers, IT sources+CDC+file-drop, ods_core mapping store, medallion lakehouse+Spark,
  ERPNext, Neo4j+GraphRAG, ML, Prometheus/floci, 5 consumer personas, richly labeled flows.
- **New Plane-4 design refinements DECIDED this session** (now charter **§13.5**): edge inference runs
  **per-site** (true edge) + cloud/central for training/batch; ML trains on **three feature planes**
  (OT historian, IT/ods_core, harmonized gold); MLflow deploys the same model to **edge + cloud**;
  online(Redis)/offline(gold) split; **closed-loop control with HITL** — model → HITL Operator Console
  (approve/edit/reject) → approved command via **UNS Sparkplug setpoint topic** → site edge → controller
  writeback (OpenPLC/OPC-UA) → actuators. Model never actuates; controller executes; human gates.
- Two-tier MQTT broker topology clarified/visualized (no new decision — charter §4): 1 Mosquitto per
  site (local autonomy + local Sparkplug map) + 1 EMQX central cluster (enterprise harmonized namespace).
- **Two-component evaluation DECIDED** (now charter **§13.6**): **Databricks Free Edition** → adopt as a
  "graduate-to managed lakehouse" milestone + cloud-native-variant option (Delta Lake, Unity Catalog;
  build medallion by hand first, then mirror) — *not* in the hand-built core. **Apache Iggy** → keep
  **Kafka** as the backbone; Iggy only as an optional explore milestone on a non-Debezium stream (Iggy
  has no Debezium/Connect ecosystem and is incubating).
- ⚠️ **Eraser gotcha:** the AI edit path (`update_diagram`) repeatedly **reverses connection arrow
  directions**. Use **`manually_update_diagram`** (verbatim DSL) whenever direction matters.

### Diagram 1 refinement session (2026-06-23, later)
Refined **Diagram 1 (Hand-built / Python-centric)** in Eraser to reflect the §13.7 audit patterns and
fix OT/IT zoning. Diagram lives in the **"SCADA Harmonization"** Eraser folder (fileId
`6Ng61sTaot9VjtU87bEY`, diagramId `vheRVPpajwodCEDwqnBZ`):
https://app.eraser.io/workspace/6Ng61sTaot9VjtU87bEY?diagram=vheRVPpajwodCEDwqnBZ&layout=canvas
- Added all 9 §13.7 patterns visually (P1 scan-rate note · P2 defense-in-depth safety group on the
  writeback · P3 graded HITL console · P4 SHAP on recommendations · P5 SPC labels · P6 equipment-template
  registry · P7 Bronze schema-validation + dead_letter · P8 downstream-join note · P9 golden-batch node).
- **OT/IT zoning corrected → new charter §13.8 (Z1–Z4):** the diagram is now **three zones** — **OT
  (left, L0–3)** · **iDMZ (middle, L3.5)** · **IT/Cloud (right, L4–5)**. **EMQX moved into the iDMZ** as
  the OT/IT conduit (Z2); **MES/LIMS/CMMS/Quality + plant Postgres moved to OT-side Level 3** (Z3, ERPNext
  stays IT); historian/Grafana/console/safety are OT-side (Z4). iDMZ crossed by exactly 3 flows
  (telemetry up, CDC up, cloud-recommendation down).
- **Owner approved the current diagram look.** Still the working hand-built diagram; once locked it
  becomes the template for Diagrams 2 (UMH) & 3 (cloud-native).
- **Eraser gotchas captured to memory:** AI `update_diagram` reverses arrow directions → use
  `manually_update_diagram`; all diagrams go in the "SCADA Harmonization" folder.
  **Added 2026-07-06 (Diagram 1 v2 layout fix):** Eraser's auto-layout ranks nodes by connection
  **operand order — the LEFT operand is placed further left, regardless of arrow direction**
  (`A < B` draws the same arrow as `B > A` but pins A left). To force the Purdue geometry
  OT | iDMZ | IT, every edge touching the iDMZ is declared with the leftward node as the left
  operand (e.g. `TimescaleDB < EMQX` for subscribe-down, `EMQX < Model Serving` for C4). Also:
  `export_diagram` **PNG fails on very large canvases — use JPEG**; reversed dotted arrows `A <-- B`
  parse fine; labeled group-to-group edges (`OT Zone --> iDMZ`) work as zone-order annotations.

### This session (2026-06-29) — owner confirmed Diagram 1 walkthrough plan

Owner reviewed repo scope and **confirmed sequencing:** (1) Diagram 1 end-to-end teaching walkthrough
with external research → (2) lock Diagram 1 → (3) Diagrams 2 & 3 → (4) Phase 0. Detailed agenda in §3.

⏭ **Roadmap (ordered — resequenced 2026-07-06; status refreshed 2026-07-27):**
- (0) ~~Review `design/SAMPLE_*`~~ — **DONE (2026-06-23)** (charter §13.7 patterns adopted).
- (a) **IN PROGRESS — the END-TO-END WALKTHROUGH** (supersedes/absorbs the Diagram-1 teaching
  walkthrough). Three threads per `design/E2E_WALKTHROUGH.md` (A order · B telemetry up ·
  C decision/control back) + the deck (`reference/enterprise_it_ot_deck/`) + web research, walked
  block-by-block against **Diagram 1 v2** using the §3 per-component cadence; the §14 gap checklist
  is *verification only* (already applied to v2). **§0.1 ISA-95 done → resume at §0.2 Purdue**
  (`design/WALKTHROUGH_PROGRESS.md` is the cursor). **Completing the walkthrough locks Diagram 1.**
  See §3.
- (b) ~~Two-components discussion~~ — **DONE** (Databricks + Iggy, charter §13.6).
- (c) **Phase 0 — PARTIALLY DONE.** Repo skeleton **landed early** (PR #22, out of sequence but
  harmless — it is diagram-independent). What remains is the **three-stage mapping table with
  the §14 columns**. The walkthrough does **not** gate it (2026-08-19). Diagrams 2 & 3 do not
  gate it either.
- (d) **Just-in-time:** Diagram 2 (UMH Core — decided, §12 #16; draw before the "Later" re-platform)
  · Diagram 3 (cloud-native → floci, before Phase 6).

### Previous session (2026-06-21) — industry discovery, Eraser MCP, full architecture review
A long working session, three threads:

**1. Real-world industry discovery (MERGED, PR #6).** Two anonymized consulting discovery slides (a
global specialty-chemicals manufacturer + a global packaged-foods/CPG manufacturer) folded into the
problem statement as *problem patterns*. Validated the thesis; sharpened it (days-to-data, within-site
integrator divergence, govern-and-reuse, M&A footprint + SAP ECC→S/4, yield/HITL feedback). Resolved
charter §12 **#13** (governance → lightweight governed catalog) and **#14** (Plane 4 flagship → yield).
No company names anywhere (branch history squashed clean before merge).

**2. Diagram convention + Eraser MCP (PR #7, branch `docs/diagram-convention-eraser`).** DECIDED: all
project diagrams are created with the **Eraser MCP** and saved to the Eraser workspace
**`scada_harmonization`** (AGENTS.md "Diagrams", HANDOFF conventions, charter tooling). Eraser MCP
installed across all local agents (Claude, Codex, Gemini, Cursor, OpenCode, Kimi, Hermes; **`pi` has no
MCP support**) — each still needs its **own OAuth login on first use** (per-tool, interactive; Hermes
saved but disabled until login).

**3. Reference-architecture review → charter §13 (same branch).** Benchmarked the design **layer by
layer (8 layers)** against a real industrial-products target architecture. Resolved 18 add/keep-out
decisions (charter **§13.1 ledger**). Net-new: OPC-UA (Geismar), edge store-and-forward, Docker-network
segmentation, historian-less site, real-time alerting, medallion lakehouse + Spark ETL, batch ingestion,
MLflow, online/offline feature store, Prometheus+Grafana observability. New learning milestones: OPC-UA,
Spark, Prometheus, MLflow (join Debezium + Redis). **Three implementation-variant diagrams** to draw in
Eraser (hand-built/Python-centric · UMH-anchored · cloud-native→floci) — **NOT yet drawn; owner asked to
hold.**

(All 2026-06-21 work is **merged to `main`**; see Git/PR state below.)

### Git / PR state
- **PR #1–#9** — charter, infra, diagram convention, §13 review, git discipline → **MERGED**.
- **PR #15** — handoff teaching-walkthrough plan → **MERGED** (`90b6cc1`).
- **PR #16** — Diagram-1 walkthrough sequencing confirmation → **MERGED** (`bcbd8cd`).
- **This session (2026-07-06), four PRs:** **#17** best-practice review adoption (charter §14
  N1–N35, §4.1 pinned stack, plan restructure) → **MERGED**. **#18** order-to-cash + no-WMS +
  `design/E2E_WALKTHROUGH.md` → **MERGED**. **#19** Diagram 1 v2 + conduit C6 + L6.4 sourcing rule +
  MinIO pin → **MERGED**. **#20** Eraser layout gotchas + this session wrap → **MERGED** (`33c9866`).
  Diagram 1 v2 (layout-corrected, owner-approved) lives in Eraser:
  https://app.eraser.io/workspace/MgnB91QGOhX8xWiKeaAK?diagram=133RhOiN_-G6Ko5kaTj8&layout=canvas
- **PR #21** — end-to-end walkthrough opener: §0 three-lens primer (ISA-95 · Purdue · IEC 62443)
  written into `design/E2E_WALKTHROUGH.md` → **MERGED** (`1f2db7c`).
- **PR #22** — Phase 0 foundation: uv skeleton + full directory structure → **MERGED** 2026-07-08
  (`352ae2b`, commit `937f40f`); branch `feat/phase-0-foundation` deleted.
- **`7b6b468`** (2026-07-11) — walkthrough checkpoint (§0.1 ISA-95 notes + `WALKTHROUGH_PROGRESS.md`),
  committed **directly to `main`** as owner-sanctioned small-doc housekeeping (no PR).
- **Branch cleanup (2026-07-07):** all merged `docs/*` PR branches deleted from the remote; stale
  local remote-tracking refs pruned. Only `main` + `entire/*` checkpoint refs remain.
- **PR #23** — docs: sync stale status docs (Phase 0 skeleton landed, walkthrough at §0.2) →
  **MERGED** 2026-07-28 (`215b9e4`).
- **PR #24** — docs hygiene (LICENSE + CI + contradiction sweep) → **MERGED** 2026-08-17
  (`8646a62`); branch `cursor/docs-hygiene-e236` deleted local + remote.
- **PR #26** Phase 1 exit is replay-only: **MERGED** (`f7bab02`).
- **PR #27** Phase 1 L0 contract: **MERGED** (`90cf3d7`).
- **PR #28** wiring (pandas + Phase 1 package inits + ty): **MERGED** 2026-08-18
  12:34 AM CT (`8564fed`); branch `cursor/pandas-wiring-ty-f25b` deleted.
- **PR #29** Phase 1 L0 generators: **MERGED** 2026-08-18 12:56 AM CT (`3039710`);
  branch `cursor/phase1-l0-datagen-5739`.
- **PR #30** Phase 1 synthetic data record: **MERGED** (`47883c7`).
- **PR #31** Polars replaces pandas: **MERGED** (`7da1621`); branch deleted.
- **PR #32** docs: R2 warehouse, Phase 1 datasheet, walkthrough is parallel:
  **MERGED** (`733cfec`); branch `cursor/docs-r2-warehouse-datasheet-3221`
  deleted.
- **PR #33** 1 s machine stream (N8 fast class): **MERGED** (`7b6cdd5`);
  branch `cursor/phase1-1s-machine-stream-7d33` deleted local + remote.
- **PR #34** docs sync to `7b6cdd5` / 34 tests: **MERGED** (`2003cbb`);
  branch `cursor/handoff-git-cleanup-7d33` deleted local + remote.
- **PR #35** Unit 100 one-pager + walkthrough-is-parallel: **MERGED**
  (`a9506d4`); branch `cursor/pid-unit100-onepager-7d33` deleted local + remote.
- **PR #36** mark #35 merged: **MERGED** (`e2c7ff3`).
- **PR #37** mark #32 merged: **MERGED** (`6e3406c`).
- **PR #38** pickup packet (mapping spine next; P&ID leftovers split):
  **MERGED** (`9ffe415`); branch `cursor/handoff-next-mapping-d4f3`
  deleted local + remote.
- **PR #39** mark #38 merged: **MERGED** (`d37409a`).
- **PR #40** charter §2 scale fold: **MERGED** (`753de7a`); branch
  `cursor/charter-problem-scale-2910` deleted local + remote.
- **PR #44** one check script: **MERGED** (`0368122`).
- **PR #45** working-tree guard: **MERGED** (`a45e9da`).
- **PR #46** the figures tool: **MERGED** (`5eb122b`).
- **PR #49** guard blind spots: **MERGED** (`095ab4c`); branch
  `fix/guard-symlink-targets` deleted local + remote.
- **As of 2026-10-07:** warehouse is R2 `lagos-chem-l0`. `entire/checkpoints/v1`
  remains on purpose. No leftover `cursor/*` remotes. Each entry above records
  the commit its PR merged at, which is history and does not age; the tip of
  `main` is reported by `scripts/facts.py main`, not written down.


## 2026-10-08: implement retrospective improvements

The owner asked to implement the retrospective suggestions. Document navigation
checks were added to the existing facts tool and check script, with regression
cases for valid links, missing assets and headings, historical examples, and
retired paths. A planted broken README link failed the navigation command and
the full check; the original README bytes were restored before the passing run.
The current test count is collected by the facts tool and recorded in HANDOFF.

Independent review caught false positives for escaped brackets and invalid code
fence closers. The author reproduced them, added failing regressions against the
unfixed scanner, and corrected label pairing and closing-fence recognition.
Valid links with escaped or nested labels remain checked. A later review found
Markdown-like text inside HTML attributes treated as links. GitHub's renderer
confirmed the distinction. The final design replaces custom Markdown recognition
with CommonMark tokens, while HTMLParser owns HTML navigation attributes.
The parser is a locked development dependency; runtime dependencies are unchanged.

A separate personal-agent-skills change separates evaluation subjects from
graders and exports prompts without grading criteria. The upstream retro and
writing-for-agents skills were installed in the shared folder and linked into
Codex. The existing historical-source judgement rule was retained in its one
home. Final PR review and merge evidence belong on the respective PRs.


## Additional excerpts from the previous handoff

These excerpts preserve earlier summaries and preferences. The charter, current
handoff, and working conventions govern when an excerpt conflicts with them.

### Resolved decisions (all in charter §4/§6/§12)
| # | Decision | Resolution |
|---|----------|-----------|
| 1 | Domain | Multi-site process / specialty-chemicals (data-driven by TEP + Industrial IoT) |
| 2 | MQTT broker | **Two-tier:** Mosquitto per-site edge + **EMQX ≥5.9 central UNS (BSL 1.1, single node** — clustering is paid; pre-5.9 "OSS" had no Kafka/Postgres bridges), connected by a **Python site-forwarder** (not a raw broker bridge — preserves Sparkplug state; the forwarder is the cross-site harmonization point) |
| 3 | Historian | **TimescaleDB** (SQL everywhere; modeling not ingest rate is the bottleneck) |
| 4 | PLC literalness | **Hybrid** — Rotterdam & Corpus Christi Python-modeled; **two real protocol sites: OpenPLC/Modbus (Beaumont) + OPC-UA/`asyncua` (Geismar)** (charter §13 L1.1) |
| 6 | Sites + enterprise | **Lagos Specialty Chemicals** (UNS root `lagos-chem`); **4 sites** — Beaumont (Allen-Bradley), Geismar (Siemens), Rotterdam (Ignition-style), Corpus Christi (CygNet) |
| 7 | Postgres deployment | ~~Historian + role-B ODS consolidated in the Timescale instance~~ **Amended (§14 N16): three Postgres homes** — OT-side Timescale (`ts_historian`), **IT-side Postgres** (`ods_core` + `erp_shadow` — the consolidation straddled the iDMZ), OT-side plant Postgres (role A, CDC-captured) |
| 8 | CDC | **Start Python poll** (Debezium-shaped events), **design for Debezium**, with an explicit hands-on Debezium learning milestone in Phase 5a (5a.1 → 5a.2 → 5a.3) |

Plus the **relational schema layout** (charter §4): two Postgres homes —
`ts_historian` + `ods_core` + `erp_shadow` (Timescale, pipeline-owned) and `mes`/`lims`/`cmms`/`quality`
(separate Postgres, source-of-record). Boundary rules: no cross-home FKs; reconciliation in
`ods_core.identity_map`; lane discipline; Neo4j reads the reconciled side only.

---

### Phase 0 — partially complete (skeleton landed; mapping table not written)

**State (2026-07-27): 2 of 3 pieces done.** The `feat/phase-0-foundation` branch shipped as PR #22
and is deleted; the skeleton is on `main`.

- ✅ **1. Python project skeleton** — `pyproject.toml` via **`uv init --lib`** (src layout), Python
  **3.13** pinned, `uv.lock` committed; runtime deps now **polars + pydantic**;
  ruff + pytest + ty in the dev group;
  `src/scada_harmonizer/` (datagen 6 layers + four planes), `config/`, `docker/`, `data/`,
  `notebooks/`, `tests/`. Phase 1 code is in
  `datagen/{generation,ingestion,augmentation,replay}`;
  later layers and the four planes stay README-only.
- ⬜ **2. Three-stage mapping table as config (THE SPINE)** — **NOT started. Next build.**
  Not gated on the walkthrough. `config/mappings/` is reserved. **YAML** + Pydantic,
  first slice = `xmeas_7` / `PT-101` across all 4 sites, **including the §14 columns**
  (N17 `raw_min`/`raw_max`/`eu_min`/`eu_max` + `scale_linear`; N10 quality; N8
  `source_cadence`; N11 `interpolation_type`; N18 UNECE unit codes). Charter §8.1
  Phase-0 exit. Pickup packet is the original HANDOFF section 3, retained in the
  [current handoff](../../HANDOFF.md).
- 🟡 **3. `design/LEARNING_LOG.md`** — seeded and growing (§0.1 ISA-95 concepts + glossary landed
  2026-07-11); continues to fill as the walkthrough proceeds.

**When resuming piece 2:** use the kickoff prompt in
[HANDOFF section 3](../../HANDOFF.md). Format is YAML (closed 2026-08-20).
Marimo notebook work still starts at **Phase 1**, not here.

### Tooling decided this session
- **`uv`** for all package/project management (`uv add`/`sync`/`run`, committed `uv.lock`). No pip/poetry.
- **FastAPI** = intended-but-deferred backend for the Plane 3 query/copilot API (~Phase 5b/7); core
  pipeline needs no HTTP backend.
- **Plane 4 (Apply / Intelligence)** captured: Track A traditional ML (Phase 6), Track B LLM/GenAI (Phase 7).
- **Redis** = deferred/optional Plane 4 (online feature store etc.); **learning Redis is a goal**.

### Explicit hands-on learning goals (deliberate milestones, like real engagements)
- **Debezium** — log-based CDC (Phase 5a milestone 5a.2/5a.3).
- **Redis** — online feature store (Phase 6 milestone). Both are *learn-by-building*, not shortcuts.

Subsequent build phases (charter §8): 1 Level-0 replay → 2 PLC tag names + Sparkplug (edge Mosquitto) →
3 OT consume (TimescaleDB + Grafana) → 4a harmonization proof (Python-modeled sites + forwarders +
central EMQX + equivalence suite) → 4b real-protocol sites (OpenPLC Beaumont & OPC-UA Geismar) →
4c resilience & zoning (store-and-forward, Docker segmentation, historian-less site)
→ 5a IT source + CDC (Debezium milestone) → 5b context (ERPNext + Neo4j) → 6 loop closure (ML/inference
+ floci) → 7 reasoning (GraphRAG) → later: re-platform onto UMH.

---

## 4. How to work on this project (observed conventions & preferences)

- **One decision at a time.** The user prefers deliberate, discussed decisions over bulk choices.
- **Learning-first.** The user wants to understand the bare-metal mechanics before enterprise tooling.
  When recommending, explain the *why* and surface trade-offs honestly (e.g. the Sparkplug-bridge
  caveat, log-based vs. poll CDC). The user explicitly wants hands-on **Debezium** experience.
- **Git workflow:** create a **branch per change → open a PR → the _user_ merges → the assistant then
  deletes the branch** (local + remote) and fast-forwards `main`. Do **not** push straight to `main`.
  **Delete the branch as soon as its PR is merged** (`git branch -d` + `git push origin --delete`).
- **Before telling the user a PR is "ready to merge," push ALL commits and verify the branch is fully
  up to date** — `git status` clean and `git log origin/<branch>..HEAD` empty. (Learned the hard way:
  PR #7 was merged before later commits were pushed, dropping charter §13 from `main` until PR #8 fixed
  it. Commits added to a branch *after* its PR merged are NOT in `main` — open a **new** PR for them.)
- **Commit messages** end with a `Co-Authored-By` trailer naming the assisting model (currently
  `Co-Authored-By: Claude Fable 5 <noreply@anthropic.com>`; use whichever model actually assisted).
- **Never commit `.codex/`** (unrelated pre-existing tooling, like `.claude/`). Stage files explicitly.
- **`reference/` is local-only** — `reference/docs/` (ISHE) and `reference/engineering_drawing_business_case/`
  (EngiGraph) are gitignored private business-case material kept as design references; only
  `reference/README.md` is tracked. Mine them for *patterns* (ISHE → Plane 1 Pydantic/harmonization;
  EngiGraph → Plane 3 ISO 15926 ontology/graph), not business framing.
- **Charter governs.** Keep `PROJECT_CHARTER.md` authoritative; mirror changes into README/AGENTS so
  they don't drift.
- **Learning-first, no black boxes.** The owner is learning the stack bare-metal. Per component:
  **explain → align → build piece by piece → run & observe → prune** (keep docstrings + a short note;
  durable concepts go to `design/LEARNING_LOG.md`). Use **Marimo** (`marimo-pair`) for interactive
  learning in `notebooks/` (one per component); migrate finalized code into the `src/scada_harmonizer/`
  package (the source of truth). Prefer raw mechanism before convenience wrappers; Docker Compose is a
  learning artifact; keep a glossary; tests encode understanding; YAGNI; deterministic re-runs; owner
  runs commands themselves. See AGENTS.md → "How we work" for the full cadence + practices.
- **Diagrams → Eraser only, saved to the `scada_harmonization` Eraser workspace.** All project diagrams
  are created with the **Eraser MCP** (registered for every local agent) and saved to the Eraser folder
  **`scada_harmonization`**; embed/link the diagram URL in the relevant `design/*.md`. See AGENTS.md →
  "Diagrams (DECIDED)".
- **Update `HANDOFF.md` at the end of EVERY session** (status, git/PR state, next steps). Mandatory.

---

## 5. Key references

| Path | What it is |
|------|-----------|
| `design/PROJECT_CHARTER.md` | **Authoritative project definition** (read this first after this file) |
| `design/DOMAIN.md` | Domain narrative — Lagos Specialty Chemicals backstory (why the 4 sites diverge) |
| `design/E2E_WALKTHROUGH.md` | End-to-end teaching walkthrough script |
| `design/WALKTHROUGH_PROGRESS.md` | Live walkthrough cursor — resume here |
| `design/LEARNING_LOG.md` | Durable concepts + glossary |
| `design/PHASE1_L0_CONTRACT.md` | Phase 1 L0 record + replay identity |
| `design/PHASE1_SYNTHETIC_DATA.md` | Phase 1 land / persist / disk record (HTML twin) |
| `design/PHASE1_DATASHEET.md` | Phase 1 local vs R2 datasheet (HTML twin) |
| `design/UNIT100_PID.md` | Unit 100 P&ID Rev B one-pager + 59-name tag list |
| `AGENTS.md` | Agent working guide — constraints, data flow, domain, build sequence |
| `README.md` | Human-facing summary |
| `design/uns_home_lab_notes.md` | Vision & scope *(archived)* |
| `design/{hand_built,umh_anchored,python_centric}_*_notes.md` | Architecture options (build phase vs. abstraction phase) |
| `design/synthetic_data_generation_notes.md` | Data strategy & the 6-layer synthetic pipeline |
| `reference/README.md` | Index of the local-only reference material (ISHE, EngiGraph) |

---

## 6. No open blocking questions

**Next build = mapping-table spine** (`xmeas_7` / `PT-101` × 4 sites, YAML).
P&ID extra pages are an owner-triggered drawing lap (§2.1 / §3), not a gate
and not abandoned. DEXPI / `book.py` wait for Phase 5b.1 (now in scope). Do not invent a
second factory.

Walkthrough stays parallel at §0.2. Completing that pass **locks Diagram 1**
as the template for Diagrams 2 & 3. It does **not** gate the mapping table.

No open blocking decisions (§12 #16 resolved → UMH Core). YAML vs TOML/JSON
is **closed: YAML**. PRs #17–#40 merged. Tabular runtime is Polars. Warehouse
is R2 `lagos-chem-l0`. Unit 100 Rev B + 59-row CSV are in
`tests/fixtures/datagen/pid/`.


## Guard fix preparation record

The following excerpt records preparation at commit `d4cb05d`, before its push.
Its next action describes that point in time. Current review and merge state
belongs in HANDOFF section 2 and PR #53.

### Guard review follow-up, 2026-10-08

PR #53 remains pending review. Cursor reproduced a global ignore under the caller's
HOME hiding an untracked file that a check edited. The fixed environment now sets
GIT_CONFIG_GLOBAL=/dev/null while preserving HOME for uv. The regression first
failed because the guard printed "All checks passed" after the planted edit.
It now requires the guard to refuse that same run. The original PR records Hamid's
authorization, "go ahead with the follow-up"; this repair stays within that concern.
Independent review found that Git still reads HOME/.config/git/ignore when the
global config file is disabled. The new default-HOME and local-config cases both
reproduced the silent pass. The environment also fixes core.excludesFile to
/dev/null at command scope. Regression cases now cover global, default-HOME,
local, and system excludes. Repository .gitignore and .git/info/exclude still
define the guard's non-ignored scope, and a separate test preserves that boundary.
The next action is independent review of this commit, then a checked push to the
existing PR. The Cursor reviewer owns merging. No runtime or phase decision changes.

### This session (2026-10-12 UTC): charter §12 #13 amendment — Plane 3 catalog + ontology authoring (docs only)

Owner-confirmed: the lightweight-catalog decision is split into three named roles
(catalog, ontology, graph). Adopting Apache-2.0 `pyshacl` (an SHACL engine implementing the
W3C SHACL Recommendation), BSD-3-Clause `rdflib`, and Apache-2.0 OpenMetadata 2.x;
`neontology` is out of the ontology pipeline because its public API and PyPI
documentation do not expose RDF/OWL ingestion (verified at pypi.org/project/neontology/
2026-10-12 UTC). Applied as an "Amended" block in §12 #13, anchored in §13.1 L5.1,
reflected in §13.2 net-new components, and a single "no separate triplestore" line added
to §13.3. Three new rows in §4.1 (`rdflib` 7.x BSD-3-Clause, `pyshacl` 0.40.x Apache-2.0,
OpenMetadata 2.x Apache-2.0). `docs/LSC-010_Learning_Log.md` gets a Plane 3 concepts
entry and four new glossary items. **No code, no service starts, no `uv add` calls.**

This work replaces PR #56, which was built against pre-#55 ground (the charter was
at `design/PROJECT_CHARTER.md`, not `docs/LSC-001_Problem_Statement_and_Project_Charter.md`,
and the cited tools didn't do what the description claimed). PR #56 was closed as
superseded on 2026-10-12 UTC with a one-line comment pointing at this branch.

Primary-source verifications (2026-10-12 UTC): `pyshacl` 0.40.1 license = Apache-2.0
(pypi.org/project/pyshacl/0.40.1/, LICENSE.txt); `rdflib` 7.6.0 license = BSD-3-Clause
(pypi.org/project/rdflib/); OpenMetadata native OWL/RDF glossary import is a 2.0
capability (`docs.open-metadata.org/v2.0.x/deployment/upgrade/breaking-changes/data-governance`,
`PUT /v1/glossaries/name/{name}/importRdf` new in 2.0).

Phase status: **Phase 0 mapping-table spine is still the next code change.** The
Plane 3 stack lands in Phase 5b/7 per §12 #13's existing note.

### This session (2026-10-12 UTC, later): durable review lessons from PR #57

Cursor's review automation posted eleven review threads against PR #57 across the
PR's commit iterations. None of them are design findings; they are durable lessons
worth recording. **Anchored to dated sections, not commit SHAs** — local commit
SHAs changed as PR #57 was force-amended before push, and any specific SHA
referenced from a prior local iteration would be unverifiable on `origin/main`
after squash. The lessons themselves, however, are stable.

- **§12 #13's identifier is `§12 #13`, not `§13 #13`.** §12 ("Open decisions")
  carries numbered items `1..N`. §13's own row ids are L (§13.1, §13.5), P (§13.7),
  and Z (§13.8); §14 carries the N1–N35 ledger (see §12 #17 and the §14 heading).
  Cross-references for the catalog / ontology / graph decision must use `§12 #13`.
  PR #56 used `§13 #13` in four files
  (`AGENTS.md`, `HANDOFF.md`, `design/LEARNING_LOG.md`, `design/PROJECT_CHARTER.md`),
  including §4.1 and §13.1 L5.1 of the latter; §13.2 of `design/PROJECT_CHARTER.md`
  did *not* contain `§13 #13` (its net-new-components paragraph names the tools but
  does not cite the decision's identifier). PR #57 carries `§12 #13` throughout.
- **Pipeline order matters in the prose.** Phase 5b.1's loader reads the
  *same* `rdflib.Graph` that `pyshacl.validate()` consumes, ignores the
  `results_graph` (the SHACL conformance report), and writes the original ontology
  triples to Neo4j via `MERGE`. Phrasing "validated triples from `pyshacl` are
  parsed by `rdflib`" reverses the order and tells future agents to load the SHACL
  report instead of the ontology. The corrected wording is in the §12 #13 bullet,
  §13.1 L5.1 row, §13.2 net-new bullet, and Learning Log runtime-graph body.
- **Tool licenses and version lines must be read from the actual packaging, not
  from the lab's prior assumption.** `pyshacl` 0.40.x is Apache-2.0 (the project's
  LICENSE.txt confirms); `rdflib` 7.x is BSD-3-Clause; OpenMetadata is Apache-2.0 and
  we pin 2.x because the native `importRdf` glossary endpoint is a 2.0 capability
  the 1.x line does not have. `pyshacl` "implements the W3C SHACL Recommendation,"
  it is not "W3C-recommended." §4.1 is the row that future agents copy-paste, so
  its claims must be exact.
- **Do not put history-of-prior-amendment prose in a concepts entry.** The
  Learning Log "Plane 3" entry originally described how this amendment differs from
  PR #56. Each rewrite attracted a conflation-finding from the bot (collapsing
  PR #56 into "one role," assigning a license error to OpenMetadata that PR #56
  did not contain). The structural fix is to keep history here, in
  `docs/history/SESSION_LOG.md`, and let the Concepts entry describe only what
  the current decision says. The Concepts entry carries a one-line pointer to
  this file for historical context.

**Structural rule (this session):** when a record names a decision and dates it,
the durable anchors are (a) the canonical section in the charter / register,
(b) a `YYYY-MM-DD` date, and (c) the published commit SHA on `main` (`git log
-1 origin/main --format=%h`), not local pre-force-push SHAs. A doc that pins a
local pre-push SHA invites a future reader to type a SHA that resolves to
nothing.

### 2026-11-08 UTC: charter §14.7 N36/N37 — SKOS match vocabulary + competency-question gate (docs only)

Owner-confirmed additions adapted from the Intentional Arrangement / Ontology Pipeline
resource catalog (Jessica Talisman, 2026: the SKOS mapping-relation vocabulary and the
"The Question Is the Contract" competency-question essay). Recorded exchange, with
Markdown stripped and quotes verbatim otherwise. Agent recommendation quoted to the
owner: *The smallest concrete move: put a match_type column on identity_map (adaptation
#1) and write the competency questions before the first ontology TTL (adaptation #4).
Both fit the next mapping-table slice or the 5b kickoff without touching any decided
contract. Want me to draft either as a charter/decision amendment for your approval?*
Owner's recorded words: *go ahead and add them* (2026-11-08, session started 2026-11-07 local).

One agent refinement, stated here so the record is honest: the recommendation said
"match_type column", but §14 N15 already defines match_rule / match_confidence columns
on identity_map, so N36 fixes SKOS mapping relations (skos:exactMatch /
skos:closeMatch / skos:broadMatch / skos:narrowMatch, plus unresolved;
skos:relatedMatch is excluded on purpose: it does not
assert a shared referent, so it cannot justify reconciling two identities) as match_rule's
value domain instead of adding a column. Same intent, no duplicate column; flagged to
the owner in the PR body.

Applied as charter §14.7 (N36: SKOS match_rule vocabulary, refines N15; N37:
competency questions gate the first config/ontology/*.ttl, anchors §12 #13's
ontology-authoring role). Dated pointers added to the N15 row, the §12 #13 amendment
block, and the §8.1 Phase 5b.1 exit criterion. Charter header "Last updated" refreshed.
No code, no services, no uv changes. PR branch: docs/ontology-vocabulary-adaptations.
Phase status unchanged: the Phase 0 mapping-table spine is still the next code change.

Merge record: PR #62 merged 2026-11-08 06:00 UTC by the owner's direct instruction
("please merge if everything is clean. and clean up") at head af59e2a with all required
checks green and the reviewer's MERGE on that head; main at 4e19062; local and remote
branch deleted.

### 2026-11-08 UTC: Brick Schema assessed as a domain-reference vocabulary, not adopted (docs only)

The owner asked to evaluate https://brickschema.org/ ("can you check if we can use
https://brickschema.org/ here. it looks great") and then approved the proposed recording
("go ahead"). The assessment, from primary sources inspected 2026-11-08 UTC, is recorded
in LSC-REF-001 as a proposal (Brick Schema, BSD-3-Clause, buildings-centric ontology,
v1.4.4 stable 2025-05-01 / v1.5.0 published 2026-10-29): NOT adopted as a canonical
vocabulary — the lab is specialty chemicals and ISO 15926/DEXPI-aligned (§12 #13) — but
kept as a pattern reference (point-type taxonomy, QUDT units, SHACL rule sets, external
references) and two bounded Phase 5b/7 proposals: a class-level vocabulary crosswalk using
plain SKOS mapping relations outside identity_map (class similarity is not same-referent
evidence, so §14 N36's identity match rules do not apply to it), while the N36 exercise
itself stays on concrete identity_map rows (the N15 seeded case). The `brickschema` Python
package (PyPI 0.8.0) defaults to five dependencies (`owlrl`, `pyshacl`, `pyshifty`,
`rdflib`, `reasonable`; default SHACL engine `shifty`, pyshacl selectable) — the lab
installs none of them; Brick v1.5.0's equipment definitions include Pump, Compressor, and
Valve, confirming the overlap noted in LSC-REF-001.

Merge records: PR #63 merged 2026-11-08 06:12 UTC (merge commit b62d0ea;
owner-authorized "please merge if everything is clean. and clean up" — post-merge handoff fix;
one transient Dagger Cloud 'project' check failure on 90b8b90 — local run passed and the
rerun on empty commit a5eb499 passed in 27.4s). PR #64 merged 2026-11-08 07:09 UTC by
cursor[bot] (merge commit f79e85d): Kimi ran two independent review rounds; cursor[bot]
then posted two inline comments holding two false claims plus a misattributed source in
the LSC-REF-001 block (subsystem list, point-class mapping, SHACL release-note
attribution — three claims across the two comments), all verified against the cited
sources and fixed in 54500d7; the bot's review of the fixed head was COMMENTED
("Clean on 54500d72", 07:09:15Z) — its earlier APPROVED was on 79ddc93, the comment-held
head, not the merged one.

### 2026-11-08 UTC (later): ISO/DEXPI/ISA-95 ontology candidate list recorded (docs only)

The owner asked for a reusable search prompt for published ontologies, then pasted that
prompt and instructed "use tiny to search" with its full text; after the reviewed results
were presented in-session, the owner approved recording them ("Please go ahead"). The
search ran via TinyFish (registry and anchor queries; primary sources inspected from
brickschema.org-style repository pages, PyPI/ISO/GitHub, and GitHub API license reads on
2026-11-08 UTC). Recorded in LSC-REF-001's "External reference vocabularies assessed
(not adopted)" section as proposals: QUDT (CC-BY-4.0, release v3.5.3 2026-10-20), PCA RDL
(formats verified, license terms explicitly unverified), IDO (ISO 23726-3, under publication,
stage 60.00 — catalogue read 2026-11-08; earlier PCA draft PDF, 2023),
ISO 15926-14/HQDM (final ISO publication status unverified; gchq/HQDM Apache-2.0 but stale;
READI-JIP draft), the IES↔HQDM SSSOM
crosswalk (LICENSE file = CC-BY-4.0; repo's own claims cited as candidate-for-review),
pyDEXPI (AGPL-3.0, DEXPI 2.0.1, active 2026-11-01), B2MML (MESA license unverified), and
an explicit negative result for a mature open ISA-95 OWL. Crosswalk lane wording keeps the
PR #64 distinction: class alignment via plain SKOS mapping relations outside identity_map;
match_rule (§14 N36) governs identity_map reconciliation rows — exactMatch/closeMatch (same
referent), broadMatch/narrowMatch (hierarchy mismatch), plus unresolved — never class-level
alignment. Learning log gains an SSSOM glossary entry. Nothing adopted; no charter change.

### 2026-11-08 UTC (later): downstream oil & gas operational-process ontology search recorded (docs only)

The owner asked whether there is an ontology specific to downstream oil and gas, then to
create a dedicated document recording the downstream O&G operational-process ontology
findings and recommendations so the search does not need to be repeated. Recorded in
LSC-REF-002 (downstream oil & gas process ontologies) as proposals, not adopted. Owner's
recorded words (session): "Also is there any one specfic for Downstream oil and gass can
you create a documents in the repo to docuemnd these findings and recommendation so that
when I am looking for operational process ontology I do nto have to do the search agaia.
Then update the repo documents to include these findings in relevant places." This follows
the earlier 2026-11-08 OT-process search (package list) whose results were also reviewed
in-session.

Findings verified from primary sources 2026-11-08 UTC via TinyFish + GitHub API + repo
fetches: COPI (INF-UFRGS-Ontologies/copi; CC-BY-4.0 LICENSE read; BFO 2020 + IOF-Core;
interoperates with ISO 15926-4, ISO 14224, CFIHOS, DEXPI; active 2026-11-04; TTL+OWL
distributions), O3PO (BDI-UFRGS/O3POntology; MIT; offshore petroleum production; paper ESWA
2024), CFIHOS ontology (tecnomod-um/cfihos; OWL, standalone + CFIHOS-IDO aligned; no LICENSE
file — GitHub API reports no license — unverified, so flagged), CFIHOS RDL v2.0 (POSC Caesar,
https://posccaesar.org/ontologies/cfihos/v2.0; GUID identity scheme — license terms not
found on-inspect, flagged), ISO 15926-14 READI-JIP draft (title confirms "process plants
including oil and gas"), BioPortal ISO-15926-2 oil entry (existence + OWL status from a
search snippet; live page bot-blocked — flagged not independently verified), and IBM ITOPS
(IT operations, archived 2024 — excluded as not oil & gas). Negatives: no mature openly
licensed ontology specific to downstream refining operations themselves was found; the
nearest are the general process-plant options already in LSC-REF-001 (PCA RDL) and, with
separate checks for its GPL license and version, OntoCAPE (RWTH Aachen, chemical-engineering
process ontology — surfaced in the 2026-11-08 search but not filed in LSC-REF-001), and
the BFO/IOF-aligned COPI. Nothing adopted; charter unchanged.

Merge records (session close, 2026-11-08 UTC): PR #67 merged 2026-11-08 18:41 UTC by
cursor[bot] (merge commit 4619942) — LSC-REF-002 downstream oil & gas operational-process
ontology search documented as proposals, not adopted. PR #68 merged 2026-11-08 19:25 UTC by
cursor[bot] (merge commit 30c20c3) — portable macOS working-tree guard in scripts/check.sh:
the snapshot moved from GNU-only tools (sed -z / stat -c / sha256sum) to an embedded Python
program; 25/25 guard tests + 172/172 full suite pass, and check.sh verified under a plain
macOS PATH with no coreutils/gnu-sed. Independent review on #68 ran on Pi (the Kimi
herdr-review harness failed with its own NameError before launching, twice); Pi verdict:
READY, no blocking findings — commit-message tool list corrected in amend 6d89fe8 after Pi
measured BSD sort -z / xargs -r actually work on macOS. The user closed the session here.

---

## 2026-11-26 — Repository rename and PPC baseline alignment

The owner approved renaming `aadehamid/scada_harmonization` to
`aadehamid/industrial-context-engineering` and renaming the companion repository
`aadehamid/Engineering_Drawing_to_Graph` to
`aadehamid/engineering-drawing-intelligence`. Superseded PR #59
(`cursor/record-session-end-7d33`) was closed and its branch deleted, and the
detached `scada_skeleton` worktree was removed.

Documentation was updated to reflect the new repository names and PPC's
reconciled architecture baseline (`f3086f7862c2cfd75c29ed0c48ed5ead4f513d1f`,
`ADR-0040` through `ADR-0056`: Delta Lake on R2, NATS JetStream with transactional
outbox on IT, OPC UA and MQTT Sparkplug B on OT, Git Turtle with `pyshacl` and
Neo4j Community, no Cloudflare D1, provisional adapter integration, and planned
`WorldExportBundle` in `WP-8B`). The Python package (`src/scada_harmonizer/`),
the live Cloudflare R2 prefix (`lagos-chem-l0/`), and the Eraser workspace
(`scada_harmonization`) remain unchanged. Mapping-table spine remains the next
build slice.

Follow-up world-model boundary alignment (2026-11-27 UTC): documented in
`README.md`, `docs/LSC-003_Synthetic_Data_Generation_Strategy.md`,
`docs/LSC-REF-001_Technology_Roles_and_Reuse_Assessment.md`,
`docs/LSC-REG-002_Source_and_Integration_Register.md`, and `HANDOFF.md`
that `aadehamid/pearland-petroleum-corporation` (reconciled at `f3086f78`,
renamed sister links in PR #12 at `ebc226f`) owns the canonical Refinery A v1
enterprise world model and two-part `WorldExportBundle` (`observable/` vs
`hidden_truth/` under `evaluation/hidden/`), while LSC and `lagos-chem-l0/` stay
this repository's independent standalone home-lab dataset.

---

## 2026-12-02 — Ecosystem documentation alignment around PPC canonical world model

Updated `README.md`, `HANDOFF.md`, `docs/LSC-REF-001_Technology_Roles_and_Reuse_Assessment.md`,
`docs/LSC-003_Synthetic_Data_Generation_Strategy.md`, and
`docs/LSC-REG-002_Source_and_Integration_Register.md` to reflect the owner's
2026-11-30 ruling and 2026-12-02 five-repository ecosystem alignment
(`EPM -> PPC -> {ICE, EDI, ECE}`):

- `aadehamid/enterprise-performance-model` (`EPM`) owns the company-agnostic
  downstream refining ontology (`ds-business-process/1.0`, pending upstream
  release); `aadehamid/pearland-petroleum-corporation` (`PPC`) owns the single
  canonical synthetic downstream enterprise world model (Refinery A) and will
  specialize `EPM`'s ontology once released.
- `PPC` adopted approved `ice-contracts-v1.2.0` (replacing its earlier
  provisional `ADR-0042` adapter), verified all 22 Refinery A frozen OT tags
  across 7 native units against `ICE`'s 13-unit UNECE Rec 20 table and live
  Mosquitto transport, and published `WorldExportBundle` v1/v2 `observable/`
  streams to `pearland-petroleum-corp` while isolating hidden truth in
  `pearland-petroleum-hidden` (`ADR-0057`).
- Legacy Cloudflare R2 bucket `lagos-chem-l0` (18 objects, `2,744,948,808`
  bytes) was inventoried and retired on 2026-11-27 under PPC `ADR-0057`.
  In-repo Phase 1 `LSC` and `TEP` files stay strictly as fast standalone
  unit-test fixtures and historical home-lab learning material.
- Updated `README.md` reference to `aadehamid/engineering-drawing-intelligence`
  from "private project" to "companion repository" so documentation does not
  hardcode repository visibility state.

---

## 2026-12-02 — Phase 2 N22 Mosquitto Docker Compose and Phase 3a OT historian foundation

Added the `ot-core` Docker Compose stack (`docker/docker-compose.yml`,
`docker/.env.example`, `docker/mosquitto/{mosquitto.conf,acl.conf,entrypoint.sh}`,
`docker/timescaledb/init.sql`, and `docker/grafana/provisioning/`), rule-level
formal N22 ACL policy verifier (`src/scada_harmonizer/runtime/n22_acl.py`), and
Phase 3a OT historian + ISA-18.2 alerting runtime (`src/scada_harmonizer/runtime/historian.py`):

- Mosquitto N22 authentication (`allow_anonymous false`, runtime `mosquitto_passwd`
  generation from env vars with `chown mosquitto` and `chmod 0600`) and
  least-privilege topic ACLs verified both formally (`verify_n22_invariants`,
  including rule-level `mqtt_pattern_subset_of` containment over the infinite
  topic space and negative mutations like `topic write untested/secret/#`) and
  live against a local Mosquitto broker.
- OT-side TimescaleDB `ts_historian` schema (`metric_registry`, `telemetry`
  hypertable with `PRIMARY KEY (ts, metric_id)` N9 idempotency, 7-day compression
  and 90-day retention policies, `current_state`, `events` ISA-18.2 hypertable,
  `telemetry_1m` `Good`-only continuous aggregate, and boundary-aware
  `gapfilled_series` `locf`/`interpolate` function), PEP-249
  `TimescaleDbHistorianSink`, and provisioned Grafana datasource and 4-panel
  dashboard (including gap-filled series and EEMUA-191 10-minute alarm rate KPI).
- Formal and property-based verification of N9 idempotency/monotonicity (including
  end-to-end `is_historical` and duplicate replay alarm suppression), N10 `NDEATH`
  staleness propagation, N11 boundary-aware `step`/`linear` gap-fill over `Good`
  samples only, and N20 ISA-18.2 4-state transitions with shelving (`200` passing
  pytest tests; containerized historian consumer daemon and 24 h store-and-forward
  drill remain the next Phase 3b slice).
- Verified the live `ot-core` Docker Compose stack (`mosquitto`, `timescaledb`,
  `grafana`) locally with real `psql` `ON CONFLICT DO NOTHING`, continuous
  aggregate refresh, `gapfilled_series`, and Grafana HTTP health/API checks.

---

## 2026-12-26 — Reader for the OT slice of a pinned world bundle

Issue #81 (PPC ticket `WM2-09e`). `src/scada_harmonizer/world_bundle/` checks a
bundle against a digest from `config/world_bundle.lock.json` and resolves each
native tag name to one point in one unit, or to nothing. `consumer.py` is a
verbatim copy of PPC's reader file, so `ruff` and `ty` leave it out and the
lockfile holds its digest.

- The tests make up a bundle with eight names that cover the six ways to name a
  tag. The 95 shared cases are PPC's own file.
- The reader also opened an unreleased trial bundle on the author's computer. The
  first trial showed that the bundle did not say in which unit a point is kept,
  so PPC added `unit_contracts.json` to the slice.
- No bundle is pinned, because PPC has not released one. Nothing else in this
  repository uses the reader yet.
- The independent review found that the reader ignored the cutoff of the bundle.
  It now refuses a row that arrived after the cutoff and a question about a later
  instant.
