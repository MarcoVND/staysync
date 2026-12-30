from datetime import datetime

import pyotp

from backend.domain.ports import TotpService

ISSUER_NAME = "StaySync Admin"
# One 30 s interval before and after: tolerates a phone whose clock is slightly off.
TOLERATED_INTERVALS = 1


class PyotpTotpService(TotpService):
    def generate_secret(self) -> str:
        return pyotp.random_base32()

    def provisioning_uri(self, secret: str, account_name: str) -> str:
        return pyotp.TOTP(secret).provisioning_uri(name=account_name, issuer_name=ISSUER_NAME)

    def matching_timecode(self, secret: str, code: str, at: datetime) -> int | None:
        try:
            return pyotp.TOTP(secret).verify_and_get_timecode(
                code, for_time=at, valid_window=TOLERATED_INTERVALS
            )
        except pyotp.OTPVerificationError:
            return None
