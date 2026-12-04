from datetime import datetime, timedelta, timezone
from decimal import Decimal
from sqlalchemy import func, select

import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Appointment, Barber, Service, User

START = datetime(2030, 1, 7, 10, 0, tzinfo=timezone.utc)


def make_base(db_session):
    client_user = User(
        email="client@example.com", password_hash="x", full_name="Client", phone="600000000"
    )
    barber_user = User(
        email="barber@example.com", password_hash="x", full_name="Barber",
        phone="600000001", role="barber",
    )
    service = Service(name="Corte", duration_minutes=30, price=Decimal("10.00"))
    db_session.add_all([client_user, barber_user, service])
    db_session.flush()
    barber = Barber(user_id=barber_user.id, display_name="Dani")
    db_session.add(barber)
    db_session.flush()
    return client_user, barber, service


def make_appointment(client_user, barber, service, start, minutes=30, status="confirmed"):
    return Appointment(
        user_id=client_user.id,
        barber_id=barber.id,
        service_id=service.id,
        starts_at=start,
        ends_at=start + timedelta(minutes=minutes),
        status=status,
    )


def test_overlapping_appointments_are_rejected(db_session):
    client_user, barber, service = make_base(db_session)
    db_session.add(make_appointment(client_user, barber, service, START))
    db_session.commit()

    db_session.add(
        make_appointment(client_user, barber, service, START + timedelta(minutes=15))
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
    
def test_back_to_back_appointments_are_allowed(db_session):
    client_user, barber, service = make_base(db_session)
    db_session.add(make_appointment(client_user, barber, service, START))
    db_session.add(
        make_appointment(client_user, barber, service, START + timedelta(minutes=30))
    )

    db_session.commit()

    count = db_session.scalar(select(func.count()).select_from(Appointment))
    assert count == 2


def test_cancelled_appointment_does_not_block_the_slot(db_session):
    client_user, barber, service = make_base(db_session)
    db_session.add(
        make_appointment(client_user, barber, service, START, status="cancelled")
    )
    db_session.commit()

    db_session.add(make_appointment(client_user, barber, service, START))
    db_session.commit()

    count = db_session.scalar(select(func.count()).select_from(Appointment))
    assert count == 2