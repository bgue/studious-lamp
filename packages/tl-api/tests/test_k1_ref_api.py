"""The reference filter of a register (P2-KIT-K1, G1) on the route, the summary, the export and
both clients, over the ledger of ``test_api_scaffold``: scaffold "designed" serves ``IWP-1``; the
"hidden" one's request serves a restricted record, which ``dora`` may read.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace

import pytest
import test_api_scaffold
from test_api_scaffold import Rig
from tl_api.client import ApiClient
from tl_core.modules import load_modules, use_modules
from tl_schema.kit.ir import FilterIR, Term
from tl_tui.embedded import EmbeddedClient

rig = test_api_scaffold.rig  # its ledger, a new one for this file
ROOT = "/projects/P123/registers"
LIST = f"{ROOT}/scaffolds"


@contextmanager
def by_reference() -> Iterator[None]:
    specs = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            more = (FilterIR("for_key", "For", "ref", (Term("typed", "for_record_id", "eq"),)),)
            first = replace(first, filters=(*first.filters, *more))
            spec = replace(spec, kit=replace(spec.kit, records=(first, *rest)))
        specs.append(spec)
    with use_modules(specs):
        yield


def keys(rig: Rig, who: str, value: str) -> tuple[int, list[str]]:
    body = rig.ok(who, LIST, filter=f"for_key:{value}")
    return body["total"], [row["key"] for row in body["rows"]]


def test_the_summary_names_the_kind_and_no_values(rig: Rig) -> None:
    with by_reference():
        _crews, _systems, _issues, _instruments, summary, _items = rig.ok("sue", ROOT)
    found = next(f for f in summary["filters"] if f["name"] == "for_key")
    assert found == {"name": "for_key", "label": "For", "kind": "ref", "choices": []}


@pytest.mark.parametrize("who", ["sue", "uma", "vera", "bot", "dora"])
def test_the_route_narrows_by_the_key(rig: Rig, who: str) -> None:
    designed = rig.s.keys["designed"]
    with by_reference():
        if who == "bot":  # the register allows no agent: as for any read of it
            assert rig.get(who, LIST, filter="for_key:IWP-1").status_code == 403
            return
        assert keys(rig, who, "IWP-1") == (1, [designed])
        for value in ("no-such-key", "", "IWP-1:extra"):
            assert keys(rig, who, value) == (0, [])
        exported = rig.get(who, f"{LIST}/export", filter="for_key:IWP-1")
    assert [r["key"] for r in csv.DictReader(io.StringIO(exported.text))] == [designed]


def test_both_clients_narrow_by_the_key(rig: Rig) -> None:
    designed = rig.s.keys["designed"]
    api = ApiClient("http://testserver", rig.s.tokens["uma"], http=rig.h.client_for(None))
    embedded = EmbeddedClient(rig.h.backend, actor="user:uma")
    with by_reference():
        for client in (api, embedded):
            found = client.list_register("P123", "scaffolds", filters={"for_key": "IWP-1"})
            assert (found.total, [r["key"] for r in found.rows]) == (1, [designed])
            none = client.list_register("P123", "scaffolds", filters={"for_key": "IWP-2"})
            assert (none.total, none.rows) == (0, [])
