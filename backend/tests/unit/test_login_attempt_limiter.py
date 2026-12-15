from datetime import timedelta

import pytest

from backend.application.auth import LoginCommand
from backend.domain.enums import LoginScope
from backend.domain.errors import InvalidCredentialsError, TooManyLoginAttemptsError
from tests.unit.conftest import ATTEMPT_WINDOW, MAX_ATTEMPTS, PASSWORD

pytestmark = pytest.mark.usefixtures("manager")

IP = "203.0.113.7"


async def fail_login(login_user, email: str = "ana@hotel.mx", ip: str | None = IP) -> None:
    with pytest.raises(InvalidCredentialsError):
        await login_user.execute(LoginCommand(email, "incorrecta", ip_address=ip))


async def test_the_sixth_attempt_is_blocked_even_with_the_right_password(login_user):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user)

    with pytest.raises(TooManyLoginAttemptsError):
        await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=IP))


async def test_four_failures_do_not_block(login_user):
    for _ in range(MAX_ATTEMPTS - 1):
        await fail_login(login_user)

    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=IP))


async def test_the_wait_is_the_time_until_the_oldest_attempt_leaves_the_window(login_user, clock):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user)
        clock.advance(timedelta(minutes=1))  # first attempt at 0, now at +5 min

    with pytest.raises(TooManyLoginAttemptsError) as blocked:
        await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=IP))

    assert blocked.value.retry_after == timedelta(minutes=10)


async def test_the_wait_is_rounded_up_and_never_less_than_a_minute(login_user, clock):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user)
    clock.advance(ATTEMPT_WINDOW - timedelta(seconds=10))

    with pytest.raises(TooManyLoginAttemptsError) as blocked:
        await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=IP))

    assert blocked.value.retry_after == timedelta(minutes=1)


async def test_the_block_ends_when_the_attempts_leave_the_window(login_user, clock):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user)
    clock.advance(ATTEMPT_WINDOW)

    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=IP))


async def test_attempts_are_counted_per_email_and_per_ip(login_user):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user)

    await fail_login(login_user, ip="198.51.100.9")  # another IP is not blocked
    await fail_login(login_user, email="otra@hotel.mx")  # another email neither


async def test_email_case_does_not_evade_the_limit(login_user):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user, email="ANA@Hotel.MX")

    with pytest.raises(TooManyLoginAttemptsError):
        await login_user.execute(LoginCommand(" ana@hotel.mx", PASSWORD, ip_address=IP))


async def test_unknown_emails_are_limited_too(login_user):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user, email="nadie@hotel.mx")

    with pytest.raises(TooManyLoginAttemptsError):
        await login_user.execute(LoginCommand("nadie@hotel.mx", "x", ip_address=IP))


async def test_attempts_without_ip_are_limited_together(login_user):
    for _ in range(MAX_ATTEMPTS):
        await fail_login(login_user, ip=None)

    with pytest.raises(TooManyLoginAttemptsError):
        await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=None))


async def test_a_successful_login_forgets_the_failures(login_user, login_attempts):
    for _ in range(MAX_ATTEMPTS - 1):
        await fail_login(login_user)

    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=IP))

    assert login_attempts.attempts == []


async def test_a_success_does_not_clear_the_attempts_of_other_keys(login_user, login_attempts):
    await fail_login(login_user, ip="198.51.100.9")

    await login_user.execute(LoginCommand("ana@hotel.mx", PASSWORD, ip_address=IP))

    assert len(login_attempts.attempts) == 1


async def test_recording_a_failure_deletes_attempts_older_than_24_hours(
    login_user, login_attempts, clock
):
    await fail_login(login_user, email="viejo@hotel.mx")
    clock.advance(timedelta(hours=24, minutes=1))

    await fail_login(login_user)

    assert [attempt[1] for attempt in login_attempts.attempts] == ["ana@hotel.mx"]


async def test_hotel_and_platform_attempts_do_not_mix(limiter):
    for _ in range(MAX_ATTEMPTS):
        await limiter.record_failure(LoginScope.PLATFORM, "ana@hotel.mx", IP)

    await limiter.ensure_allowed(LoginScope.HOTEL, "ana@hotel.mx", IP)
    with pytest.raises(TooManyLoginAttemptsError):
        await limiter.ensure_allowed(LoginScope.PLATFORM, "ana@hotel.mx", IP)
