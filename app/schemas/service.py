from pydantic import BaseModel, ConfigDict, Field
from decimal import Decimal

from app.texts import NulFreeStr


class ServiceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    
    name: NulFreeStr = Field(min_length=1, max_length=100)
    duration_minutes:int = Field(gt=0, le=480)
    price: Decimal = Field(ge=0, max_digits=8, decimal_places=2)
    
    
class ServiceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    
    id:int
    name:str
    duration_minutes:int
    price:Decimal
    active:bool 
    
