from dataclasses import dataclass
from datetime import timedelta

MAX_RETRIES = 3  # also the upper bound of the CHECK on `email_notifications.attempt_count`


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """Exponential wait between attempts: base, base x 5, base x 25 (1, 5 and 25 minutes by default).

    `attempt_count` counts the retries already scheduled. The first send plus `max_retries` retries
    makes at most 4 attempts; after the last failure the email is `failed`.
    """

    base_delay: timedelta = timedelta(minutes=1)
    multiplier: int = 5
    max_retries: int = MAX_RETRIES

    def __post_init__(self) -> None:
        if not 0 < self.max_retries <= MAX_RETRIES:
            raise ValueError(f"max_retries must be between 1 and {MAX_RETRIES}.")

    def can_retry(self, attempt_count: int) -> bool:
        return attempt_count < self.max_retries

    def delay_before_retry(self, retry_number: int) -> timedelta:
        """Wait before retry number `retry_number` (1 is the first retry)."""
        factor: int = self.multiplier ** (retry_number - 1)
        return self.base_delay * factor
