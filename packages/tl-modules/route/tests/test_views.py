"""The read views of travelers (P2-RT1 S4): order, filters, totals before the limit, effective step
states, the statement bound, and a traveler hidden with its scope item (real filter)."""

from __future__ import annotations

import hashlib
import io
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import DbTarget, open_uow
from tl_adapters.objectstore.fs import FsObjectStore
from tl_core import confidentiality as cf
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.modules import ConfidentialSource, confidential_sources
from tl_mod_assign.testing import PACKAGE, RtWorld, write_package
from tl_mod_assign.walk_world import (
    MAY_READ_SECRET,
    MISSING_KEY,
    READERS,
    SECRET_WORD,
    WalkWorld,
    count_statements,
)
from tl_mod_route import views
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.quality.punch_world import SCOPE


@pytest.fixture
def walk(db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> WalkWorld:
    """Two scope items and what hangs on them; the second is restricted (the real filter)."""
    w = WalkWorld(db)
    w.people()
    w.editions()
    w.build()
    w.classify(monkeypatch)
    return w


def key_of(world: RtWorld, record: str) -> str:
    return str(world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=record))


def read(world: RtWorld, fn: Callable[..., Any], *args: Any, **kw: Any) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        return fn(uow.conn(), SCOPE, *args, **kw)


# --- the list ------------------------------------------------------------------------------------


def test_the_list_is_ordered_by_key_and_counts_before_the_limit(world: RtWorld) -> None:
    made = [world.traveler() for _ in range(3)]
    keys = sorted(key_of(world, m) for m in made)
    page = read(world, views.traveler_list)
    assert [r.key for r in page.rows] == keys and page.total == 3
    short = read(world, views.traveler_list, limit=2)
    assert [r.key for r in short.rows] == keys[:2] and short.total == 3
    assert len(read(world, views.traveler_list, limit=0).rows) == 1  # clamped up to one
    assert len(read(world, views.traveler_list, limit=-7).rows) == 1
    assert len(read(world, views.traveler_list, limit=10**9).rows) == 3  # and down to the cap


def test_the_limit_is_clamped_to_the_cap(world: RtWorld, monkeypatch: pytest.MonkeyPatch) -> None:
    for _ in range(3):
        world.traveler()
    monkeypatch.setattr(views, "MAX_LIMIT", 2)
    page = read(world, views.traveler_list, limit=500)
    assert len(page.rows) == 2 and page.total == 3


def test_the_list_filters_by_state_and_by_subject_key(world: RtWorld) -> None:
    first = world.traveler()
    second = world.traveler()
    world.step("rob", first, "formwork")
    states = {r.id: r.state for r in read(world, views.traveler_list).rows}
    assert states == {first: world.state_of(first, "Open"), second: "Open"}
    assert states[first] != "Open"  # the first fact started it
    open_only = read(world, views.traveler_list, state="Open")
    assert [r.id for r in open_only.rows] == [second] and open_only.total == 1
    started = read(world, views.traveler_list, state=states[first])
    assert [r.id for r in started.rows] == [first]
    none = read(world, views.traveler_list, state="Complete")
    assert none.rows == [] and none.total == 0
    subject = world.traveler_row(second)["subject_id"]
    found = read(world, views.traveler_list, subject_key=key_of(world, subject))
    assert [r.id for r in found.rows] == [second] and found.total == 1
    assert read(world, views.traveler_list, subject_key="nope").total == 0
    with pytest.raises(ValueError, match="unknown traveler state"):
        read(world, views.traveler_list, state="Dancing")


def test_a_row_names_the_subject_the_route_and_the_step_counts(world: RtWorld) -> None:
    traveler = world.traveler()
    item = world.traveler_row(traveler)["subject_id"]
    (row,) = read(world, views.traveler_list).rows
    assert row.id == traveler and "-TRV-" in row.key
    assert row.subject_id == item and row.subject_key == key_of(world, item)
    assert row.subject_title == "Slab pour"
    assert (row.route_id, row.route_version, row.route_package) == ("concrete-pour", 1, PACKAGE)
    assert row.state == "Open" and row.location_ref is None
    assert (row.steps_total, row.steps_confirmed) == (6, 0)  # the cold weather step is left out
    world.step("rob", traveler, "formwork")
    world.call(
        "con",
        "ConfirmStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        seen_fact_event_ids=world.fact_ids(traveler, "formwork"),
    )
    (after,) = read(world, views.traveler_list).rows
    assert (after.steps_total, after.steps_confirmed) == (6, 1)
    cold = world.traveler(item=world.scope_item(cold=True))
    found = {r.id: r for r in read(world, views.traveler_list).rows}
    assert found[cold].steps_total == 7


