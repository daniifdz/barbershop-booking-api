from datetime import time

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ScheduleDay(BaseModel):
    model_config = ConfigDict(extra="forbid")

    weekday: int = Field(ge = 0, le = 6)
    start_time: time
    end_time: time
    
    @model_validator(mode="after")
    def check_end_after_start(self):
        if self.start_time.tzinfo is not None or self.end_time.tzinfo is not None:
            raise ValueError("Schedule times must be local times without a timezone")
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self
    


class ScheduleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: list[ScheduleDay] = Field(max_length=7) 
    
    @model_validator(mode="after")
    def check_unique_weekdays(self):
        weekdays = [day.weekday for day in self.days]
        if len(weekdays) != len(set(weekdays)):
            raise ValueError("weekdays must not repeat")
        return self
    

class ScheduleDayRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    weekday: int
    start_time: time
    end_time: time