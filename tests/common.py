"""A fake Techem resident API and helpers for setting up the integration."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from homeassistant.const import CONF_EMAIL
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.techem.api import TechemApiError
from custom_components.techem.const import (
    CONF_COUNTRY,
    CONF_REFRESH_TOKEN,
    CONF_STORE_PASSWORD,
    CONF_TENANCY_ID,
    DOMAIN,
)


def tenancy(data_from: str = "2020-01-01", data_to: str = "2030-01-01") -> dict[str, Any]:
    return {"tenancy_id": 1, "address": "Home 1", "data_from": data_from, "data_to": data_to}


def meter(meter_id: int, room: str | None, *quantities: str) -> dict[str, Any]:
    return {
        "meter_id": meter_id,
        "meter_number": f"M{meter_id}",
        "room_name": room,
        "quantities": list(quantities or ["hca"]),
    }


def meter_value(meter_id: int) -> float:
    """The last 30 days reading of a meter: 4.0 for M10, 6.0 for M11 and so on."""
    return 4.0 + 2 * (meter_id - 10)


@dataclass
class FakeTechem:
    """Answers resident API requests from a list of meters.

    Room and tenancy totals add up the meters. Ungrouped reports return 70.0,
    and every comparison is double the value, a change of -50 %. Daily reports
    return 1.0 a day, and days from `partial_from` on are incomplete.
    """

    meters: list[dict[str, Any]] = field(
        default_factory=lambda: [
            meter(10, "Kitchen"),
            meter(11, "Bath", "hca", "indoor-temperature"),
        ]
    )
    tenancy: dict[str, Any] = field(default_factory=tenancy)
    units: dict[str, str] = field(default_factory=dict)
    # Quantities Techem answers with an error.
    rejected: set[str] = field(default_factory=set)
    partial_from: date | None = None
    queries: list[dict[str, str]] = field(default_factory=list)

    async def request(self, method, path, *, token=None, params=None, json=None):
        assert token == "access"
        if path == "tenancies":
            return {"results": [self.tenancy], "next": None}
        if path == "meters":
            return {"results": self.meters, "next": None}
        assert path == "consumption"
        return self.consumption(params)

    def consumption(self, params) -> dict[str, Any]:
        query = dict(params)
        quantity = query["quantity"]
        self.queries.append(query)
        if quantity in self.rejected:
            raise TechemApiError(422, "invalid-quantity")
        series = [
            {
                "quantity": quantity,
                "measurement_unit": self.units.get(quantity, "hca-unit"),
                "expressed_as": None,
            }
        ]
        if query.get("resolution") == "day":
            return self.daily(query, series)
        comparisons = [value for key, value in params if key == "comparison"]
        meters = [m for m in self.meters if quantity in m["quantities"]]

        def row(value, room_name=None, meter_id=None):
            return {
                "summary": [value],
                "room_name": room_name,
                "meter_id": meter_id,
                "comparisons": [
                    {"summary": [value * 2], "change_ratio": [-0.5]} for _ in comparisons
                ],
            }

        total = row(sum(meter_value(m["meter_id"]) for m in meters))
        if query.get("group_by") == "room":
            rooms: dict[str, float] = {}
            for m in meters:
                if m["room_name"]:
                    rooms[m["room_name"]] = rooms.get(m["room_name"], 0) + meter_value(
                        m["meter_id"]
                    )
            rows = [row(value, room_name=room) for room, value in rooms.items()]
        elif query.get("group_by") == "meter":
            rows = [row(meter_value(m["meter_id"]), meter_id=m["meter_id"]) for m in meters]
        else:
            rows, total = [row(70.0)], None
        return {
            "series": series,
            "comparisons": [{"comparison": name} for name in comparisons],
            "rows": rows,
            "total": total,
        }

    def daily(self, query: dict[str, str], series: list[dict[str, Any]]) -> dict[str, Any]:
        start, end = date.fromisoformat(query["from_date"]), date.fromisoformat(query["to_date"])
        days = [start + timedelta(days=i) for i in range((end - start).days + 1)]
        return {
            "timestamps": [dt_util.start_of_local_day(day).isoformat() for day in days],
            "partial": [bool(self.partial_from and day >= self.partial_from) for day in days],
            "series": series,
            "comparisons": [],
            "rows": [{"summary": [float(len(days))], "values": [[1.0] * len(days)]}],
            "total": None,
        }


def tenancy_entry(**data: Any) -> MockConfigEntry:
    """A version 2 entry for tenancy 1 that stores only a refresh token."""
    return MockConfigEntry(
        domain=DOMAIN,
        unique_id="1",
        version=2,
        data={
            CONF_COUNTRY: "dk",
            CONF_EMAIL: "a@example.com",
            CONF_STORE_PASSWORD: False,
            CONF_REFRESH_TOKEN: "first",
            CONF_TENANCY_ID: 1,
            **data,
        },
    )


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


def state(hass: HomeAssistant, unique_id: str):
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique_id)
    return entity_id and hass.states.get(entity_id)


def device_of(hass: HomeAssistant, unique_id: str) -> dr.DeviceEntry:
    entities = er.async_get(hass)
    entity_id = entities.async_get_entity_id("sensor", DOMAIN, unique_id)
    return dr.async_get(hass).async_get(entities.async_get(entity_id).device_id)
