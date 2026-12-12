"""What Techem quantities and measurement units mean in Home Assistant."""

from __future__ import annotations

from homeassistant.const import UnitOfEnergy, UnitOfVolume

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

# Techem measurement units; unknown units are shown as Techem names them.
UNITS = {
    "hca-unit": "enh",  # Heat cost allocator units, the unit used before 2.0
    "kwh": UnitOfEnergy.KILO_WATT_HOUR,
    "mwh": UnitOfEnergy.MEGA_WATT_HOUR,
    "m3": UnitOfVolume.CUBIC_METERS,
    "liter": UnitOfVolume.LITERS,
}


def quantity_name(quantity: str) -> str:
    return CONSUMPTION_QUANTITIES.get(quantity, quantity)


def unit(techem_unit: str) -> str:
    """Return the Home Assistant unit of a Techem measurement unit."""
    return UNITS.get(techem_unit, techem_unit)
