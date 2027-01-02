"""What an agent's traveler proposal may hold: no record id, but any number (P2-READY S3b)."""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.util import new_ulid
from tl_mod_route.errors import MSG_ID_VALUE, RouteRuleError
from tl_mod_route.tools import refuse_ids

BARCODE = "1" * 26
ID = new_ulid()


@pytest.mark.parametrize("value", [BARCODE, f"heat {BARCODE}", {"heat": [BARCODE]}, 3, None])
def test_a_barcode_of_26_digits_is_no_record_id(value: Any) -> None:
    refuse_ids("K-1", value)


@pytest.mark.parametrize("value", [ID, f"see \u2013{ID}", {"a": [f"x\n{ID}"]}, {ID: 1}])
def test_a_record_id_is_refused_wherever_it_stands(value: Any) -> None:
    with pytest.raises(RouteRuleError) as caught:
        refuse_ids("K-1", value)
    assert str(caught.value) == MSG_ID_VALUE
