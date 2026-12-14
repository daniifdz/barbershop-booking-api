import pytest
from fastapi.testclient import TestClient

from app.main import app
from tests.helpers import PASSWORD, auth_headers, create_user

HSTS = "max-age=15552000"
ALLOWED_ORIGIN = "http://localhost:5173"
BEARER = {"Authorization": "Bearer not-a-real-token"}
BAD_LOGIN = {"email": "ana@example.com", "password": "clave-mala-123"}


def assert_basic_headers(response):
    assert response.headers.get_list("x-content-type-options") == ["nosniff"]
    assert response.headers.get_list("strict-transport-security") == [HSTS]


def assert_not_cacheable(response):
    assert_basic_headers(response)
    assert response.headers.get_list("cache-control") == ["no-store"]


def assert_cacheable(response):
    assert_basic_headers(response)
    assert "cache-control" not in response.headers


def test_successful_login_has_the_three_headers(client, db_session):
    create_user(client, db_session, "ana@example.com")

    response = client.post(
        "/auth/login",
        json={"email": "ana@example.com", "password": PASSWORD},
    )

    assert response.status_code == 200
    assert "access_token" in response.json()
    assert_not_cacheable(response)


def test_request_with_authorization_is_not_cacheable(client, db_session):
    create_user(client, db_session, "ana@example.com")

    response = client.get("/services", headers=auth_headers(client, "ana@example.com"))

    assert response.status_code == 200
    assert_not_cacheable(response)


@pytest.mark.parametrize("path", ["/health", "/services"])
def test_public_200_has_no_cache_control(client, path):
    response = client.get(path)

    assert response.status_code == 200
    assert_cacheable(response)


def test_401_has_the_three_headers(client):
    response = client.get("/auth/me")

    assert response.status_code == 401
    assert_not_cacheable(response)


def test_404_has_the_three_headers(client):
    response = client.get("/does-not-exist", headers=BEARER)

    assert response.status_code == 404
    assert_not_cacheable(response)


def test_413_has_the_three_headers(client):
    response = client.post("/auth/login", content=b"x" * (16 * 1024 + 1))

    assert response.status_code == 413
    assert_not_cacheable(response)


def test_422_has_the_three_headers(client):
    response = client.post("/auth/login", json={})

    assert response.status_code == 422
    assert_not_cacheable(response)


def test_429_has_the_three_headers(client):
    for _ in range(5):
        client.post("/auth/login", json=BAD_LOGIN)

    response = client.post("/auth/login", json=BAD_LOGIN)

    assert response.status_code == 429
    assert_not_cacheable(response)


def test_anonymous_404_outside_auth_has_no_cache_control(client):
    response = client.get("/does-not-exist")

    assert response.status_code == 404
    assert_cacheable(response)


@pytest.mark.parametrize(
    "path, check", [("/health", assert_cacheable), ("/auth/login", assert_not_cacheable)]
)
def test_cors_preflight_has_the_headers(client, path, check):
    response = client.options(
        path,
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == ALLOWED_ORIGIN
    check(response)


def test_500_has_the_three_headers():
    def boom():
        raise RuntimeError("boom")

    app.add_api_route("/_test/boom", boom)
    try:
        failing_client = TestClient(app, raise_server_exceptions=False)
        response = failing_client.get("/_test/boom", headers=BEARER)
    finally:
        app.router.routes.pop()

    assert response.status_code == 500
    assert_not_cacheable(response)
