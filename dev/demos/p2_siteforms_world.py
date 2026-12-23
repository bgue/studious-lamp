"""The shared helpers of the P2-SITEFORMS demo drivers (`dev/demos/P2-SITEFORMS.sh`, SITEFORMS-T0).

Constants, re-exports and ``shift_day``: no clause code. The world (ledger, fakes, app, clock) is
the P2-FIELD world; the RT-1 helpers come from ``p2_rt1_world``. ``miss`` is not defined in
``p2_field_world``, so it is taken from ``p2_rt1_world`` (which imports it from ``p2_mod3_demo``).

The drivers run from this directory (``dev/demos``), so the sibling imports resolve.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from p2_field_world import Api, Clock, World, check
from p2_rt1_world import json_of, miss, refused

__all__ = [
    "Api",
    "Clock",
    "FORM_CODES",
    "PASSWORD_ENV",
    "PEOPLE",
    "PROJECT",
    "SCOPE",
    "World",
    "ZONE",
    "check",
    "json_of",
    "miss",
    "refused",
    "shift_day",
]

PROJECT = "P200"
SCOPE = f"project:{PROJECT}"
ZONE = "America/Toronto"
PEOPLE = {
    "author": "jdoe",
    "controller": "lhartmann",
    "sms_foreman": "rgarcia",
    "web_foreman": "cbrooks",
    "chat_worker": "pnair",
    "approver": "lchen",
    "authority": "mokafor",
}
FORM_CODES = {
    "prestart": "daily-prestart",
    "hot_work": "ptw-hot-work-request",
    "sign_on": "ptw-sign-on",
    "hand_back": "ptw-hand-back",
    "jha": "job-hazard-assessment",
}
PASSWORD_ENV = "P2_SITEFORMS_PASSWORD"


def shift_day(now: datetime) -> str:
    """The date a permit asks for to run in the shift that holds at ``now``: the day it began on the
    site (shifts start 06:00). A permit is not issued before the first shift of its date."""
    return (now.astimezone(ZoneInfo(ZONE)) - timedelta(hours=6)).date().isoformat()
