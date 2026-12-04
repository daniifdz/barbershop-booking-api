from pydantic import BaseModel, ConfigDict, Field, AwareDatetime


class AppointmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    barber_id:int = Field(gt=0)
    service_id:int = Field(gt=0)
    starts_at:AwareDatetime
    
    
class AppointmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    barber_id: int
    service_id: int
    starts_at: AwareDatetime
    ends_at: AwareDatetime
    status: str