from datetime import UTC, datetime, timedelta

import pyotp
import pytest
from cryptography.fernet import Fernet, InvalidToken

from backend.infrastructure.config import MissingSettingError, Settings
from backend.infrastructure.security import FernetSecretCipher, PyotpTotpService

VALID_KEY = "c3RheXN5bmMtdGVzdC1vbmx5LXRvdHAta2V5LTAwMDE="
NOW = datetime(2026, 1, 1, 8, 0, 10, tzinfo=UTC)


@pytest.mark.parametrize(
    ("offset", "accepted"), [(-60, False), (-30, True), (0, True), (30, True), (60, False)]
)
def test_a_code_is_accepted_one_interval_before_and_after(offset, accepted):
    service = PyotpTotpService()
    secret = service.generate_secret()
    code = pyotp.TOTP(secret).at(NOW + timedelta(seconds=offset))

    timecode = service.matching_timecode(secret, code, NOW)

    expected = int((NOW + timedelta(seconds=offset)).timestamp()) // 30
    assert timecode == (expected if accepted else None)


@pytest.mark.parametrize("code", ["", "12345", "abcdef", "ñ", "1234567"])
def test_garbage_is_not_a_code(code):
    service = PyotpTotpService()

    assert service.matching_timecode(service.generate_secret(), code, NOW) is None


def test_the_uri_names_the_account_and_the_issuer():
    uri = PyotpTotpService().provisioning_uri("JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP", "ana@staysync.mx")

    assert uri.startswith("otpauth://totp/StaySync%20Admin:ana%40staysync.mx?")
    assert "secret=JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP" in uri


def test_the_cipher_hides_the_secret_and_survives_a_key_rotation():
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    encrypted = FernetSecretCipher([old]).encrypt("JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP")

    assert "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP" not in encrypted
    assert len(FernetSecretCipher([old]).encrypt(pyotp.random_base32())) <= 255
    assert FernetSecretCipher([new, old]).decrypt(encrypted) == "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"
    with pytest.raises(InvalidToken):
        FernetSecretCipher([new]).decrypt(encrypted)


@pytest.mark.parametrize("value", [None, " , ", "not-a-key", f"{VALID_KEY},x"])
def test_the_encryption_key_is_checked(value):
    settings = Settings(database_url="postgresql+asyncpg://x", totp_encryption_key=value)

    with pytest.raises(MissingSettingError, match="TOTP_ENCRYPTION_KEY"):
        settings.require_totp_encryption_keys()
