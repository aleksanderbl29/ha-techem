from datetime import timedelta

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import ConfigEntryState
from homeassistant.util import dt as dt_util

from tests.common import device_of, meter, setup, state, tenancy_entry

CLIMATE = ("hca", "indoor-temperature", "indoor-relative-humidity")


async def test_rooms_get_yesterdays_indoor_climate(hass, techem):
    techem.api.meters = [meter(10, "Kitchen", *CLIMATE)]
    techem.api.units = {"indoor-temperature": "celsius", "indoor-relative-humidity": "percent"}
    await setup(hass, tenancy_entry())

    temperature = state(hass, "techem_1_indoor-temperature_room_kitchen")
    assert float(temperature.state) == 4.0
    assert temperature.name == "Kitchen Temperature yesterday"
    assert temperature.attributes["device_class"] == SensorDeviceClass.TEMPERATURE
    assert temperature.attributes["unit_of_measurement"] == "°C"
    humidity = state(hass, "techem_1_indoor-relative-humidity_room_kitchen")
    assert humidity.attributes["device_class"] == SensorDeviceClass.HUMIDITY
    assert device_of(hass, "techem_1_indoor-temperature_room_kitchen") == device_of(
        hass, "techem_1_room_kitchen"
    )
    yesterday = (dt_util.now().date() - timedelta(days=1)).isoformat()
    query = next(q for q in techem.api.queries if q["quantity"] == "indoor-temperature")
    assert (query["from_date"], query["to_date"], query["group_by"]) == (
        yesterday,
        yesterday,
        "room",
    )


async def test_climate_in_unknown_units_has_no_device_class(hass, techem):
    techem.api.meters = [meter(10, "Kitchen", *CLIMATE)]
    await setup(hass, tenancy_entry())

    temperature = state(hass, "techem_1_indoor-temperature_room_kitchen")
    assert "device_class" not in temperature.attributes


async def test_climate_techem_does_not_report_is_skipped(hass, techem):
    techem.api.meters = [meter(10, "Kitchen", *CLIMATE)]
    techem.api.rejected = {"indoor-temperature"}
    entry = tenancy_entry()
    await setup(hass, entry)

    assert entry.state is ConfigEntryState.LOADED
    assert state(hass, "techem_1_indoor-temperature_room_kitchen") is None
    assert state(hass, "techem_1_indoor-relative-humidity_room_kitchen") is not None
