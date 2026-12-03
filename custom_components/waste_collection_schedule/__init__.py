"""Waste Collection Schedule Component."""

from .const import DOMAIN
from .init_ui import (  # noqa: F401
    async_migrate_entry,
    async_setup_entry,
    async_unload_entry,
    async_update_listener,
)
from .init_yaml import CONFIG_SCHEMA, async_setup  # noqa: F401


async def async_remove_config_entry_device(hass, config_entry, device_entry) -> bool:
    """Allow removal of obsolete services only."""
    coordinator = hass.data.get(DOMAIN, {}).get(config_entry.entry_id)

    if coordinator is None:
        return False

    active_identifier = (
        DOMAIN,
        coordinator.shell.unique_id,
    )

    return (
        any(domain == DOMAIN for domain, _ in device_entry.identifiers)
        and active_identifier not in device_entry.identifiers
    )
