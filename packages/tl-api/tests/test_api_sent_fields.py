"""An edit keeps the fields it was not sent (P2-REQ1 A1), over HTTP and through ``ApiClient``.

Every command whose handler asks ``model_fields_set`` has a row in ``CASES``; the rows are compared
with what the sources say, so a new one fails here until it is listed. For each: one field sent, the
others stay; null sent, it clears; nothing sent, the old refusal; and the embedded handler and the
API write equal events. "Stays" is read from every current-state table, not from the answer.
"""

from __future__ import annotations

import ast
import json
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import inspect, text
from tl_adapters.db import open_uow
from tl_api.commands import COMMANDS, command_spec
from tl_core import confidentiality as cf
from tl_core.archive.sealer import read_events
from tl_core.auth import accounts, sessions
from tl_core.auth.password import prepare_password
from tl_core.modules import ProposableCommand, module_proposables
from tl_core.services import idempotency, proposals
from tl_mod_documents.handlers.documents import UpdateDocument, handle_update_document
from tl_mod_quality.testing import provider
from tl_testkit.api.harness import Harness, ensure_agent
from tl_testkit.awp.awp_world import World
from tl_testkit.forms.forms_world import field as form_field
from tl_testkit.requisitions import req_world
from tl_testkit.requisitions.fulfil_world import FLANGE, Yard, restrict

PACKAGES = Path(__file__).resolve().parents[3] / "packages"
SCOPE = "project:P123"
ACTOR = "user:ada"
PASSWORD = "correct horse battery"


# --- the table, found by source -------------------------------------------------------------


#: How a piece of code asks which fields were sent. ``exclude_unset`` is the indirect way.
MARKS = frozenset({"model_fields_set", "__pydantic_fields_set__"})
UNSET = "exclude_unset"

#: The readers that are not the handler of one command, each with why that is safe.
NOT_A_COMMAND = {
    ("tl_core/services/commands.py", "sent_fields"): "the rule itself: what a command sends",
    ("tl_core/services/proposals.py", "_stored_command"): "the same rule for a stored command",
    ("tl_schema/compile.py", "_build_pset"): "reads a LinkML definition, not a command",
}

Function = ast.FunctionDef | ast.AsyncFunctionDef
Scope = Function | ast.ClassDef


def _reads(node: ast.AST) -> list[ast.expr | None]:
    """What ``node`` asks about, when it reads the sent fields (``None``: it cannot be told)."""
    if isinstance(node, ast.Attribute) and node.attr in MARKS:
        return [node.value]
    if isinstance(node, ast.Call):
        if any(k.arg == UNSET for k in node.keywords):
            return [node.func.value if isinstance(node.func, ast.Attribute) else None]
        texts = [a.value for a in node.args if isinstance(a, ast.Constant)]
        if MARKS & {t for t in texts if isinstance(t, str)}:  # getattr(cmd, "...")
            return [node.args[0]]
    return []


def _annotated(note: ast.expr | None) -> list[str]:
    """The class names of an annotation, the members of a union each; ``None`` adds nothing."""
    if isinstance(note, ast.BinOp) and isinstance(note.op, ast.BitOr):
        return _annotated(note.left) + _annotated(note.right)
    if isinstance(note, ast.Constant):
        if note.value is None:
            return []
        return _annotated(ast.parse(str(note.value), mode="eval").body)
    return [ast.unparse(note) if note is not None else "?"]


def _commands_read(about: ast.expr | None, chain: list[Scope], names: set[str]) -> set[str]:
    """The commands whose sent fields are read, or nothing when any of them cannot be named."""
    if not isinstance(about, ast.Name):
        return set()
    if about.id == "self":
        owners = {s.name for s in chain if isinstance(s, ast.ClassDef)}
        return owners & names
    for scope in reversed(chain):
        if isinstance(scope, ast.ClassDef):
            continue
        a = scope.args
        for arg in [*a.posonlyargs, *a.args, *a.kwonlyargs]:
            if arg.arg == about.id:
                read = set(_annotated(arg.annotation))
                return read if read <= names else set()
    return set()


