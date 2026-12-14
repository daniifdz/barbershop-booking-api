import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session_factory  
from app.models import User, Service
from app.security import hash_password

from decimal import Decimal

# Fictitious: from Ofcom's range reserved for drama (07700 900000-900999).
ADMIN_PHONE = "+447700900000"


def seed_admin(db: Session, email:str, password:str) -> None:
    existing = db.scalar(select(User).where(User.email ==email))
    if existing is not None:
        print ("admin already exists, skipping")
        return
    
    db.add(
        User(
            email = email,
            password_hash = hash_password(password),
            full_name = "admin",
            phone = ADMIN_PHONE,
            role="admin"
        )
    )
    db.commit()
    print("admin created")
    
SERVICES = [
    {"name": "Corte", "duration_minutes": 30, "price": Decimal("10.00")},
    {"name": "Corte y barba", "duration_minutes": 45, "price": Decimal("13.00")},
]

def seed_services(db: Session) -> None:
    for data in SERVICES:
        existing = db.scalar(select(Service).where(Service.name ==data["name"]))
        if existing is not None:
            print(f"service '{data['name']}' already exists, skipping")
            continue
        db.add(Service(**data))
        print(f"service '{data['name']}' created")
    db.commit()


def main() -> None:
    email = os.environ["ADMIN_EMAIL"].strip().lower()
    password = os.environ["ADMIN_PASSWORD"]
    with get_session_factory()() as db:
        seed_admin(db, email, password)
        seed_services(db)


if __name__ == "__main__":
    main()