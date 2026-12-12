from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.techem.api import TechemAuthError, TechemClient, Tokens
from custom_components.techem.const import (
    CONF_COUNTRY,
    CONF_OBJECT_ID,
    CONF_REFRESH_TOKEN,
    CONF_STORE_PASSWORD,
    CONF_TENANCY_ID,
    DOMAIN,
)

TENANCY = {"tenancy_id": 1, "address": "Home 1", "data_from": "2020-01-01", "data_to": "2030-01-01"}
METERS = [
    {"meter_id": 10, "meter_number": "M10", "room_name": "Kitchen", "quantities": ["hca"]},
    {
        "meter_id": 11,
        "meter_number": "M11",
        "room_name": "Bath",
        "quantities": ["hca", "indoor-temperature"],
    },
]


def consumption(params):
    query = dict(params)
    comparisons = [value for key, value in params if key == "comparison"]

    def row(value, room_name=None, meter_id=None):
        return {
            "summary": [value],
            "room_name": room_name,
            "meter_id": meter_id,
            "comparisons": [{"summary": [value * 2], "change_ratio": [-0.5]} for _ in comparisons],
        }

    total = None
    if query.get("group_by") == "room":
        rows, total = [row(4.0, room_name="Kitchen"), row(6.0, room_name="Bath")], row(10.0)
    elif query.get("group_by") == "meter":
        rows, total = [row(4.0, meter_id=10), row(6.0, meter_id=11)], row(10.0)
    else:
        rows = [row(70.0)]
    return {
        "series": [
            {"quantity": query["quantity"], "measurement_unit": "hca-unit", "expressed_as": None}
        ],
        "comparisons": [{"comparison": name} for name in comparisons],
        "rows": rows,
        "total": total,
    }


async def fake_request(self, method, path, *, token=None, params=None, json=None):
    assert token == "access"
    return {
        "tenancies": lambda: {"results": [TENANCY], "next": None},
        "meters": lambda: {"results": METERS, "next": None},
        "consumption": lambda: consumption(params),
    }[path]()


@pytest.fixture
def techem():
    tokens = AsyncMock(return_value=Tokens("access", float("inf"), "rotated"))
    with (
        patch.object(TechemClient, "request", fake_request),
        patch.object(TechemClient, "refresh", tokens) as refresh,
        patch.object(TechemClient, "sign_in", tokens) as sign_in,
    ):
        yield refresh, sign_in


def state(hass, unique_id):
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique_id)
    return entity_id and hass.states.get(entity_id)


async def setup(hass, entry):
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def test_setup_creates_sensors_and_persists_the_rotated_token(hass, techem):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="1",
        version=2,
        data={
            CONF_COUNTRY: "dk",
            CONF_EMAIL: "a@example.com",
            CONF_STORE_PASSWORD: False,
            CONF_REFRESH_TOKEN: "first",
            CONF_TENANCY_ID: 1,
        },
    )
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.data[CONF_REFRESH_TOKEN] == "rotated"
    techem[0].assert_awaited_once_with("first")
    assert float(state(hass, "techem_1_hca_week_total").state) == 70.0
    assert float(state(hass, "techem_1_hca_week_daily_average").state) == 10.0
    assert float(state(hass, "techem_1_hca_week_change").state) == -50.0
    assert float(state(hass, "techem_1_heat_total").state) == 10.0
    assert float(state(hass, "techem_1_room_kitchen").state) == 4.0
    meter = state(hass, "techem_1_meter_M11")
    assert float(meter.state) == 6.0
    assert meter.attributes["unit_of_measurement"] == "enh"
    assert meter.attributes["room"] == "Bath"
    assert meter.name == "Bath Heat meter M11 last 30 days"
    assert state(hass, "techem_1_indoor-temperature_week_total") is None


def device_of(hass, unique_id):
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, unique_id)
    return dr.async_get(hass).async_get(er.async_get(hass).async_get(entity_id).device_id)


async def test_rooms_are_devices_in_their_areas_with_their_meters(hass, techem):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="1",
        version=2,
        data={
            CONF_COUNTRY: "dk",
            CONF_EMAIL: "a@example.com",
            CONF_STORE_PASSWORD: False,
            CONF_REFRESH_TOKEN: "first",
            CONF_TENANCY_ID: 1,
        },
    )
    await setup(hass, entry)

    home = device_of(hass, "techem_1_heat_total")
    room = device_of(hass, "techem_1_room_kitchen")
    bath = device_of(hass, "techem_1_room_bath")
    areas = ar.async_get(hass)
    assert home.name == "Techem" and home.area_id is None
    assert room.name == "Kitchen" and room.via_device_id == home.id
    assert areas.async_get_area(room.area_id).name == "Kitchen"
    assert device_of(hass, "techem_1_meter_M11").id == bath.id
    assert areas.async_get_area(bath.area_id).name == "Bath"
    assert state(hass, "techem_1_room_kitchen").name == "Kitchen Heat last 30 days"


async def test_graphql_entry_migrates_and_keeps_its_entities(hass, techem):
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="abc",
        version=1,
        data={
            CONF_COUNTRY: "dk",
            CONF_EMAIL: "a@example.com",
            CONF_PASSWORD: "pw",
            CONF_OBJECT_ID: "abc",
        },
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    legacy = registry.async_get_or_create(
        "sensor",
        DOMAIN,
        "techem_abc_heat_total",
        config_entry=entry,
        suggested_object_id="techem_heat_total",
    )
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.version == 2
    assert entry.unique_id == "1"
    assert entry.data == {
        CONF_COUNTRY: "dk",
        CONF_EMAIL: "a@example.com",
        CONF_PASSWORD: "pw",
        CONF_OBJECT_ID: "abc",
        CONF_STORE_PASSWORD: True,
        CONF_TENANCY_ID: 1,
        CONF_REFRESH_TOKEN: "rotated",
    }
    techem[1].assert_awaited_once_with("a@example.com", "pw")
    assert float(hass.states.get(legacy.entity_id).state) == 10.0


async def test_rejected_session_starts_reauth(hass, techem):
    techem[0].side_effect = TechemAuthError(401, "refresh-token-reused")
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="1",
        version=2,
        data={
            CONF_COUNTRY: "dk",
            CONF_EMAIL: "a@example.com",
            CONF_STORE_PASSWORD: False,
            CONF_REFRESH_TOKEN: "used",
            CONF_TENANCY_ID: 1,
        },
    )
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == [
        SOURCE_REAUTH
    ]