# --- the detail ----------------------------------------------------------------------------------


def test_the_detail_gives_the_steps_in_file_order_with_their_effective_state(
    world: RtWorld,
) -> None:
    traveler = world.traveler()
    detail = read(world, views.traveler_detail, key_of(world, traveler))
    assert [s.step_key for s in detail.steps] == [
        "formwork",
        "rebar",
        "embeds",
        "client-hold",
        "pour",
        "cure",
    ]
    assert [s.state for s in detail.steps] == [
        "ready",
        "ready",
        "ready",
        "ready",  # a gate with nothing before it is ready; its inspection does the step
        "not_ready",
        "not_ready",
    ]
    first = detail.steps[0]
    assert first.name == "Formwork" and first.instruction.startswith("Erect the formwork")
    assert first.attempt == 1 and first.recorders == 0 and first.done_at is None
    assert detail.steps[3].inspection_key is not None and "-INS-" in detail.steps[3].inspection_key
    pour = detail.steps[4]
    assert (pour.unit, pour.quantity_planned, pour.quantity) == ("m3", "12", None)
    assert (
        detail.route_package == PACKAGE
        and detail.route_hash == world.traveler_row(traveler)["route_hash"]
    )
    assert detail.version == int(
        world.scalar("SELECT version FROM cur_core_record WHERE id = :i", i=traveler)
    )
    assert detail.row.id == traveler and detail.row.steps_total == 6


def test_a_recorded_step_shows_its_facts_and_a_gate_follows_its_inspection(
    world: RtWorld,
) -> None:
    traveler = world.ready_pour()
    key = key_of(world, traveler)
    world.step("rob", traveler, "formwork")
    world.step("ria", traveler, "formwork", quantity=None)
    steps = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}
    assert steps["formwork"].state == "done" and steps["formwork"].recorders == 2
    assert steps["formwork"].done_at is not None and steps["formwork"].disagrees is False
    assert steps["client-hold"].state == "confirmed" and steps["pour"].state == "ready"
    world.step("rob", traveler, "pour", **world.pour_values())
    pour = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}["pour"]
    assert pour.state == "done" and pour.quantity == "12" and pour.recorders == 1


def test_a_held_step_and_a_blocked_traveler_show_their_state(world: RtWorld) -> None:
    traveler = world.traveler()
    key = key_of(world, traveler)
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="rebar", reason="Wrong grade")
    steps = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}
    assert steps["rebar"].state == "held" and steps["rebar"].held_reason == "Wrong grade"
    assert steps["formwork"].state == "ready"
    world.block(traveler)
    blocked = {s.step_key: s for s in read(world, views.traveler_detail, key).steps}
    assert blocked["formwork"].state == "not_ready" and blocked["rebar"].state == "held"


def test_a_refused_confirmation_shows_the_reason_and_the_next_attempt(world: RtWorld) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    world.call(
        "con",
        "RefuseStep",
        traveler_id=traveler,
        step_key="formwork",
        attempt=1,
        reason="Out of plumb",
    )
    step = read(world, views.traveler_detail, key_of(world, traveler)).steps[0]
    assert (step.attempt, step.state, step.refused_reason) == (2, "ready", None)


def test_the_assignment_of_a_step_shows_by_key(world: RtWorld) -> None:
    traveler = world.traveler()
    made = world.call(
        "uma",
        "OfferAssignment",
        assignee_id="user:rob",
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "formwork"}],
    )
    world.call("rob", "AcceptAssignment", assignment_id=made.stream_id)
    world.step("rob", traveler, "formwork", assignment_id=made.stream_id)
    steps = read(world, views.traveler_detail, key_of(world, traveler)).steps
    assert steps[0].assignment_key == made.key and steps[1].assignment_key is None


