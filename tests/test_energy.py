from homeassistant.components.sensor import SensorDeviceClass

from tests.common import meter, setup, state, tenancy_entry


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