def _readers(source: str, names: set[str]) -> tuple[set[str], set[str]]:
    """``(commands, unnamed)``: the commands a source reads the sent fields of, and the functions
    or classes that read them of something no command name can be given to."""
    found: set[str] = set()
    unnamed: set[str] = set()

    def walk(node: ast.AST, chain: list[Scope]) -> None:
        for about in _reads(node):
            read = _commands_read(about, chain, names)
            found.update(read)
            if not read:
                unnamed.add(chain[-1].name if chain else "<module>")
        inner = [*chain, node] if isinstance(node, Scope) else chain
        for child in ast.iter_child_nodes(node):
            walk(child, inner)

    walk(ast.parse(source), [])
    return found, unnamed


def _source_readers() -> tuple[set[str], set[tuple[str, str]]]:
    names = {spec.name for spec in COMMANDS}
    found: set[str] = set()
    unnamed: set[tuple[str, str]] = set()
    for path in PACKAGES.rglob("*.py"):
        if "src" not in path.parts or "generated" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        if not any(mark in source for mark in (*MARKS, UNSET)):
            continue
        read, others = _readers(source, names)
        found |= read
        where = "/".join(path.parts[path.parts.index("src") + 1 :])
        unnamed |= {(where, name) for name in others}
    return found, unnamed


@dataclass(frozen=True)
class Case:
    """One edit command: how to make its record, what to send, what may change."""

    name: str
    make: Callable[[Seeder], dict[str, Any]]  # -> the fields that name the record
    one: tuple[str, Any]  # the one field sent, and its new value
    changes: tuple[str, ...]  # the columns that change with it
    null: str  # the field sent as null
    cleared: tuple[str, ...]  # the columns that change with that
    scope: str = SCOPE


@dataclass
class Seeder:
    h: Harness
    made: dict[str, Any] = field(default_factory=dict[str, Any])

    def post(self, name: str, /, scope: str = SCOPE, **body: Any) -> dict[str, Any]:
        response = self.h.client.post(
            f"/commands/{name}",
            headers=self.h.headers(ACTOR),
            json={"scope": scope, "source": "test", **body},
        )
        assert response.status_code == 200, (name, response.text)
        return response.json()


def _document(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "RegisterDocument", number="D-1", title="Plan", description="first floor",
        originator="ACME",
    )  # fmt: skip
    return {"stream_id": made["stream_id"]}


def _letter(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "ReceiveCorrespondence", subject="Gate", body="Please open", external_ref="R-1",
        from_name="Owner", received_on="2026-03-01", response_required=True,
        response_due="2027-03-01",
    )  # fmt: skip
    return {"stream_id": made["stream_id"]}


def _technical(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "RaiseTechnical", subtype="rfi", subject="Beam", question="Which size?",
        proposed_solution="W310", discipline="civil",
        required_by=(datetime.now(UTC).date() + timedelta(days=30)).isoformat(),
    )  # fmt: skip
    return {"stream_id": made["stream_id"]}


def _commercial(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "RaiseCommercial", subtype="change_notice", subject="Delay", body="Late access",
        schedule_impact_days=3, schedule_impact_note="crane", entitlement_basis="clause 8",
    )  # fmt: skip
    return {"stream_id": made["stream_id"]}


def _cwa(s: Seeder) -> dict[str, Any]:
    made = s.post("DefineCwa", code="A1", title="Area one", location_text="north")
    return {"cwa": made["stream_id"]}


def _cwp(s: Seeder) -> dict[str, Any]:
    _cwa(s)
    made = s.post(
        "CreateCwp", discipline="CIV", title="Footings", cwa_code="A1",
        planned_start="2026-03-01", planned_finish="2026-04-01", budget_hours="100",
        contractor_text="ACME",
    )  # fmt: skip
    return {"cwp": made["stream_id"]}


