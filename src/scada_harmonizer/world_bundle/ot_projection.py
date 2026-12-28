"""Give each native tag name of a pinned world bundle one meaning and one unit, or say why not.

A synthetic world can publish a **bundle**: one folder with a manifest that names every file and
its SHA-256. This module reads the bundle's slice for operational technology (OT). It takes the
folder, checks it against the digest in this repository's lockfile, and then answers two questions
about a reading: which point does the native name mean, and what is the number worth?

Both answers fail closed.

* A name that nobody mapped, that means two points, that was retired or that is outside its dates
  is ``UNRESOLVED``. A near spelling never counts as a match.
* A number whose declared unit, quantity basis or scale factor does not fit the point is a
  ``HOLD`` and has no value. ``ppmw`` and ``P1`` (percent) are both mass fractions and are ten
  thousand times apart, so a wrong label must never pass as the right one.

``consumer.py`` is a verbatim copy of the file that the publisher gives to its readers. The
lockfile holds the digest of that copy. Do not edit it here: take a new copy with a new bundle.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, NamedTuple

from scada_harmonizer.world_bundle import consumer

LOCKFILE = Path(__file__).resolve().parents[3] / "config" / "world_bundle.lock.json"
LOCK_VERSION = "world-bundle-lock/1"
RESOLVED, UNRESOLVED, HOLD = "RESOLVED", consumer.UNRESOLVED, "HOLD"
_SLICE = "projections/ice_ot_l0/"
_CROSSWALKS = ("crosswalks/release_assertions.json", "crosswalks/world_assertions.json")

_NATIVE = ("source_system", "source_namespace", "native_id")
_UNIT = ("canonical_ref", "unit", "quantity_basis")
_CONVERSION = ("declared_unit", "declared_basis", "unit", "quantity_basis")
_WORKLIST = (
    "named_by",
    "name_space",
    "point_name",
    "effective_from_utc",
    "delivered_at_utc",
    "ingested_at_utc",
    "unit",
    "quantity_basis",
)

Unit = tuple[str, str]  # The unit and the quantity basis, such as ("ppmw", "MASS_FRACTION").
Row = Mapping[str, Any]


class Reading(NamedTuple):
    """The answer for one reading. ``value`` is set only when ``status`` is ``RESOLVED``."""

    status: str
    canonical_ref: str | None = None
    value: float | None = None
    unit: str | None = None
    reason: str | None = None


def pinned_digest(lockfile: Path = LOCKFILE) -> str:
    """Return the manifest digest of the bundle that this repository has accepted."""
    lock = consumer.read_json(lockfile.read_bytes())
    if not isinstance(lock, dict) or set(lock) != {
        "schema_version",
        "bundle_version",
        "expected_manifest_sha256",
        "consumer_sha256",
        "note",
    }:
        raise consumer.BundleRefused("the lockfile has other keys than expected")
    if lock["schema_version"] != LOCK_VERSION:
        raise consumer.BundleRefused(f"the lockfile is no {LOCK_VERSION}")
    copy = hashlib.sha256(Path(consumer.__file__).read_bytes()).hexdigest()
    if copy != lock["consumer_sha256"]:
        raise consumer.BundleRefused("consumer.py is not the copy that the lockfile names")
    if lock["expected_manifest_sha256"] is None:
        raise consumer.BundleRefused(f"no bundle is pinned: {lock['note']}")
    digest = lock["expected_manifest_sha256"]
    if not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest):
        raise consumer.BundleRefused("the lockfile gives no SHA-256 for the manifest")
    return digest


def _finite(number: Any) -> bool:
    """Say whether this is a number that a float can hold. ``True`` is no number here."""
    try:
        return type(number) in (int, float) and math.isfinite(number)
    except OverflowError:
        return False


def _has_texts(row: Any, names: Sequence[str]) -> bool:
    return isinstance(row, dict) and all(
        isinstance(row.get(name), str) and row[name].strip() for name in names
    )


def _checked(row: Any, names: Sequence[str], factor: str | None = None) -> Row:
    """Return a row that has a text under each name and, where one is due, a usable factor."""
    if not _has_texts(row, names):
        raise consumer.BundleRefused(f"a row lacks one of {', '.join(names)}")
    if factor is not None:
        number = row.get(factor)
        if not _finite(number) or number <= 0:
            raise consumer.BundleRefused(f"{factor} is {number!r} and has to be a positive number")
    return row


class OtWorld:
    """The tags, crosswalks and units of one checked bundle.

    ``cutoff_utc`` is the last instant that the bundle covers. No row may have arrived after it,
    and nobody may ask for a later one. Only a shared case has no cutoff.
    """

    def __init__(
        self,
        assertions: Sequence[Row],
        units: Sequence[Row] = (),
        conversions: Sequence[Row] = (),
        worklist: Sequence[Row] = (),
        cutoff_utc: str | None = None,
    ) -> None:
        if not all(
            isinstance(table, list | tuple) for table in (assertions, units, conversions, worklist)
        ):
            raise consumer.BundleRefused("a table is no list of rows")
        self.cutoff_utc = cutoff_utc
        self._cutoff = None if cutoff_utc is None else consumer.micros(cutoff_utc)
        if cutoff_utc is not None and self._cutoff is None:
            raise consumer.BundleRefused("the cutoff of the bundle is no UTC instant")
        self.worklist = tuple(_checked(row, _WORKLIST, "scale_factor") for row in worklist)
        for row in self.worklist:
            delivered = consumer.micros(row["delivered_at_utc"])
            ingested = consumer.micros(row["ingested_at_utc"])
            if delivered is None or ingested is None or ingested < delivered:
                raise consumer.BundleRefused(f"{row['point_name']} has clocks out of order")
            if self._cutoff is not None and ingested > self._cutoff:
                raise consumer.BundleRefused(f"{row['point_name']} arrived after the cutoff")
        self._assertions: dict[tuple[str, ...], list[Row]] = {}
        for row in assertions:
            name = tuple(_checked(row, _NATIVE)[key] for key in _NATIVE)
            self._assertions.setdefault(name, []).append(row)
        self._units: dict[str, Unit] = {
            row["canonical_ref"]: (row["unit"], row["quantity_basis"])
            for row in (_checked(row, _UNIT) for row in units)
        }
        if len(self._units) != len(units):
            raise consumer.BundleRefused("a point has two units")
        self._factors: dict[tuple[Unit, Unit], float] = {
            (
                (row["declared_unit"], row["declared_basis"]),
                (row["unit"], row["quantity_basis"]),
            ): row["scale_factor"]
            for row in (_checked(row, _CONVERSION, "scale_factor") for row in conversions)
        }
        if len(self._factors) != len(conversions):
            raise consumer.BundleRefused("a conversion has two factors")

    def resolve(self, system: Any, namespace: Any, native_id: Any, at_utc: Any) -> str:
        """Return the canonical point that a native name means at an instant, or ``UNRESOLVED``."""
        if not all(isinstance(part, str) for part in (system, namespace, native_id)):
            return UNRESOLVED
        rows = self._assertions.get((system, namespace, native_id), [])
        return consumer.resolve_tag(rows, system, namespace, native_id, at_utc)

    def harmonize(
        self,
        *,
        system: Any,
        namespace: Any,
        native_id: Any,
        at_utc: Any,
        value: Any,
        unit: Any,
        quantity_basis: Any,
        scale_factor: Any,
    ) -> Reading:
        """Return one reading in the unit in which its point is kept, or say why there is none."""
        point = self.resolve(system, namespace, native_id, at_utc)
        if point == UNRESOLVED:
            return Reading(UNRESOLVED, reason="no single accepted mapping is in force")
        kept = self._units.get(point)
        if kept is None:
            return Reading(HOLD, point, reason="the bundle names no unit for this point")
        if not isinstance(unit, str) or not isinstance(quantity_basis, str):
            return Reading(HOLD, point, reason="the unit or the quantity basis is no text")
        factor = self._factors.get(((unit, quantity_basis), kept))
        if factor is None:
            return Reading(
                HOLD, point, reason=f"no conversion from {unit} ({quantity_basis}) to {kept[0]}"
            )
        # The source has to declare the exact factor. A close one means that it meant another unit.
        if type(scale_factor) not in (int, float) or scale_factor != factor:
            return Reading(
                HOLD, point, reason=f"the factor to {kept[0]} is {factor}, not {scale_factor}"
            )
        if not _finite(value):
            return Reading(HOLD, point, reason="the value is not a finite number")
        converted = value * factor
        if not _finite(converted):
            return Reading(HOLD, point, reason=f"the value is too large in {kept[0]}")
        return Reading(RESOLVED, point, converted, kept[0])

    def visible_worklist(self, cutoff_utc: str) -> list[Row]:
        """Return the exported names that had reached this reader by the cutoff.

        ``delivered_at_utc`` alone does not make a row visible. The reader has it from
        ``ingested_at_utc`` on.
        """
        cutoff = consumer.micros(cutoff_utc)
        if cutoff is None:
            raise ValueError("the cutoff is no UTC instant with six decimals")
        if self._cutoff is not None and cutoff > self._cutoff:
            raise ValueError(f"the bundle covers nothing after {self.cutoff_utc}")
        return [
            row
            for row in self.worklist
            if consumer.visibility(
                consumer.micros(row["delivered_at_utc"]),
                consumer.micros(row["ingested_at_utc"]),
                cutoff,
            )
            == consumer.VISIBLE
        ]

    def harmonize_name(self, row: Row, value: float = 1.0) -> Reading:
        """Return what one row of the worklist means, with ``value`` as its number."""
        if not isinstance(row, Mapping):
            return Reading(UNRESOLVED, reason="the row is no object")
        return self.harmonize(
            system=row.get("named_by"),
            namespace=row.get("name_space"),
            native_id=row.get("point_name"),
            at_utc=row.get("effective_from_utc"),
            value=value,
            unit=row.get("unit"),
            quantity_basis=row.get("quantity_basis"),
            scale_factor=row.get("scale_factor"),
        )


def answer(case: Row) -> Any:
    """Answer one of the publisher's shared cases with the code that this repository runs."""
    given = case["given"]
    if case["kind"] == "tag":
        rows = given["assertions"]
        if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
            return UNRESOLVED
        # A bundle with a nameless mapping is refused. In a shared case it matches no name.
        return OtWorld([row for row in rows if _has_texts(row, _NATIVE)]).resolve(
            given["source_system"], given["source_namespace"], given["native_id"], given["at_utc"]
        )
    return consumer.answer(case)


