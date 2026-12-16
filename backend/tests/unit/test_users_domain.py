import pytest

from backend.application.users.account_setup_invitation import AccountSetupPolicy
from backend.domain.pagination import PageRequest
from backend.domain.users import ROLE_DISPLAY_NAMES, User, UserRole, is_valid_email


@pytest.mark.parametrize("email", ["a@b.mx", "luis.perez+x@hotel.com.mx"])
def test_valid_emails(email: str):
    assert is_valid_email(email)


@pytest.mark.parametrize(
    "email", ["", "sin-arroba", "a@b", "a b@c.mx", "a@b.mx,c@d.mx", "x" * 160 + "@a.mx"]
)
def test_invalid_emails(email: str):
    assert not is_valid_email(email)


def test_every_role_has_a_display_name():
    assert set(ROLE_DISPLAY_NAMES) == set(UserRole)


def test_a_user_without_password_is_pending_activation():
    user = User(1, 1, "Ana", "ana@hotel.mx", None, UserRole.MANAGER, None, True)

    assert user.pending_activation
    assert not User(
        1, 1, "Ana", "ana@hotel.mx", "hash", UserRole.MANAGER, None, True
    ).pending_activation


def test_page_offset_starts_at_the_first_row():
    assert PageRequest(1, 20).offset == 0
    assert PageRequest(3, 20).offset == 40


def test_the_setup_link_points_to_the_activation_page_without_a_double_slash():
    from datetime import timedelta

    policy = AccountSetupPolicy("https://app.staysync.mx/", timedelta(hours=72))

    assert policy.link_for("abc") == "https://app.staysync.mx/activar-cuenta?token=abc"
    assert policy.lifetime_hours == 72
