"""Pure policy for dashboard manual selection; never enables execution."""
from .profiles import PROFILES


def manual_options(data, options, profile):
    if {**data, **options}.get("control_mode") != "manual":
        raise ValueError("Manual control must first be explicitly enabled")
    if profile not in ("hold", *PROFILES):
        raise ValueError("Invalid profile")
    return {**options, "manual_profile": profile}
