"""Typed views of the Techem resident API responses."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

COMPARISON_PREVIOUS_PERIOD = "previous-period"
COMPARISON_PREVIOUS_YEAR = "previous-year"
COMPARISON_PROPERTY_AVERAGE = "property-average"


@dataclass(frozen=True)
class Tenancy:
    """A resident's tenancy (home) and the dates Techem has data for."""

    id: int
    address: str
    data_from: date
    data_to: date

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Tenancy:
        return cls(
            id=int(data["tenancy_id"]),
            address=data.get("address") or f"Tenancy {data['tenancy_id']}",
            data_from=date.fromisoformat(data["data_from"]),
            data_to=date.fromisoformat(data["data_to"]),
        )


@dataclass(frozen=True)
class Meter:
    """A physical meter in a tenancy."""

    id: int
    number: str
    room: str | None
    quantities: tuple[str, ...]

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Meter:
        return cls(
            id=int(data["meter_id"]),
            number=str(data["meter_number"]),
            room=data.get("room_name"),
            quantities=tuple(data.get("quantities") or ()),
        )


@dataclass(frozen=True)
class Period:
    """An inclusive range of whole days."""

    start: date
    end: date

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1


@dataclass(frozen=True)
class Comparison:
    """The value of a comparison period and the relative change against it."""

    value: float | None
    change_ratio: float | None


@dataclass(frozen=True)
class Reading:
    """One period total of one quantity, with its comparisons by name."""

    value: float | None
    unit: str
    comparisons: Mapping[str, Comparison] = field(default_factory=dict)
    # One value per timestamp of the report, when it has a resolution.
    values: tuple[float | None, ...] = ()

    def change_percent(self, comparison: str) -> float | None:
        cmp = self.comparisons.get(comparison)
        if cmp is None or cmp.change_ratio is None:
            return None
        return cmp.change_ratio * 100


@dataclass(frozen=True)
class ConsumptionQuery:
    """Parameters of a consumption report for one quantity.

    Without a resolution the report has a single bucket for the whole period.
    """

    tenancy_id: int
    quantity: str
    start: date
    end: date  # inclusive
    group_by: str | None = None
    comparisons: tuple[str, ...] = ()
    resolution: str | None = None

    def to_params(self) -> list[tuple[str, str]]:
        params = [
            ("tenancy", str(self.tenancy_id)),
            ("quantity", self.quantity),
            ("from_date", self.start.isoformat()),
            ("to_date", self.end.isoformat()),
        ]
        if self.group_by:
            params += [("group_by", self.group_by), ("total", "true")]
        params += [("comparison", name) for name in self.comparisons]
        if self.resolution:
            params.append(("resolution", self.resolution))
        return params


@dataclass(frozen=True)
class ConsumptionReport:
    """Period totals for the whole tenancy and, when grouped, per room or meter."""

    total: Reading | None
    rooms: Mapping[str, Reading] = field(default_factory=dict)
    meters: Mapping[int, Reading] = field(default_factory=dict)
    timestamps: tuple[datetime, ...] = ()
    # Whether each bucket is still incomplete.
    partial: tuple[bool, ...] = ()

    @classmethod
    def from_api(cls, data: Mapping[str, Any], quantity: str) -> ConsumptionReport:
        index = next(
            (
                i
                for i, series in enumerate(data["series"])
                if series["quantity"] == quantity and series.get("expressed_as") is None
            ),
            None,
        )
        if index is None:
            raise ValueError(f"Techem omitted the {quantity} series")
        unit = data["series"][index]["measurement_unit"]
        names = [cmp["comparison"] for cmp in data.get("comparisons") or ()]

        def reading(row: Mapping[str, Any]) -> Reading:
            return Reading(
                value=row["summary"][index],
                unit=unit,
                comparisons={
                    name: Comparison(cmp["summary"][index], cmp["change_ratio"][index])
                    for name, cmp in zip(names, row.get("comparisons") or (), strict=False)
                },
                values=tuple(row["values"][index]) if row.get("values") else (),
            )

        rows = data.get("rows") or []
        total = data.get("total")
        if total is None and len(rows) == 1 and not _is_grouped(rows[0]):
            total = rows[0]
        return cls(
            total=reading(total) if total else None,
            rooms={row["room_name"]: reading(row) for row in rows if row.get("room_name")},
            meters={
                row["meter_id"]: reading(row) for row in rows if row.get("meter_id") is not None
            },
            timestamps=tuple(datetime.fromisoformat(ts) for ts in data.get("timestamps") or ()),
            partial=tuple(bool(p) for p in data.get("partial") or ()),
        )


def _is_grouped(row: Mapping[str, Any]) -> bool:
    return bool(row.get("room_name")) or row.get("meter_id") is not None
