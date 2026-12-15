from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Location:
    id: int
    name: str
