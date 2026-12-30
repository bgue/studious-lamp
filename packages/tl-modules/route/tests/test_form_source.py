"""The form source of a traveler (P2-SITEFORMS S8): the step-evidence forms due from a person.

The route world: ``pour`` takes the form ``pour-record`` (version of the template made below).
``my_rows`` is a read under the viewer; ``binding`` answers ``None`` always.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from importlib.metadata import EntryPoint
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth import sessions
from tl_core.forms.registry import FormSourceLoadError, load_form_sources
from tl_core.forms.types import FormSource
from tl_core.kit import engine
from tl_mod_assign import crew_set
from tl_mod_assign.handlers import life
from tl_mod_assign.testing import RtWorld, write_package
from tl_mod_route import form_source as fs
from tl_mod_route.form_source import MY_ROWS_LIMIT, RouteFormSource, source
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import PASSWORD
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.quality.punch_world import SCOPE
from tl_testkit.subjects import fill_subjects

NOW = datetime(2026, 12, 2, 8, tzinfo=UTC)
CODE = "pour-record"


class Setup:
    """The route world with the form ``pour-record`` published and named by the ``pour`` step."""

    def __init__(self, world: RtWorld, schema_dir: Path) -> None:
        self.world = world
        self.forms = Forms(world.db)
        self.template = self.forms.template(form_code=CODE)
        self.version = int(
            world.scalar(
                "SELECT template_version FROM cur_forms_template WHERE id = :i", i=self.template
            )
        )
        self.schema_dir = schema_dir
        write_package(schema_dir, {"form": CODE, "version": self.version, "min_photos": 0})

    def assigned(self, step: str = "pour", to: str = "rob", accept: bool = True) -> tuple[str, str]:
        """A new traveler with an offered (and by default accepted) assignment of ``step``:
        ``(traveler id, assignment id)``."""
        traveler = self.world.traveler()
        return traveler, self.offer(traveler, step, to, accept)

    def offer(self, traveler: str, step: str, to: str = "rob", accept: bool = True) -> str:
        made = self.world.call(
            "uma",
            "OfferAssignment",
            assignee_id=f"user:{to}",
            window_start="2026-12-02",
            window_end="2026-12-03",
            lines=[{"kind": "step", "traveler_id": traveler, "step_key": step}],
        )
        assignment = str(made.stream_id)
        if accept:
            self.world.call(to, "AcceptAssignment", assignment_id=assignment)
        return assignment

    def submit(self, who: str, traveler: str, **more: Any) -> str:
        return str(self.forms.submit(who, self.template, subject_id=traveler, **more).stream_id)

    def rows(self, who: str, now: datetime = NOW) -> list[dict[str, Any]]:
        with open_uow(self.world.db, readonly=True) as uow:
            conn = uow.conn()
            viewer = cf.viewer_for_actor(conn, f"user:{who}")
            return source_of().my_rows(conn, viewer, now, SCOPE)

    def key(self, traveler: str) -> str:
        return str(self.world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler))

    def hide(self, traveler: str) -> None:
        """The traveler is hidden from a plain reader with its scope item (a projection write: the
        subject is now a restricted record)."""
        secret = self.world.hidden_record()
        with open_uow(self.world.db) as uow:
            uow.conn().execute(
                text("UPDATE cur_route_traveler SET subject_id = :s WHERE id = :i"),
                {"s": secret, "i": traveler},
            )
            fill_subjects(uow.conn(), [traveler])


def source_of() -> RouteFormSource:
    found = source()
    assert isinstance(found, RouteFormSource)
    return found


@pytest.fixture
def setup(world: RtWorld, schema_dir: Path) -> Setup:
    return Setup(world, schema_dir)


# --- the rows ----------------------------------------------------------------------------------


def test_the_assignee_sees_the_step_form_and_nobody_else_does(setup: Setup) -> None:
    traveler, _ = setup.assigned()
    other, _ = setup.assigned(to="ria")
    [row] = setup.rows("rob")
    assert row == {
        "record_id": traveler,
        "key": setup.key(traveler),
        "stage": "pour",
        "form_code": CODE,
        "kind": "step",
        "web": f"/web/forms/t/{setup.template}?project=P123&subject={setup.key(traveler)}",
    }
    [mine] = setup.rows("ria")
    assert mine["record_id"] == other
    assert setup.rows("uma") == [] and setup.rows("con") == []


def test_an_offered_a_cancelled_and_a_done_assignment_show_nothing(setup: Setup) -> None:
    traveler, offered = setup.assigned(accept=False)
    assert setup.rows("rob") == []
    second, cancelled = setup.assigned()
    assert len(setup.rows("rob")) == 1
    setup.world.call("uma", "CancelAssignment", assignment_id=cancelled, reason="Not needed")
    assert setup.rows("rob") == []
    setup.world.call("rob", "AcceptAssignment", assignment_id=offered)
    assert [r["record_id"] for r in setup.rows("rob")] == [traveler]
    assert second != traveler


def test_work_on_the_way_and_on_site_still_shows_its_form(setup: Setup) -> None:
    _, assignment = setup.assigned()
    for command in ("MarkOnTheWay", "MarkOnSite"):
        setup.world.call("rob", command, assignment_id=assignment)
        assert len(setup.rows("rob")) == 1


def test_a_step_without_evidence_shows_nothing(setup: Setup) -> None:
    setup.assigned(step="formwork")
    assert setup.rows("rob") == []


def test_a_recorded_step_shows_nothing(setup: Setup) -> None:
    traveler, _ = setup.assigned()
    setup.world.verify_gate(traveler)
    assert len(setup.rows("rob")) == 1
    # recorded with a submission of someone else: it is the recorded step that clears the row
    made = setup.submit("ria", traveler)
    setup.world.step("rob", traveler, "pour", quantity="12", evidence={"submission_id": made})
    assert setup.rows("rob") == []


def test_the_viewers_own_submission_removes_the_row_and_nobody_elses_does(setup: Setup) -> None:
    traveler, _ = setup.assigned()
    setup.submit("ria", traveler)  # someone else's
    setup.submit("uma", setup.world.traveler())  # the viewer's, for another traveler
    assert [r["record_id"] for r in setup.rows("rob")] == [traveler]
    setup.forms.save("rob", setup.template, subject_id=traveler)  # a draft is not a submission
    assert [r["record_id"] for r in setup.rows("rob")] == [traveler]
    setup.submit("rob", traveler)
    assert setup.rows("rob") == []


def test_a_voided_submission_does_not_count(setup: Setup) -> None:
    traveler, _ = setup.assigned()
    made = setup.submit("rob", traveler)
    assert setup.rows("rob") == []
    setup.forms.call("ada", "VoidFormSubmission", submission_id=made, reason="Wrong job")
    assert [r["record_id"] for r in setup.rows("rob")] == [traveler]


def test_a_submission_of_another_version_does_not_count(setup: Setup) -> None:
    traveler, _ = setup.assigned()
    revised = str(
        setup.forms.call("ada", "ReviseFormTemplate", template_id=setup.template).stream_id
    )
    setup.forms.call("ada", "PublishFormTemplate", template_id=revised)
    setup.forms.submit("rob", revised, subject_id=traveler)  # version 2: the step pins version 1
    assert [r["record_id"] for r in setup.rows("rob")] == [traveler]


def test_a_form_with_no_published_template_at_the_pinned_version_shows_nothing(
    setup: Setup,
) -> None:
    write_package(setup.schema_dir, {"form": CODE, "version": setup.version + 1, "min_photos": 0})
    setup.assigned()
    assert setup.rows("rob") == []


def test_a_traveler_whose_route_cannot_be_loaded_is_skipped(setup: Setup) -> None:
    setup.assigned()
    setup.assigned()
    assert len(setup.rows("rob")) == 2
    # the package now says something else: the travelers' pinned hash no longer matches
    write_package(setup.schema_dir, {"form": CODE, "version": setup.version, "min_photos": 3})
    assert setup.rows("rob") == []


# --- the viewer ----------------------------------------------------------------------------------


def test_a_hidden_traveler_is_missing_and_never_takes_a_slot(setup: Setup) -> None:
    hidden, _ = setup.assigned()
    shown, _ = setup.assigned()
    before = setup.rows("rob")
    assert [r["record_id"] for r in before] == [hidden, shown]
    setup.hide(hidden)
    got = setup.rows("rob")
    assert [r["record_id"] for r in got] == [shown]
    assert setup.key(hidden) not in repr(got)
    assert got == before[1:]  # the answer of a world where the hidden one was never offered


def test_the_cap_comes_after_the_viewer_filter(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    """101 readable lines and 5 hidden ones read as 100 rows, on a smaller cap here: three
    readable lines and two hidden ones that sort first read as three rows."""
    assert MY_ROWS_LIMIT == 100
    monkeypatch.setattr(fs, "MY_ROWS_LIMIT", 3)
    hidden = [setup.assigned()[0] for _ in range(2)]
    shown = [setup.assigned()[0] for _ in range(4)]
    for traveler in hidden:
        setup.hide(traveler)
    got = setup.rows("rob")
    assert [r["record_id"] for r in got] == shown[:3]


def test_an_agent_a_company_scope_and_a_missing_word_get_nothing(
    setup: Setup, monkeypatch: pytest.MonkeyPatch
) -> None:
    setup.assigned()
    assert len(setup.rows("rob")) == 1
    with open_uow(setup.world.db, readonly=True) as uow:
        conn = uow.conn()
        agent = cf.Viewer(actor="agent:bot", account="")
        assert source_of().my_rows(conn, agent, NOW, SCOPE) == []
        assert source_of().my_rows(conn, cf.LOWEST, NOW, SCOPE) == []
        rob = cf.viewer_for_actor(conn, "user:rob")
        assert source_of().my_rows(conn, rob, NOW, "company") == []
        assert source_of().my_rows(conn, rob, NOW, SCOPE.replace("P123", "P999")) == []
        monkeypatch.setattr(fs, "holds_word", lambda *a, **k: False)
        assert source_of().my_rows(conn, rob, NOW, SCOPE) == []
        monkeypatch.setattr(fs, "holds_word", _raises)
        assert source_of().my_rows(conn, rob, NOW, SCOPE) == []


def _raises(*args: Any, **kwargs: Any) -> bool:
    raise RuntimeError("no")


# --- the registry and the binding ---------------------------------------------------------------


def test_the_entry_point_is_found_by_the_registry() -> None:
    found = load_form_sources()
    assert isinstance(found["route.Traveler"], RouteFormSource)
    assert isinstance(source(), FormSource)
    assert (source().record_type, source().view_word) == ("route.Traveler", "route.view")


def test_two_sources_of_one_record_type_are_refused() -> None:
    point = EntryPoint(
        "route_traveler", "tl_mod_route.form_source:source", "throughline.form_sources"
    )
    twin = EntryPoint("route_twin", "tl_mod_route.form_source:source", "throughline.form_sources")
    with pytest.raises(FormSourceLoadError, match="declared twice"):
        load_form_sources([point, twin])


def test_binding_is_none_and_the_route_answers_as_for_a_missing_key(
    setup: Setup, tmp_path: Path
) -> None:
    traveler, _ = setup.assigned()
    with open_uow(setup.world.db, readonly=True) as uow:
        viewer = cf.viewer_for_actor(uow.conn(), "user:rob")
        assert source_of().binding(uow.conn(), traveler, viewer, NOW) is None
        assert source_of().binding(uow.conn(), setup.key(traveler), viewer, NOW) is None
    harness = Harness.build(tmp_path, target=setup.world.db)
    try:
        token = sessions.sign_in(harness.backend, username="rob", password=PASSWORD)[1]
        client = harness.client_for(None)
        client.headers.update({"Authorization": f"Bearer {token}"})
        key = setup.key(traveler)
        real = client.get(f"/forms/for/{key}", params={"project": "P123"})
        missing = client.get("/forms/for/P123-TRV-9999", params={"project": "P123"})
        assert real.status_code == missing.status_code == 404
        assert real.content == missing.content
        assert real.headers.get("content-type") == missing.headers.get("content-type")
    finally:
        harness.close()


# --- a crew as the assignee (P2-RT2A T7) --------------------------------------------------------

Clock = Callable[[datetime], None]
#: The day the crews are formed on; the offers are windowed after it.
FORMED = datetime(2026, 12, 1, 12, tzinfo=UTC)


@pytest.fixture
def at(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """Moves the clock the crew commands read (the day a span starts or ends is the site day)."""

    def move(moment: datetime) -> None:
        for module in (engine, crew_set, life):
            monkeypatch.setattr(module, "utcnow", lambda moment=moment: moment)

    move(FORMED)
    return move


def noon(day: str) -> datetime:
    """Noon UTC of ``day``: the same site day in every zone the tests use."""
    return datetime.fromisoformat(f"{day}T12:00:00").replace(tzinfo=UTC)


def crew_of(setup: Setup, *names: str) -> str:
    """A crew of ``rob`` (the foreman) and ``names``, formed on ``FORMED``'s day."""
    members = ",".join(f"user:{n}" for n in ("rob", *names))
    made = setup.world.run(
        "con", "FormCrew", {"name": "Concrete A", "members": members, "foreman": "user:rob"}
    )
    return str(made.stream_id)


