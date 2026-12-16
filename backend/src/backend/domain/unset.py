"""The marker of a field a client did not send in a partial update."""

from enum import Enum


class Unset(Enum):
    """`None` is a real value for some fields (a cleared location or description), so «not sent» needs its own marker."""

    UNSET = "unset"


UNSET = Unset.UNSET
