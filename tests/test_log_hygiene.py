"""SQL parameter values must not reach exception messages or logs."""

import logging
from decimal import Decimal

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_engine
from app.models import Service

SENTINEL = "SENTINEL-8f3a1c"


@pytest.fixture
def app_engine(engine, db_session, monkeypatch):
    """The engine the app builds, pointed at the test database."""
    monkeypatch.setenv(
        "DATABASE_URL", engine.url.render_as_string(hide_password=False)
    )
    get_engine.cache_clear()
    yield get_engine()
    get_engine().dispose()
    get_engine.cache_clear()


def new_service() -> Service:
    return Service(name=SENTINEL, duration_minutes=30, price=Decimal("10.00"))


def test_integrity_error_hides_sql_parameters(app_engine):
    with Session(app_engine) as session:
        session.add(new_service())
        session.commit()
        session.add(new_service())
        with pytest.raises(IntegrityError) as raised:
            session.commit()

    # The value can still show up in PostgreSQL's own DETAIL line, which
    # hide_parameters does not cover, so this checks SQLAlchemy's part only.
    message = str(raised.value)
    assert "[parameters:" not in message
    assert "SQL parameters hidden" in message


def test_engine_info_log_does_not_contain_parameters(app_engine, caplog):
    caplog.set_level(logging.INFO, logger="sqlalchemy.engine")

    with Session(app_engine) as session:
        session.add(new_service())
        session.commit()

    # SQLAlchemy logs through a child logger, "sqlalchemy.engine.Engine".
    messages = [
        record.getMessage()
        for record in caplog.records
        if record.name == "sqlalchemy.engine"
        or record.name.startswith("sqlalchemy.engine.")
    ]
    # Guards against passing because nothing was logged at all.
    assert any("INSERT INTO services" in message for message in messages)
    assert SENTINEL not in "\n".join(messages)
