"""What Techem quantities and measurement units mean in Home Assistant."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfTemperature, UnitOfVolume
from homeassistant.util.unit_conversion import EnergyConverter, VolumeConverter

# Quantities that measure consumption, by display name.
CONSUMPTION_QUANTITIES = {
    "hca": "Heat",
    "heat-energy": "Heat energy",
    "heat-volume": "Heat volume",
    "gas-volume": "Gas",
    "hot-water-volume": "Hot water",
    "cold-water-volume": "Cold water",
    "total-water-volume": "Water",
    "electricity-energy": "Electricity",
    "cooling-energy": "Cooling energy",
    "cooling-volume": "Cooling volume",
}

# Indoor climate quantities, by display name.
CLIMATE_QUANTITIES = {
    "indoor-temperature": "Temperature",
    "indoor-relative-humidity": "Humidity",
}

# Techem measurement units; unknown units are shown as Techem names them.
UNITS = {
    "hca-unit": "enh",  # Heat cost allocator units, the unit used before 2.0
    "kwh": UnitOfEnergy.KILO_WATT_HOUR,
    "mwh": UnitOfEnergy.MEGA_WATT_HOUR,
    "m3": UnitOfVolume.CUBIC_METERS,
    "liter": UnitOfVolume.LITERS,
    # Not yet seen from Techem; guessed from its naming of other units.
    "celsius": UnitOfTemperature.CELSIUS,
    "degree-celsius": UnitOfTemperature.CELSIUS,
    "percent": PERCENTAGE,
    "relative-humidity": PERCENTAGE,
}

_ENERGY_UNITS = {UnitOfEnergy.KILO_WATT_HOUR, UnitOfEnergy.MEGA_WATT_HOUR}
_VOLUME_UNITS = {UnitOfVolume.CUBIC_METERS, UnitOfVolume.LITERS}
_WATER_QUANTITIES = {"hot-water-volume", "cold-water-volume", "total-water-volume"}


def quantity_name(quantity: str) -> str:
    return CONSUMPTION_QUANTITIES.get(quantity) or CLIMATE_QUANTITIES.get(quantity, quantity)


def unit(techem_unit: str) -> str:
    """Return the Home Assistant unit of a Techem measurement unit."""
    return UNITS.get(techem_unit, techem_unit)


def unit_class(ha_unit: str) -> str | None:
    """Return the recorder unit class, which lets statistics convert units."""
    if ha_unit in _ENERGY_UNITS:
        return EnergyConverter.UNIT_CLASS
    if ha_unit in _VOLUME_UNITS:
        return VolumeConverter.UNIT_CLASS
    return None


def device_class(quantity: str, ha_unit: str) -> SensorDeviceClass | None:
    """Return the device class of a quantity in a Home Assistant unit, if it has one."""
    if quantity == "indoor-temperature":
        return SensorDeviceClass.TEMPERATURE if ha_unit == UnitOfTemperature.CELSIUS else None
    if quantity == "indoor-relative-humidity":
        return SensorDeviceClass.HUMIDITY if ha_unit == PERCENTAGE else None
    if ha_unit in _ENERGY_UNITS:
        return SensorDeviceClass.ENERGY
    if ha_unit in _VOLUME_UNITS:
        if quantity in _WATER_QUANTITIES:
            return SensorDeviceClass.WATER
        if quantity == "gas-volume":
            return SensorDeviceClass.GAS
        return SensorDeviceClass.VOLUME
    return None
