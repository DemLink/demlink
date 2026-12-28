"""Cognito ID tokens, signed with a key made for the test. No AWS needed."""

import time
from types import SimpleNamespace

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from app.adapters.aws.cognito_auth import CognitoAuthenticator
from app.domain.errors import Unauthenticated

ISSUER = "https://cognito-idp.eu-west-1.amazonaws.com/eu-west-1_test"
CLIENT_ID = "dashboard-client"


def new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


KEY = new_key()


class KeySet:
    """Stands in for the public keys that Cognito publishes."""

    def get_signing_key_from_jwt(self, token: str):
        jwt.get_unverified_header(token)  # raises for text that is no token
        return SimpleNamespace(key=KEY.public_key())


class UnreachableKeySet:
    def get_signing_key_from_jwt(self, token: str):
        raise jwt.PyJWKClientConnectionError("no network")


def make_token(key=KEY, **changes) -> str:
    claims = {
        "sub": "user-1",
        "cognito:username": "user-1",
        "cognito:groups": ["bank_staff"],
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "token_use": "id",
        "exp": int(time.time()) + 600,
        **changes,
    }
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm="RS256", headers={"kid": "k1"})


def sign_in(token: str, keys=None):
    auth = CognitoAuthenticator(ISSUER, CLIENT_ID, keys or KeySet())
    return auth.authenticate({"Authorization": f"Bearer {token}"})


def test_valid_token() -> None:
    user = sign_in(make_token())
    assert (user.user_id, user.groups) == ("user-1", ["bank_staff"])


def test_user_without_a_group_gets_no_role() -> None:
    assert sign_in(make_token(**{"cognito:groups": None})).groups == []


@pytest.mark.parametrize(
    "token",
    [
        make_token(exp=int(time.time()) - 10),
        make_token(exp=None),
        make_token(aud="another-app"),
        make_token(iss="https://example.com"),
        make_token(token_use="access"),
        make_token(key=new_key()),
        jwt.encode({"sub": "user-1"}, "shared-secret-" * 4, algorithm="HS256"),
        "not-a-token",
    ],
    ids="expired no_expiry audience issuer access_token other_key algorithm garbage".split(),
)
def test_other_tokens_are_refused(token) -> None:
    with pytest.raises(Unauthenticated):
        sign_in(token)


@pytest.mark.parametrize("headers", [{}, {"Authorization": "Basic abc"}, {"authorization": "x"}])
def test_missing_token(headers) -> None:
    with pytest.raises(Unauthenticated):
        CognitoAuthenticator(ISSUER, CLIENT_ID, KeySet()).authenticate(headers)


def test_unreachable_keys_mean_no_access() -> None:
    with pytest.raises(Unauthenticated):
        sign_in(make_token(), UnreachableKeySet())
