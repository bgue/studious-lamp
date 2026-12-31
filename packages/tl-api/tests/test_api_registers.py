"""The five register routes (P2-KIT-S5), on the scaffold register, against the four old routes.

The ledger is the one of ``test_api_scaffold``: seven scaffolds, one hidden from the lowest reader
and one with a subject a spreadsheet would read as a formula; ``rob`` holds no grant, ``vera`` is a
viewer of scaffold, ``sue`` a superuser, ``dora`` the document controller and ``bot`` an agent.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from typing import Any

import pytest
import test_api_scaffold
from test_api_scaffold import BASE as OLD
from test_api_scaffold import DUE, MISSING, Rig
from tl_core.auth import module_roles
from tl_core.modules import load_modules, use_modules
from tl_mod_scaffold.views import EXPORT_COLUMNS

rig = test_api_scaffold.rig  # its ledger, a new one for this file
ROOT = "/projects/P123/registers"
LIST = f"{ROOT}/scaffolds"
EXPORT = f"{LIST}/export"
OPTIONS = f"{LIST}/options/RegisterScaffold/request_id"
SHARED = (
    "key",
    "subject",
    "state",
    "tag",
    "tagged_on",
    "last_inspected_on",
    "next_due_on",
    "location",
    "elevation",
    "gridline",
    "load_class",
    "request_key",
)


def shared(row: dict[str, Any]) -> dict[str, Any]:
    return {name: row[name] for name in SHARED}


def record_path(key: str) -> str:
    return f"{LIST}/records/{key}"


def paths(rig: Rig) -> tuple[str, ...]:
    return (ROOT, LIST, EXPORT, record_path(rig.s.keys["inspected"]), OPTIONS)


@contextmanager
def scaffold_register(**changes: Any) -> Iterator[None]:
    """The installed modules, the scaffold register changed as ``changes`` say."""
    specs = []
    for spec in load_modules():
        if spec.name == "scaffold":
            assert spec.kit is not None
            first, *rest = spec.kit.records
            spec = replace(spec, kit=replace(spec.kit, records=(replace(first, **changes), *rest)))
        specs.append(spec)
    with use_modules(specs):
        yield


# --- the routes ---------------------------------------------------------------------------------


def test_the_five_routes_are_registered(rig: Rig) -> None:
    found = rig.h.app.openapi()["paths"]
    wanted = {
        "/projects/{project}/registers": "list_registers",
        "/projects/{project}/registers/{slug}": "list_register",
        "/projects/{project}/registers/{slug}/export": "export_register",
        "/projects/{project}/registers/{slug}/records/{key}": "get_register_record",
        "/projects/{project}/registers/{slug}/options/{command}/{field}": "list_register_options",
    }
    for path, operation in wanted.items():
        assert found[path]["get"]["operationId"] == operation
        assert found[path]["get"]["tags"] == ["registers"]


def test_no_token_is_401_on_each_route(rig: Rig) -> None:
    for path in paths(rig):
        assert rig.get(None, path).status_code == 401, path


def test_the_bare_path_describes_the_registers_the_caller_may_view(rig: Rig) -> None:
    found = {r["slug"]: r for r in rig.ok("rob", ROOT)}
    one = found["scaffolds"]
    assert one["label"] == "scaffolds"
    assert [li["name"] for li in one["lists"]] == ["all", "due"]
    assert {f["name"]: f["kind"] for f in one["filters"]} == {
        "state": "choice",
        "tag": "choice",
        "overdue": "flag",
    }
    tag = next(f for f in one["filters"] if f["name"] == "tag")
    assert tag["choices"] == ["green", "yellow", "red"]
    assert {"key", "subject", "state"} <= {c["name"] for c in one["columns"]}


# --- against the old scaffold routes ------------------------------------------------------------


@pytest.mark.parametrize("who", ["rob", "dora"])
@pytest.mark.parametrize(
    "old, new",
    [
        ({}, []),
        ({"state": "Inspected"}, ["state:Inspected"]),
        ({"state": "In Use"}, ["state:In Use"]),
        ({"tag": "green"}, ["tag:green"]),
        ({"overdue": "true"}, ["overdue:true"]),
        ({"tag": "yellow", "overdue": "true"}, ["tag:yellow", "overdue:true"]),
    ],
)
def test_the_list_equals_the_old_list(
    rig: Rig, who: str, old: dict[str, str], new: list[str]
) -> None:
    before = rig.ok(who, OLD, **old)
    after = rig.ok(who, LIST, filter=new)
    assert after["total"] == before["total"]
    assert [shared(r) for r in after["rows"]] == [shared(r) for r in before["rows"]]


def test_the_due_list_equals_the_old_due_route(rig: Rig) -> None:
    for who in ("rob", "dora"):
        before = [r["key"] for r in rig.ok(who, DUE)]
        assert before == [r["key"] for r in rig.ok(who, LIST, list="due")["rows"]]


def test_limit_and_offset_page_the_rows(rig: Rig) -> None:
    every = [r["key"] for r in rig.ok("rob", LIST)["rows"]]
    page = rig.ok("rob", LIST, limit=2, offset=1)
    assert page["total"] == 6 and [r["key"] for r in page["rows"]] == every[1:3]
    assert rig.ok("rob", LIST, limit=0)["rows"] != []
    assert rig.ok("rob", LIST, offset=10**30)["rows"] == []


def test_the_detail_equals_the_old_detail(rig: Rig) -> None:
    key = rig.s.keys["in_use"]
    before = rig.ok("rob", f"{OLD}/{key}")
    after = rig.ok("rob", record_path(key))
    assert shared(after["row"]) == shared(before["row"])
    assert after["row"]["version"] == before["version"]
    assert after["row"]["inspection_count"] == before["inspection_count"] == 2
    names = ("key", "inspected_on", "inspector", "result", "tag", "note")
    assert [{n: c[n] for n in names} for c in after["children"]["inspections"]] == [
        {n: c[n] for n in names} for c in before["inspections"]
    ]


def test_the_export_starts_with_the_old_columns_and_carries_the_headers(rig: Rig) -> None:
    for fmt, media in (("csv", "text/csv"), ("jsonl", "application/x-ndjson")):
        new = rig.get("rob", EXPORT, format=fmt)
        old = rig.get("rob", "/projects/P123/scaffold-export", format=fmt)
        assert new.status_code == 200
        assert new.headers["content-type"].startswith(media)
        assert new.headers["content-disposition"] == f"attachment; filename=scaffolds-P123.{fmt}"
        if fmt == "csv":
            after = list(csv.DictReader(io.StringIO(new.text)))
            before = list(csv.DictReader(io.StringIO(old.text)))
            assert "id" not in after[0]
        else:
            after = [json.loads(line) for line in new.text.splitlines()]
            before = [json.loads(line) for line in old.text.splitlines()]
        assert tuple(after[0])[:12] == tuple(EXPORT_COLUMNS)[:12]
        assert [{n: r[n] for n in list(EXPORT_COLUMNS)[:12]} for r in after] == [
            {n: r[n] for n in list(EXPORT_COLUMNS)[:12]} for r in before
        ]
    assert "'=SUM(A1)" in rig.get("rob", EXPORT).text


def test_the_export_takes_the_list_and_the_filters(rig: Rig) -> None:
    text = rig.get("rob", EXPORT, format="jsonl", list="due", filter=["tag:green"]).text
    assert [json.loads(line)["key"] for line in text.splitlines()] == [rig.s.keys["inspected"]]


def test_an_admin_of_an_odd_project_name_gets_a_plain_file_name(rig: Rig) -> None:
    response = rig.get("ada", "/projects/P%C3%A9%22/registers/scaffolds/export")
    assert response.status_code == 200
    assert response.headers["content-disposition"] == "attachment; filename=scaffolds-P__.csv"


# --- refusals -----------------------------------------------------------------------------------


def test_an_unknown_slug_is_404_register_not_found(rig: Rig) -> None:
    for path in (
        f"{ROOT}/nothing",
        f"{ROOT}/nothing/export",
        f"{ROOT}/nothing/records/{rig.s.keys['inspected']}",
        f"{ROOT}/nothing/options/RegisterScaffold/request_id",
    ):
        response = rig.get("uma", path)
        assert response.status_code == 404, path
        assert response.json() == {"error": "register_not_found", "message": "no such register"}


@pytest.mark.parametrize(
    "params, text",
    [
        ({"list": "zzz"}, "unknown list"),
        ({"filter": ["zzz:1"]}, "unknown filter"),
        ({"filter": ["location:Unit 1"]}, "unknown filter"),
        ({"filter": ["tag:blue"]}, "unknown filter value"),
        ({"filter": ["tag"]}, "unknown filter value"),
        ({"filter": ["overdue:yes"]}, "a flag filter is true or false"),
        ({"filter": ["tag:green", "tag:red"]}, "a filter is given twice"),
    ],
)
def test_a_bad_list_or_filter_is_422_with_the_fixed_text(
    rig: Rig, params: dict[str, Any], text: str
) -> None:
    for path in (LIST, EXPORT):
        response = rig.get("uma", path, **params)
        assert response.status_code == 422, path
        assert response.json() == {"error": "invalid_argument", "message": text}


def test_an_unknown_export_format_is_422(rig: Rig) -> None:
    response = rig.get("uma", EXPORT, format="xml")
    assert response.status_code == 422
    assert response.json()["message"] == "unknown export format"


def test_a_hidden_record_answers_as_an_invented_key(rig: Rig) -> None:
    hidden = rig.get("rob", record_path(rig.s.keys["hidden"]))
    missing = rig.get("rob", record_path(MISSING))
    other = rig.get("rob", f"/projects/P999/registers/scaffolds/records/{rig.s.keys['inspected']}")
    slashed = rig.get("rob", record_path("a/b"))
    assert hidden.status_code == missing.status_code == other.status_code == 404
    assert hidden.json() == missing.json() == other.json() == slashed.json()
    assert hidden.json() == {"error": "record_not_found", "message": "no such record"}
    assert rig.ok("dora", record_path(rig.s.keys["hidden"]))["row"]["key"] == rig.s.keys["hidden"]


def test_the_view_word_is_asked_before_anything_is_read(rig: Rig) -> None:
    with scaffold_register(view_word="scaffold.tag.green"):  # a controller's word
        for path in (LIST, EXPORT, record_path(rig.s.keys["inspected"]), record_path(MISSING)):
            response = rig.get("uma", path, list="zzz")
            assert response.status_code == 403, path
            assert response.json()["error"] == "forbidden"
        assert "scaffolds" not in [r["slug"] for r in rig.ok("uma", ROOT)]
        assert rig.ok("sue", LIST)["total"] == 6
        assert "scaffolds" in [r["slug"] for r in rig.ok("sue", ROOT)]
        # the picker asks for the command's word, not the register's
        assert rig.get("uma", OPTIONS).status_code == 200


# --- agents -------------------------------------------------------------------------------------


def test_an_agent_is_refused_a_register_that_is_not_open_to_it(rig: Rig) -> None:
    for path in paths(rig)[1:]:
        response = rig.get("bot", path)
        assert response.status_code == 403, path
        assert response.json() == {
            "error": "forbidden",
            "message": "this register is not open to agents",
        }
    # the system register of completions says agent_read (P2-COMPLETIONS S2), as the crew register
    # does (P2-RT2A S7a); no scaffold one
    assert [r["slug"] for r in rig.ok("bot", ROOT)] == ["crews", "systems"]
    assert rig.get("bot", record_path(MISSING)).status_code == 403


def test_an_agent_reads_a_register_that_is_open_and_still_nothing_hidden(rig: Rig) -> None:
    with scaffold_register(agent_read=True):
        assert [r["slug"] for r in rig.ok("bot", ROOT)] == ["crews", "systems", "scaffolds"]
        assert rig.ok("bot", LIST)["total"] == 6
        assert rig.get("bot", EXPORT).status_code == 200
        assert rig.get("bot", record_path(rig.s.keys["inspected"])).status_code == 200
        assert rig.get("bot", record_path(rig.s.keys["hidden"])).status_code == 404
        assert rig.get("bot", OPTIONS).status_code == 200


# --- the picker ---------------------------------------------------------------------------------


def test_the_picker_offers_the_requests_the_caller_may_read(rig: Rig) -> None:
    for_uma = rig.ok("uma", OPTIONS)
    assert for_uma and set(for_uma[0]) == {"id", "key", "title"}
    for_dora = rig.ok("dora", OPTIONS)
    assert len(for_dora) == len(for_uma) + 1  # the request that serves the restricted record
    first = for_uma[0]
    assert first in rig.ok("uma", OPTIONS, q=first["key"])
    assert rig.ok("uma", OPTIONS, q="no such title") == []
    assert rig.ok("uma", OPTIONS, q="x" * 60_000) == []


def test_the_picker_needs_the_commands_word(rig: Rig) -> None:
    assert rig.ok("vera", LIST)["total"] == 6  # a viewer of scaffold lists
    response = rig.get("vera", OPTIONS)
    assert response.status_code == 403
    assert "RegisterScaffold" in response.json()["message"]


def test_without_the_read_word_of_requisitions_there_is_no_option(
    rig: Rig, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = module_roles.holds_word

    def holds(conn: Any, holder: Any, *, scope: str, module: str, word: str) -> bool:
        if module == "requisitions":
            return False
        return real(conn, holder, scope=scope, module=module, word=word)

    monkeypatch.setattr("tl_core.kit.offers.holds_word", holds)
    assert rig.ok("uma", OPTIONS) == []


@pytest.mark.parametrize(
    "tail",
    [
        "RegisterScaffold/title",
        "RegisterScaffold/zzz",
        "ErectScaffold/scaffold",
        "NoSuchCommand/request_id",
        "RaiseRequisition/request_id",
    ],
)
def test_the_picker_is_404_but_for_a_record_input_of_the_registers_command(
    rig: Rig, tail: str
) -> None:
    response = rig.get("uma", f"{LIST}/options/{tail}")
    assert response.status_code == 404
    assert response.json() == {"error": "not_found", "message": "no such input"}