def crew_offer(setup: Setup, crew: str, traveler: str, accept: bool = True) -> str:
    made = setup.world.call(
        "uma",
        "OfferAssignment",
        assignee_kind="crew",
        assignee_id=crew,
        window_start="2026-12-02",
        window_end="2026-12-03",
        lines=[{"kind": "step", "traveler_id": traveler, "step_key": "pour"}],
    )
    assignment = str(made.stream_id)
    if accept:
        setup.world.call("rob", "AcceptAssignment", assignment_id=assignment)
    return assignment


def test_each_member_and_the_foreman_see_the_row_and_an_outsider_does_not(
    setup: Setup, at: Clock
) -> None:
    crew = crew_of(setup, "ria")
    traveler = setup.world.traveler()
    crew_offer(setup, crew, traveler)
    assert [r["record_id"] for r in setup.rows("rob")] == [traveler]
    assert [r["record_id"] for r in setup.rows("ria")] == [traveler]
    assert setup.rows("uma") == [] and setup.rows("con") == []


def test_an_offered_crew_assignment_shows_nothing(setup: Setup, at: Clock) -> None:
    crew = crew_of(setup, "ria")
    crew_offer(setup, crew, setup.world.traveler(), accept=False)
    assert setup.rows("rob") == [] and setup.rows("ria") == []


