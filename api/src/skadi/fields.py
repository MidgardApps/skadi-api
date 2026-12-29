"""Types of request fields that several routes share."""

from typing import Annotated

from pydantic import BaseModel, Field

# No control characters, which break mails, exports, and calendars, and no space at the ends.
_LINE = r"^[^\s\p{C}]([^\p{C}]*[^\s\p{C}])?$"


class Body(BaseModel, extra="forbid"):
    """Base of request bodies. An unknown field is an error."""


# The mail with the link proves an address, so the pattern only catches typing errors, and the
# control characters that a mail must not have.
_PART = r"[^@\s\p{C}<>,;]+"
Address = Annotated[str, Field(max_length=254, pattern=rf"^{_PART}@{_PART}\.{_PART}$")]
Password = Annotated[str, Field(min_length=12, max_length=256)]
Line = Annotated[str, Field(max_length=120, pattern=_LINE)]
Latitude = Annotated[float, Field(ge=-90, le=90)]
Longitude = Annotated[float, Field(ge=-180, le=180)]
Secret = Annotated[str, Field(min_length=1, max_length=256)]
# What an integer column holds. A larger number would end as an error of the database.
MAX_NUMBER = 2**31 - 1
# A version, or another number that counts from 1.
Counted = Annotated[int, Field(ge=1, le=MAX_NUMBER)]
# The number of the text that somebody read. 0 stands for none, and the route refuses it.
TextVersion = Annotated[int, Field(ge=0, le=MAX_NUMBER)]
# Six digits of an app, or a recovery code. People copy both with spaces.
Code = Annotated[str, Field(min_length=6, max_length=40)]
