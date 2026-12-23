"""Blood-type compatibility policy (OQ-06).

Supports both ``red_cell_compatible`` (approved default per OQ-06) and
``exact`` matching. Donors with blood type ``unknown`` are never accepted.
"""

from app.domain.enums import BloodType
from app.domain.errors import ConfigError

# Standard ABO/Rh red-cell donor compatibility per recipient blood type.
_RED_CELL_COMPATIBLE: dict[str, list[str]] = {
    BloodType.O_NEG.value: ["O-"],
    BloodType.O_POS.value: ["O-", "O+"],
    BloodType.A_NEG.value: ["O-", "A-"],
    BloodType.A_POS.value: ["O-", "O+", "A-", "A+"],
    BloodType.B_NEG.value: ["O-", "B-"],
    BloodType.B_POS.value: ["O-", "B+", "O+", "B-"],
    BloodType.AB_NEG.value: ["O-", "A-", "B-", "AB-"],
    BloodType.AB_POS.value: ["O-", "O+", "A-", "A+", "B-", "B+", "AB-", "AB+"],
}


def accepted_donor_types(
    request_blood_type: str | BloodType,
    policy: str = "red_cell_compatible",
) -> list[str]:
    """Return donor blood types eligible to serve ``request_blood_type``.

    Raises ``ConfigError`` for an unknown policy or invalid request blood type.
    """
    bt = request_blood_type.value if isinstance(request_blood_type, BloodType) else request_blood_type
    if bt not in _RED_CELL_COMPATIBLE:
        raise ConfigError(f"Unsupported request blood type for compatibility: {bt!r}")

    if policy == "red_cell_compatible":
        return list(_RED_CELL_COMPATIBLE[bt])
    if policy == "exact":
        return [bt]
    raise ConfigError(f"Unknown compatibility policy: {policy!r}")
