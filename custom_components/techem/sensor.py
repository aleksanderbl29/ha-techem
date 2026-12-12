"""Sensor platform for Techem integration."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import slugify

from .const import DOMAIN
from .coordinator import QuantityData, TechemConfigEntry, TechemCoordinator, TechemData
from .models import (
    COMPARISON_PREVIOUS_PERIOD,
    COMPARISON_PREVIOUS_YEAR,
    COMPARISON_PROPERTY_AVERAGE,
    Meter,
    Reading,
)
from .quantities import device_class, quantity_name, unit

# Unique ID suffixes of the sensors created before 2.0, by quantity and key.
LEGACY_KEYS: Mapping[str, Mapping[str, str]] = {
    "hca": {
        "month_total": "heat_total",
        "month_change_previous_period": "comparison_previous_period",
        "month_change_previous_year": "comparison_previous_year",
        "month_change_property_average": "comparison_property",
    },
    **{
        quantity: {
            "year_total": f"{legacy}_yearly",
            "year_change": f"{legacy}_comparison_yearly",
            "week_total": f"{legacy}_weekly",
            "week_daily_average": f"{legacy}_daily_average",
            "week_change": f"{legacy}_comparison_weekly",
        }
        for quantity, legacy in (("heat-energy", "energy"), ("total-water-volume", "water"))
    },
}
# Room and meter sensors before 2.0 only existed for heat cost allocators.
LEGACY_UNPREFIXED_QUANTITY = "hca"


def home_device(home: str) -> DeviceInfo:
    """Return the device of the tenancy, which holds its totals."""
    return DeviceInfo(
        identifiers={(DOMAIN, home)},
        name="Techem",
        manufacturer="Techem",
        entry_type=DeviceEntryType.SERVICE,
    )


def room_device(home: str, room: str) -> DeviceInfo:
    """Return the device of a room, suggesting the area of the same name."""
    return DeviceInfo(
        identifiers={(DOMAIN, f"{home}_room_{slugify(room)}")},
        name=room,
        manufacturer="Techem",
        suggested_area=room,
        via_device=(DOMAIN, home),
    )


@dataclass(frozen=True, kw_only=True)
class TechemSensorDescription(SensorEntityDescription):
    """Describes a sensor derived from one reading of a quantity."""

    reading_fn: Callable[[TechemData, str], Reading | None]
    # Report the change against this comparison in percent instead of the value.
    comparison: str | None = None
    per_day: bool = False
    # Give the sensor the device class of its quantity and unit.
    classified: bool = False
    attributes: Mapping[str, Any] = field(default_factory=dict)
    # The device of the sensor, given the identifier of the tenancy device.
    device_fn: Callable[[str], DeviceInfo] = home_device


def _of_quantity(
    reading_fn: Callable[[QuantityData], Reading | None],
) -> Callable[[TechemData, str], Reading | None]:
    """Read from the consumption readings of the sensor's quantity."""

    def reading(data: TechemData, quantity: str) -> Reading | None:
        readings = data.quantities.get(quantity)
        return readings and reading_fn(readings)

    return reading


def _month_total(data: QuantityData) -> Reading | None:
    return data.month and data.month.total


def _total(key: str, name: str, reading_fn, **kwargs) -> TechemSensorDescription:
    return TechemSensorDescription(
        key=key,
        name=name,
        reading_fn=_of_quantity(reading_fn),
        state_class=kwargs.pop("state_class", SensorStateClass.MEASUREMENT),
        suggested_display_precision=1,
        **kwargs,
    )


def _change(key: str, name: str, reading_fn, comparison: str) -> TechemSensorDescription:
    return TechemSensorDescription(
        key=key,
        name=name,
        reading_fn=_of_quantity(reading_fn),
        comparison=comparison,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
        icon="mdi:percent",
    )


SENSORS: tuple[TechemSensorDescription, ...] = (
    _total(
        "year_total",
        "this year",
        lambda d: d.year,
        state_class=SensorStateClass.TOTAL_INCREASING,
        classified=True,
    ),
    _change("year_change", "compared to last year", lambda d: d.year, COMPARISON_PREVIOUS_YEAR),
    _total("week_total", "last 7 days", lambda d: d.week),
    _total(
        "week_daily_average",
        "daily average last 7 days",
        lambda d: d.week,
        per_day=True,
        icon="mdi:calendar-today",
    ),
    _change(
        "week_change", "compared to previous 7 days", lambda d: d.week, COMPARISON_PREVIOUS_PERIOD
    ),
    _total("month_total", "last 30 days", _month_total),
    _change(
        "month_change_previous_period",
        "last 30 days compared to previous period",
        _month_total,
        COMPARISON_PREVIOUS_PERIOD,
    ),
    _change(
        "month_change_previous_year",
        "last 30 days compared to last year",
        _month_total,
        COMPARISON_PREVIOUS_YEAR,
    ),
    _change(
        "month_change_property_average",
        "last 30 days compared to property average",
        _month_total,
        COMPARISON_PROPERTY_AVERAGE,
    ),
)


