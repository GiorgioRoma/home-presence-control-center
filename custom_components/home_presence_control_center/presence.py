"""Pure, local presence inference. No device control or network I/O."""
from dataclasses import dataclass
from enum import StrEnum
from math import isfinite
from typing import Iterable, Mapping


class Presence(StrEnum):
    PRESENT = "present"
    AWAY = "away"
    UNCERTAIN = "uncertain"


@dataclass(frozen=True)
class Source:
    entity_id: str
    present: tuple[str, ...] = ("home",)
    away: tuple[str, ...] = ("not_home",)
    max_age: float | None = None  # seconds; disabled unless source reports regularly


@dataclass(frozen=True)
class Reading:
    state: str
    age: float = 0


def classify(source: Source, reading: Reading | None) -> Presence:
    """Never infer absence from unavailable, unrecognized or stale input."""
    if reading is None or reading.state in ("unknown", "unavailable", ""):
        return Presence.UNCERTAIN
    if not isfinite(reading.age) or reading.age < 0:
        return Presence.UNCERTAIN
    if source.max_age is not None and reading.age > source.max_age:
        return Presence.UNCERTAIN
    if reading.state in source.present and reading.state not in source.away:
        return Presence.PRESENT
    if reading.state in source.away and reading.state not in source.present:
        return Presence.AWAY
    return Presence.UNCERTAIN


def resolve_person(values: Iterable[Presence], rule: str = "any") -> Presence:
    """Any: positive wins. All: require agreement. Priority: positive evidence wins; only the first source can confirm absence."""
    values = tuple(values)
    if not values:
        return Presence.UNCERTAIN
    if rule == "priority":
        if Presence.PRESENT in values:
            return Presence.PRESENT
        return Presence.AWAY if values[0] == Presence.AWAY else Presence.UNCERTAIN
    if rule == "all":
        return values[0] if all(v == values[0] for v in values) else Presence.UNCERTAIN
    if rule != "any":
        raise ValueError("Invalid presence rule")
    if Presence.PRESENT in values:
        return Presence.PRESENT
    if all(v == Presence.AWAY for v in values):
        return Presence.AWAY
    return Presence.UNCERTAIN


def household(people: Iterable[Presence], occupancy: Iterable[Presence] = ()) -> Presence:
    """Occupancy is positive evidence only; clear sensors are not proof of absence."""
    people, occupancy = tuple(people), tuple(occupancy)
    if Presence.PRESENT in people or Presence.PRESENT in occupancy:
        return Presence.PRESENT
    if people and all(v == Presence.AWAY for v in people) and all(
        v != Presence.UNCERTAIN for v in occupancy
    ):
        return Presence.AWAY
    return Presence.UNCERTAIN


@dataclass(frozen=True)
class Decision:
    presence: Presence
    profile: str
    reason: str


def recommend(presence: Presence, alarm: str | None = None) -> Decision:
    """Alarm is context, never a substitute for tracking every resident."""
    if alarm in ("arming", "disarming", "pending", "triggered", "unknown", "unavailable", ""):
        return Decision(presence, "hold", "alarm_unconfirmed")
    if alarm == "armed_night":
        return Decision(presence, "night" if presence == Presence.PRESENT else "hold", "night_alarm")
    if alarm in ("armed_home", "armed_custom_bypass"):
        return Decision(presence, "home" if presence == Presence.PRESENT else "hold", "home_alarm")
    if alarm == "armed_away" and presence != Presence.AWAY:
        return Decision(presence, "hold", "away_alarm_conflict")
    if alarm not in (None, "disarmed", "armed_away"):
        return Decision(presence, "hold", "alarm_unrecognized")
    if presence == Presence.UNCERTAIN:
        return Decision(presence, "hold", "presence_uncertain")
    return Decision(presence, "home" if presence == Presence.PRESENT else "away", "presence_confirmed")


class DepartureDelay:
    """Require continuous verified absence; unknown resets the departure timer."""
    def __init__(self, seconds: float):
        if not isfinite(seconds) or seconds < 0:
            raise ValueError("Invalid delay")
        self.seconds = seconds
        self.since: float | None = None

    def remaining(self, now: float) -> float | None:
        return None if self.since is None else max(0, self.seconds - (now - self.since))

    def update(self, candidate: Presence, now: float) -> Presence:
        if candidate != Presence.AWAY:
            self.since = None
            return candidate
        if self.since is None or now < self.since:
            self.since = now
        return Presence.AWAY if now - self.since >= self.seconds else Presence.UNCERTAIN


def evaluate_details(people: Iterable[Mapping], readings: Mapping[str, Reading]):
    """Return resident classifications and local per-source diagnostics.

    Sources with no away mapping are positive-only: they can confirm presence
    but cannot participate in the absence quorum.
    """
    result = {}
    details = {}
    for person in people:
        sources = [Source(**source) for source in person["sources"]]
        values = [(s, classify(s, readings.get(s.entity_id))) for s in sources]
        positive_only = [v for s, v in values if not s.away]
        eligible = [v for s, v in values if s.away]
        result[person["name"]] = (
            Presence.PRESENT if Presence.PRESENT in positive_only
            else resolve_person(eligible, person.get("rule", "any"))
        )
        details[person["name"]] = {
            s.entity_id: {"classification": v.value, "positive_only": not bool(s.away)}
            for s, v in values
        }
    return result, details


def evaluate_people(people: Iterable[Mapping], readings: Mapping[str, Reading]) -> dict[str, Presence]:
    return evaluate_details(people, readings)[0]