def _wbs(s: Seeder) -> dict[str, Any]:
    s.post("DefineWbsNode", code="1", title="Site")
    made = s.post("DefineWbsNode", code="1.1", title="Civil", parent_code="1")
    return {"node": made["stream_id"]}


def _package(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "RecordExternalPackage", package_type="ewp", package_no="EWP-1", title="Steel",
        status_text="issued", forecast_date="2026-03-01", actual_date="2026-03-02",
        constraint_source=True,
    )  # fmt: skip
    return {"id": made["stream_id"]}


def _item(s: Seeder) -> dict[str, Any]:
    s.post(
        "DefineItem", scope="company", code="FL-100", title="Flange", category="pipe",
        base_uom="EA", size_text="DN100", rating_text="PN16", material_code="CS",
        consumable=True,
    )  # fmt: skip
    return {"code": "FL-100"}


def _po_line(s: Seeder) -> dict[str, Any]:
    _item(s)
    s.post("AdoptItem", item_code="FL-100")
    s.post(
        "RecordPoLine", po_number="4471", line_no=1, item_code="FL-100", qty_ordered="10",
        uom="EA", promised_date="2026-03-01", supplier_text="ACME",
    )  # fmt: skip
    return {"po_number": "4471", "line_no": 1}


def _receipt(s: Seeder) -> dict[str, Any]:
    _item(s)
    s.post("AdoptItem", item_code="FL-100")
    s.post("DefineLocation", code="YARD", title="Yard", kind="project")
    made = s.post(
        "CreateReceipt", supplier_text="ACME", delivery_ref="DN-1", received_on="2026-03-01",
        location_code="YARD", lines=[{"item_code": "FL-100", "qty": "4", "uom": "EA"}],
    )  # fmt: skip
    return {"stream_id": made["stream_id"]}


def _issue(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "RaiseIssue", issue_type="deficiency", title="Spill", description="oil",
        area="A1", system="S1", due_on="2026-03-01",
    )  # fmt: skip
    return {"issue": made["stream_id"]}


def _punch(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "RaisePunchItem", subject="Bolt missing", description="base plate", area="A1",
        system="S1", due_on="2026-03-01", category="B",
    )  # fmt: skip
    return {"punch_item": made["stream_id"]}


def _checklist(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "CreateChecklist", title="Pour", discipline="civil",
        questions=[{"id": "q1", "text": "Clean?", "kind": "pass_fail"}],
    )  # fmt: skip
    return {"checklist": made["stream_id"]}


def _template(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "DraftFormTemplate", scope="company", title="Daily", form_code="dly-1",
        fields=[form_field("note")],
    )  # fmt: skip
    return {"template_id": made["stream_id"]}


def _requisition(s: Seeder) -> dict[str, Any]:
    made = s.post(
        "RaiseRequisition",
        requisition={
            "kind": "labor", "subject": "Riggers", "need_by": "2026-03-01", "craft": "rigger",
            "headcount": 2, "start_date": "2026-03-02", "end_date": "2026-03-09",
            "requirements": "tickets", "location_text": "north",
        },
    )  # fmt: skip
    return {"requisition": made["stream_id"], "expected_version": made["version"]}


