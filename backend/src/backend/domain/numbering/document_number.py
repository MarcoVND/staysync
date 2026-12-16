from enum import Enum

NUMBER_DIGITS = 6
FIRST_NUMBER = 1


class DocumentType(Enum):
    """Documents numbered consecutively by each hotel; `prefix` is what the guest sees.

    `lock_key` is the stable namespace of the type for the database lock that serializes the
    numbering: never change or reuse a value once released.
    """

    RESERVATION_FOLIO = ("R", 1)
    PAYMENT_RECEIPT = ("C", 2)

    def __init__(self, prefix: str, lock_key: int) -> None:
        self.prefix = prefix
        self.lock_key = lock_key

    def format(self, number: int) -> str:
        """`R-000001`: at least six digits; past 999999 it simply grows (`R-1000000`)."""
        if number < FIRST_NUMBER:
            raise ValueError("Document numbers start at 1.")
        return f"{self.prefix}-{number:0{NUMBER_DIGITS}d}"

    def next_after(self, highest_number: int | None) -> str:
        """The document that follows the highest number issued so far (`None` = none yet)."""
        return self.format(FIRST_NUMBER if highest_number is None else highest_number + 1)

    @property
    def number_pattern(self) -> str:
        """Regular expression with one group capturing the digits of a number of this type."""
        return rf"^{self.prefix}-([0-9]{{1,15}})$"
