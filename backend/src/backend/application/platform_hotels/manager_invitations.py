from dataclasses import dataclass

from backend.application.platform_hotels.get_hotel_detail import HotelDetailLoader
from backend.application.platform_hotels.manager_onboarding import (
    MANAGER_INVITED_ACTION,
    ManagerOnboarding,
)
from backend.application.shared.require_found import require_found
from backend.application.users.account_setup_invitation import AccountSetupInvitation
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import HotelStatus
from backend.domain.errors import ConflictError, ResourceNotFoundError, UserAlreadyActiveError
from backend.domain.hotels import HotelDetail, HotelRecord
from backend.domain.ports import (
    AuditLog,
    PlatformAuditLog,
    PlatformHotelRepository,
    TenantContext,
    UserRepository,
)
from backend.domain.users import UserRole

MANAGER_INVITATION_RESENT_ACTION = "manager_invitation_resent"
HOTEL_CANCELLED_MESSAGE = "Este hotel está cancelado: ya no se invitan gerentes"


@dataclass(frozen=True, slots=True)
class InviteManagerCommand:
    hotel_id: int
    full_name: str
    email: str
    platform_user_id: int
    ip_address: str | None = None


@dataclass(frozen=True, slots=True)
class ResendManagerInvitationCommand:
    hotel_id: int
    user_id: int
    platform_user_id: int
    ip_address: str | None = None


async def _open_hotel(hotels: PlatformHotelRepository, hotel_id: int) -> HotelRecord:
    """The hotel, if it still operates or may again: a cancelled hotel gets no new managers."""
    hotel = require_found("hotel", await hotels.get_by_id(hotel_id))
    if hotel.status is HotelStatus.CANCELLED:
        raise ConflictError("hotel_cancelled", HOTEL_CANCELLED_MESSAGE)
    return hotel


class InviteManager:
    """A super admin invites another manager to a hotel, e.g. when none is active (HU-41).

    Same email rules as HU-03 (422 on `full_name` or `email`, 409 `email_unavailable`). Logs
    `user_created` in the hotel's log and `manager_invited` in the platform log.
    """

    def __init__(
        self,
        hotels: PlatformHotelRepository,
        onboarding: ManagerOnboarding,
        platform_audit_log: PlatformAuditLog,
        loader: HotelDetailLoader,
    ) -> None:
        self._hotels = hotels
        self._onboarding = onboarding
        self._platform_audit_log = platform_audit_log
        self._loader = loader

    async def execute(self, command: InviteManagerCommand) -> HotelDetail:
        full_name, email = ManagerOnboarding.validated(command.full_name, command.email)
        hotel = await _open_hotel(self._hotels, command.hotel_id)
        actor = AuditActor.platform_member(command.platform_user_id)
        manager = await self._onboarding.invite(
            hotel.id,
            full_name,
            email,
            actor=actor,
            email_field="email",
            ip_address=command.ip_address,
        )
        await self._platform_audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action=MANAGER_INVITED_ACTION,
                entity_type="user",
                entity_id=manager.id,
                new_values={"full_name": manager.full_name, "email": manager.email},
                ip_address=command.ip_address,
            ),
            hotel_id=hotel.id,
        )
        return await self._loader.load(hotel)


class ResendManagerInvitation:
    """Support or a super admin sends a new setup link to a manager without a password (HU-41).

    The previous links stop working. A user who is not a manager of this hotel answers 404; one who
    already defined a password, 409 `user_already_active`. Logs `invitation_resent` in the hotel's
    log (author: the StaySync member) and `manager_invitation_resent` in the platform log.
    """

    def __init__(
        self,
        hotels: PlatformHotelRepository,
        tenant_context: TenantContext,
        users: UserRepository,
        invitation: AccountSetupInvitation,
        platform_audit_log: PlatformAuditLog,
        hotel_audit_log: AuditLog,
        loader: HotelDetailLoader,
    ) -> None:
        self._hotels = hotels
        self._tenant_context = tenant_context
        self._users = users
        self._invitation = invitation
        self._platform_audit_log = platform_audit_log
        self._hotel_audit_log = hotel_audit_log
        self._loader = loader

    async def execute(self, command: ResendManagerInvitationCommand) -> HotelDetail:
        hotel = await _open_hotel(self._hotels, command.hotel_id)
        await self._tenant_context.activate(hotel.id)
        user = await self._users.get_by_id(command.user_id)  # another hotel's user is hidden (RLS)
        if user is None or user.role is not UserRole.MANAGER:
            raise ResourceNotFoundError("user")
        if not user.pending_activation:
            raise UserAlreadyActiveError

        expires_at = await self._invitation.send(user)
        actor = AuditActor.platform_member(command.platform_user_id)
        await self._hotel_audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action="invitation_resent",
                entity_type="user",
                entity_id=user.id,
                new_values={"invitation_expires_at": expires_at},
                ip_address=command.ip_address,
            )
        )
        await self._platform_audit_log.record(
            AuditEntry.of_change(
                actor=actor,
                action=MANAGER_INVITATION_RESENT_ACTION,
                entity_type="user",
                entity_id=user.id,
                new_values={"email": user.email, "invitation_expires_at": expires_at},
                ip_address=command.ip_address,
            ),
            hotel_id=hotel.id,
        )
        return await self._loader.load(hotel)
