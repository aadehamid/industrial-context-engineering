# world_bundle — read the OT slice of a pinned synthetic world

A synthetic world can publish a **bundle**: one folder with a manifest that names every file and its SHA-256. This package reads the bundle's OT slice and gives each native tag name one meaning, or none. It holds no name, tag or unit of a company. All of that comes from the bundle. Nothing else in this repository uses the package yet.

PPC defines the format for its World Model v2. PPC's older `WorldExportBundle` v1/v2 artifacts have another format, and this package does not read them.

| File | What it does |
|---|---|
| `consumer.py` | Checks the bundle and holds the reading rules. It is a verbatim copy of the publisher's file. Do not edit it. |
| `ot_projection.py` | Resolves a native name, converts a number to the unit of its point, and answers the shared cases |
| `__main__.py` | Tries a downloaded bundle and counts what became of each exported name |

## What a reading becomes

| Answer | When |
|---|---|
| `RESOLVED` | One accepted mapping is in force, and the declared unit, quantity basis and factor fit the point. The reading has a value. |
| `UNRESOLVED` | Nobody mapped the name, it means two points, it was retired, or the instant is outside its dates. A near spelling does not count. |
| `HOLD` | The point is known, but the declared unit, basis or factor does not fit it. The reading has no value. |

The bundle names its cutoff, the last instant that it covers. A bundle with a name that arrived later is refused, and so is a question about a later instant to `visible_worklist`.

## Take a new bundle

1. Download the bundle. Get the SHA-256 of its manifest from the publisher's release and never from the bundle.
2. Copy the publisher's `v2_bundle_consumer.py` over `consumer.py` if it has changed.
3. Try the bundle:

   ```bash
   uv run python -m scada_harmonizer.world_bundle FOLDER --sha256 DIGEST
   ```

   The command refuses a bundle with a missing, an added or a changed file, a forbidden word, or months that are kept back for evaluation. It also refuses when this adapter answers one of the publisher's shared cases wrongly. With `--check-only` it prints only that it accepted the bundle.
4. Write the version, both digests and a note into `config/world_bundle.lock.json`, and copy the bundle's `conformance/parity_vectors.json` to `tests/fixtures/world_bundle/`.
5. Run `scripts/check.sh`.

No bundle has been released yet. The lockfile says so, and `open_ot_world` refuses to open anything without a digest. No bundle is ever committed here. The tests make up a bundle with eight names.

`scripts/world_bundle_controls.py` takes one guard away at a time in a copy of this repository and shows that a named test notices. The test suite runs it.
