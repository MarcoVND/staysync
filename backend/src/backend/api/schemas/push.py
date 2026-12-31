from pydantic import BaseModel, Field


class PushPublicKeyResponse(BaseModel):
    """`public_key` is null while the server has no VAPID keys: there are no pushes to activate."""

    public_key: str | None


class PushSubscriptionKeys(BaseModel):
    p256dh: str = Field(max_length=255)
    auth: str = Field(max_length=255)


class RegisterPushSubscriptionRequest(BaseModel):
    """What `PushSubscription.toJSON()` returns in the browser."""

    endpoint: str
    keys: PushSubscriptionKeys


class RemovePushSubscriptionRequest(BaseModel):
    endpoint: str
