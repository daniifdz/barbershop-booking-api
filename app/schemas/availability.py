from datetime import date

from pydantic import AwareDatetime, BaseModel


class AvailabilityRead(BaseModel):
    date: date
    service_id: int
    slots: list[AwareDatetime]
