from homeassistant.helpers import area_registry as ar

from tests.common import device_of, meter, setup, state, tenancy_entry


async def test_rooms_are_devices_in_their_areas_with_their_meters(hass, techem):
    await setup(hass, tenancy_entry())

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


async def test_new_rooms_and_meters_appear_on_the_next_update(hass, techem):
    entry = tenancy_entry()
    await setup(hass, entry)
    assert state(hass, "techem_1_room_hall") is None

    techem.api.meters.append(meter(12, "Hall"))
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()

    assert float(state(hass, "techem_1_room_hall").state) == 8.0
    assert float(state(hass, "techem_1_meter_M12").state) == 8.0
    assert device_of(hass, "techem_1_meter_M12").name == "Hall"
