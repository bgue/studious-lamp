"""``WebReadClient``: the server's own read functions behind the terminal's read method names.

Every method of the client mirrors one JSON route (``MIRRORS``: method name -> ``operation_id``) and
calls that route's function with the caller's actor and viewer. A page can therefore show nothing
the JSON route would not. Twin tickets raise the number pinned here in their own ticket.
"""

from __future__ import annotations

import functools
import importlib
import inspect
import json
import re
from datetime import date
from typing import Any
from unittest import mock

import pytest
from pydantic_core import to_jsonable_python
from tl_api.errors import body_for
from tl_core.auth.errors import ForbiddenError
from tl_web import present
from tl_web.reads import MIRRORS, UnsupportedRead, WebReadClient

P = "P123"
SCOPE = "project:P123"
#: Public attributes of ``WebReadClient`` that are not reads (none today).
#: ``assignment_acts`` reads nothing new: it says which act the caller may do on rows that
#: ``list_assignments`` and its like have already answered.
NOT_READS: frozenset[str] = frozenset({"assignment_acts", "open_step_keys", "working_steps"})
#: Reads of one awp record: this world holds none, so the route and the mirror both refuse (404).
ABSENT = frozenset(
    {
        "get_cwp",
        "get_iwp",
        "get_iwp_readiness",
        "get_form_template_version",
        "get_form_for_record",
        "get_form_submission",
        "list_iwp_scope",
        "get_constraint",
        "get_requisition",
        "get_work_order",
        "get_model",
        "get_wbs_node",
        "get_path",
        "get_materials_lot",
        "get_materials_receipt",
        "get_materials_mto_line",
        "get_traveler",
        "preview_reconfiguration",
        "get_assignment",
        "get_register_record",
        "get_inspection",
        "get_permit",
        "list_gas_tests",
        "get_weekly_plan",
        "get_awp_look_ahead",
        "get_tag",
    }
)
#: Reads of one record the world holds but this reader may not see: the route and the mirror 404.
ABSENT_FOR = {"bob": frozenset({"get_commercial"})}


#: Reads the generic comparison skips: ``referrers`` needs the cursor key and navigation on, so it
#: is walked in ``test_web_reads_referrers.py``.
# ``export_register`` answers text, not JSON: compared byte for byte in ``test_registers.py``
SKIPPED_BY_COMPARISON: frozenset[str] = frozenset({"referrers", "export_register"})


def public_methods() -> set[str]:
    return {
        name
        for name, member in vars(WebReadClient).items()
        if not name.startswith("_") and callable(member)
    }


def dropping_none(value: Any) -> Any:
    """JSON with the null members left out (the API leaves them out of some bodies)."""
    if isinstance(value, dict):
        return {k: dropping_none(v) for k, v in value.items() if v is not None}
    if isinstance(value, list):
        return [dropping_none(v) for v in value]
    return value


def as_json(value: Any) -> Any:
    return dropping_none(json.loads(json.dumps(to_jsonable_python(value), sort_keys=True)))


# --- the table ----------------------------------------------------------------------------------


def test_the_mirror_count_is_pinned(k: Any) -> None:
    assert len(MIRRORS) == 95, (
        "MIRRORS in tl_web/reads.py changed size: twin tickets raise this number in their own "
        "ticket (and add the read to this test's CASES)"
    )


def test_the_two_reads_of_the_record_screen_have_their_rows() -> None:
    assert MIRRORS["conformance"] == "get_conformance"
    assert MIRRORS["trace"] == "get_record_trace"


def test_every_key_is_a_public_method_and_every_method_is_a_key() -> None:
    assert set(MIRRORS) <= public_methods(), sorted(set(MIRRORS) - public_methods())
    assert public_methods() - NOT_READS == set(MIRRORS), sorted(public_methods() ^ set(MIRRORS))


def test_every_value_is_a_route_function_of_tl_api_routes(world: Any, k: Any) -> None:
    by_operation: dict[str, Any] = {}
    for _, route in k.iter_routes(world.app.routes):
        operation = getattr(route, "operation_id", None)
        if operation:
            by_operation[operation] = route
    for method, operation in MIRRORS.items():
        route = by_operation.get(operation)
        assert route is not None, f"{method}: no route with operation_id {operation}"
        assert route.endpoint.__module__.startswith(
            (
                "tl_api.routes.",
                "tl_mod_forms.routes",
                "tl_mod_models.routes",
                "tl_mod_permits.routes",
            )
        ), (method, route.endpoint)