def _room_sensor(room: str) -> TechemSensorDescription:
    return _total(
        f"room_{slugify(room)}",
        "last 30 days",
        lambda d: d.month and d.month.rooms.get(room),
        icon="mdi:home-thermometer",
        device_fn=lambda home: room_device(home, room),
    )


def _meter_sensor(meter: Meter) -> TechemSensorDescription:
    return _total(
        f"meter_{meter.number}",
        f"meter {meter.number} last 30 days",
        lambda d: d.month_by_meter and d.month_by_meter.meters.get(meter.id),
        icon="mdi:gauge",
        attributes={"meter_number": meter.number, "room": meter.room},
        device_fn=lambda home: room_device(home, meter.room) if meter.room else home_device(home),
    )


def _climate_sensor(room: str) -> TechemSensorDescription:
    def reading(data: TechemData, quantity: str) -> Reading | None:
        report = data.climate.get(quantity)
        return report and report.rooms.get(room)

    return TechemSensorDescription(
        key=f"room_{slugify(room)}",
        name="yesterday",
        reading_fn=reading,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        classified=True,
        device_fn=lambda home: room_device(home, room),
    )


def unique_id_suffix(quantity: str, key: str) -> str:
    """Return the unique ID suffix, keeping those of sensors created before 2.0."""
    if legacy := LEGACY_KEYS.get(quantity, {}).get(key):
        return legacy
    if quantity == LEGACY_UNPREFIXED_QUANTITY and key.startswith(("room_", "meter_")):
        return key
    return f"{quantity}_{key}"


def sensor_descriptions(data: TechemData) -> Iterator[tuple[str, TechemSensorDescription]]:
    """Yield the quantity and description of every sensor the data has readings for."""
    for quantity, readings in data.quantities.items():
        for description in (
            *SENSORS,
            *(_room_sensor(room) for room in readings.month.rooms if readings.month),
            *(
                _meter_sensor(data.meters[meter_id])
                for meter_id in (readings.month_by_meter.meters if readings.month_by_meter else ())
                if meter_id in data.meters
            ),
        ):
            yield quantity, description
    for quantity, report in data.climate.items():
        for room in report.rooms:
            yield quantity, _climate_sensor(room)


def current_devices(coordinator: TechemCoordinator) -> list[DeviceInfo]:
    """Return the devices of the sensors the latest data has readings for."""
    return [
        description.device_fn(coordinator.home_id)
        for _, description in sensor_descriptions(coordinator.data)
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: TechemConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors, adding those of new quantities, rooms and meters on updates."""
    coordinator = entry.runtime_data
    known: set[tuple[str, str]] = set()

    @callback
    def add_new_sensors() -> None:
        new = [
            (quantity, description)
            for quantity, description in sensor_descriptions(coordinator.data)
            if (quantity, description.key) not in known
        ]
        known.update((quantity, description.key) for quantity, description in new)
        if new:
            async_add_entities(TechemSensor(coordinator, *sensor) for sensor in new)

    add_new_sensors()
    entry.async_on_unload(coordinator.async_add_listener(add_new_sensors))


class TechemSensor(CoordinatorEntity[TechemCoordinator], SensorEntity):
    """A reading of one quantity of a Techem tenancy."""

    entity_description: TechemSensorDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: TechemCoordinator,
        quantity: str,
        description: TechemSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._quantity = quantity
        self._attr_unique_id = (
            f"techem_{coordinator.home_id}_{unique_id_suffix(quantity, description.key)}"
        )
        self._attr_name = f"{quantity_name(quantity)} {description.name}"
        self._attr_device_info = description.device_fn(coordinator.home_id)

    @property
    def _reading(self) -> Reading | None:
        return self.entity_description.reading_fn(self.coordinator.data, self._quantity)

    @property
    def native_value(self) -> float | None:
        reading = self._reading
        description = self.entity_description
        if reading is None:
            return None
        if description.comparison:
            return reading.change_percent(description.comparison)
        if reading.value is None or not description.per_day:
            return reading.value
        days = self.coordinator.data.quantities[self._quantity].week_days
        return reading.value / days if days else None

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self.entity_description.native_unit_of_measurement:
            return self.entity_description.native_unit_of_measurement
        reading = self._reading
        return reading and unit(reading.unit)

    @property
    def device_class(self) -> SensorDeviceClass | None:
        reading = self._reading
        if reading is None or not self.entity_description.classified:
            return None
        return device_class(self._quantity, unit(reading.unit))

    @property
    def extra_state_attributes(self) -> Mapping[str, Any] | None:
        reading = self._reading
        attributes = dict(self.entity_description.attributes)
        if reading and not (self.entity_description.comparison or self.entity_description.per_day):
            attributes |= {
                name.replace("-", "_"): cmp.value for name, cmp in reading.comparisons.items()
            }
        return attributes or None
