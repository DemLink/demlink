"""Unit tests for blood-type compatibility policies (OQ-06)."""

import pytest

from app.domain.enums import BloodType
from app.domain.errors import ConfigError
from app.services.compatibility import accepted_donor_types


@pytest.mark.parametrize("blood_type", [b for b in BloodType if b != BloodType.UNKNOWN])
def test_default_policy_is_exact_match(blood_type: BloodType) -> None:
    """OQ-06: only the requested type is approved."""
    assert accepted_donor_types(blood_type) == [blood_type.value]
    assert accepted_donor_types(blood_type.value, policy="exact") == [blood_type.value]


def test_red_cell_policy_is_not_available_without_approval() -> None:
    with pytest.raises(NotImplementedError, match="OQ-06"):
        accepted_donor_types("A-", policy="red_cell_compatible")


def test_rejects_unknown_blood_type_and_policy() -> None:
    with pytest.raises(ConfigError):
        accepted_donor_types("unknown")
    with pytest.raises(ConfigError):
        accepted_donor_types("O-", policy="invalid_policy")
