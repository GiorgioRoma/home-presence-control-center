"""Generate a portable native Lovelace view without writing HA configuration."""
import re


def build_view(entity_id, language="it", manual_entity=None):
    if not re.fullmatch(r"sensor\.[a-z0-9_]+", entity_id):
        raise ValueError("Expected a sensor entity ID")
    if language not in ("it", "en"):
        raise ValueError("Unsupported language")
    if manual_entity is not None and not re.fullmatch(r"select\.[a-z0-9_]+", manual_entity):
        raise ValueError("Expected a select entity ID")
    it = language == "it"
    def label(a, b):
        return a if it else b
    def attribute(name):
        return "state_attr('" + entity_id + "', '" + name + "')"
    def markdown(title, body):
        return {"type": "markdown", "title": title, "content": body}
    def mapping(name, nested=False):
        start = "{% set data = " + attribute(name) + " or {} %}\n"
        if nested:
            body = "{% for resident, sources in data.items() %}\n**{{ resident | e }}**\n{% for source, info in sources.items() %}\n- `{{ source }}`: {{ info.classification }}{% if info.positive_only %} (positive-only){% endif %}\n{% endfor %}\n{% else %}—{% endfor %}"
        else:
            body = "{% for name, value in data.items() %}\n- {{ name | e }}: **{{ value }}**\n{% else %}—{% endfor %}"
        return start + body
    def sequence(name, preview=False):
        start = "{% set data = " + attribute(name) + " or [] %}\n"
        # Preview schema is defined by profiles.PlannedChange. Keep IDs and values readable on narrow displays.
        body = "{% for item in data %}\n- {{ item.entity_id | e }}: **{{ item.current | e }} → {{ item.desired | e }}**\n{% else %}—{% endfor %}" if preview else "{% for item in data %}\n- {{ item | e }}\n{% else %}—{% endfor %}"
        return start + body
    fields = [("mode", "Modalità", "Mode"), ("recommended_profile", "Profilo raccomandato", "Recommended profile"), ("selected_profile", "Profilo selezionato", "Selected profile"), ("execution_status", "Esecuzione", "Execution"), ("reason", "Motivo", "Reason")]
    view = {"title": "Home Presence Control Center", "path": "hpcc", "icon": "mdi:home-account", "cards": [
        {"type": "entities", "title": label("Stato e profili", "Status and profiles"), "show_header_toggle": False, "entities": [entity_id] + [{"type": "attribute", "entity": entity_id, "attribute": key, "name": label(a,b)} for key,a,b in fields]},
        markdown(label("Residenti", "Residents"), mapping("residents")),
        markdown(label("Fonti", "Sources"), mapping("sources", True)),
        markdown(label("Azioni previste", "Planned actions"), sequence("profile_preview", True)),
        markdown(label("Blocchi", "Blockers"), sequence("profile_blockers")),
        markdown(label("Ripristini pendenti", "Pending restorations"), sequence("pending_restorations")),
        markdown(label("Ultime azioni", "Last actions"), sequence("last_applied_entities")),
        markdown(label("Controllo", "Control"),
                 "{% set remaining = " + attribute("departure_remaining_seconds") + " %}\n" +
                 label("Attesa uscita: ", "Departure delay: ") +
                 "{% if remaining is none %}—{% else %}{{ remaining }} s{% endif %}\n\n" +
                 (label("Il selettore funziona solo in modalità manuale e può eseguire azioni reali. ", "The selector works only in manual mode and may execute real actions. ") if manual_entity else "") +
                 label("Modifica modalità e profilo da Impostazioni → Dispositivi e servizi → Home Presence Control Center → Configura → Modalità di controllo. Il salvataggio può eseguire azioni reali.", "Change mode and profile in Settings → Devices & services → Home Presence Control Center → Configure → Control mode. Saving can execute real actions.")),
    ]}
    if manual_entity is not None:
        view["cards"].insert(1, {"type": "entities", "title": label("Profilo manuale", "Manual profile"), "show_header_toggle": False, "entities": [manual_entity]})
    return view
