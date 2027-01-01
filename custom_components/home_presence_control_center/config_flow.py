"""Native UI for household configuration and individual source mappings."""
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import selector
from . import DOMAIN, internal_entities
from .execution import MODES, control_conflicts
from .profiles import DOMAINS as TARGET_DOMAINS, PROFILES, save_target, remove_target
from .config_model import DOMAINS, RULES, defaults, make_source, save_resident, save_source, remove_source


def _entity(domains, multiple=False, excluded=()):
    return selector.EntitySelector(selector.EntitySelectorConfig(
        domain=list(domains), multiple=multiple, exclude_entities=sorted(excluded)))


def _settings(data):
    schema = {vol.Required("departure_delay", default=data.get("departure_delay", 600)): selector.NumberSelector(
        selector.NumberSelectorConfig(min=0, max=3600, step=30, unit_of_measurement="s", mode="box"))}
    for key, domains, multiple in (
        ("alarm", ["alarm_control_panel"], False), ("occupancy", ["binary_sensor"], True),
    ):
        marker = vol.Optional(key, default=data[key]) if data.get(key) else vol.Optional(key)
        schema[marker] = _entity(domains, multiple)
    return vol.Schema(schema)


class HPCCConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None):
        await self.async_set_unique_id(DOMAIN)
        self._abort_if_unique_id_configured()
        if user_input is not None:
            return self.async_create_entry(title="Home Presence Control Center", data=user_input)
        return self.async_show_form(step_id="user", data_schema=_settings({}))

    @staticmethod
    def async_get_options_flow(config_entry):
        return HPCCOptionsFlow()