# --- the reads equal the JSON routes ------------------------------------------------------------


def cases(w: Any) -> dict[str, tuple[tuple[Any, ...], dict[str, Any], dict[str, Any]]]:
    """method -> (args, kwargs, path and query parameters of the JSON route)."""
    rfi, item, doc = w.ids["open_rfi"], w.ids["open"], w.ids["open_document"]
    return {
        "list_rfis": ((P,), {}, {"project": P}),
        "get_rfi": (
            (P, w.numbers["open_rfi"]),
            {},
            {"project": P, "number": w.numbers["open_rfi"]},
        ),
        "list_correspondence": ((P,), {}, {"project": P}),
        "get_correspondence": (
            (P, w.numbers["open"]),
            {},
            {"project": P, "number": w.numbers["open"]},
        ),
        "list_documents": ((P,), {}, {"project": P}),
        "get_document": ((P, "ISO-9002"), {}, {"project": P, "number": "ISO-9002"}),
        "list_clocks": ((P,), {}, {"project": P}),
        "get_clock": (
            (P, w.hidden.extra_ids["open_clock"]),
            {},
            {"project": P, "clock_id": w.hidden.extra_ids["open_clock"]},
        ),
        "list_correspondence_domains": ((P,), {}, {"project": P}),
        "form_metadata": (
            (SCOPE, "correspondence.TechnicalItem", rfi),
            {},
            {"scope": SCOPE, "record_type": "correspondence.TechnicalItem", "record_id": rfi},
        ),
        "workflow_status": ((rfi,), {}, {"record_id": rfi}),
        "allowed_actions": ((rfi,), {}, {"record_id": rfi}),
        "history": ((item,), {}, {"record_id": item}),
        "links_of": ((item,), {}, {"record_id": item}),
        "link_counts": (([item, rfi],), {}, {"record_id": [item, rfi]}),
        "list_record_files": (
            (item,),
            {},
            {"record_id": item, "scope": SCOPE, "current_only": "true"},
        ),
        "file_info": (
            (SCOPE, w.hidden.extra_ids["open_file"]),
            {},
            {"file_id": w.hidden.extra_ids["open_file"], "scope": SCOPE},
        ),
        "thread_page": ((item,), {}, {"record_id": item}),
        "get_record": ((SCOPE, w.numbers["open"]), {}, {"scope": SCOPE, "key": w.numbers["open"]}),
        "get_record_by_id": ((doc,), {}, {"record_id": doc}),
        "conformance": ((rfi,), {}, {"record_id": rfi}),
        "trace": ((item,), {}, {"record_id": item}),
        "list_accounts": ((), {}, {}),
        "list_cwps": ((P,), {}, {"project": P}),
        "get_cwp": ((P, "CWP-1"), {}, {"project": P, "number": "CWP-1"}),
        "list_cwas": ((P,), {}, {"project": P}),
        "wbs_tree": ((P,), {}, {"project": P}),
        "get_wbs_node": ((P, "1.1"), {}, {"project": P, "code": "1.1"}),
        "get_path": ((P,), {}, {"project": P}),
        "list_path_versions": ((P,), {}, {"project": P}),
        "list_packages": ((P,), {}, {"project": P}),
        "list_materials_stock": ((P,), {}, {"project": P}),
        "get_materials_lot": ((P, "LOT-1"), {}, {"project": P, "key": "LOT-1"}),
        "list_materials_movements": ((P,), {}, {"project": P}),
        "list_materials_receipts": ((P,), {}, {"project": P}),
        "get_materials_receipt": ((P, "GR-1"), {}, {"project": P, "number": "GR-1"}),
        "list_materials_locations": ((P,), {}, {"project": P}),
        "list_materials_mto_lines": ((P,), {}, {"project": P}),
        "get_materials_mto_line": ((P, "MTO-1"), {}, {"project": P, "key": "MTO-1"}),
        "list_materials_items": ((), {"project": P}, {"project": P}),
        "list_materials_item_projects": (("ITEM-1",), {}, {"code": "ITEM-1"}),
        "list_iwps": ((P,), {}, {"project": P}),
        "get_iwp": ((P, "P123-IWP-PIP-0001"), {}, {"project": P, "number": "P123-IWP-PIP-0001"}),
        "list_iwp_scope": (
            (P, "P123-IWP-PIP-0001"),
            {},
            {"project": P, "number": "P123-IWP-PIP-0001"},
        ),
        "list_constraints": ((P,), {}, {"project": P}),
        "get_constraint": ((P, "P123-CON-0001"), {}, {"project": P, "key": "P123-CON-0001"}),
        "get_iwp_readiness": (
            (P, "P123-IWP-PIP-0001"),
            {},
            {"project": P, "number": "P123-IWP-PIP-0001"},
        ),
        "list_form_templates": ((), {}, {}),
        "get_form_template_version": (("TPL-0001", 1), {}, {"key": "TPL-0001", "version": 1}),
        "get_form_for_record": ((P, "P123-INS-0001"), {}, {"project": P, "key": "P123-INS-0001"}),
        "list_form_submissions": ((P,), {}, {"project": P}),
        "list_my_forms": ((P,), {}, {"project": P}),
        "get_form_submission": ((P, "P123-FRM-0001"), {}, {"project": P, "key": "P123-FRM-0001"}),
        "get_setting": (
            ("ui.people_source",),
            {"project": P},
            {"key": "ui.people_source", "project": P},
        ),
        "project_people": ((P,), {}, {"project": P}),
        "list_requisitions": ((P,), {}, {"project": P}),
        "get_requisition": (
            (P, "P123-REQ-LAB-9999"),
            {},
            {"project": P, "key": "P123-REQ-LAB-9999"},
        ),
        "list_work_orders": ((P,), {}, {"project": P}),
        "get_work_order": ((P, "P123-WO-9999"), {}, {"project": P, "key": "P123-WO-9999"}),
        "list_models": ((P,), {}, {"project": P}),
        "get_model": ((P, "MOD-NOT-A-MODEL"), {}, {"project": P, "model_id": "MOD-NOT-A-MODEL"}),
        "locations": ((w.ids["open"],), {}, {"record_id": w.ids["open"]}),
        "list_travelers": ((P,), {}, {"project": P}),
        "get_traveler": ((P, "P123-TRV-9999"), {}, {"project": P, "key": "P123-TRV-9999"}),
        "preview_reconfiguration": (
            (P, "P123-TRV-9999"),
            {"target_version": 2},
            {"project": P, "key": "P123-TRV-9999", "target_version": 2},
        ),
        "list_reconfiguration_due": ((P,), {}, {"project": P}),
        "list_assignments": ((P,), {}, {"project": P}),
        "get_assignment": ((P, "P123-ASG-9999"), {}, {"project": P, "key": "P123-ASG-9999"}),
        "my_work_today": ((P,), {}, {"project": P}),
        "my_roles": ((SCOPE,), {}, {"project": SCOPE}),
        "list_registers": ((P,), {}, {"project": P}),
        "list_register": ((P, "scaffolds"), {}, {"project": P, "slug": "scaffolds"}),
        "get_register_record": (
            (P, "scaffolds", "P123-SCF-9999"),
            {},
            {"project": P, "slug": "scaffolds", "key": "P123-SCF-9999"},
        ),
        "list_inspections": ((P,), {}, {"project": P}),
        "get_inspection": (
            (P, "P123-INS-9999"),
            {},
            {"project": P, "key": "P123-INS-9999"},
        ),
        "list_permits": ((P,), {}, {"project": P}),
        "get_permit_board": ((P,), {}, {"project": P}),
        "get_permit": ((P, "P123-PTW-9999"), {}, {"project": P, "key": "P123-PTW-9999"}),
        "list_gas_tests": ((P, "P123-PTW-9999"), {}, {"project": P, "key": "P123-PTW-9999"}),
        "feed_page": ((SCOPE,), {}, {"scope": SCOPE}),
        "list_proposals": ((SCOPE,), {}, {"scope": SCOPE}),
        "get_proposal": (
            (w.hidden.extra_ids["open_proposal"],),
            {"scope": SCOPE},
            {"proposal_id": w.hidden.extra_ids["open_proposal"], "scope": SCOPE},
        ),
        "list_weekly_plans": ((P,), {}, {"project": P}),
        "get_weekly_plan": ((P, "2026-W01"), {}, {"project": P, "week": "2026-W01"}),
        "list_miss_reasons": ((P,), {}, {"project": P}),
        "get_awp_look_ahead": ((P, "NOSCHED"), {}, {"project": P, "schedule": "NOSCHED"}),
        "list_commercial": ((P,), {}, {"project": P}),
        "get_commercial": (
            (P, w.numbers["commercial"]),
            {},
            {"project": P, "number": w.numbers["commercial"]},
        ),
        "list_tags": ((P,), {}, {"project": P}),
        "get_tag": ((P, "P-9999"), {}, {"project": P, "number": "P-9999"}),
        "list_schedules": ((P,), {}, {"project": P}),
        "register_options": (
            (P, "RegisterScaffold", "request_id"),
            {},
            {
                "project": P,
                "slug": "scaffolds",
                "command": "RegisterScaffold",
                "field": "request_id",
            },
        ),
    }


