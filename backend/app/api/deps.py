"""Shared pieces of the API: wiring, the signed-in user, and role checks."""

import logging
from collections.abc import Callable
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request

from app.config import load_settings
from app.container import build_deps
from app.deps import Deps
from app.domain.errors import Forbidden
from app.domain.models import StaffUser

BANK_STAFF = "bank_staff"
HOSPITAL_STAFF = "hospital_staff"


@lru_cache(maxsize=1)
def get_deps() -> Deps:
    """Built once per process. Tests replace it with an override."""
    settings = load_settings()
    logging.getLogger().setLevel(settings.log_level)
    return build_deps(settings)


DepsParam = Annotated[Deps, Depends(get_deps)]


def current_user(request: Request, deps: DepsParam) -> StaffUser:
    """Raises ``Unauthenticated`` without a valid sign-in."""
    return deps.authenticator.authenticate(request.headers)


def require_groups(*groups: str) -> Callable[[StaffUser], StaffUser]:
    """Dependency that lets only members of ``groups`` in."""

    def check(user: Annotated[StaffUser, Depends(current_user)]) -> StaffUser:
        if not set(groups) & set(user.groups):
            raise Forbidden("Your role does not allow this action")
        return user

    return check


AnyStaff = Annotated[StaffUser, Depends(require_groups(BANK_STAFF, HOSPITAL_STAFF))]
BankStaff = Annotated[StaffUser, Depends(require_groups(BANK_STAFF))]