def open_ot_world(folder: Path, expected_manifest_sha256: str | None = None) -> OtWorld:
    """Check a bundle, ask this adapter every shared case, and return the bundle's OT slice.

    The digest comes from the lockfile. Pass one only to try a new bundle before it is pinned.
    """
    if expected_manifest_sha256 is None:
        expected_manifest_sha256 = pinned_digest()
    manifest, files = consumer.open_bundle(folder, expected_manifest_sha256)
    needed = [
        *_CROSSWALKS,
        *(_SLICE + name for name in ("unit_contracts.json", "unit_conversions.json")),
        _SLICE + "point_worklist.json",
        consumer.VECTORS,
    ]
    missing = [name for name in needed if name not in files]
    if missing:
        raise consumer.BundleRefused(f"the bundle has no {missing}")
    held = {name: consumer.read_json(files[name]) for name in needed}
    for name in needed[:-1]:
        if not isinstance(held[name], list) or not all(isinstance(row, dict) for row in held[name]):
            raise consumer.BundleRefused(f"{name} is no list of rows")
    problems = consumer.vector_problems(held[consumer.VECTORS], answer)
    if problems:
        raise consumer.BundleRefused(f"this adapter answers a shared case wrongly: {problems[:3]}")
    return OtWorld(
        [row for name in _CROSSWALKS for row in held[name]],
        held[_SLICE + "unit_contracts.json"],
        held[_SLICE + "unit_conversions.json"],
        held[_SLICE + "point_worklist.json"],
        manifest["observable_cutoff"],
    )
