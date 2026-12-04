from pydantic import BaseModel, ConfigDict, Field, AwareDatetime


class AppointmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    barber_id:int = Field(gt=0)
    service_id:int = Field(gt=0)
    starts_at:AwareDatetime