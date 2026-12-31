from typing import Annotated

from fastapi import APIRouter, Depends, Response, status

from backend.api.access_control import require_authenticated_role
from backend.api.dependencies import (
    get_current_user,
    get_register_push_subscription,
    get_remove_push_subscription,
    get_user_agent,
)
from backend.api.schemas.push import (
    PushPublicKeyResponse,
    RegisterPushSubscriptionRequest,
    RemovePushSubscriptionRequest,
)
from backend.application.push import RegisterPushSubscription, RemovePushSubscription
from backend.domain.push import NewPushSubscription
from backend.domain.users import User
from backend.infrastructure.config import Settings, get_settings

# Every role gets notices (the cleaning staff their tasks, the managers the failures), so it needs no module.
router = APIRouter(
    prefix="/push", tags=["push"], dependencies=[Depends(require_authenticated_role())]
)


@router.get("/clave-publica", response_model=PushPublicKeyResponse)
async def get_public_key(
    settings: Annotated[Settings, Depends(get_settings)],
) -> PushPublicKeyResponse:
    """The VAPID public key the browser needs to subscribe."""
    keys = settings.vapid_settings
    return PushPublicKeyResponse(public_key=keys.public_key if keys else None)


@router.post("/suscripciones", status_code=status.HTTP_204_NO_CONTENT)
async def register_subscription(
    body: RegisterPushSubscriptionRequest,
    user: Annotated[User, Depends(get_current_user)],
    user_agent: Annotated[str | None, Depends(get_user_agent)],
    register: Annotated[RegisterPushSubscription, Depends(get_register_push_subscription)],
) -> Response:
    """Save this browser for the user. 409 `push_subscription_taken` if it is of an account of another hotel:
    the browser must unsubscribe and subscribe again, which gives it a new endpoint."""
    await register.execute(
        NewPushSubscription(
            user_id=user.id,
            endpoint=body.endpoint,
            p256dh_key=body.keys.p256dh,
            auth_key=body.keys.auth,
            user_agent=user_agent,
        )
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/suscripciones", status_code=status.HTTP_204_NO_CONTENT)
async def remove_subscription(
    body: RemovePushSubscriptionRequest,
    user: Annotated[User, Depends(get_current_user)],
    remove: Annotated[RemovePushSubscription, Depends(get_remove_push_subscription)],
) -> Response:
    """Forget this browser. The endpoint goes in the body: it is private, and a URL ends up in the logs."""
    await remove.execute(user.id, body.endpoint)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
