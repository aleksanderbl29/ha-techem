from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.techem.api import TechemAuthError
from custom_components.techem.const import (
    CONF_COUNTRY,
    CONF_OBJECT_ID,
    CONF_REFRESH_TOKEN,
    CONF_STORE_PASSWORD,
    CONF_TENANCY_ID,
    DOMAIN,
)
from tests.common import setup, state, tenancy_entry


async def test_setup_creates_sensors_and_persists_the_rotated_token(hass, techem):
    entry = tenancy_entry()
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert entry.data[CONF_REFRESH_TOKEN] == "rotated"
    techem.refresh.assert_awaited_once_with("first")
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
    techem.sign_in.assert_awaited_once_with("a@example.com", "pw")
    assert float(hass.states.get(legacy.entity_id).state) == 10.0


async def test_rejected_session_starts_reauth(hass, techem):
    techem.refresh.side_effect = TechemAuthError(401, "refresh-token-reused")
    entry = tenancy_entry(**{CONF_REFRESH_TOKEN: "used"})
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert [flow["context"]["source"] for flow in hass.config_entries.flow.async_progress()] == [
        SOURCE_REAUTH
    ]
