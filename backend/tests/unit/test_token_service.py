from datetime import timedelta

import jwt
import pytest

from backend.domain.errors import InvalidSessionError
from backend.domain.tokens import SUPPORT_TOKEN_MAX_LIFETIME, TokenType
from backend.infrastructure.security import JwtTokenService, TokenSecrets
from backend.infrastructure.security.jwt_token_service import AUDIENCES
from tests.conftest import (
    TEST_HOTEL_TOKEN_SECRET,
    TEST_PLATFORM_TOKEN_SECRET,
    TEST_SUPPORT_TOKEN_SECRET,
)
from tests.unit.fakes import FakeClock

HOTEL_ID = 7


def issue(service: JwtTokenService, clock: FakeClock, token_type: TokenType, **overrides):
    values = {
        "user_id": 3,
        "session_id": 11,
        "role": "manager",
        "hotel_id": HOTEL_ID if token_type.belongs_to_hotel else None,
        "issued_at": clock.now(),
        "lifetime": timedelta(minutes=15),
    }
    return service.issue(token_type, **{**values, **overrides})


@pytest.mark.parametrize("token_type", list(TokenType))
def test_every_type_round_trips_its_claims(token_service, clock, token_type):
    issued = issue(token_service, clock, token_type)

    claims = token_service.decode(issued.value, token_type)

    assert claims.token_type is token_type
    assert (claims.user_id, claims.session_id, claims.role) == (3, 11, "manager")
    assert claims.hotel_id == (HOTEL_ID if token_type.belongs_to_hotel else None)
    assert claims.issued_at == clock.now().replace(microsecond=0)
    assert claims.expires_at == issued.expires_at
    assert claims.token_id
    assert claims.read_only is (token_type is TokenType.SUPPORT_ACCESS)


@pytest.mark.parametrize("issued_as", list(TokenType))
@pytest.mark.parametrize("expected_as", list(TokenType))
def test_a_token_is_never_accepted_where_another_type_is_expected(
    token_service, clock, issued_as, expected_as
):
    token = issue(token_service, clock, issued_as).value

    if issued_as is expected_as:
        token_service.decode(token, expected_as)
    else:
        with pytest.raises(InvalidSessionError):
            token_service.decode(token, expected_as)


def test_every_type_has_its_own_audience():
    assert len(set(AUDIENCES.values())) == len(TokenType)
    assert AUDIENCES[TokenType.HOTEL_ACCESS] == "staysync-hotel"
    assert AUDIENCES[TokenType.HOTEL_REFRESH] == "staysync-hotel-refresh"
    assert AUDIENCES[TokenType.PLATFORM_ACCESS] == "staysync-platform"
    assert AUDIENCES[TokenType.PLATFORM_REFRESH] == "staysync-platform-refresh"
    assert AUDIENCES[TokenType.PLATFORM_MFA_CHALLENGE] == "staysync-platform-mfa"
    assert AUDIENCES[TokenType.PLATFORM_MFA_SETUP] == "staysync-platform-mfa-setup"
    assert AUDIENCES[TokenType.SUPPORT_ACCESS] == "staysync-support"


