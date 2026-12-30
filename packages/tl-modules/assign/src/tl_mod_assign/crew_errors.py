"""The fixed texts of the crew commands (ADR-0070 decision 1). None carries a caller's value.

They are raised as the kit's rule refusal; a command on a disbanded crew gets the kit's closed
text.
"""

from __future__ import annotations

from typing import Final

MSG_NO_ACCOUNT: Final = "no such account"
MSG_NAME_TAKEN: Final = "a crew of this project already has that name"
MSG_PAST: Final = "a crew change cannot be dated before today"
MSG_FOREMAN_NOT_MEMBER: Final = "the foreman must be a member of the crew"
MSG_ALREADY_IN: Final = "that person is already in the crew"
MSG_NOT_IN: Final = "that person is not in the crew on that day"
MSG_FOREMAN_FIRST: Final = "set another foreman first"
MSG_SIZE: Final = "a crew has 1 to 50 members"
