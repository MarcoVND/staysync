from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def deposit_required(lodging_total: Decimal, deposit_percentage: Decimal) -> Decimal:
    """The deposit: the lodging total times the percentage of the policy, rounded to the cent.

    The same rule as `v_reservation_account.deposit_required` (half up), so the screen and the
    account of the reservation always agree.
    """
    return (lodging_total * deposit_percentage / Decimal(100)).quantize(
        CENT, rounding=ROUND_HALF_UP
    )


def hold_expiration(created_at: datetime, hold_hours: int) -> datetime:
    """When the hold of a reservation without deposit ends: `hold_hours` after it was created."""
    return created_at + timedelta(hours=hold_hours)