CASES = (
    Case("UpdateDocument", _document, ("title", "Plan rev"), ("title",),
         "description", ("description",)),
    Case("UpdateCorrespondence", _letter, ("subject", "Gate 2"), ("subject", "title"),
         "external_ref", ("external_ref",)),
    Case("UpdateTechnical", _technical, ("subject", "Beam 2"), ("subject", "title"),
         "proposed_solution", ("proposed_solution",)),
    Case("UpdateCommercial", _commercial, ("subject", "Delay 2"), ("subject", "title"),
         "schedule_impact_note", ("schedule_impact_note",)),
    Case("ReviseCwa", _cwa, ("title", "Area 1"), ("title",), "location_text", ("location_text",)),
    Case("ReviseCwp", _cwp, ("title", "Piers"), ("title",),
         "contractor_text", ("contractor_text",)),
    Case("ReviseWbsNode", _wbs, ("title", "Civils"), ("title",),
         "parent_code", ("parent_code", "parent_id", "position", "depth")),
    Case("UpdateExternalPackage", _package, ("status_text", "held"), ("status_text",),
         "actual_date", ("actual_date",)),
    Case("ReviseItem", _item, ("title", "Flange 2"), ("title",),
         "size_text", ("size_text",), scope="company"),
    Case("UpdatePoLine", _po_line, ("qty_ordered", "12"), ("qty_ordered",),
         "promised_date", ("promised_date",)),
    Case("ReviseReceipt", _receipt, ("supplier_text", "Other"), ("supplier_text", "title"),
         "delivery_ref", ("delivery_ref",)),
    Case("EditIssue", _issue, ("title", "Spill 2"), ("title",), "description", ("description",)),
    Case("EditPunchItem", _punch, ("subject", "Nut missing"), ("subject", "title"),
         "description", ("description",)),
    Case("EditChecklist", _checklist, ("title", "Pour 2"), ("title",),
         "discipline", ("discipline",)),
    Case("EditFormTemplate", _template, ("title", "Weekly"), ("title",),
         "form_code", ("form_code",), scope="company"),
    Case("EditRequisition", _requisition, ("subject", "Riggers 2"), ("subject", "title"),
         "requirements", ("requirements",)),
)  # fmt: skip
BY_NAME = {case.name: case for case in CASES}


def test_every_command_that_reads_the_sent_fields_is_listed() -> None:
    found, unnamed = _source_readers()
    assert found == set(BY_NAME)
    assert unnamed == set(NOT_A_COMMAND)


def test_a_reader_the_table_cannot_name_is_seen() -> None:
    names = {"A", "B"}
    for source, want in (
        ("def given(cmd: Command):\n    return cmd.model_fields_set", (set(), {"given"})),
        ("def anything(cmd: Any):\n    return cmd.model_fields_set", (set(), {"anything"})),
        ("def kw(uow, *, cmd: A):\n    return cmd.model_fields_set", ({"A"}, set())),
        ("def either(cmd: A | B | None):\n    cmd.__pydantic_fields_set__", ({"A", "B"}, set())),
        ("def dumped(cmd: Command):\n    cmd.model_dump(exclude_unset=True)", (set(), {"dumped"})),
        ("def half(cmd: A | Command):\n    cmd.model_fields_set", (set(), {"half"})),
        ("def named(cmd: A):\n    getattr(cmd, 'model_fields_set')", ({"A"}, set())),
        (
            "def other(cmd: A, x):\n    return x.model_dump(exclude_unset=True)",
            (set(), {"other"}),
        ),
    ):
        assert _readers(source, names) == want, source


# --- the harness, on both databases ---------------------------------------------------------


@pytest.fixture
def harness(parity_harness: Harness, tmp_path: Path) -> Iterator[Harness]:
    with parity_harness.backend(False) as uow:
        accounts.create_account(
            uow, username="ada", display_name="Ada", kind="person", roles=["admin"],
            password=prepare_password(PASSWORD, username="ada"), by="svc:test",
        )  # fmt: skip
    _, token = sessions.sign_in(parity_harness.backend, username="ada", password=PASSWORD)
    parity_harness.tokens[ACTOR] = token
    with provider(tmp_path):  # the fixture packages and a route for each kind of issue
        World(parity_harness.target or parity_harness.db).editions()  # the code lists
        yield parity_harness


#: Columns that move with every write, not with what was written.
BOOKKEEPING = frozenset(
    {"version", "updated_at", "updated_by", "last_event_id", "last_seq", "seq", "event_id",
     "search_text", "stream_version", "row_version", "changed_at", "changed_by"}
)  # fmt: skip
#: Projections of the history itself, not current state of the record.
NOT_STATE = ("cur_core_activity", "cur_core_feed", "cur_feed", "cur_core_search", "cur_core_outbox")