def test_a_token_signed_with_another_secret_is_rejected_even_with_the_right_audience(
    token_service, clock
):
    forged = jwt.encode(
        {
            "sub": "3",
            "sid": 11,
            "hid": HOTEL_ID,
            "role": "manager",
            "iat": int(clock.now().timestamp()),
            "exp": int((clock.now() + timedelta(minutes=5)).timestamp()),
            "jti": "x",
            "aud": AUDIENCES[TokenType.HOTEL_ACCESS],
        },
        TEST_PLATFORM_TOKEN_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(InvalidSessionError):
        token_service.decode(forged, TokenType.HOTEL_ACCESS)


def test_the_hotel_secret_cannot_forge_a_platform_token(token_service, clock):
    forged = jwt.encode(
        {
            "sub": "3",
            "sid": 11,
            "role": "super_admin",
            "iat": int(clock.now().timestamp()),
            "exp": int((clock.now() + timedelta(minutes=5)).timestamp()),
            "jti": "x",
            "aud": AUDIENCES[TokenType.PLATFORM_ACCESS],
        },
        TEST_HOTEL_TOKEN_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(InvalidSessionError):
        token_service.decode(forged, TokenType.PLATFORM_ACCESS)


def test_the_none_algorithm_is_rejected(token_service, clock):
    unsigned = jwt.encode(
        {
            "sub": "3",
            "sid": 11,
            "hid": HOTEL_ID,
            "role": "manager",
            "iat": int(clock.now().timestamp()),
            "exp": int((clock.now() + timedelta(minutes=5)).timestamp()),
            "jti": "x",
            "aud": AUDIENCES[TokenType.HOTEL_ACCESS],
        },
        None,
        algorithm="none",
    )

    with pytest.raises(InvalidSessionError):
        token_service.decode(unsigned, TokenType.HOTEL_ACCESS)


def test_a_tampered_token_is_rejected(token_service, clock):
    token = issue(token_service, clock, TokenType.HOTEL_ACCESS).value
    header, payload, signature = token.split(".")

    with pytest.raises(InvalidSessionError):
        token_service.decode(f"{header}.{payload}x.{signature}", TokenType.HOTEL_ACCESS)


@pytest.mark.parametrize("garbage", ["", "not-a-jwt", "a.b.c"])
def test_garbage_is_rejected(token_service, garbage):
    with pytest.raises(InvalidSessionError):
        token_service.decode(garbage, TokenType.HOTEL_ACCESS)


def test_a_token_expires_at_its_exp_according_to_the_clock(token_service, clock):
    token = issue(token_service, clock, TokenType.HOTEL_ACCESS).value
    clock.advance(timedelta(minutes=14, seconds=59))
    token_service.decode(token, TokenType.HOTEL_ACCESS)
    clock.advance(timedelta(seconds=1))

    with pytest.raises(InvalidSessionError):
        token_service.decode(token, TokenType.HOTEL_ACCESS)


def test_two_tokens_have_different_ids(token_service, clock):
    first = issue(token_service, clock, TokenType.HOTEL_ACCESS).value
    second = issue(token_service, clock, TokenType.HOTEL_ACCESS).value

    assert (
        token_service.decode(first, TokenType.HOTEL_ACCESS).token_id
        != token_service.decode(second, TokenType.HOTEL_ACCESS).token_id
    )


@pytest.mark.parametrize(
    ("token_type", "hotel_id"),
    [
        (TokenType.HOTEL_ACCESS, None),
        (TokenType.HOTEL_REFRESH, None),
        (TokenType.SUPPORT_ACCESS, None),
        (TokenType.PLATFORM_ACCESS, HOTEL_ID),
        (TokenType.PLATFORM_REFRESH, HOTEL_ID),
    ],
)
def test_the_hotel_claim_must_fit_the_type(token_service, clock, token_type, hotel_id):
    with pytest.raises(ValueError, match="hotel_id"):
        issue(token_service, clock, token_type, hotel_id=hotel_id)


def test_a_support_token_lasts_at_most_60_minutes(token_service, clock):
    issue(token_service, clock, TokenType.SUPPORT_ACCESS, lifetime=SUPPORT_TOKEN_MAX_LIFETIME)

    with pytest.raises(ValueError, match="60 minutes"):
        issue(
            token_service,
            clock,
            TokenType.SUPPORT_ACCESS,
            lifetime=SUPPORT_TOKEN_MAX_LIFETIME + timedelta(seconds=1),
        )


def test_a_token_must_have_a_positive_lifetime(token_service, clock):
    with pytest.raises(ValueError, match="expire"):
        issue(token_service, clock, TokenType.HOTEL_ACCESS, lifetime=timedelta(0))


def test_a_support_token_carries_the_read_only_claim(token_service, clock):
    token = issue(token_service, clock, TokenType.SUPPORT_ACCESS).value

    payload = jwt.decode(
        token,
        TEST_SUPPORT_TOKEN_SECRET,
        algorithms=["HS256"],
        audience="staysync-support",
        options={"verify_exp": False},
    )
    assert payload["ro"] is True
    assert payload["hid"] == HOTEL_ID


def test_a_token_missing_a_required_claim_is_rejected(clock):
    secrets = TokenSecrets(
        TEST_HOTEL_TOKEN_SECRET, TEST_PLATFORM_TOKEN_SECRET, TEST_SUPPORT_TOKEN_SECRET
    )
    service = JwtTokenService(secrets, clock)
    without_sid = jwt.encode(
        {
            "sub": "3",
            "hid": HOTEL_ID,
            "role": "manager",
            "iat": 1,
            "exp": int((clock.now() + timedelta(minutes=5)).timestamp()),
            "jti": "x",
            "aud": AUDIENCES[TokenType.HOTEL_ACCESS],
        },
        TEST_HOTEL_TOKEN_SECRET,
        algorithm="HS256",
    )

    with pytest.raises(InvalidSessionError):
        service.decode(without_sid, TokenType.HOTEL_ACCESS)
