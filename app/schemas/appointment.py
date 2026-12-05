from pydantic import BaseModel, ConfigDict, AwareDatetime
from app.ids import BodyId

class AppointmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    barber_id: BodyId
    service_id: BodyId
    starts_at: AwareDatetime
    
    
class AppointmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    barber_id: int
    service_id: int
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    status: str