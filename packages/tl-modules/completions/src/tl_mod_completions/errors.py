"""The refusals of the completions commands (fixed words)."""

from __future__ import annotations

from typing import Final

MSG_NEEDS_PARENT: Final = "a subsystem needs a system as its parent"
MSG_NO_PARENT: Final = "a system has no parent"
MSG_NO_ROUTE: Final = "no turnover route is in force for this project"
MSG_TWO_ROUTES: Final = "more than one package in force has a turnover route"
MSG_KEY_SPACE: Final = "a key has no space at its start or end"
MSG_NO_SIGN: Final = "a turnover route needs a step with a sign word"
MSG_GATE: Final = "a turnover route has no inspection step"
MSG_NOT_PROJECT: Final = "systems belong to a project"
MSG_NOT_SUBSYSTEM: Final = "only a subsystem takes tags"
MSG_NO_TAG: Final = "name at least one tag"
MSG_TOO_MANY_TAGS: Final = "at most {most} tags in one act"
MSG_TAG_ENDED: Final = "tag {number} is {state} and cannot join a subsystem"
MSG_IN_SUBSYSTEM: Final = "{number} is already in subsystem {key}"
MSG_IN_OTHER: Final = "{number} is already in another subsystem"
MSG_HAS_LINK: Final = "{number} already has a link to this subsystem; retract it first"
MSG_NOT_MEMBER: Final = "{number} is not in this subsystem"
MSG_NO_MEMBERS: Final = "this subsystem has no tags"
MSG_TWO_ITR_ROUTES: Final = "more than one ITR route is in force for class {class_code}"
MSG_NOTHING_WAITING: Final = "no tag of this subsystem is waiting for ITRs"
MSG_SIGNED: Final = "withdraw the certificate before you redo ITRs"
MSG_SIGNED_FOR: Final = "{number} is covered by the certificate of {key}: withdraw that one first"
MSG_NO_ITRS: Final = "{number} has no ITRs to redo"
MSG_NOTHING_SIGNED: Final = "there is no signed certificate to withdraw"
