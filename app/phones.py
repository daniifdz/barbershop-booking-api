import re
from typing import Annotated

from pydantic import AfterValidator, Field
from pydantic_core import PydanticCustomError

# Checked before normalizing, so huge inputs are rejected without processing them.
MAX_PHONE_INPUT_LENGTH = 30

# An optional leading "+", then groups of digits joined by one space, "-" or ".".
# ASCII only: "\d" would also match other scripts' digits (e.g. Arabic-Indic).
FORMAT = re.compile(r"\+?[0-9]+(?:[ .-][0-9]+)*")
SEPARATORS = re.compile(r"[ .-]")
NATIONAL = re.compile(r"[6-9][0-9]{8}")
SPANISH = re.compile(r"\+34[6-9][0-9]{8}")
INTERNATIONAL = re.compile(r"\+[1-9][0-9]{7,14}")


def invalid_phone() -> PydanticCustomError:
    # A fixed message: the value received is never included.
    return PydanticCustomError("value_error", "invalid phone number")


def normalize_phone(value: str) -> str:
    """Return the phone as "+" followed by digits, or raise a validation error."""
    phone = value.strip(" ")
    if not FORMAT.fullmatch(phone):
        raise invalid_phone()
    phone = SEPARATORS.sub("", phone)
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if NATIONAL.fullmatch(phone):
        phone = "+34" + phone
    # After the two conversions above, so "0034..." cannot skip the Spanish rule.
    if phone.startswith("+34"):
        valid = SPANISH.fullmatch(phone)
    else:
        valid = INTERNATIONAL.fullmatch(phone)
    if not valid:
        raise invalid_phone()
    return phone


Phone = Annotated[
    str, Field(max_length=MAX_PHONE_INPUT_LENGTH), AfterValidator(normalize_phone)
]