def _state(h: Harness) -> dict[str, Counter[str]]:
    with open_uow(h.target or h.db, readonly=True) as uow:
        conn = uow.conn()
        out: dict[str, Counter[str]] = {}
        for table in inspect(conn).get_table_names():
            if not table.startswith("cur_") or table.startswith(NOT_STATE):
                continue
            rows = conn.execute(text(f"SELECT * FROM {table}")).mappings()
            out[table] = Counter(
                json.dumps(
                    {k: v for k, v in row.items() if k not in BOOKKEEPING},
                    sort_keys=True,
                    default=str,
                )
                for row in rows
            )
        return out


def _changed(
    before: dict[str, Counter[str]], after: dict[str, Counter[str]]
) -> tuple[set[str], list[dict[str, Any]]]:
    """The columns that differ, and the new rows."""
    columns: set[str] = set()
    fresh: list[dict[str, Any]] = []
    for table, rows in after.items():
        gone = [json.loads(r) for r in (before[table] - rows).elements()]
        new = [json.loads(r) for r in (rows - before[table]).elements()]
        if not gone and not new:
            continue
        assert len(gone) == len(new), (table, gone, new)
        for row in new:
            old = min(gone, key=lambda g: sum(g[k] != row[k] for k in row))
            gone.remove(old)
            diff = {k for k in row if row[k] != old[k]}
            if diff:
                columns |= diff
                fresh.append(row)
    return columns, fresh


def _events(h: Harness) -> int:
    with open_uow(h.target or h.db, readonly=True) as uow:
        return int(uow.conn().execute(text("SELECT COUNT(*) FROM events")).scalar_one())


def _http(h: Harness, case: Case, body: dict[str, Any]) -> tuple[int, Any]:
    response = h.client.post(
        f"/commands/{case.name}",
        headers=h.headers(ACTOR),
        json={"scope": case.scope, "source": "test", **body},
    )
    return response.status_code, response.json()


def _client(h: Harness, case: Case, body: dict[str, Any]) -> tuple[int, Any]:
    spec = command_spec(case.name)
    assert spec is not None
    try:
        command = spec.model(actor=ACTOR, source="test", scope=case.scope, **body)
    except ValueError as exc:  # the model's own "nothing to change": refused before it is sent
        return 422, str(exc)
    api = h.api(ACTOR)
    try:
        return 200, api._command(case.name, command).model_dump(mode="json")  # pyright: ignore[reportPrivateUsage]
    except Exception as exc:
        return int(getattr(exc, "status_code", 0)) or 422, str(exc)


DOORS = {"http": _http, "client": _client}


@pytest.mark.parametrize("door", sorted(DOORS))
@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_one_field_sent_the_others_stay(harness: Harness, case: Case, door: str) -> None:
    target = case.make(Seeder(harness))
    before = _state(harness)
    name, value = case.one
    status, answer = DOORS[door](harness, case, {**target, name: value})
    assert status == 200, answer
    columns, _ = _changed(before, _state(harness))
    assert columns and columns <= set(case.changes), columns


@pytest.mark.parametrize("door", sorted(DOORS))
@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_null_sent_clears_only_that_field(harness: Harness, case: Case, door: str) -> None:
    target = case.make(Seeder(harness))
    before = _state(harness)
    status, answer = DOORS[door](harness, case, {**target, case.null: None})
    assert status == 200, answer
    columns, rows = _changed(before, _state(harness))
    assert columns and columns <= set(case.cleared), columns
    assert any(row.get(column, "-") is None for row in rows for column in case.cleared), rows


@pytest.mark.parametrize("door", sorted(DOORS))
@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_nothing_sent_is_the_old_refusal(harness: Harness, case: Case, door: str) -> None:
    target = case.make(Seeder(harness))
    events = _events(harness)
    status, answer = DOORS[door](harness, case, dict(target))
    assert 400 <= status < 500, answer
    assert _events(harness) == events


class _Rollback(Exception):
    pass


