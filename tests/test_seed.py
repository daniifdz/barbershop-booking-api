from sqlalchemy import func, select

from app.models import Service, User
from app.schemas.user import UserCreate
from app.seed import SERVICES, seed_admin, seed_services


def test_seed_admin_is_idempotent(db_session):
    seed_admin(db_session, "admin@example.com", "una-clave-de-prueba-123")
    seed_admin(db_session, "admin@example.com", "una-clave-de-prueba-123")

    count = db_session.scalar(select(func.count()).select_from(User))
    admin = db_session.scalar(select(User))

    assert count == 1
    assert admin.role == "admin"
    assert admin.password_hash.startswith("$argon2")
    
    
def test_seed_services_is_idempotent(db_session):
    seed_services(db_session)
    seed_services(db_session)
                    
    count = db_session.scalar(select(func.count()).select_from(Service))
    
    assert count == len(SERVICES)


def test_seed_admin_phone_is_valid_and_normalized(db_session):
    seed_admin(db_session, "admin@example.com", "una-clave-de-prueba-123")
    admin = db_session.scalar(select(User))

    user = UserCreate(
        email=admin.email, password="x" * 8, full_name=admin.full_name, phone=admin.phone
    )

    assert user.phone == admin.phone
