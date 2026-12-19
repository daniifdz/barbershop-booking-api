from typing import Annotated

from pydantic import AfterValidator
from pydantic_core import PydanticCustomError


def reject_nul(value: str) -> str:
    """PostgreSQL text cannot hold NUL, so it is a 422 here instead of a 500 later."""
    if "\x00" in value:
        # A fixed message: the value received is never included.
        raise PydanticCustomError("value_error", "must not contain NUL characters")
    return value


# Any text a client sends, unless it has a stricter type (Phone, EmailStr).
NulFreeStr = Annotated[str, AfterValidator(reject_nul)]
