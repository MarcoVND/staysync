from backend.domain.ports import PushSubscriptionRepository
from backend.domain.push import (
    NewPushSubscription,
    push_subscription_taken,
    validate_push_subscription,
)


class RegisterPushSubscription:
    """Saves the browser of the user to send them pushes. Repeating it is fine: the app does it when it opens.

    A device belongs to whoever used it last, so the previous user of a shared phone stops getting theirs there.
    """

    def __init__(self, subscriptions: PushSubscriptionRepository) -> None:
        self._subscriptions = subscriptions

    async def execute(self, subscription: NewPushSubscription) -> None:
        validate_push_subscription(subscription)
        if not await self._subscriptions.save(subscription):
            raise push_subscription_taken()


class RemovePushSubscription:
    """Forgets a browser of the user (logout, or «Desactivar»). It is not an error if it was not there."""

    def __init__(self, subscriptions: PushSubscriptionRepository) -> None:
        self._subscriptions = subscriptions

    async def execute(self, user_id: int, endpoint: str) -> None:
        await self._subscriptions.delete(user_id, endpoint)
