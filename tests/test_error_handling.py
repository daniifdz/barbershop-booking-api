import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.errors import unhandled_exception_handler
from app.middleware import request_id_middleware

SECRET = "secret internal detail"


@pytest.fixture
def boom_client():
    app = FastAPI()
    app.middleware("http")(request_id_middleware)
    app.add_exception_handler(Exception, unhandled_exception_handler)

    @app.get("/boom")
    def boom():
        raise RuntimeError(SECRET)

    return TestClient(app, raise_server_exceptions=False)


def test_unexpected_error_returns_generic_500(boom_client):
    response = boom_client.get("/boom")

    assert response.status_code == 500
    assert response.json()["detail"] == "internal server error"
    assert SECRET not in response.text
    assert response.headers["X-Request-ID"] != "-"
    assert response.headers["X-Request-ID"] == response.json()["request_id"]


def test_unexpected_error_is_logged_with_details(boom_client, caplog):
    boom_client.get("/boom")

    assert SECRET in caplog.text
    assert any(record.levelname == "ERROR" for record in caplog.records)


def test_every_response_has_a_different_request_id(client):
    first = client.get("/health")
    second = client.get("/health")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]