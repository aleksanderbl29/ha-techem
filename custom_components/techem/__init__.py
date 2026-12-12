"""Techem Energy Monitor integration."""

from __future__ import annotations

import logging

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import CONF_COUNTRY, CONF_OBJECT_ID, CONF_STORE_PASSWORD
from .coordinator import TechemConfigEntry, TechemCoordinator
from .sensor import current_devices

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: TechemConfigEntry) -> bool:
    """Set up Techem from a config entry."""
    coordinator = TechemCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_empty_devices(hass, entry)
    return True


@callback
def _remove_empty_devices(hass: HomeAssistant, entry: TechemConfigEntry) -> None:
    """Remove devices left without entities, such as rooms that are gone."""
    devices = dr.async_get(hass)
    entities = er.async_get(hass)
    for device in dr.async_entries_for_config_entry(devices, entry.entry_id):
        if not er.async_entries_for_device(entities, device.id, include_disabled_entities=True):
            devices.async_update_device(device.id, remove_config_entry_id=entry.entry_id)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: TechemConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow removing a device unless Techem still reports readings for it."""
    current = {
        identifier
        for info in current_devices(entry.runtime_data)
        for identifier in info["identifiers"]
    }
    return not device.identifiers & current


async def async_unload_entry(hass: HomeAssistant, entry: TechemConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: TechemConfigEntry) -> bool:
    """Migrate entries created for the GraphQL API.

    Version 1 entries hold a GraphQL object ID instead of a tenancy. The
    object ID is kept so their sensors keep their unique IDs, and the
    coordinator resolves the tenancy on the next setup.
    """
    if entry.version > 2:
        return False
    if entry.version == 1:
        data = {
            key: entry.data[key]
            for key in (CONF_COUNTRY, CONF_EMAIL, CONF_PASSWORD, CONF_OBJECT_ID)
        }
        hass.config_entries.async_update_entry(
            entry, data={**data, CONF_STORE_PASSWORD: True}, version=2
        )
        _LOGGER.debug("Migrated Techem entry %s to version 2", entry.entry_id)
    return True