def test_next_ready_step_is_the_first_ready_one_in_file_order(world: RtWorld) -> None:
    traveler = world.traveler()
    key = key_of(world, traveler)
    assert read(world, views.next_ready_step, key).step_key == "formwork"
    world.step("rob", traveler, "formwork")
    assert read(world, views.next_ready_step, key).step_key == "rebar"
    world.call("rob", "HoldStep", traveler_id=traveler, step_key="rebar", reason="Wrong grade")
    assert read(world, views.next_ready_step, key).step_key == "embeds"
    world.step("rob", traveler, "embeds")
    assert read(world, views.next_ready_step, key).step_key == "client-hold"
    world.verify_gate(traveler)
    assert read(world, views.next_ready_step, key).step_key == "pour"


def test_another_project_and_a_missing_key_answer_none(world: RtWorld) -> None:
    traveler = world.traveler()
    key = key_of(world, traveler)
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        assert views.traveler_detail(conn, "project:P999", key) is None
        assert views.next_ready_step(conn, "project:P999", key) is None
        assert views.traveler_list(conn, "project:P999").total == 0
        assert views.traveler_detail(conn, SCOPE, MISSING_KEY) is None
        assert views.next_ready_step(conn, SCOPE, MISSING_KEY) is None


def test_a_traveler_whose_route_changed_still_reads_with_its_stored_states(
    world: RtWorld, schema_dir: Path
) -> None:
    traveler = world.traveler()
    world.step("rob", traveler, "formwork")
    write_package(schema_dir, evidence={"form": "other-form", "version": 1})
    steps = read(world, views.traveler_detail, key_of(world, traveler)).steps
    assert [s.step_key for s in steps][:2] == ["formwork", "rebar"]
    assert steps[0].name == "formwork" and steps[0].state == "done"
    assert steps[1].state == "not_ready"  # without the route nothing is computed ready


# --- the statement bound -------------------------------------------------------------------------


def test_a_call_asks_a_fixed_number_of_statements_whatever_the_page(world: RtWorld) -> None:
    for _ in range(4):
        world.verify_gate(world.traveler())
    with open_uow(world.db, readonly=True) as uow:
        conn = uow.conn()
        with count_statements(conn) as seen:
            page = views.traveler_list(conn, SCOPE)
        assert len(page.rows) == 4 and len(seen) <= 5
        with count_statements(conn) as seen:
            views.traveler_detail(conn, SCOPE, page.rows[0].key)
        assert len(seen) <= 5
        with count_statements(conn) as seen:
            views.next_ready_step(conn, SCOPE, page.rows[0].key)
        assert len(seen) <= 5
        with count_statements(conn) as seen:  # a hidden-filter reader asks the same number
            views.traveler_list(conn, SCOPE, viewer=cf.LOWEST)
        assert len(seen) <= 5


# --- hidden with the scope item (the real filter) ------------------------------------------------


def test_a_traveler_on_a_restricted_item_is_read_by_the_readers_who_may_read_the_item(
    walk: WalkWorld,
) -> None:
    secret_key = key_of(walk, walk.secret_traveler)
    open_key = key_of(walk, walk.open_traveler)
    for reader in READERS:
        may = reader in MAY_READ_SECRET
        page = walk.read(reader, views.traveler_list)
        assert [r.key for r in page.rows] == sorted([open_key, secret_key] if may else [open_key])
        assert page.total == len(page.rows)
        assert (walk.read(reader, views.traveler_detail, secret_key) is not None) is may
        assert walk.read(reader, views.traveler_detail, open_key) is not None
        assert (walk.read(reader, views.next_ready_step, secret_key) is not None) is may
        assert walk.read(reader, views.next_ready_step, open_key) is not None


@pytest.mark.parametrize("reader", [r for r in READERS if r not in MAY_READ_SECRET])
def test_a_hidden_traveler_answers_as_a_missing_one_on_every_read(
    walk: WalkWorld, reader: str
) -> None:
    secret_key = key_of(walk, walk.secret_traveler)
    for fn in (views.traveler_detail, views.next_ready_step):
        assert walk.read(reader, fn, secret_key) == walk.read(reader, fn, MISSING_KEY) is None
    page = walk.read(reader, views.traveler_list)
    assert walk.secret_traveler not in {r.id for r in page.rows}
    assert walk.read(reader, views.traveler_list, state="Open").total == 1
    assert (
        walk.read(reader, views.traveler_list, subject_key=key_of(walk, walk.secret_item)).total
        == 0
    )
    # nothing the reader gets holds the restricted item's words
    assert SECRET_WORD not in repr(page)
    assert walk.secret_item not in repr(page) and secret_key not in repr(page)


