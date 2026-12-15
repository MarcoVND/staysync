from backend.domain.ports import Clock, SessionRepository


class RevokeAllSessions:
    """Closes every open session of one user, hotel user or StaySync team member.

    Build it with the repository of the kind of user. HU-02, HU-04, HU-05, HU-37 and HU-44 call it
    when a password changes, a role changes or an account is deactivated. For hotel users the
    request's hotel context must already be active.
    """

    def __init__(self, sessions: SessionRepository, clock: Clock) -> None:
        self._sessions = sessions
        self._clock = clock

    async def execute(self, owner_id: int) -> int:
        """Returns how many sessions were open."""
        return await self._sessions.revoke_all_for_owner(owner_id, self._clock.now())
