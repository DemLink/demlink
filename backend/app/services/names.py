"""Shortened donor names for staff screens (SEC-04)."""

from app.domain.models import Donor


def display_name(donor: Donor | None) -> str:
    """First name and one initial, for example ``Abebe K.``"""
    parts = (donor.full_name or "").split() if donor else []
    if not parts:
        return "Unknown donor"
    return parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0]}."