def test_the_total_and_the_page_agree_for_a_reader_who_hides_some(walk: WalkWorld) -> None:
    for _ in range(3):  # three more open travelers around the hidden one
        walk.open_traveler_on_new_item()
    page = walk.read("user", views.traveler_list, limit=2)
    assert (len(page.rows), page.total) == (2, 4)  # the hidden one is not counted, and no gap
    full = walk.read("user", views.traveler_list)
    assert page.rows == full.rows[:2] and full.total == 4
    assert walk.read("controller", views.traveler_list).total == 5


# --- the evidence a step cites (P2-READY S4) -----------------------------------------------------

SHEET_TABLE = "test_sheet_class"


def attach(world: RtWorld, tmp_path: Path, record: str, name: str = "a.jpg") -> str:
    """A scanned, available file of ``record`` (its id)."""
    service = FileService(FsObjectStore(tmp_path / "docs", secret=b"s"), secret=b"s",
                          scan_inline=True)  # fmt: skip
    data = b"\xff\xd8\xff " + f"{record}/{name}".encode()
    base: dict[str, Any] = {"actor": "user:dora", "source": "test", "scope": SCOPE}
    declared = RegisterUpload(
        **base, record_id=record, filename=name, content_type="image/jpeg", size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
    )  # fmt: skip
    with cf.system_view(), open_uow(world.db) as uow:
        ticket = service.register_upload(uow, declared, by_module=True)
        made = service.complete_upload(
            uow,
            CompleteUpload(**base, upload_id=ticket.upload_id),
            io.BytesIO(data),
            by_module=True,
        )
    assert made.status == "available"
    return made.file_id


def sheet(walk: WalkWorld, who: str = "uma") -> str:
    forms = Forms(walk.db)
    return str(forms.submit(who, forms.template()).stream_id)


def restrict_sheets(walk: WalkWorld, hidden: str, monkeypatch: pytest.MonkeyPatch) -> None:
    """``hidden`` becomes a restricted submission after it was cited (the other sheets stay)."""
    with open_uow(walk.db) as uow:
        conn = uow.conn()
        conn.execute(text(f"CREATE TABLE {SHEET_TABLE} (id TEXT PRIMARY KEY, cls TEXT)"))
        for row in walk.rows("SELECT id FROM cur_core_record WHERE type = 'forms.Submission'"):
            cls = "restricted" if row["id"] == hidden else "internal"
            conn.execute(
                text(f"INSERT INTO {SHEET_TABLE} (id, cls) VALUES (:i, :c)"),
                {"i": row["id"], "c": cls},
            )
    source = ConfidentialSource(
        record_types=frozenset({"forms.Submission"}),
        table=SHEET_TABLE,
        id_column="id",
        class_column="cls",
    )
    before = list(confidential_sources())
    monkeypatch.setattr(cf, "confidential_sources", lambda: [*before, source])


def formwork(walk: WalkWorld, reader: str, traveler: str) -> views.StepRow:
    found = walk.read(reader, views.traveler_detail, key_of(walk, traveler))
    assert found is not None
    return found.steps[0]


def test_the_detail_gives_the_cited_sheet_and_the_number_of_photos(
    walk: WalkWorld, tmp_path: Path
) -> None:
    traveler = walk.open_traveler
    made = sheet(walk)
    files = [attach(walk, tmp_path, traveler, n) for n in ("a.jpg", "b.jpg")]
    walk.step("rob", traveler, "formwork", evidence={"submission_id": made, "file_ids": files})
    step = formwork(walk, "user", traveler)
    assert named(step) == [(made, key_of(walk, made))]
    assert step.files == 2
    other = walk.read("user", views.traveler_detail, key_of(walk, traveler)).steps[1]
    assert (other.sheets, other.files) == ([], 0)


def test_a_file_the_traveler_does_not_list_is_not_counted(walk: WalkWorld, tmp_path: Path) -> None:
    traveler = walk.open_traveler
    here = attach(walk, tmp_path, traveler)
    elsewhere = attach(walk, tmp_path, walk.open_item)
    walk.step("rob", traveler, "formwork", evidence={"file_ids": [here, elsewhere]})
    assert formwork(walk, "user", traveler).files == 1
    with open_uow(walk.db) as uow:  # as a superseded revision of a slot would be
        uow.conn().execute(
            text("UPDATE cur_files SET superseded_by = 'x' WHERE file_id = :f"), {"f": here}
        )
    assert formwork(walk, "user", traveler).files == 0


