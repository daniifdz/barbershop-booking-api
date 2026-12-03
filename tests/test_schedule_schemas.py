import pytest
from pydantic import ValidationError
from datetime import time

from app.schemas.schedule import ScheduleDay, ScheduleUpdate


def test_create_valid_schedule():
    day = ScheduleDay(
        weekday=2,
        start_time=time(9,0),
        end_time=time(14,0)   
    )
    
    assert day.weekday == 2
    assert day.start_time == time(9,0)
    assert day.end_time == time(14,0)
    
def test_end_time_before_start_time():
    with pytest.raises(ValidationError):
        ScheduleDay(
            weekday=2,
            start_time=time(11,0),
            end_time=time(9,0)   
        )    
    
def test_repeated_weekday_is_rejected():
    first = ScheduleDay(weekday=0, start_time=time(9, 0), end_time=time(14, 0))
    second = ScheduleDay(weekday=0, start_time=time(16, 0), end_time=time(20, 0))
    
    
    with pytest.raises(ValidationError):
        ScheduleUpdate(days=[first, second])

def test_different_weekdays_are_accepted():
    monday = ScheduleDay(weekday=0, start_time=time(9, 0), end_time=time(14, 0))
    tuesday = ScheduleDay(weekday=1, start_time=time(9, 0), end_time=time(14, 0))

    update = ScheduleUpdate(days=[monday, tuesday])

    assert len(update.days) == 2