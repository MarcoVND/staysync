from pydantic import BaseModel

from backend.domain.locations import Location


class LocationResponse(BaseModel):
    id: int
    name: str

    @classmethod
    def from_location(cls, location: Location) -> LocationResponse:
        return cls(id=location.id, name=location.name)
