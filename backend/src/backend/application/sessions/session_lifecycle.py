import secrets
from dataclasses import dataclass
from datetime import datetime

from backend.domain.errors import InvalidSessionError, RefreshTokenReusedError
from backend.domain.ports import Clock, SessionRepository, TokenHasher, TokenService
from backend.domain.sessions import NewSession, Session, SessionPolicy
from backend.domain.tokens import TokenClaims, TokenType


@dataclass(frozen=True, slots=True)
class SessionFamily:
    """The token types and time limits of one kind of session (hotel app or admin panel)."""

    access_type: TokenType
    refresh_type: TokenType
    policy: SessionPolicy


@dataclass(frozen=True, slots=True)
class IssuedTokens:
    access_token: str
    access_expires_in_seconds: int
    refresh_token: str
    refresh_expires_at: datetime


@dataclass(frozen=True, slots=True)
class OpenedSession:
    session: Session
    tokens: IssuedTokens


class SessionLifecycle:
    """Opens sessions and keeps them alive: token issuing, refresh rotation and reuse detection.

    Generic over the kind of session (hotel users or the StaySync team): it only depends on the
    session repository and the token types of its `SessionFamily`. The callers add what is specific:
    activating the hotel context and checking that the user and the hotel are still usable.
    """

    def __init__(
        self,
        sessions: SessionRepository,
        token_service: TokenService,
        token_hasher: TokenHasher,
        clock: Clock,
        family: SessionFamily,
    ) -> None:
        self._sessions = sessions
        self._token_service = token_service
        self._token_hasher = token_hasher
        self._clock = clock
        self._family = family

    @property
    def policy(self) -> SessionPolicy:
        return self._family.policy

    async def open(
        self,
        owner_id: int,
        role: str,
        hotel_id: int | None,
        user_agent: str | None,
        ip_address: str | None,
    ) -> OpenedSession:
        now = self._clock.now()
        # The refresh token names its session, so the session must exist first: it starts with the
        # hash of a random value nobody holds, replaced in the same transaction by the real one.
        placeholder_hash = self._token_hasher.hash(secrets.token_urlsafe(32))
        session = await self._sessions.add(
            NewSession(
                owner_id=owner_id,
                refresh_token_hash=placeholder_hash,
                created_at=now,
                expires_at=now + self._family.policy.max_lifetime,
                user_agent=user_agent,
                ip_address=ip_address,
            )
        )
        tokens = self._issue_tokens(session, role, hotel_id, now)
        stored = await self._sessions.rotate_refresh_token(
            session.id, placeholder_hash, self._token_hasher.hash(tokens.refresh_token), now
        )
        if (
            not stored
        ):  # pragma: no cover - the session was created a moment ago in this transaction
            raise InvalidSessionError
        return OpenedSession(session=session, tokens=tokens)

    # --- Access tokens (every request) ---

    def decode_access_token(self, token: str) -> TokenClaims:
        return self._token_service.decode(token, self._family.access_type)

    async def load_for_access(self, claims: TokenClaims) -> Session:
        """The open session of the token. The caller must have activated the hotel context first."""
        session = await self._sessions.get_by_id(claims.session_id)
        if (
            session is None
            or session.owner_id != claims.user_id
            or not session.is_active_at(self._clock.now(), self._family.policy.idle_timeout)
        ):
            raise InvalidSessionError
        return session

    async def record_activity(self, session: Session) -> None:
        await self._sessions.update_last_activity(session.id, self._clock.now())

    # --- Refresh tokens (rotation) ---

    def decode_refresh_token(self, token: str) -> TokenClaims:
        return self._token_service.decode(token, self._family.refresh_type)

    async def load_for_refresh(self, claims: TokenClaims, presented_token: str) -> Session:
        """The session a refresh token belongs to, if the token is its CURRENT one.

        An old token of a rotated session means it leaked (or was replayed): the whole session is
        revoked, so neither the thief nor the owner can continue, and the caller must commit that.
        """
        session = await self._sessions.get_by_id(claims.session_id)
        now = self._clock.now()
        if (
            session is None
            or session.owner_id != claims.user_id
            or not session.is_active_at(now, self._family.policy.idle_timeout)
        ):
            raise InvalidSessionError
        if not session.has_refresh_token_hash(self._token_hasher.hash(presented_token)):
            await self._sessions.revoke(session.id, now)
            raise RefreshTokenReusedError
        return session

    async def rotate(self, session: Session, role: str, hotel_id: int | None) -> IssuedTokens:
        """New access and refresh tokens; the previous refresh token stops being valid."""
        now = self._clock.now()
        tokens = self._issue_tokens(session, role, hotel_id, now)
        rotated = await self._sessions.rotate_refresh_token(
            session.id,
            session.refresh_token_hash,
            self._token_hasher.hash(tokens.refresh_token),
            now,
        )
        if not rotated:
            # Another request used the same refresh token first: treat it as a reuse.
            await self._sessions.revoke(session.id, now)
            raise RefreshTokenReusedError
        return tokens

    async def revoke(self, session: Session) -> None:
        await self._sessions.revoke(session.id, self._clock.now())

    def _issue_tokens(
        self, session: Session, role: str, hotel_id: int | None, now: datetime
    ) -> IssuedTokens:
        access_lifetime = self._family.policy.access_token_lifetime
        access = self._token_service.issue(
            self._family.access_type,
            user_id=session.owner_id,
            session_id=session.id,
            role=role,
            hotel_id=hotel_id,
            issued_at=now,
            lifetime=access_lifetime,
        )
        # The refresh token lives as long as the session itself; the idle limit is checked on the session.
        refresh = self._token_service.issue(
            self._family.refresh_type,
            user_id=session.owner_id,
            session_id=session.id,
            role=role,
            hotel_id=hotel_id,
            issued_at=now,
            lifetime=session.expires_at - now,
        )
        return IssuedTokens(
            access_token=access.value,
            access_expires_in_seconds=int(access_lifetime.total_seconds()),
            refresh_token=refresh.value,
            refresh_expires_at=refresh.expires_at,
        )