def json_path(world: Any, method: str, params: dict[str, Any]) -> tuple[str, dict[str, Any]]:
    """The path of the route behind ``method`` and the query that is left over."""
    operation = MIRRORS[method]
    for path, ops in world.app.openapi()["paths"].items():
        for op in ops.values():
            if op.get("operationId") == operation:
                names = set(re.findall(r"\{(\w+)\}", path))
                filled = path.format(**{n: params[n] for n in names})
                return filled, {k: v for k, v in params.items() if k not in names}
    raise AssertionError(f"no route for {operation}")


@pytest.mark.parametrize("reader", ["boss", "bob"])
def test_each_mirror_returns_what_the_json_route_returns_for_the_same_viewer(
    world: Any, reader: str
) -> None:
    client = world.reads(reader)
    api = world.api(reader)
    table = cases(world)
    covered = set(table) | {"list_code_lists"} | SKIPPED_BY_COMPARISON
    assert covered == set(MIRRORS), "a mirror has no case here"
    for method, (args, kwargs, params) in table.items():
        if method == "list_accounts" and reader != "boss":
            continue  # the plain user is refused (test below)
        path, query = json_path(world, method, params)
        sent = api.get(path, params=query)
        if method in ABSENT or method in ABSENT_FOR.get(reader, ()):
            assert sent.status_code == 404, f"{reader} {method}: {sent.status_code}"
            with pytest.raises(Exception, match="no "):
                getattr(client, method)(*args, **kwargs)
            continue
        assert sent.status_code == 200, f"{reader} {method}: {sent.status_code} {sent.text[:200]}"
        got = as_json(getattr(client, method)(*args, **kwargs))
        assert got == dropping_none(sent.json()), f"{reader} {method} differs from {path}"