def _embedded(h: Harness, case: Case, body: dict[str, Any]) -> list[tuple[str, Any]]:
    """The events the handler writes for the command as a local caller builds it; rolled back."""
    spec = command_spec(case.name)
    assert spec is not None
    command = spec.model(actor=ACTOR, source="test", scope=case.scope, **body)
    made: list[tuple[str, Any]] = []
    try:
        with h.backend(False) as uow:
            with cf.use_viewer(cf.viewer_for_actor(uow.conn(), ACTOR)):
                result = spec.handler(uow, command)
            made = [(e.event_type, e.payload) for e in result.events]
            raise _Rollback
    except _Rollback:
        return made


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.name)
def test_the_api_writes_the_events_the_embedded_handler_writes(
    harness: Harness, case: Case
) -> None:
    target = case.make(Seeder(harness))
    body = {**target, case.one[0]: case.one[1]}
    local = _embedded(harness, case, body)
    status, answer = _http(harness, case, body)
    assert status == 200, answer
    assert [(e["event_type"], e["payload"]) for e in answer["events"]] == local


# --- a stored command (proposals) ------------------------------------------------------------

EDIT_TOOL = "propose_document_edit"


@pytest.fixture
def editable(monkeypatch: pytest.MonkeyPatch) -> None:
    """``UpdateDocument`` as a command an agent and a rule may propose. No shipped proposable
    command reads the sent fields; a module may declare one, and it must not clear on accept."""
    declared = module_proposables()
    declared[EDIT_TOOL] = ProposableCommand(
        tool=EDIT_TOOL, model=UpdateDocument, handler=handle_update_document, access="user"
    )
    monkeypatch.setattr(proposals, "module_proposables", lambda: declared)
    monkeypatch.setattr(
        proposals, "RULE_PROPOSABLE", proposals.RULE_PROPOSABLE | {"UpdateDocument"}
    )


@pytest.mark.parametrize("proposer", ["agent", "rule"])
def test_an_accepted_proposal_that_edits_one_field_changes_one_field(
    harness: Harness, editable: None, proposer: str
) -> None:
    target = _document(Seeder(harness))
    name = "agent:triage" if proposer == "agent" else "svc:rule-tidy"
    command = UpdateDocument(
        actor=name, source="test", scope=SCOPE, title="Plan rev", originator=None, **target
    )
    if proposer == "agent":
        ensure_agent(harness, name)
    before = _state(harness)
    with harness.backend(False) as uow:
        if proposer == "agent":
            filed = proposals.propose(
                uow, tool=EDIT_TOOL, agent=name, command=command, summary="rename"
            )
        else:
            filed = proposals.propose_for_rule(
                uow, proposer=name, command=command, summary="rename",
                trigger_event_id="01J0000000000000000000000Z", correlation_id="c1",
            )  # fmt: skip
    sent = {"title", "originator", "stream_id"}
    assert sent <= set(filed.command)
    assert not {"description", "doc_type", "discipline", "expected_version"} & set(filed.command)
    with harness.backend(False) as uow:
        with cf.use_viewer(cf.viewer_for_actor(uow.conn(), ACTOR)):
            proposals.accept_proposal(uow, proposal_id=filed.proposal_id, by=ACTOR)
    columns, rows = _changed(
        {k: v for k, v in before.items() if k != "cur_proposals"},
        {k: v for k, v in _state(harness).items() if k != "cur_proposals"},
    )
    assert columns == {"title", "originator"}, columns
    assert any(row.get("originator", "-") is None for row in rows)


# --- the first answer is read as the replayed one is (ADR-0016) -------------------------------


