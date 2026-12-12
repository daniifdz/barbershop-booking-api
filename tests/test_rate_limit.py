import logging
import threading

import pytest
from fastapi.testclient import TestClient

from app.main import app

PASSWORD = "clave-correcta-123"
IP_A = "203.0.113.10"
IP_B = "198.51.100.20"
TOO_MANY = {"detail": "too many requests"}


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def clock(monkeypatch):
    from app.rate_limit import limiter

    fake = FakeClock()
    monkeypatch.setattr(limiter, "clock", fake)
    return fake


@pytest.fixture
def behind_proxy(monkeypatch):
    monkeypatch.setenv("CLIENT_IP_HEADER", "CF-Connecting-IP")


def from_ip(ip: str) -> dict:
    return {"CF-Connecting-IP": ip}


def user_data(email: str) -> dict:
    return {
        "email": email,
        "password": PASSWORD,
        "full_name": "Test User",
        "phone": "600123456",
    }


def login(client, email="ana@example.com", password="clave-mala-123", ip=None, **extra):
    headers = {**(from_ip(ip) if ip else {}), **extra}
    body = {"email": email, "password": password}
    return client.post("/auth/login", json=body, headers=headers)


def register(client, number: int, ip=None):
    headers = from_ip(ip) if ip else {}
    body = user_data(f"user{number}@example.com")
    return client.post("/auth/register", json=body, headers=headers)


def exhaust_login_ip_limit(client, **kwargs):
    for number in range(10):
        response = login(client, email=f"nobody{number}@example.com", **kwargs)
        assert response.status_code == 401


def assert_limited(response, retry_after: int | None = None):
    assert response.status_code == 429
    assert response.json() == TOO_MANY
    assert int(response.headers["retry-after"]) >= 1
    if retry_after is not None:
        assert response.headers["retry-after"] == str(retry_after)


# Login: every attempt, per IP


def test_login_over_ip_limit_returns_429_without_hashing(client, monkeypatch):
    exhaust_login_ip_limit(client)

    def fail(*args):
        pytest.fail("Argon2 must not run for a rejected login")

    monkeypatch.setattr("app.routers.auth.verify_password", fail)

    assert_limited(login(client, email="one-more@example.com"))


def test_login_ip_limit_is_released_after_a_minute(client, clock):
    exhaust_login_ip_limit(client)
    assert_limited(login(client), retry_after=60)

    clock.advance(59)
    assert_limited(login(client), retry_after=1)  # Rejections do not extend it.

    clock.advance(1)
    assert login(client).status_code == 401


# Login: failures


def test_five_failures_block_that_email_and_ip_only(client, behind_proxy):
    client.post("/auth/register", json=user_data("ana@example.com"))
    for _ in range(5):
        assert login(client, ip=IP_A).status_code == 401

    assert_limited(login(client, password=PASSWORD, ip=IP_A))
    # The owner of the account, somewhere else, is not locked out.
    assert login(client, password=PASSWORD, ip=IP_B).status_code == 200


def test_failures_of_another_email_do_not_block_a_login(client):
    client.post("/auth/register", json=user_data("luis@example.com"))
    for _ in range(5):
        login(client, email="ana@example.com")
    assert_limited(login(client, email="ana@example.com"))

    response = login(client, email="luis@example.com", password=PASSWORD)

    assert response.status_code == 200


def test_email_is_counted_regardless_of_case(client):
    for _ in range(5):
        login(client, email="Ana@Example.com")

    assert_limited(login(client, email="ana@example.com"))


def test_successful_login_resets_the_failures(client):
    client.post("/auth/register", json=user_data("ana@example.com"))
    for _ in range(2):
        for _ in range(4):
            assert login(client).status_code == 401
        assert login(client, password=PASSWORD).status_code == 200


def test_failures_are_released_after_fifteen_minutes(client, clock):
    client.post("/auth/register", json=user_data("ana@example.com"))
    for _ in range(5):
        login(client)
    assert_limited(login(client, password=PASSWORD), retry_after=900)

    clock.advance(900)

    assert login(client, password=PASSWORD).status_code == 200


def test_email_ceiling_stops_attempts_spread_over_many_ips(
    client, behind_proxy, clock, monkeypatch
):
    monkeypatch.setattr("app.routers.auth.verify_password", lambda *args: False)
    for number in range(50):
        ip = f"203.0.113.{number // 5}"
        assert login(client, ip=ip).status_code == 401

    assert_limited(login(client, ip=IP_B), retry_after=3600)

    clock.advance(3600)
    assert login(client, ip=IP_B).status_code == 401


# Register


