from pydantic import BaseModel, ConfigDict, Field
from app.ids import BodyId
from app.texts import NulFreeStr

class BarberCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id: BodyId
    display_name: NulFreeStr = Field(min_length=1, max_length=100)
    
    
    
class BarberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id:int
    display_name:str
