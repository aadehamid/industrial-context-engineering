# Industrial data harmonization and contextualization engine

This repository (`aadehamid/industrial-context-engineering`, renamed from
`scada_harmonization` on 2026-11-26) provides an enterprise-agnostic industrial
OT harmonization and contextualization engine (`ice-contracts-v1.2.0` and the
Phase 2 Sparkplug B 3.0 / retained ISA-95 Unified Namespace runtime). It turns
site-specific tags, units, and identities into a governed Sparkplug B Unified
Namespace; planned Phase 3+ consumers will connect operational, business, and
engineering context in a knowledge graph. The Python package name (`src/scada_harmonizer/`) and the
Eraser workspace (`scada_harmonization`) stay unchanged. The historical Phase 1
Lagos Specialty Chemicals (LSC) bucket (`lagos-chem-l0`) was retired on
2026-11-27 under PPC `ADR-0057`; the remaining in-repo LSC and TEP files serve
strictly as fast unit-test fixtures and historical home-lab learning material.

The lab is a learning environment and reusable architecture engine. Only the
physical Level 0 fixtures are synthetic. The software above them exercises real
protocols, services, and data contracts.

## Start here

1. Read [HANDOFF.md](HANDOFF.md) sections 2 and 3 for current status and what to build next.
2. Read [the project charter](docs/LSC-001_Problem_Statement_and_Project_Charter.md) for the problem, scope, architecture, decisions, and phase exit criteria.
3. Use [the master index](docs/LSC-000_Master_Index.md) to choose a subject or learning path.
4. Read [working conventions](docs/WORKING_CONVENTIONS.md) and [the development guide](docs/DEVELOPMENT.md) before making changes.

## What the lab explores

| Plane | Responsibility | Charter |
| --- | --- | --- |
| Harmonize | Conform site-specific OT representations into reusable telemetry | Section 3, Plane 1 |
| Record | Turn curated operational events into enterprise records | Section 3, Plane 2 |
| Contextualize | Reconcile IT, OT, and engineering identities into connected context | Section 3, Plane 3 |
| Apply | Use the governed context for ML and graph-based reasoning | Section 3, Plane 4 |

The three-stage mapping connects a Level 0 variable to a site PLC tag and a
Sparkplug metric. The Unit 100 engineering record links the 59-name tag schedule
to that work. See [the engineering record](docs/LSC-007_Unit_100_Engineering_Record.md)
and [the Level 0 contract](docs/LSC-004_Level_0_Contract.md).

The drawing-to-graph learning path is defined in charter section 8, Phase 5b.1.
The companion repository `aadehamid/engineering-drawing-intelligence`
(formerly `aadehamid/Engineering_Drawing_to_Graph`) adds an authoring-system
backend route; it is a separate project, not a dependency.

## Relationship to Pearland Petroleum Corporation (PPC)

Across the five-repository downstream ecosystem (`enterprise-performance-model`,
`pearland-petroleum-corporation`, `industrial-context-engineering`,
`engineering-drawing-intelligence`, and `enterprise-context-engineering`),
`aadehamid/enterprise-performance-model` (`EPM`) owns the company-agnostic
downstream refining ontology (`ds-business-process/1.0`, pending upstream
release), and `aadehamid/pearland-petroleum-corporation` (`PPC`) owns the
single canonical synthetic downstream enterprise world model (Refinery A, and
will specialize `EPM`'s ontology once `ds-business-process/1.0` is released).
`ICE` remains an enterprise-agnostic reusable engine with no hardcoded `PPC`
data or private credentials; `PPC` serves as its realistic integration testbed.

Per the owner's 2026-11-30 ruling and 2026-12-02 ecosystem alignment, Lagos
Specialty Chemicals (`LSC`) is retired as a competing synthetic enterprise
world. The legacy Cloudflare R2 bucket `lagos-chem-l0` was inventoried and
retired on 2026-11-27 under PPC `ADR-0057`, which separated PPC storage into
observable (`pearland-petroleum-corp`) and hidden-truth
(`pearland-petroleum-hidden`) buckets. In-repo Phase 1 `LSC` and `TEP` files
(`config/mappings/unit100_pt101.yaml`, `tests/fixtures/datagen/`) stay strictly
as fast standalone unit-test fixtures and historical home-lab learning material.

`PPC` now publishes coherent Refinery A `WorldExportBundle` v1/v2 artifacts and
adopted approved `ice-contracts-v1.2.0` (replacing its earlier provisional
`ADR-0042` adapter), verifying all 22 Refinery A frozen OT tags across 7 native
units against `ICE`'s 13-unit UNECE Rec 20 table and live Mosquitto transport.
See
[LSC-REF-001](docs/LSC-REF-001_Technology_Roles_and_Reuse_Assessment.md#2026-12-02-ppc-canonical-world-model-and-ice-contracts-v120-alignment).

## Repository layout

| Path | Responsibility |
| --- | --- |
| `docs/` | Numbered project documents, learning guides, and document index |
| `docs/archive/` | Superseded design alternatives |
| `docs/history/` | Dated session records |
| `src/scada_harmonizer/` | Python package and finalized component code |
| `config/` | Site configuration and mapping bindings |
| `docker/` | Infrastructure configuration |
| `notebooks/` | Marimo learning notebooks |
| `tests/` | Tests and small deterministic fixtures |
| `scripts/` | Shared verification and facts tools |
| `data/` | Ignored local scratch data |
| `reference/` | Local-only reference material; its README is tracked |

The charter governs project definitions. `HANDOFF.md` section 2 owns current
status. Document history does not change either authority.

## Development

Use `uv` for Python project management. Run `scripts/check.sh` for the repository
gates; CI and the pre-push hook call the same script. Figures and searches come
from `scripts/facts.py`. See [the development guide](docs/DEVELOPMENT.md).

## License

[MIT](LICENSE)
