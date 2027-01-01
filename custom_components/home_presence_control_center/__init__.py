"""Home Presence Control Center."""
DOMAIN = "home_presence_control_center"


def internal_entities(hass, entry_id):
    """Identify HPCC outputs by registry ownership, including renamed entities."""
    from homeassistant.helpers import entity_registry as er
    return {entry.entity_id for entry in er.async_entries_for_config_entry(er.async_get(hass), entry_id)}


async def async_setup_entry(hass, entry):
    """Load the monitor and opt-in profile controller."""
    await hass.config_entries.async_forward_entry_setups(entry, ["sensor", "select"])
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


async def _reload(hass, entry):
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass, entry):
    return await hass.config_entries.async_unload_platforms(entry, ["sensor", "select"])
