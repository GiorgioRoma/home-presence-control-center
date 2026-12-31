"""Manual profile selector, available only after explicit control opt-in."""
from homeassistant.components.select import SelectEntity
from homeassistant.exceptions import HomeAssistantError
from .profiles import PROFILES



async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ManualProfile(entry)])


class ManualProfile(SelectEntity):
    _attr_name = "HPCC Manual Profile"
    _attr_should_poll = False
    _attr_options = ["hold", *PROFILES]

    def __init__(self, entry):
        self.entry = entry
        self._attr_unique_id = entry.entry_id + "_manual_profile"

    @property
    def available(self):
        return {**self.entry.data, **self.entry.options}.get("control_mode") == "manual"

    @property
    def current_option(self):
        value = {**self.entry.data, **self.entry.options}.get("manual_profile", "hold")
        return value if value in self.options else "hold"

    async def async_select_option(self, option):
        from .manual import manual_options
        try:
            options = manual_options(self.entry.data, self.entry.options, option)
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self.async_write_ha_state()
