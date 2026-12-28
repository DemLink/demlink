"""Development sign-in: trusts the ``X-Dev-User`` header (ADR-021).

Never available outside ``STAGE=local``. ``Settings`` refuses that
combination, and the constructor checks it again.
"""

from collections.abc import Mapping

from app.domain.errors import ConfigError, Unauthenticated
from app.domain.models import StaffUser


class DevAuth:
    """Reads ``X-Dev-User: <user_id>:<group>[,<group>]``."""

    def __init__(self, stage: str) -> None:
        if stage != "local":
            raise ConfigError("DevAuth is only allowed when STAGE=local")

    def authenticate(self, headers: Mapping[str, str]) -> StaffUser:
        values = {name.lower(): value for name, value in headers.items()}
        user_id, separator, groups = values.get("x-dev-user", "").partition(":")
        names = [group.strip() for group in groups.split(",") if group.strip()]
        if not user_id.strip() or not separator or not names:
            raise Unauthenticated("Send the header X-Dev-User: <user_id>:<group>")
        return StaffUser(user_id=user_id.strip(), groups=names)
