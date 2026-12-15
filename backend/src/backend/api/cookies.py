from dataclasses import dataclass
from datetime import datetime

from fastapi import Response

from backend.domain.ports import Clock


@dataclass(frozen=True, slots=True)
class RefreshCookie:
    """The httpOnly cookie that carries a refresh token.

    Each kind of session has its own name and path, so the hotel session and the admin panel session
    never mix: the browser only sends each cookie to its own auth endpoints.
    """

    name: str
    path: str
    secure: bool

    def set(self, response: Response, token: str, expires_at: datetime, clock: Clock) -> None:
        response.set_cookie(
            key=self.name,
            value=token,
            max_age=max(0, int((expires_at - clock.now()).total_seconds())),
            path=self.path,
            secure=self.secure,
            httponly=True,
            samesite="strict",
        )

    def clear(self, response: Response) -> None:
        response.delete_cookie(
            key=self.name, path=self.path, secure=self.secure, httponly=True, samesite="strict"
        )


HOTEL_REFRESH_COOKIE_NAME = "staysync_refresh"
HOTEL_REFRESH_COOKIE_PATH = "/api/auth"
PLATFORM_REFRESH_COOKIE_NAME = "staysync_platform_refresh"
PLATFORM_REFRESH_COOKIE_PATH = "/api/plataforma/auth"


def hotel_refresh_cookie(secure: bool) -> RefreshCookie:
    return RefreshCookie(HOTEL_REFRESH_COOKIE_NAME, HOTEL_REFRESH_COOKIE_PATH, secure)


def platform_refresh_cookie(secure: bool) -> RefreshCookie:
    """For the admin panel endpoints (HU-34)."""
    return RefreshCookie(PLATFORM_REFRESH_COOKIE_NAME, PLATFORM_REFRESH_COOKIE_PATH, secure)
