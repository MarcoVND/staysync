from backend.application.auth import LoginAttemptLimiter
from backend.domain.enums import LoginScope
from backend.domain.errors import FieldValidationError
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import Clock, PlatformUserRepository, SecretCipher, TotpService

INVALID_CODE_MESSAGE = "El código no es válido o ya venció. Escribe el código actual de tu app."
MFA_ATTEMPTS_KEY_PREFIX = "mfa:"


class MfaCodeVerifier:
    """Checks 6-digit codes, limiting the guesses and refusing a code that was already used.

    The attempts are counted per member, whatever the IP: whoever knows the password must not get
    more guesses by changing address, nor by typing the password again.
    """

    def __init__(
        self,
        users: PlatformUserRepository,
        totp: TotpService,
        cipher: SecretCipher,
        limiter: LoginAttemptLimiter,
        clock: Clock,
    ) -> None:
        self._users = users
        self._totp = totp
        self._cipher = cipher
        self._limiter = limiter
        self._clock = clock

    async def reserve_attempt(self, user: PlatformUser) -> None:
        """Call it before `verify` or `timecode_of`. Raises TooManyLoginAttemptsError."""
        await self._limiter.reserve_attempt(LoginScope.PLATFORM, _attempts_key(user))

    async def forget_attempts(self, user: PlatformUser) -> None:
        await self._limiter.clear(LoginScope.PLATFORM, _attempts_key(user), None)

    async def verify(self, user: PlatformUser, code: str) -> None:
        """The code of a member whose second factor is on. Each code works only once."""
        timecode = self.timecode_of(user, code)
        if not await self._users.accept_timecode(user.id, timecode):
            raise FieldValidationError("code", INVALID_CODE_MESSAGE)

    def timecode_of(self, user: PlatformUser, code: str) -> int:
        """Interval of a right code for the stored secret, in use or still being set up."""
        timecode = None
        if user.encrypted_totp_secret is not None:
            secret = self._cipher.decrypt(user.encrypted_totp_secret)
            timecode = self._totp.matching_timecode(secret, code, self._clock.now())
        if timecode is None:
            raise FieldValidationError("code", INVALID_CODE_MESSAGE)
        return timecode


def _attempts_key(user: PlatformUser) -> str:
    return f"{MFA_ATTEMPTS_KEY_PREFIX}{user.id}"