def test_register_over_limit_returns_429(client):
    for number in range(10):
        assert register(client, number).status_code == 201

    assert_limited(register(client, 10))


def test_register_limit_is_released_after_an_hour(client, clock):
    for number in range(10):
        register(client, number)
    assert_limited(register(client, 10), retry_after=3600)

    clock.advance(3600)

    assert register(client, 10).status_code == 201


def test_invalid_register_bodies_are_not_counted(client):
    for _ in range(15):
        assert client.post("/auth/register", json={}).status_code == 422

    assert register(client, 1).status_code == 201


def test_other_routes_are_not_limited(client):
    exhaust_login_ip_limit(client)

    for _ in range(30):
        assert client.get("/services").status_code == 200
        assert client.get("/health").status_code == 200


# Client IP


def test_configured_header_separates_clients(client, behind_proxy):
    exhaust_login_ip_limit(client, ip=IP_A)

    assert_limited(login(client, ip=IP_A))
    assert login(client, ip=IP_B).status_code == 401


def test_client_headers_are_ignored_when_none_is_configured(client):
    for number in range(10):
        login(client, email=f"nobody{number}@example.com", ip=f"203.0.113.{number}")

    response = login(client, ip=IP_B, **{"X-Forwarded-For": IP_B})

    assert_limited(response)


def test_only_the_configured_header_is_trusted(client, behind_proxy):
    exhaust_login_ip_limit(client, ip=IP_A)

    response = login(client, ip=IP_A, **{"X-Forwarded-For": IP_B})

    assert_limited(response)


def test_invalid_header_value_falls_back_to_the_connection(client, behind_proxy):
    for number in range(10):
        login(client, email=f"nobody{number}@example.com", ip=f"garbage-{number}")

    assert_limited(login(client, ip="more-garbage"))


def test_ipv6_clients_are_grouped_by_their_64_prefix(client, behind_proxy):
    for number in range(10):
        login(client, email=f"nobody{number}@example.com", ip=f"2001:db8:1:1::{number}")

    assert_limited(login(client, ip="2001:db8:1:1:ffff::1"))
    assert login(client, ip="2001:db8:1:2::1").status_code == 401


# Store


def test_concurrent_attempts_cannot_exceed_the_limit():
    from app.rate_limit import Limit, RateLimiter

    store = RateLimiter()
    results = []
    threads = [
        threading.Thread(
            target=lambda: results.append(store.acquire([("key", Limit(5, 60))]))
        )
        for _ in range(50)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert results.count(None) == 5


def test_full_store_discards_the_oldest_keys_and_warns(caplog):
    from app.rate_limit import Limit, RateLimiter

    store = RateLimiter(max_keys=3)
    once = Limit(1, 60)
    for key in ("first@example.com", "203.0.113.1", "third"):
        assert store.acquire([(key, once)]) is None
    assert caplog.records == []

    assert store.acquire([("fourth", once)]) is None

    assert store.acquire([("third", once)]) is not None  # Kept.
    assert store.acquire([("first@example.com", once)]) is None  # Discarded.
    warnings = [r for r in caplog.records if r.levelno == logging.WARNING]
    assert warnings
    assert "first@example.com" not in caplog.text
    assert "203.0.113.1" not in caplog.text


def test_expired_keys_make_room_without_a_warning(caplog):
    from app.rate_limit import Limit, RateLimiter

    clock = FakeClock()
    store = RateLimiter(max_keys=2, clock=clock)
    store.acquire([("a", Limit(1, 60))])
    store.acquire([("b", Limit(1, 60))])
    clock.advance(60)

    store.acquire([("c", Limit(1, 60))])

    assert caplog.records == []


# Startup


@pytest.mark.parametrize(
    "header, expected",
    [
        ("CF-Connecting-IP", "header CF-Connecting-IP"),
        ("", "connection address"),
    ],
)
def test_startup_logs_the_client_ip_source(monkeypatch, caplog, header, expected):
    monkeypatch.setenv("CLIENT_IP_HEADER", header)

    with caplog.at_level(logging.INFO), TestClient(app):
        pass

    assert f"rate limiting reads the client IP from the {expected}" in caplog.text


# Browser


def test_429_is_readable_from_an_allowed_origin(client):
    origin = "http://localhost:5173"
    exhaust_login_ip_limit(client)

    response = login(client, Origin=origin)

    assert_limited(response)
    assert response.headers["x-request-id"]
    assert response.headers["access-control-allow-origin"] == origin
    exposed = response.headers["access-control-expose-headers"]
    assert exposed == "X-Request-ID, Retry-After"
