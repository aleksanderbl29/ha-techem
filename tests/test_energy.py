from datetime import timedelta

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import (
    list_statistic_ids,
    statistics_during_period,
)
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.util import dt as dt_util
import pytest
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done,
)

from tests.common import meter, setup, state, tenancy, tenancy_entry


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(recorder_mock, enable_custom_integrations):
    """Start the recorder before Home Assistant, as statistics need it."""
    yield


async def imported_sums(hass, statistic_id):
    await hass.async_block_till_done(wait_background_tasks=True)
    await async_wait_recording_done(hass)
    rows = await get_instance(hass).async_add_executor_job(
        statistics_during_period,
        hass,
        dt_util.utc_from_timestamp(0),
        None,
        {statistic_id},
        "hour",
        None,
        {"sum"},
    )
    return [
        (dt_util.as_local(dt_util.utc_from_timestamp(row["start"])).date(), row["sum"])
        for row in rows.get(statistic_id, [])
    ]


async def test_daily_readings_are_imported_and_continued(hass, techem):
    today = dt_util.now().date()
    days = [today - timedelta(days=n) for n in (4, 3, 2, 1)]
    techem.api.tenancy = tenancy(data_from=days[0].isoformat())
    techem.api.partial_from = days[2]
    entry = tenancy_entry()
    await setup(hass, entry)

    assert await imported_sums(hass, "techem:1_hca") == [(days[0], 1.0), (days[1], 2.0)]
    metadata = await get_instance(hass).async_add_executor_job(list_statistic_ids, hass)
    assert {
        "statistic_id": "techem:1_hca",
        "name": "Techem Heat",
        "statistics_unit_of_measurement": "enh",
    }.items() <= next(m for m in metadata if m["statistic_id"] == "techem:1_hca").items()

    techem.api.partial_from = None
    techem.api.queries.clear()
    await entry.runtime_data.async_refresh()

    assert await imported_sums(hass, "techem:1_hca") == [
        (days[0], 1.0),
        (days[1], 2.0),
        (days[2], 3.0),
        (days[3], 4.0),
    ]
    daily = [q for q in techem.api.queries if q.get("resolution") == "day"]
    assert [(q["from_date"], q["to_date"]) for q in daily] == [
        (days[2].isoformat(), days[3].isoformat())
    ]


async def test_energy_and_water_totals_have_device_classes(hass, techem):
    techem.api.meters = [meter(10, "Kitchen", "heat-energy", "total-water-volume", "hca")]
    techem.api.units = {"heat-energy": "kwh", "total-water-volume": "m3"}
    await setup(hass, tenancy_entry())

    energy = state(hass, "techem_1_energy_yearly")
    assert energy.attributes["device_class"] == SensorDeviceClass.ENERGY
    assert energy.attributes["unit_of_measurement"] == "kWh"
    assert (
        state(hass, "techem_1_water_yearly").attributes["device_class"] == SensorDeviceClass.WATER
    )
    assert "device_class" not in state(hass, "techem_1_hca_year_total").attributes
    assert "device_class" not in state(hass, "techem_1_energy_weekly").attributes
