from pydantic import BaseModel, ConfigDict, AwareDatetime, Field
from app.dates import END_DATETIME, MIN_DATETIME
from app.ids import BodyId

class AppointmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    barber_id: BodyId
    service_id: BodyId
    starts_at: AwareDatetime = Field(ge=MIN_DATETIME, lt=END_DATETIME)
    
    
class AppointmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    barber_id: int
    service_id: int
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    status: str