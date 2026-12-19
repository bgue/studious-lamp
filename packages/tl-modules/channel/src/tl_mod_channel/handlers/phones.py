"""A phone number in E.164 form and the country it belongs to (``channel.countries``).

Pure. A number is cleaned of spaces, dots, dashes and brackets and must then be ``+`` and 8 to 15
digits (the shape of ``tl_core.channels.Address``). The country comes from the calling code; the
shared North American code ``+1`` is split by area code into Canada, the United States and the
rest (Caribbean and territories: refused, as no pilot country). The tables are small on purpose;
a country that is not listed here cannot be enabled until a row is added.
"""

from __future__ import annotations

import re
from typing import Final

_CLEAN = re.compile(r"[ .\-()]")
_E164 = re.compile(r"\+[1-9][0-9]{7,14}")

#: Canadian area codes (NANPA).
CANADA_AREA_CODES: Final = frozenset(
    "204 226 236 249 250 257 263 289 306 343 354 365 367 368 382 403 416 418 431 437 438 450 "
    "468 474 506 514 519 548 579 581 584 587 604 613 639 647 672 683 705 709 742 753 778 780 "
    "782 807 819 825 867 873 879 902 905".split()
)
#: Caribbean and territory area codes of ``+1``: neither Canada nor the United States here.
NANP_OTHER: Final = frozenset(
    "242 246 264 268 284 340 345 441 473 649 658 664 670 671 684 721 758 767 784 787 809 829 "
    "849 868 869 876 939".split()
)
#: Calling codes other than ``+1`` that a deployment may enable (longest code first when read).
CALLING_CODES: Final = {
    "44": "GB",
    "33": "FR",
    "49": "DE",
    "52": "MX",
    "61": "AU",
    "64": "NZ",
    "353": "IE",
    "91": "IN",
    "34": "ES",
    "39": "IT",
    "31": "NL",
    "358": "FI",
}


def normalise_phone(text: str) -> str | None:
    """``+15550100000`` for ``+1 (555) 010-0000``, or ``None`` when it is not E.164."""
    cleaned = _CLEAN.sub("", text)
    return cleaned if _E164.fullmatch(cleaned) else None


def country_of(e164: str) -> str | None:
    """The two-letter country of a normalised number, or ``None`` when not known here."""
    digits = e164[1:]
    if digits.startswith("1"):
        area = digits[1:4]
        if area in CANADA_AREA_CODES:
            return "CA"
        return None if area in NANP_OTHER or len(digits) != 11 else "US"
    for length in (3, 2):
        found = CALLING_CODES.get(digits[:length])
        if found is not None:
            return found
    return None
