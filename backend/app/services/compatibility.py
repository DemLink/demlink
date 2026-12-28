"""Which donor blood types may serve a request (OQ-06).

Only exact matching is approved. Allowing red-cell-compatible types is a
clinical decision for the blood bank, so that policy stays unavailable until
the bank approves it.
"""

from app.domain.enums import BloodType
from app.domain.errors import ConfigError

EXACT_POLICY = "exact"
RED_CELL_POLICY = "red_cell_compatible"


def accepted_donor_types(
    request_blood_type: str | BloodType, policy: str = EXACT_POLICY
) -> list[str]:
    """Return the donor blood types that may serve ``request_blood_type``."""
    try:
        blood_type = BloodType(request_blood_type)
    except ValueError:
        raise ConfigError(f"Unknown request blood type: {request_blood_type!r}") from None
    if blood_type == BloodType.UNKNOWN:
        raise ConfigError("A request cannot be made for blood type 'unknown'")

    if policy == EXACT_POLICY:
        return [blood_type.value]
    if policy == RED_CELL_POLICY:
        raise NotImplementedError("Red-cell-compatible matching needs blood bank approval (OQ-06)")
    raise ConfigError(f"Unknown compatibility policy: {policy!r}")
