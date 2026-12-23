"""Authenticator port interface for staff API requests."""

from collections.abc import Mapping
from typing import Protocol

from app.domain.models import StaffUser


class Authenticator(Protocol):
    def authenticate(self, headers: Mapping[str, str]) -> StaffUser: ...
