"""Safe changes to a stored request (optimistic locking)."""

from collections.abc import Callable

from app.domain.errors import NotFound, VersionConflict
from app.domain.models import BloodRequest
from app.ports.repositories import Repositories


def load_request(repos: Repositories, request_id: str) -> BloodRequest:
    request = repos.requests.get(request_id)
    if request is None:
        raise NotFound(f"Request {request_id} does not exist")
    return request


def change_request(
    repos: Repositories,
    request_id: str,
    change: Callable[[BloodRequest], BloodRequest],
) -> BloodRequest:
    """Load, change and save a request.

    ``change`` may raise a domain error when the status does not allow it. If
    someone else saved in between, the step is repeated once on fresh data.
    """
    for last_try in (False, True):
        request = load_request(repos, request_id)
        changed = change(request)
        if changed == request:
            return request
        try:
            return repos.requests.update(changed, expected_version=request.version)
        except VersionConflict:
            if last_try:
                raise
    raise AssertionError("unreachable")
