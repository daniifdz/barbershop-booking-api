from pydantic import BaseModel, ConfigDict, Field

class BarberCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    user_id:int = Field(gt=0)
    display_name:str = Field(min_length=1, max_length=100)
    
    
    
class BarberRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id:int
    display_name:str