def test_the_first_answer_names_no_record_the_caller_may_not_read(
    parity_harness: Harness, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """``uma`` moves her requisition off a location that has been restricted since she raised it:
    the event names the old location, and neither the first answer nor the replay shows it."""
    h = parity_harness
    world = req_world.World(h.target or h.db)
    world.people()
    world.editions()
    yard = Yard(world, tmp_path / "yard")
    old, new = (
        str(world.scalar("SELECT id FROM cur_core_record WHERE key LIKE :k", k=f"%{code}"))
        for code in ("LA", "LB")
    )
    rid = yard.raised((FLANGE, "1"), from_location=old)
    restrict(world, monkeypatch, ["materials.InventoryLocation"], old)
    _, token = sessions.sign_in(h.backend, username="uma", password=req_world.PASSWORD)
    body = {
        "scope": SCOPE,
        "source": "test",
        "requisition": rid,
        "expected_version": world.version(rid),
        "from_location_id": new,
        "idempotency_key": "move-1",
    }
    headers = {"Authorization": f"Bearer {token}"}
    first = h.client_for(None).post("/commands/EditRequisition", headers=headers, json=body)
    assert first.status_code == 200, first.text
    replay = h.client_for(None).post("/commands/EditRequisition", headers=headers, json=body)
    assert first.json() == replay.json()
    assert old not in first.text and new in first.text
    # an answer drops the events of another hidden record, and keeps those of its own stream
    with h.backend(True) as uow:
        conn = uow.conn()
        theirs = [e for e in read_events(conn, 1, 100_000) if e.stream_id == old]
        low = cf.viewer_for_actor(conn, "user:uma")
        assert theirs and idempotency.shown_events(conn, theirs, low, own=rid) == []
        assert idempotency.shown_events(conn, theirs, low, own=old) == theirs


@pytest.mark.parametrize(
    "stream_type, event_type, field_name, covered",
    [
        ("route.Traveler", "Step.Added", "cause_ref", False),
        ("awp.IWP", "IWP.ScopeAdded", "record_id", True),
    ],
)
def test_the_own_stream_does_not_show_a_hidden_record_it_names(
    parity_harness: Harness,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stream_type: str,
    event_type: str,
    field_name: str,
    covered: bool,
) -> None:
    """``own`` only overrides "the caller may not see this stream": an event of it that names a
    hidden record is redacted where ``PAYLOAD_REFS`` covers it, else left out."""
    h = parity_harness
    world = req_world.World(h.target or h.db)
    world.people()
    world.editions()
    yard = Yard(world, tmp_path / "yard")
    old, new = (
        str(world.scalar("SELECT id FROM cur_core_record WHERE key LIKE :k", k=f"%{code}"))
        for code in ("LA", "LB")
    )
    rid = yard.raised((FLANGE, "1"), from_location=new)
    restrict(world, monkeypatch, ["materials.InventoryLocation"], old)
    with h.backend(True) as uow:
        conn = uow.conn()
        base = next(e for e in read_events(conn, 1, 100_000) if e.stream_id == rid)
        low = cf.viewer_for_actor(conn, "user:uma")

        def made(stream: str, kind: str, event: str, name: str, value: str) -> list[Any]:
            update = {
                "stream_id": stream,
                "stream_type": kind,
                "event_type": event,
                "payload": {name: value},
            }
            return [base.model_copy(update=update)]

        naming = made(rid, stream_type, event_type, field_name, old)
        shown = idempotency.shown_events(conn, naming, low, own=rid)
        # the IWP's reference is nulled; the traveler's has no rule, so the event goes
        assert [e.payload for e in shown] == ([{field_name: None}] if covered else [])
        assert idempotency.shown_events(conn, naming, low) == []
        # a second mention that no rule covers takes the event with it
        twice = [naming[0].model_copy(update={"payload": {field_name: old, "note": old}})]
        assert idempotency.shown_events(conn, twice, low, own=rid) == []
        readable = made(rid, stream_type, event_type, field_name, new)
        assert idempotency.shown_events(conn, readable, low, own=rid) == readable
        # a hidden own stream that names only itself (or, for a thread, its record) stays
        for stream, kind in ((old, stream_type), (f"thread:{old}", "core.Thread")):
            itself = made(stream, kind, event_type, "about", old)
            assert idempotency.shown_events(conn, itself, low, own=stream) == itself
            assert idempotency.shown_events(conn, itself, low) == []
