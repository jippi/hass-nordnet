"""Nordnet portfolio integration with in-memory QR sessions."""
from homeassistant.exceptions import ConfigEntryAuthFailed

from .const import DOMAIN, PLATFORMS
from .coordinator import Coordinator


async def async_setup_entry(hass, entry):
    client = hass.data.setdefault(DOMAIN, {}).setdefault("handoffs", {}).pop(entry.data["market"], None)
    if client is None:
        raise ConfigEntryAuthFailed("Approve a Nordnet QR login after a restart")
    coordinator = Coordinator(hass, entry, client)
    try:
        await coordinator.async_config_entry_first_refresh()
        entry.runtime_data = coordinator
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        coordinator.async_start_keepalive()
    except BaseException:
        await coordinator.async_stop_keepalive()
        client.clear()
        await client.http.close()
        raise
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        coordinator = entry.runtime_data
        await coordinator.async_stop_keepalive()
        coordinator.client.clear()
        await coordinator.client.http.close()
        return True
    return False


async def async_migrate_entry(hass, entry):
    if entry.version < 5:
        hass.config_entries.async_update_entry(entry, data={"market": "dk", "accounts": []},
                                                options={}, version=5, unique_id="nordnet_dk")
    return entry.version == 5
