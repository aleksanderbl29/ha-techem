"""Techem Energy Monitor integration."""

from __future__ import annotations

import logging

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant

from .const import CONF_COUNTRY, CONF_OBJECT_ID, CONF_STORE_PASSWORD
from .coordinator import TechemConfigEntry, TechemCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: TechemConfigEntry) -> bool:
    """Set up Techem from a config entry."""
    coordinator = TechemCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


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
