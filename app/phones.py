import re
from typing import Annotated

from pydantic import AfterValidator, Field
from pydantic_core import PydanticCustomError

# Checked before normalizing, so huge inputs are rejected without processing them.
MAX_PHONE_INPUT_LENGTH = 30

# ASCII only: "\d" would also match other scripts' digits (e.g. Arabic-Indic).
ALLOWED_CHARACTERS = re.compile(r"[0-9+ .()-]*")
SEPARATORS = re.compile(r"[ .()-]")
SPANISH = re.compile(r"[6-9][0-9]{8}")
INTERNATIONAL = re.compile(r"\+[1-9][0-9]{7,14}")


def normalize_phone(value: str) -> str:
    """Return the phone in international format (+ and digits) or raise.

    The error message is fixed and never includes the value received.
    """
    if not ALLOWED_CHARACTERS.fullmatch(value):
        raise PydanticCustomError("value_error", "invalid phone number")
    phone = SEPARATORS.sub("", value)
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if SPANISH.fullmatch(phone):
        phone = "+34" + phone
    if not INTERNATIONAL.fullmatch(phone):
        raise PydanticCustomError("value_error", "invalid phone number")
    return phone


Phone = Annotated[
    str, Field(max_length=MAX_PHONE_INPUT_LENGTH), AfterValidator(normalize_phone)
]
