"""My forms, legs (b) and (c): the rows each form source reports through its ``my_rows``
(P2-SITEFORMS Tmyc). The sources are stubs injected with ``load_form_sources``; forms may not import
permits."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_mod_forms import my_forms as my_forms_module
from tl_mod_forms.my_forms import MyFormRow, my_forms
from tl_testkit.forms.forms_world import SCOPE, World

UMA = cf.Viewer(actor="user:uma", level=0, account="user:uma")
BOT = cf.Viewer(actor="agent:bot", level=0, account="")
NOW = datetime.now(UTC)
TODAY = NOW.date()
DAY = timedelta(days=1)


class StubSource:
    """A form source: ``my_rows`` returns ``rows`` (or ``rows(viewer)``), or raises ``error``."""

    def __init__(self, record_type: str, rows: Any = (), *, error: Exception | None = None) -> None:
        self.record_type = record_type
        self.rows: Any = rows
        self.error = error
        self.viewers: list[cf.Viewer] = []

    def my_rows(
        self, conn: Any, viewer: cf.Viewer, now: datetime, scope: str
    ) -> list[dict[str, Any]]:
        self.viewers.append(viewer)
        if self.error is not None:
            raise self.error
        source_rows: Any = self.rows
        found: Any = source_rows(viewer) if callable(source_rows) else source_rows
        return list(found)


class NoRowsSource:
    """A form source with no ``my_rows`` at all: it is skipped."""

    record_type = "x.NoRows"


def use(monkeypatch: pytest.MonkeyPatch, *sources: Any) -> None:
    ordered = sorted(sources, key=lambda s: s.record_type)
    monkeypatch.setattr(
        my_forms_module, "load_form_sources", lambda: {s.record_type: s for s in ordered}
    )


def step(
    key: str, stage: str = "sign_on", code: str = "permit-signon", **more: Any
) -> dict[str, Any]:
    return {
        "record_id": f"rec-{key}",
        "key": key,
        "stage": stage,
        "form_code": code,
        "kind": "permit_stage",
        **more,
    }


def mine(world: World, viewer: cf.Viewer = UMA, **more: Any) -> list[MyFormRow]:
    with open_uow(world.db, readonly=True) as uow:
        return my_forms(uow.conn(), viewer, TODAY, NOW, scope=SCOPE, **more).rows


def page(world: World, viewer: cf.Viewer = UMA, **more: Any) -> Any:
    with open_uow(world.db, readonly=True) as uow:
        return my_forms(uow.conn(), viewer, TODAY, NOW, scope=SCOPE, **more)


def distribute(world: World, audience: list[str], **more: Any) -> None:
    fields: dict[str, Any] = {
        "form_code": "daily-prestart",
        "audience": audience,
        "cadence": "daily",
        "active_from": (TODAY - DAY).isoformat(),
        "heading": "Daily pre-start",
    }
    world.call("ada", "DistributeForm", **{**fields, **more})


@pytest.fixture
def prestart(world: World) -> str:
    return world.template(form_code="daily-prestart")


# --- the union and its shape --------------------------------------------------------------------


def test_a_source_row_is_a_step_between_the_distributions_and_the_drafts(
    world: World, prestart: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.template(form_code="permit-signon")
    distribute(world, ["account:uma"], heading="Daily pre-start")
    world.save("uma", prestart)
    use(monkeypatch, StubSource("permits.Permit", [step("P123-PTW-0007")]))
    rows = mine(world)
    assert [r.kind for r in rows] == ["distribution", "step", "draft"]
    row = rows[1]
    assert (row.kind, row.form_code, row.label, row.key, row.due_time) == (
        "step",
        "permit-signon",
        "P123-PTW-0007",
        "P123-PTW-0007",
        None,
    )
    assert row.links.web == "/web/forms/for/P123-PTW-0007?project=P123&stage=sign_on"
    assert row.links.message is False


def test_a_row_carried_web_path_is_used_and_any_other_web_value_is_ignored(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    carried = "/web/forms/t/abc?project=P123&draft=d1"
    use(
        monkeypatch,
        StubSource(
            "assign.Step",
            [step("S-1", web=carried), step("S-2", web="https://elsewhere.example/x")],
        ),
    )
    by_key = {r.key: r.links.web for r in mine(world)}
    assert by_key == {
        "S-1": carried,
        "S-2": "/web/forms/for/S-2?project=P123&stage=sign_on",
    }


def test_a_stage_part_is_left_out_when_the_row_has_no_stage(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    use(monkeypatch, StubSource("assign.Step", [step("S-9", stage=None)]))  # type: ignore[arg-type]
    (row,) = mine(world)
    assert row.links.web == "/web/forms/for/S-9?project=P123"


def test_the_viewer_filter_of_the_source_is_applied_and_the_viewer_is_the_callers(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def rows_for(viewer: cf.Viewer) -> list[dict[str, Any]]:
        shown = [step("P123-A")]
        if viewer.level >= 1:  # a restricted record: only a cleared viewer may see its row
            shown.append(step("P123-HIDDEN"))
        return shown

    source = StubSource("permits.Permit", rows_for)
    use(monkeypatch, source)
    assert [r.key for r in mine(world, UMA)] == ["P123-A"]
    page_for_uma = page(world, UMA)
    assert page_for_uma.total == 1
    cleared = cf.Viewer(actor="user:uma", level=1, account="user:uma")
    assert [r.key for r in mine(world, cleared)] == ["P123-A", "P123-HIDDEN"]
    assert source.viewers[0] is not None and source.viewers[0].level == 0
    assert source.viewers[-1].level == 1


def test_limit_and_offset_cut_after_the_union_and_total_counts_the_union(
    world: World, prestart: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    distribute(world, ["account:uma"], heading="D")
    use(monkeypatch, StubSource("permits.Permit", [step(f"P123-{n}") for n in "ABC"]))
    whole = page(world, UMA)
    assert whole.total == 4
    cut = page(world, UMA, limit=2, offset=1)
    assert (cut.total, [r.key for r in cut.rows]) == (4, ["P123-A", "P123-B"])
    tail = page(world, UMA, limit=10, offset=3)
    assert (tail.total, [r.key for r in tail.rows]) == (4, ["P123-C"])


# --- failures and malformed rows ----------------------------------------------------------------


def test_a_source_that_raises_is_skipped_and_logs_its_type_not_its_message(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    broken = StubSource("bad.Broken", error=RuntimeError("SECRET-MARKER-123 record text"), rows=[])
    use(monkeypatch, broken, StubSource("permits.Permit", [step("P123-OK")]))
    with caplog.at_level(logging.WARNING, logger=my_forms_module.__name__):
        rows = mine(world)
    assert [r.key for r in rows] == ["P123-OK"]
    messages = [r.getMessage() for r in caplog.records if r.name == my_forms_module.__name__]
    assert messages == ["form source 'bad.Broken' my_rows failed: RuntimeError"]
    assert "SECRET-MARKER-123" not in caplog.text


def test_a_source_without_my_rows_is_skipped(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    use(monkeypatch, NoRowsSource(), StubSource("permits.Permit", [step("P123-OK")]))
    assert [r.key for r in mine(world)] == ["P123-OK"]


def test_malformed_rows_are_skipped_and_never_raised(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    no_key = {"record_id": "r", "stage": "sign_on", "form_code": "permit-signon"}
    int_key = step("unused") | {"key": 7}
    int_code = step("P123-X") | {"form_code": 3}
    not_a_dict = "P123-STRING"
    use(
        monkeypatch,
        StubSource("permits.Permit", [no_key, int_key, int_code, not_a_dict, step("P123-OK")]),
    )
    assert [r.key for r in mine(world)] == ["P123-OK"]


def test_agents_and_the_system_get_an_empty_page_and_no_source_is_called(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = StubSource("permits.Permit", [step("P123-OK")])
    use(monkeypatch, source)
    for viewer in (BOT, cf.Viewer(actor="user:uma", level=1, account="", system=True)):
        shown = page(world, viewer)
        assert (shown.rows, shown.total) == ([], 0)
    assert source.viewers == []


# --- links.message ------------------------------------------------------------------------------


def test_message_is_true_when_the_newest_published_template_lists_it_and_bound_ones_count(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.template(form_code="toolbox", channels=["web", "message"])
    world.template(form_code="daily-prestart")
    world.template(
        form_code="bound-form", channels=["message"], bound_record_type="quality.PunchItem"
    )
    use(
        monkeypatch,
        StubSource(
            "permits.Permit",
            [
                step("P123-1", code="toolbox"),
                step("P123-2", code="daily-prestart"),
                step("P123-3", code="bound-form"),
            ],
        ),
    )
    flags = {r.key: r.links.message for r in mine(world)}
    assert flags == {"P123-1": True, "P123-2": False, "P123-3": True}


def test_a_step_row_and_a_distribution_of_the_same_form_both_show(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.template(form_code="toolbox")
    distribute(world, ["account:uma"], form_code="toolbox", heading="Toolbox")
    use(monkeypatch, StubSource("permits.Permit", [step("P123-T", code="toolbox")]))
    rows = mine(world)
    assert sorted(r.kind for r in rows) == ["distribution", "step"]
    assert {r.form_code for r in rows} == {"toolbox"}