@pytest.mark.parametrize("reader", ["boss", "bob"])
def test_list_code_lists_is_every_list_with_its_usable_values(world: Any, reader: str) -> None:
    lists = world.reads(reader).list_code_lists(SCOPE)
    api = world.api(reader)
    standards = api.get("/standards", params={"kind": "code_list"})
    assert standards.status_code == 200
    names = {str(s["code"]) for s in standards.json()}
    assert set(lists) == names
    for name, values in lists.items():
        sent = api.get(f"/code-lists/{name}/values", params={"project": P})
        assert values == {str(v["code"]): str(v["label"]) for v in sent.json()}, name


def test_get_form_for_record_takes_the_stage_query_of_its_route(world: Any) -> None:
    """The one mirror row, called a second time with a stage (P2-SITEFORMS S9): the same route,
    the same query, the same 404."""
    from tl_mod_forms import routes as forms_routes

    key = "P123-INS-0001"
    sent = world.api("bob").get("/forms/for/" + key, params={"project": P, "stage": "sign_on"})
    assert sent.status_code == 404
    with mock.patch.object(
        forms_routes, "get_form_for_record", wraps=forms_routes.get_form_for_record
    ) as spy:
        with pytest.raises(Exception, match="no "):
            world.reads("bob").get_form_for_record(P, key, "sign_on")
        with pytest.raises(Exception, match="no "):
            world.reads("bob").get_form_for_record(P, key)
    assert [c.kwargs["stage"] for c in spy.call_args_list] == ["sign_on", None]
    assert MIRRORS["get_form_for_record"] == "get_form_for_record"


