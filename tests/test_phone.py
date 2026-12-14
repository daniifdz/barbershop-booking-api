import logging

import pytest
from pydantic import ValidationError

from app.schemas.user import UserCreate

USER = {
    "email": "phone@example.com",
    "password": "hola1234",
    "full_name": "Usuario Prueba",
}
INVALID_PHONE = {"type": "value_error", "loc": ["body", "phone"], "msg": "invalid phone number"}

# 30 characters once padded; only valid because outer spaces are stripped.
AT_LIMIT = " " * 8 + "+34 612 345 678" + " " * 7

VALID_PHONES = [
    ("612345678", "+34612345678"),
    ("612 34 56 78", "+34612345678"),
    ("612-345-678", "+34612345678"),
    ("612.345.678", "+34612345678"),
    ("  612345678  ", "+34612345678"),
    ("+34 612 345 678", "+34612345678"),
    ("+34 612-345-678", "+34612345678"),
    ("0034612345678", "+34612345678"),
    ("+44 20 7946 0958", "+442079460958"),
    ("91 234.56.78", "+34912345678"),
    ("712345678", "+34712345678"),
    ("812345678", "+34812345678"),
    ("+12345678", "+12345678"),  # 8 digits, the minimum.
    ("+123456789012345", "+123456789012345"),  # 15 digits, the maximum.
    (AT_LIMIT, "+34612345678"),
]

INVALID_PHONES = [
    pytest.param("", id="empty"),
    pytest.param("   ", id="only-separators"),
    pytest.param("12345", id="too-short"),
    pytest.param("abcdefghi", id="letters"),
    pytest.param("+1", id="plus-one-digit"),
    pytest.param("+0123456789", id="leading-zero-after-plus"),
    pytest.param("000123456789", id="leading-zero-after-00"),
    pytest.param("+34123", id="plus34-three-digits"),
    pytest.param("+1234567", id="seven-digits"),
    pytest.param("+1234567890123456", id="sixteen-digits"),
    pytest.param("512345678", id="spanish-bad-first-digit"),
    pytest.param("61234567", id="spanish-eight-digits"),
    pytest.param("6123456789", id="spanish-ten-digits"),
    pytest.param("++34612345678", id="double-plus"),
    pytest.param("34+612345678", id="plus-in-the-middle"),
    pytest.param("612345678 ext 1", id="extension"),
    pytest.param("612345678\U0001F600", id="emoji"),
    pytest.param("\U0001F4DE\U0001F4DE\U0001F4DE", id="only-emojis"),
    pytest.param("\x00", id="nul"),
    pytest.param("612\x00345678", id="nul-inside"),
    pytest.param("612\t345678", id="tab"),
    pytest.param("612345678\n", id="newline"),
    pytest.param("612\N{NO-BREAK SPACE}345678", id="no-break-space"),
    pytest.param("\N{ARABIC-INDIC DIGIT SIX}" * 9, id="arabic-digits"),
    pytest.param("\N{FULLWIDTH DIGIT SIX}" * 9, id="fullwidth-digits"),
    pytest.param("((612345678", id="parentheses"),
    pytest.param("(+34) 612345678", id="parenthesized-prefix"),
    pytest.param("(91) 234.56.78", id="parenthesized-area-code"),
    pytest.param("612  345678", id="two-spaces"),
    pytest.param("612--345678", id="two-hyphens"),
    pytest.param("612 -345678", id="space-and-hyphen"),
    pytest.param("-612345678", id="leading-separator"),
    pytest.param("612345678-", id="trailing-separator"),
    pytest.param("+ 34 612345678", id="separator-after-plus"),
    pytest.param("6+12345678", id="plus-not-at-start"),
    pytest.param("+3461234", id="plus34-five-digits"),
    pytest.param("+34512345678", id="plus34-bad-first-digit"),
    pytest.param("+346123456789", id="plus34-ten-digits"),
    pytest.param("0034512345678", id="0034-bad-first-digit"),
    pytest.param("34612345678", id="34-without-plus"),
]

TOO_LONG = AT_LIMIT + " "  # 31 characters, valid once stripped and normalized.


@pytest.mark.parametrize("phone, expected", VALID_PHONES)
def test_schema_normalizes_valid_phone(phone, expected):
    assert UserCreate(**USER, phone=phone).phone == expected


@pytest.mark.parametrize("phone", [*INVALID_PHONES, TOO_LONG])
def test_schema_rejects_invalid_phone(phone):
    with pytest.raises(ValidationError):
        UserCreate(**USER, phone=phone)


def test_phone_is_required():
    with pytest.raises(ValidationError):
        UserCreate(**USER)


@pytest.mark.parametrize("phone, expected", VALID_PHONES)
def test_register_stores_normalized_phone(client, phone, expected):
    response = client.post("/auth/register", json={**USER, "phone": phone})

    assert response.status_code == 201, response.json()
    assert response.json()["phone"] == expected


@pytest.mark.parametrize("phone", INVALID_PHONES)
def test_register_rejects_invalid_phone(client, phone):
    response = client.post("/auth/register", json={**USER, "phone": phone})

    assert response.status_code == 422
    assert response.json() == {"detail": [INVALID_PHONE]}


def test_register_rejects_phone_over_30_characters(client):
    response = client.post("/auth/register", json={**USER, "phone": TOO_LONG})

    assert response.status_code == 422
    [error] = response.json()["detail"]
    assert error["loc"] == ["body", "phone"]
    assert error["type"] == "string_too_long"
    assert error.get("ctx") == {"max_length": 30}


def test_register_without_phone_is_rejected(client):
    response = client.post("/auth/register", json=USER)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", "phone"]


def test_invalid_phone_is_not_echoed_or_logged(client, caplog):
    caplog.set_level(logging.DEBUG)
    phone = "SENTINEL-7c2e-91"

    response = client.post("/auth/register", json={**USER, "phone": phone})

    assert response.status_code == 422
    assert phone not in response.text
    assert phone not in caplog.text
