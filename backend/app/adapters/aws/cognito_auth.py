"""Staff sign-in with Amazon Cognito (docs/08-security-safety.md section 3)."""

import logging
from collections.abc import Mapping

import jwt

from app.config import Settings
from app.domain.errors import ConfigError, Unauthenticated
from app.domain.models import StaffUser

logger = logging.getLogger(__name__)


class CognitoAuthenticator:
    """Checks the ID token that the dashboard sends as ``Authorization: Bearer``."""

    def __init__(self, issuer: str, client_id: str, keys: object | None = None) -> None:
        self._issuer = issuer
        self._client_id = client_id
        self._keys = keys or jwt.PyJWKClient(f"{issuer}/.well-known/jwks.json", timeout=5)

    @classmethod
    def from_settings(cls, settings: Settings) -> "CognitoAuthenticator":
        if not (settings.user_pool_id and settings.user_pool_client_id and settings.aws_region):
            raise ConfigError(
                "AUTH_MODE=cognito needs USER_POOL_ID, USER_POOL_CLIENT_ID and AWS_REGION"
            )
        host = f"https://cognito-idp.{settings.aws_region}.amazonaws.com"
        return cls(f"{host}/{settings.user_pool_id}", settings.user_pool_client_id)

    def authenticate(self, headers: Mapping[str, str]) -> StaffUser:
        values = {name.lower(): value for name, value in headers.items()}
        scheme, _, token = values.get("authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            raise Unauthenticated("Sign in first")
        claims = self._verify(token.strip())
        return StaffUser(
            user_id=claims.get("cognito:username") or claims["sub"],
            groups=claims.get("cognito:groups", []),
        )

    def _verify(self, token: str) -> dict:
        try:
            claims = jwt.decode(
                token,
                self._keys.get_signing_key_from_jwt(token).key,
                algorithms=["RS256"],
                audience=self._client_id,
                issuer=self._issuer,
                options={"require": ["exp", "iss", "aud", "sub"]},
            )
        except jwt.PyJWTError as exc:
            # Includes the case that the public keys cannot be loaded.
            logger.warning("Token refused: %s", type(exc).__name__)
            raise Unauthenticated("Your sign-in is not valid. Sign in again") from None
        if claims.get("token_use") != "id":
            raise Unauthenticated("Send the ID token, not the access token")
        return claims