def test_a_plain_user_may_not_list_accounts_and_an_admin_may(world: Any) -> None:
    with pytest.raises(ForbiddenError):
        world.reads("bob").list_accounts()
    assert len(world.reads("boss").list_accounts()) >= 5


def test_the_agent_is_refused_the_project_people_read_as_the_json_route_refuses_it(
    world: Any,
) -> None:
    sent = world.api("bot").get(f"/projects/{P}/people")
    assert sent.status_code == 403
    with pytest.raises(Exception) as caught:
        world.reads("bot").project_people(P)
    mapped = body_for(caught.value)
    assert mapped is not None and mapped[0] == sent.status_code
    assert (mapped[1].error, mapped[1].message) == (sent.json()["error"], sent.json()["message"])


@pytest.mark.parametrize("reader", ["boss", "ctl", "bob"])
def test_list_rfis_rows_and_count_equal_the_json_rows(world: Any, reader: str) -> None:
    mine = world.reads(reader).list_rfis(P)
    route = world.api(reader).get(f"/projects/{P}/rfis").json()
    assert [r.number for r in mine.lines] == [r["number"] for r in route["lines"]]
    assert mine.total == route["total"] == len(mine.lines)


def test_a_plain_users_rows_and_count_leave_the_hidden_out(world: Any) -> None:
    admin = [r.number for r in world.reads("boss").list_rfis(P).lines]
    plain = world.reads("bob").list_rfis(P)
    numbers = [r.number for r in plain.lines]
    assert world.numbers["restricted_rfi"] in admin
    for hidden in ("secret_rfi", "restricted_rfi"):
        assert world.numbers[hidden] not in numbers
    assert plain.total == len(plain.lines) == len(admin) - 1  # only the restricted one differs


def test_a_hidden_rfi_and_an_unknown_one_raise_the_same_error(world: Any) -> None:
    errors = []
    for number in (world.numbers["secret_rfi"], "P123-RFI-9999"):
        with pytest.raises(Exception) as caught:
            world.reads("bob").get_rfi(P, number)
        errors.append((type(caught.value), str(caught.value).replace(number, "N")))
    assert errors[0] == errors[1]
    sent = world.api("bob").get(f"/projects/{P}/rfis/{world.numbers['secret_rfi']}")
    assert sent.status_code == 404
    assert world.reads("bob").get_record_by_id(world.ids["secret_rfi"]) is None


def test_the_three_reads_that_answer_none_or_empty_do_so_for_a_hidden_record(world: Any) -> None:
    bob = world.reads("bob")
    hidden = world.ids["restricted"]
    assert bob.get_record_by_id(hidden) is None
    assert bob.get_record(SCOPE, world.numbers["restricted"]) is None
    assert bob.history(hidden) == []
    assert bob.list_record_files(hidden) == []
    with pytest.raises(Exception) as caught:  # file_info raises the route's 404
        bob.file_info(SCOPE, world.hidden.extra_ids["restricted_file"])
    mapped = body_for(caught.value)
    assert mapped is not None and mapped[0] == 404


@pytest.mark.parametrize("name", ["list_records", "get_schedule", "nope", "__nope__"])
def test_any_other_read_raises_unsupported_read(world: Any, name: str) -> None:
    client = world.reads("bob")
    with pytest.raises(UnsupportedRead) as caught:
        getattr(client, name)
    assert isinstance(caught.value, AttributeError) and caught.value.name == name


def test_not_implemented_and_mapped_errors_pass_through(world: Any) -> None:
    client = world.reads("bob")

    def not_there(**_: Any) -> Any:
        raise NotImplementedError("not installed")

    with mock.patch("tl_web.reads.links_routes.get_record_trace", not_there):
        with pytest.raises(NotImplementedError):
            client.trace(world.ids["open"])
    with pytest.raises(Exception) as caught:
        client.get_correspondence(P, "P123-COR-9999")
    assert body_for(caught.value) is not None  # the table maps it: the page shows its text


