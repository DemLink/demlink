"""Unit tests for blood-type compatibility policies (OQ-06)."""

import pytest

from app.domain.enums import BloodType
from app.domain.errors import ConfigError
from app.services.compatibility import accepted_donor_types


def test_red_cell_compatible_default() -> None:
    assert accepted_donor_types(BloodType.O_NEG) == ["O-"]
    assert set(accepted_donor_types("A-")) == {"O-", "A-"}
    assert set(accepted_donor_types("O+")) == {"O-", "O+"}
    assert len(accepted_donor_types("AB+")) == 8


def test_exact_policy() -> None:
    assert accepted_donor_types("A-", policy="exact") == ["A-"]
    assert accepted_donor_types("AB+", policy="exact") == ["AB+"]


def test_rejects_unknown_blood_type_and_policy() -> None:
    with pytest.raises(ConfigError):
        accepted_donor_types("unknown")
    with pytest.raises(ConfigError):
        accepted_donor_types("O-", policy="invalid_policy")