def test_a_voided_sheet_is_not_shown(walk: WalkWorld) -> None:
    traveler = walk.open_traveler
    made = sheet(walk)
    walk.step("rob", traveler, "formwork", evidence={"submission_id": made})
    Forms(walk.db).call("ada", "VoidFormSubmission", submission_id=made, reason="Wrong area")
    assert formwork(walk, "user", traveler).sheets == []


def test_a_hidden_sheet_is_as_if_not_cited_for_five_kinds_of_reader(
    walk: WalkWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    traveler = walk.open_traveler
    made = sheet(walk)
    photo = attach(walk, tmp_path, traveler)
    walk.step("rob", traveler, "formwork", evidence={"submission_id": made, "file_ids": [photo]})
    key = key_of(walk, made)
    restrict_sheets(walk, made, monkeypatch)
    for reader in READERS:
        step = formwork(walk, reader, traveler)
        shown = [(made, key)] if reader in MAY_READ_SECRET else []
        assert named(step) == shown, reader
        assert step.files == 1  # the photo is the traveler's, which the reader reads


def test_a_photo_of_a_hidden_traveler_is_counted_for_no_one_who_may_not_read_it(
    walk: WalkWorld, tmp_path: Path
) -> None:
    traveler = walk.secret_traveler
    photo = attach(walk, tmp_path, traveler)
    walk.step("dora", traveler, "formwork", evidence={"file_ids": [photo]})
    cited = {"formwork": [views.Citation("no-such-fact", None, (photo,))]}
    for reader, viewer in READERS.items():
        with open_uow(walk.db, readonly=True) as uow:
            found = views.cited_evidence(uow.conn(), traveler, cited, viewer=viewer)
        assert found["formwork"].files == (1 if reader in MAY_READ_SECRET else 0), reader


def test_an_agent_gets_no_sheet_since_it_has_no_forms_read(walk: WalkWorld) -> None:
    traveler = walk.open_traveler
    made = sheet(walk)
    walk.step("rob", traveler, "formwork", evidence={"submission_id": made})
    key = key_of(walk, traveler)
    got: dict[str, list[tuple[str, str]]] = {}
    for actor in ("user:rob", "agent:bot"):
        with open_uow(walk.db, readonly=True) as uow:
            found = views.traveler_detail_for(uow.conn(), SCOPE, key, actor)
        assert found is not None
        got[actor] = named(found.steps[0])
    assert got == {"user:rob": [(made, key_of(walk, made))], "agent:bot": []}


def test_a_detail_with_evidence_asks_two_statements_more(walk: WalkWorld, tmp_path: Path) -> None:
    traveler = walk.open_traveler
    key = key_of(walk, traveler)
    with open_uow(walk.db, readonly=True) as uow:
        with count_statements(uow.conn()) as without:
            views.traveler_detail(uow.conn(), SCOPE, key)
    for step in ("formwork", "rebar"):
        walk.step(
            "rob", traveler, step,
            evidence={"submission_id": sheet(walk),
                      "file_ids": [attach(walk, tmp_path, traveler, step)]},
        )  # fmt: skip
    with open_uow(walk.db, readonly=True) as uow:
        with count_statements(uow.conn()) as seen:
            views.traveler_detail(uow.conn(), SCOPE, key)
    assert len(seen) == len(without) + 2


# --- every fact of the attempt (round 2) ---------------------------------------------------------


def named(step: views.StepRow) -> list[tuple[str, str]]:
    return [(s.id, s.key) for s in step.sheets]


def two_recorders(
    walk: WalkWorld, step: str, first: dict[str, Any], second: dict[str, Any]
) -> None:
    for who, evidence in (("rob", first), ("ria", second)):
        more = {"evidence": evidence} if evidence else {}
        walk.step(who, walk.open_traveler, step, **more)


def test_the_sheet_and_photos_of_the_second_recorder_show(walk: WalkWorld, tmp_path: Path) -> None:
    made = sheet(walk)
    photo = attach(walk, tmp_path, walk.open_traveler)
    two_recorders(walk, "formwork", {}, {"submission_id": made, "file_ids": [photo]})
    step = formwork(walk, "user", walk.open_traveler)
    assert (named(step), step.files) == ([(made, key_of(walk, made))], 1)


def test_sheets_are_in_the_order_recorded_and_files_are_counted_once(
    walk: WalkWorld, tmp_path: Path
) -> None:
    first, second = sheet(walk), sheet(walk)
    a, b = (attach(walk, tmp_path, walk.open_traveler, n) for n in ("a.jpg", "b.jpg"))
    two_recorders(
        walk,
        "formwork",
        {"submission_id": first, "file_ids": [a]},
        {"submission_id": second, "file_ids": [a, b]},
    )
    step = formwork(walk, "user", walk.open_traveler)
    assert [s.id for s in step.sheets] == [first, second]
    assert step.files == 2


def test_a_sheet_cited_twice_is_named_once(walk: WalkWorld) -> None:
    made = sheet(walk)
    two_recorders(walk, "formwork", {"submission_id": made}, {"submission_id": made})
    assert [s.id for s in formwork(walk, "user", walk.open_traveler).sheets] == [made]


def test_a_hidden_second_sheet_is_left_out_for_five_kinds_of_reader(
    walk: WalkWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    first, second = sheet(walk), sheet(walk)
    two_recorders(walk, "formwork", {"submission_id": first}, {"submission_id": second})
    restrict_sheets(walk, second, monkeypatch)
    for reader in READERS:
        shown = [first, second] if reader in MAY_READ_SECRET else [first]
        step = formwork(walk, reader, walk.open_traveler)
        assert [s.id for s in step.sheets] == shown, reader
    with open_uow(walk.db, readonly=True) as uow:  # the agent rule holds for every fact
        found = views.traveler_detail_for(
            uow.conn(), SCOPE, key_of(walk, walk.open_traveler), "agent:bot"
        )
    assert found is not None and found.steps[0].sheets == []


def test_a_returned_sheet_is_not_shown_even_when_sent_again(walk: WalkWorld) -> None:
    forms = Forms(walk.db)
    template = forms.template()
    first, second = (str(forms.submit("uma", template).stream_id) for _ in range(2))
    two_recorders(walk, "formwork", {"submission_id": first}, {"submission_id": second})
    forms.call("ada", "ReturnFormSubmission", submission_id=first, note="Wrong area")
    assert [s.id for s in formwork(walk, "user", walk.open_traveler).sheets] == [second]
    forms.call("uma", "SubmitForm", draft_id=first, answers=[{"q": "topic", "value": "Again"}])
    assert [s.id for s in formwork(walk, "user", walk.open_traveler).sheets] == [second]


def test_a_sheet_sent_again_before_it_is_cited_is_shown(walk: WalkWorld) -> None:
    forms = Forms(walk.db)
    made = sheet(walk)
    forms.call("ada", "ReturnFormSubmission", submission_id=made, note="Wrong area")
    forms.call("uma", "SubmitForm", draft_id=made, answers=[{"q": "topic", "value": "Again"}])
    walk.step("rob", walk.open_traveler, "formwork", evidence={"submission_id": made})
    assert [s.id for s in formwork(walk, "user", walk.open_traveler).sheets] == [made]


def test_five_steps_with_two_recorders_ask_one_statement_more(
    walk: WalkWorld, tmp_path: Path
) -> None:
    traveler, key = walk.open_traveler, key_of(walk, walk.open_traveler)

    def count() -> int:
        with open_uow(walk.db, readonly=True) as uow:
            with count_statements(uow.conn()) as seen:
                views.traveler_detail(uow.conn(), SCOPE, key, codes=False)
        return len(seen)

    without = count()

    def both(step: str, **more: Any) -> None:
        for who in ("rob", "ria"):
            photo = attach(walk, tmp_path, traveler, f"{step}-{who}")
            evidence = {"submission_id": sheet(walk), "file_ids": [photo]}
            walk.step(who, traveler, step, evidence=evidence, **more)

    for step in ("formwork", "rebar", "embeds"):
        both(step)
    walk.verify_gate(traveler)
    both("pour", quantity="12")
    walk.call("con", "ConfirmStep", traveler_id=traveler, step_key="pour",
              attempt=1, seen_fact_event_ids=walk.fact_ids(traveler, "pour"))  # fmt: skip
    both("cure")
    with open_uow(walk.db, readonly=True) as uow:
        found = views.traveler_detail(uow.conn(), SCOPE, key, codes=False)
    assert found is not None
    assert [len(s.sheets) for s in found.steps if s.sheets] == [2] * 5
    assert [s.files for s in found.steps if s.sheets] == [2] * 5
    assert count() == without + 3  # the sheets, the files, and the ledger once