def test_the_renderers_run_over_the_seeded_records_with_no_unsupported_read(world: Any) -> None:
    from tl_tui import details, labels_load

    raised: list[str] = []
    original = WebReadClient.__getattr__

    def watch(self: WebReadClient, name: str) -> Any:
        try:
            return original(self, name)
        except UnsupportedRead:
            raised.append(name)
            raise

    client = world.reads("bob")
    with mock.patch.object(WebReadClient, "__getattr__", watch):
        as_client = present.as_client(client)
        labels = labels_load.load_labels(as_client, SCOPE, ("correspondence.TechnicalItem",))
        for key in (world.numbers["open_rfi"], world.numbers["open"], "ISO-9002"):
            record = client.get_record(SCOPE, key)
            assert record is not None, key
            rows = details.details_for(as_client, P, record, labels, present.display.DisplayMode())
            assert len(rows) > 0, key
            assert not any(r.label == details.NOTE_LABEL for r in rows), f"{key}: renderer failed"
    assert not raised, f"UnsupportedRead raised for {raised}"


def test_my_work_today_with_a_day_equals_the_json_route_for_boss(world: Any) -> None:
    sent = world.api("boss").get(f"/projects/{P}/my-work", params={"today": "2026-12-02"})
    assert sent.status_code == 200, sent.text[:200]
    got = world.reads("boss").my_work_today(P, today=date(2026, 12, 2))
    assert as_json(got) == dropping_none(sent.json())


# --- the requisition and work order reads (P2-VP1-S1), over a world that holds some ---------------


@pytest.mark.parametrize("reader", ["boss", "ctl", "bob"])
def test_the_four_requisition_mirrors_equal_the_json_routes_for_the_same_viewer(
    req_world_ro: Any, reader: str
) -> None:
    rw = req_world_ro
    client = rw.world.reads(reader)
    api = rw.world.api(reader)

    def route(path: str, **params: Any) -> Any:
        sent = api.get(path, params=params or None)
        assert sent.status_code == 200, (reader, path, sent.text[:200])
        return dropping_none(sent.json())

    assert as_json(client.list_requisitions(P)) == route(f"/projects/{P}/requisitions")
    kinds = client.list_requisitions(P, kind="labor", state="Approved", limit=5)
    assert as_json(kinds) == route(
        f"/projects/{P}/requisitions", kind="labor", state="Approved", limit=5
    )
    by_for = client.list_requisitions(P, for_key=rw.iwp_key["open"])
    assert as_json(by_for) == route(f"/projects/{P}/requisitions", **{"for": rw.iwp_key["open"]})
    assert [r.key for r in by_for.rows] == [rw.req["open"]]
    by_who = client.list_requisitions(P, requester="user:rob")
    assert as_json(by_who) == route(f"/projects/{P}/requisitions", requester="user:rob")
    assert as_json(client.list_work_orders(P)) == route(f"/projects/{P}/work-orders")
    assert as_json(client.list_work_orders(P, state="Open")) == route(
        f"/projects/{P}/work-orders", state="Open"
    )
    for name in ("open", "approved"):
        got = as_json(client.get_requisition(P, rw.req[name]))
        assert got == route(f"/projects/{P}/requisitions/{rw.req[name]}")
    assert as_json(client.get_work_order(P, rw.wo["approved"])) == route(
        f"/projects/{P}/work-orders/{rw.wo['approved']}"
    )


@pytest.mark.parametrize("reader", ["boss", "ctl", "bob"])
def test_a_hidden_requisition_and_work_order_raise_what_the_json_route_says_or_are_read(
    req_world_ro: Any, reader: str
) -> None:
    rw = req_world_ro
    client = rw.world.reads(reader)
    api = rw.world.api(reader)
    cleared = reader != "bob"
    for read, path, key, never in (
        (client.get_requisition, "requisitions", rw.req["hidden"], "P123-REQ-LAB-9999"),
        (client.get_work_order, "work-orders", rw.wo["hidden"], "P123-WO-9999"),
    ):
        sent = api.get(f"/projects/{P}/{path}/{key}")
        if cleared:
            assert sent.status_code == 200 and as_json(read(P, key)) == dropping_none(sent.json())
            continue
        assert sent.status_code == 404
        with pytest.raises(Exception) as hidden:
            read(P, key)
        with pytest.raises(Exception) as missing:
            read(P, never)
        mapped = body_for(hidden.value)
        assert mapped is not None and mapped[0] == 404
        assert str(hidden.value).replace(key, "K") == str(missing.value).replace(never, "K")