class HPCCOptionsFlow(config_entries.OptionsFlow):
    @property
    def current(self):
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def internal(self):
        return internal_entities(self.hass, self.config_entry.entry_id)

    @property
    def people(self):
        return self.current.get("people", [])

    def _save(self, people):
        return self.async_create_entry(title="", data={**self.current, "people": people, "control_mode": "monitor"})

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(step_id="init", menu_options=["resident", "manage", "settings", "profiles", "control"])

    async def async_step_settings(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="", data={**self.current, "alarm": None, "occupancy": [], **user_input, "control_mode": "monitor"})
        return self.async_show_form(step_id="settings", data_schema=_settings(self.current))

    async def async_step_resident(self, user_input=None):
        return self._resident_form("resident", None, user_input)

    async def async_step_edit_resident(self, user_input=None):
        return self._resident_form("edit_resident", self.person, user_input)

    def _resident_form(self, step, person, user_input):
        errors = {}
        if user_input is not None:
            try:
                return self._save(save_resident(self.people, user_input["name"], user_input["rule"],
                                                person["name"] if person else None))
            except ValueError as exc:
                errors["base"] = str(exc)
        values = user_input or person or {}
        schema = vol.Schema({
            vol.Required("name", default=values.get("name", "")): selector.TextSelector(),
            vol.Required("rule", default=values.get("rule", "any")): vol.In(RULES),
        })
        return self.async_show_form(step_id=step, data_schema=schema, errors=errors)

    async def async_step_manage(self, user_input=None):
        if not self.people:
            return self.async_abort(reason="no_residents")
        if user_input is not None:
            self.person = next(p for p in self.people if p["name"] == user_input["name"])
            return await self.async_step_resident_menu()
        return self.async_show_form(step_id="manage", data_schema=vol.Schema({
            vol.Required("name"): vol.In([p["name"] for p in self.people])}))

    async def async_step_resident_menu(self, user_input=None):
        options = ["edit_resident", "add_source", "remove_resident"]
        if self.person["sources"]:
            options[2:2] = ["edit_source", "remove_source", "prioritize_source"]
        return self.async_show_menu(step_id="resident_menu", menu_options=options,
                                    description_placeholders={"name": self.person["name"]})

    async def async_step_remove_resident(self, user_input=None):
        if user_input is not None:
            return self._save([p for p in self.people if p["name"] != self.person["name"]])
        return self.async_show_form(step_id="remove_resident", data_schema=vol.Schema({}),
                                    description_placeholders={"name": self.person["name"]})

    async def async_step_add_source(self, user_input=None):
        errors = {}
        if user_input is not None:
            self.source_entity = user_input["entity_id"]
            if self.source_entity in self.internal:
                errors["base"] = "invalid_source"
            elif not any(s["entity_id"] == self.source_entity for s in self.person["sources"]):
                self.original_source = None
                return await self.async_step_mapping()
            else:
                errors["base"] = "duplicate_source"
        return self.async_show_form(step_id="add_source", data_schema=vol.Schema({
            vol.Required("entity_id"): _entity(DOMAINS, excluded=self.internal)}), errors=errors)

    def _source_selector(self, step):
        return self.async_show_form(step_id=step, data_schema=vol.Schema({
            vol.Required("entity_id"): vol.In([s["entity_id"] for s in self.person["sources"]])}))

    async def async_step_edit_source(self, user_input=None):
        if user_input is None:
            return self._source_selector("edit_source")
        self.source_entity = user_input["entity_id"]
        self.original_source = next(s for s in self.person["sources"] if s["entity_id"] == self.source_entity)
        return await self.async_step_mapping()

    async def async_step_mapping(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                if self.source_entity in self.internal:
                    raise ValueError("invalid_source")
                source = make_source(self.source_entity, user_input["present_states"],
                                     user_input.get("away_states", ""), user_input["max_age"])
                return self._save(save_source(self.people, self.person["name"], source,
                                              self.source_entity if self.original_source else None))
            except ValueError as exc:
                errors["base"] = str(exc)
        positive, negative = defaults(self.source_entity)
        if self.original_source:
            positive = ",".join(self.original_source["present"])
            negative = ",".join(self.original_source["away"])
        values = user_input or {"present_states": positive, "away_states": negative,
                                "max_age": (self.original_source or {}).get("max_age") or 0}
        schema = vol.Schema({
            vol.Required("present_states", default=values["present_states"]): selector.TextSelector(),
            vol.Optional("away_states", default=values.get("away_states", "")): selector.TextSelector(),
            vol.Required("max_age", default=values["max_age"]): selector.NumberSelector(
                selector.NumberSelectorConfig(min=0, max=86400, step=60, mode="box")),
        })
        return self.async_show_form(step_id="mapping", data_schema=schema, errors=errors,
                                    description_placeholders={"entity": self.source_entity})

    async def async_step_remove_source(self, user_input=None):
        if user_input is None:
            return self._source_selector("remove_source")
        return self._save(remove_source(self.people, self.person["name"], user_input["entity_id"]))

    async def async_step_prioritize_source(self, user_input=None):
        if user_input is None:
            return self._source_selector("prioritize_source")
        entity = user_input["entity_id"]
        source = next(s for s in self.person["sources"] if s["entity_id"] == entity)
        return self._save(save_source(self.people, self.person["name"], source, entity, first=True))


    async def async_step_profiles(self, user_input=None):
        options = ["add_target"]
        if self.current.get("targets"):
            options += ["edit_target", "remove_target"]
        return self.async_show_menu(step_id="profiles", menu_options=options)

    async def async_step_add_target(self, user_input=None):
        errors = {}
        if user_input is not None:
            self.target_entity = user_input["entity_id"]
            if self.target_entity not in self.internal:
                return await self.async_step_target_values()
            errors["base"] = "invalid_target"
        return self.async_show_form(step_id="add_target", data_schema=vol.Schema({
            vol.Required("entity_id"): _entity(TARGET_DOMAINS, excluded=self.internal)}), errors=errors)

    def _target_selector(self, step):
        return self.async_show_form(step_id=step, data_schema=vol.Schema({
            vol.Required("entity_id"): vol.In([t["entity_id"] for t in self.current.get("targets", [])])}))

    async def async_step_edit_target(self, user_input=None):
        if user_input is None:
            return self._target_selector("edit_target")
        self.target_entity = user_input["entity_id"]
        return await self.async_step_target_values()

    async def async_step_remove_target(self, user_input=None):
        if user_input is None:
            return self._target_selector("remove_target")
        return self.async_create_entry(title="", data={**self.current, "control_mode": "monitor", "targets": remove_target(
            self.current.get("targets", []), user_input["entity_id"])})

    async def async_step_target_values(self, user_input=None):
        errors = {}
        targets = self.current.get("targets", [])
        state = self.hass.states.get(self.target_entity)
        options = (["on", "off"] if self.target_entity.startswith(("switch.", "input_boolean."))
                   else list(state.attributes.get("options", [])) if state else [])
        if user_input is not None:
            values = {k: v for k, v in user_input.items() if k in PROFILES and v}
            if self.target_entity in self.internal:
                errors["base"] = "invalid_target"
            elif user_input.get("capture_home") and user_input.get("restore_home"):
                errors["base"] = "invalid_restore"
            elif user_input.get("capture_home"):
                if state is None or state.state not in options:
                    errors["base"] = "invalid_value"
                else:
                    values["home"] = state.state
            if not errors:
                try:
                    if any(v not in options for v in values.values()):
                        raise ValueError("invalid_value")
                    return self.async_create_entry(title="", data={**self.current, "targets": save_target(
                        targets, self.target_entity, values, user_input.get("restore_home", False)), "control_mode": "monitor"})
                except ValueError as exc:
                    errors["base"] = str(exc)
        old_target = next((t for t in targets if t["entity_id"] == self.target_entity), {})
        previous = old_target.get("values", {})
        schema = {vol.Required(k, default=(user_input or previous).get(k, "")): vol.In(["", *options]) for k in PROFILES}
        schema[vol.Required("capture_home", default=False)] = selector.BooleanSelector()
        schema[vol.Required("restore_home", default=(user_input or old_target).get("restore_home", False))] = selector.BooleanSelector()
        return self.async_show_form(step_id="target_values", data_schema=vol.Schema(schema), errors=errors,
                                    description_placeholders={"entity": self.target_entity, "state": state.state if state else "unavailable"})

    async def async_step_control(self, user_input=None):
        errors = {}
        if user_input is not None:
            mode = user_input["control_mode"]
            if mode != "monitor" and not user_input["confirm_execution"]:
                errors["base"] = "confirm_execution"
            elif mode != "monitor" and control_conflicts(self.current, self.internal):
                errors["base"] = "control_conflict"
            else:
                return self.async_create_entry(title="", data={
                    **self.current, "control_mode": mode, "manual_profile": user_input["manual_profile"],
                })
        # Confirmation is never preselected, even if execution was already enabled.
        values = user_input or self.current
        return self.async_show_form(step_id="control", data_schema=vol.Schema({
            vol.Required("control_mode", default=values.get("control_mode", "monitor")): vol.In(MODES),
            vol.Required("manual_profile", default=values.get("manual_profile", "hold")): vol.In(("hold", *PROFILES)),
            vol.Required("confirm_execution", default=False): selector.BooleanSelector(),
        }), errors=errors)