@pytest.mark.parametrize(
    ("start", "end", "day", "seen"),
    [
        ("2026-12-01", "2026-12-01", "2026-12-02", False),  # ended yesterday
        ("2026-12-01", "2026-12-01", "2026-12-01", True),  # last day
        ("2026-12-03", "2026-12-05", "2026-12-02", False),  # starts tomorrow
        ("2026-12-03", "2026-12-05", "2026-12-03", True),  # first day
    ],
)
def test_a_member_sees_the_row_only_on_the_days_of_their_span(
    setup: Setup, at: Clock, start: str, end: str, day: str, seen: bool
) -> None:
    crew = crew_of(setup)
    traveler = setup.world.traveler()
    crew_offer(setup, crew, traveler)
    setup.world.call("con", "AddCrewMember", crew=crew, member="user:ria", from_day=start)
    setup.world.call("con", "EndCrewMember", crew=crew, member="user:ria", to_day=end)
    got = setup.rows("ria", now=noon(day))
    assert [r["record_id"] for r in got] == ([traveler] if seen else [])


def test_the_crew_day_is_the_site_day_and_not_the_utc_day(setup: Setup, at: Clock) -> None:
    crew = crew_of(setup)
    traveler = setup.world.traveler()
    crew_offer(setup, crew, traveler)
    setup.world.call("con", "AddCrewMember", crew=crew, member="user:ria", from_day="2026-12-02")
    # 03:00 UTC on the 2nd is still the 1st on the site (Toronto): not yet a member's day
    early = datetime(2026, 12, 2, 3, tzinfo=UTC)
    assert setup.rows("ria", now=early) == []
    assert [r["record_id"] for r in setup.rows("ria", now=noon("2026-12-02"))] == [traveler]


def test_one_members_submission_removes_only_their_row(setup: Setup, at: Clock) -> None:
    crew = crew_of(setup, "ria")
    traveler = setup.world.traveler()
    crew_offer(setup, crew, traveler)
    setup.submit("ria", traveler)
    assert setup.rows("ria") == []
    assert [r["record_id"] for r in setup.rows("rob")] == [traveler]


def test_a_member_who_cannot_read_a_restricted_traveler_gets_no_row_and_the_cap_counts_visible(
    setup: Setup, at: Clock, monkeypatch: pytest.MonkeyPatch
) -> None:
    crew = crew_of(setup, "ria")
    monkeypatch.setattr(fs, "MY_ROWS_LIMIT", 3)
    hidden = [setup.world.traveler() for _ in range(2)]
    shown = [setup.world.traveler() for _ in range(4)]
    for traveler in (*hidden, *shown):
        crew_offer(setup, crew, traveler)
    for traveler in hidden:
        setup.hide(traveler)
    got = setup.rows("ria")
    assert [r["record_id"] for r in got] == shown[:3]
    assert all(setup.key(h) not in repr(got) for h in hidden)