def test_a_person_without_the_view_word_and_an_agent_are_refused_as_the_json_route_refuses(
    req_world_ro: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The mirror runs the route's own word check (``requisitions.view`` on the project), not just
    its function: the route's ``Reader`` is a dependency a direct call would skip."""
    from tl_core.auth import module_roles

    rw = req_world_ro
    real = module_roles.holds_word

    def without_word(conn: Any, holder: Any, **kwargs: Any) -> bool:
        return False if holder.actor == "user:vic" else real(conn, holder, **kwargs)

    monkeypatch.setattr(module_roles, "holds_word", without_word)
    for who in ("vic", "bot"):
        req, wo = rw.req["open"], rw.wo["approved"]
        for method, args, path in (
            ("list_requisitions", (P,), f"/projects/{P}/requisitions"),
            ("get_requisition", (P, req), f"/projects/{P}/requisitions/{req}"),
            ("list_work_orders", (P,), f"/projects/{P}/work-orders"),
            ("get_work_order", (P, wo), f"/projects/{P}/work-orders/{wo}"),
        ):
            sent = rw.world.api(who).get(path)
            assert sent.status_code == 403, (who, method)
            with pytest.raises(Exception) as caught:
                getattr(rw.world.reads(who), method)(*args)
            mapped = body_for(caught.value)
            assert mapped is not None and mapped[0] == 403, (who, method)
            assert mapped[1].message == sent.json()["message"], (who, method)


# --- locations (P2-MOD2) ------------------------------------------------------------------------


def test_an_unknown_and_a_hidden_record_raise_the_same_error_and_the_json_route_404s(
    world: Any,
) -> None:
    bob = world.reads("bob")
    api = world.api("bob")
    answers: list[tuple[str, int, str]] = []
    for record_id in ("REC-NOT-A-RECORD", world.ids["restricted"]):
        with pytest.raises(Exception) as caught:
            bob.locations(record_id)
        mapped = body_for(caught.value)
        assert mapped is not None and mapped[1].error == "record_not_found", record_id
        answers.append((str(caught.value).replace(record_id, "<id>"), mapped[0], mapped[1].error))
        assert api.get(f"/records/{record_id}/locations").status_code == 404, record_id
    assert answers[0] == answers[1], answers


def test_the_agent_mirror_answers_as_the_json_route_does(world: Any) -> None:
    record_id = world.ids["open"]
    sent = world.api("bot").get(f"/records/{record_id}/locations")
    if sent.status_code == 200:
        found = world.reads("bot").locations(record_id)
        assert as_json(found) == as_json(sent.json())
    else:
        with pytest.raises(Exception) as caught:
            world.reads("bot").locations(record_id)
        mapped = body_for(caught.value)
        assert mapped is not None and mapped[0] == sent.status_code, sent.status_code


def test_kinds_and_limit_reach_the_route(world: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    import tl_api.routes.locations as locations_module

    record_id = world.ids["open"]
    seen: list[tuple[Any, Any, Any]] = []
    delegate = locations_module.read_locations

    def recording(uow: Any, principal: Any, rid: str, kinds: Any, limit: Any, cursor: Any) -> Any:
        seen.append((kinds, limit, cursor))
        return delegate(uow, principal, rid, kinds, limit, cursor)

    monkeypatch.setattr(locations_module, "read_locations", recording)
    found = world.reads("boss").locations(record_id, kinds=["model"], limit=1, cursor=None)
    assert seen[-1] == (["model"], 1, None), seen
    sent = world.api("boss").get(
        f"/records/{record_id}/locations", params={"kinds": "model", "limit": 1}
    )
    assert sent.status_code == 200, sent.status_code
    assert as_json(found) == as_json(sent.json())
    world.reads("boss").locations(record_id, kinds=None)
    assert seen[-1][0] == (), seen


# --- the office page reads (P2-WEB B-T01) --------------------------------------------------------


def test_a_plain_reader_gets_fewer_proposals(world: Any) -> None:
    everyone = {p.proposal_id for p in world.reads("boss").list_proposals(SCOPE)}
    plain = {p.proposal_id for p in world.reads("bob").list_proposals(SCOPE)}
    hidden = world.hidden.extra_ids["restricted_proposal"]
    assert plain < everyone and hidden in everyone - plain
    with pytest.raises(Exception) as caught:
        world.reads("bob").get_proposal(hidden, scope=SCOPE)
    mapped = body_for(caught.value)
    assert mapped is not None and mapped[0] == 404


def test_a_plain_reader_gets_fewer_commercial_rows(world: Any) -> None:
    everyone = [r.number for r in world.reads("boss").list_commercial(P).lines]
    plain = [r.number for r in world.reads("bob").list_commercial(P).lines]
    assert world.numbers["commercial"] in everyone
    assert set(plain) < set(everyone) and world.numbers["commercial"] not in plain


#: (method, route module, route function, args, kwargs, every parameter the route must get)
PASSED = (
    (
        "list_proposals", "proposals", "list_proposals", (SCOPE,),
        {"status": "accepted", "all_statuses": True, "limit": 3},
        {"scope": SCOPE, "status": "accepted", "agent": None, "all_statuses": True, "limit": 3},
    ),
    (
        "get_proposal", "proposals", "get_proposal", ("ID",), {"scope": SCOPE},
        {"proposal_id": "ID", "scope": SCOPE},
    ),
    (
        "list_weekly_plans", "awp_weeks", "list_weekly_plans", (P,), {"limit": 3},
        {"project": P, "limit": 3},
    ),
    (
        "get_weekly_plan", "awp_weeks", "get_weekly_plan", (P, "2026-W02"), {},
        {"project": P, "week": "2026-W02"},
    ),
    ("list_miss_reasons", "awp_weeks", "list_miss_reasons", (P,), {}, {"project": P}),
    (
        "get_awp_look_ahead", "awp_weeks", "get_awp_look_ahead", (P, "S1"),
        {"snapshot": 2, "weeks": 7},
        {"project": P, "schedule": "S1", "snapshot": 2, "weeks": 7},
    ),
    (
        "list_commercial", "correspondence", "list_commercial", (P,),
        {"subtype": "a", "state": "b", "only_open": True, "time_bars_only": True, "limit": 3},
        {
            "project": P, "subtype": "a", "state": "b", "only_open": True,
            "time_bars_only": True, "limit": 3,
        },
    ),
    (
        "get_commercial", "correspondence", "get_commercial", (P, "N"), {},
        {"project": P, "number": "N"},
    ),
    (
        "list_tags", "engineering", "list_tags", (P,),
        {
            "class_code": "c", "status": "s", "mnemonic": "m", "area": "a",
            "number_status": "ok", "include_ended": True, "limit": 3, "offset": 4,
        },
        {
            "project": P, "class_code": "c", "status": "s", "mnemonic": "m", "area": "a",
            "number_status": "ok", "include_ended": True, "limit": 3, "offset": 4,
        },
    ),
    ("get_tag", "engineering", "get_tag", (P, "N"), {}, {"project": P, "number": "N"}),
    ("list_schedules", "schedule", "list_schedules", (P,), {}, {"project": P}),
)  # fmt: skip


@pytest.mark.parametrize(
    ("method", "module", "function", "args", "kwargs", "expected"),
    PASSED,
    ids=[row[0] for row in PASSED],
)
def test_the_office_reads_pass_every_route_parameter(
    world: Any,
    method: str,
    module: str,
    function: str,
    args: tuple[Any, ...],
    kwargs: dict[str, Any],
    expected: dict[str, Any],
) -> None:
    routes = importlib.import_module(f"tl_api.routes.{module}")
    route = getattr(routes, function)
    seen: list[dict[str, Any]] = []

    @functools.wraps(route)  # keeps the annotations ``guard_action`` reads
    def recording(**params: Any) -> None:
        seen.append(params)

    with mock.patch.object(routes, function, recording):
        getattr(world.reads("boss"), method)(*args, **kwargs)
    [params] = seen
    assert set(params) == set(inspect.signature(route).parameters), method
    assert {k: v for k, v in params.items() if k not in ("ctx", "actor")} == expected
