"""Measurement units for heat cost allocators."""


def unit(techem_unit: str) -> str:
    """Keep the Home Assistant unit used by existing allocator sensors."""
    return "enh" if techem_unit == "hca-unit" else techem_unit
