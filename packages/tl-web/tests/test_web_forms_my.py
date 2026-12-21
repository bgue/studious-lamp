"""``/web/forms/my``, the phone landing page (P2-SITEFORMS T2a).

The rows come from the route ``GET /forms/my`` read as the viewer; the page groups them and shows
each ``links.web`` as an anchor. The tests fill a real world (a distribution, a draft) and, for the
rows a fixture cannot make cheaply (a permit stage, a link that is not a web path), hand the client
a ``Page`` of real ``MyFormRow`` values. Fixtures as ``test_web_forms_pages.py``.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from types import ModuleType, SimpleNamespace
from typing import Any

import pytest
from tl_mod_forms.my_forms import MyFormLinks, MyFormRow
from tl_web.reads import WebReadClient

PROJECT = "P123"
SCOPE = f"project:{PROJECT}"
HEADING = "Daily pre-start"
TEMPLATE_KEY = "daily-prestart"


def _field(fid: str) -> dict[str, Any]:
    return {
        "id": fid, "text": f"Question {fid}", "kind": "text", "required": True, "unit": None,
        "min": None, "max": None, "choices": None, "fails_when": None, "section": None,
        "help": None, "visible_when": None,
    }  # fmt: skip


def _yesterday() -> date:
    return datetime.now(UTC).date() - timedelta(days=1)


def _distribute(fw: Any, audience: list[str], heading: str = HEADING) -> None:
    """A published ``daily-prestart`` distributed to ``audience``, due 06:30, on the web."""
    made = fw.run("boss", "DraftFormTemplate", scope="company", title="Pre-start",
                  fields=[_field("topic")], form_code=TEMPLATE_KEY)  # fmt: skip
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=made.stream_id)
    fw.run(
        "boss",
        "DistributeForm",
        scope=SCOPE,
        form_code=TEMPLATE_KEY,
        audience=audience,
        cadence="daily",
        due_time="06:30",
        surfaces=["web"],
        active_from=_yesterday(),
        heading=heading,
    )  # fmt: skip


def page(fw: Any, who: str, path: str = "/web/forms/my", **params: str) -> Any:
    return fw.world.web(who).client.get(path, params={"project": PROJECT, **params})


def links(htmlkit: ModuleType, response: Any) -> list[tuple[str, str]]:
    return htmlkit.parse(response.text).links()


def route_rows(fw: Any, who: str) -> list[Any]:
    """The rows the JSON route answers the viewer, read through the same mirror the page uses."""
    return fw.world.reads(who).list_my_forms(PROJECT).rows


def fake_rows(monkeypatch: pytest.MonkeyPatch, rows: list[MyFormRow]) -> list[int]:
    """Replace the page's read: it returns ``rows`` and counts its calls."""
    calls: list[int] = []

    def fake(self: WebReadClient, project: str, *, limit: int = 100, offset: int = 0) -> Any:
        calls.append(1)
        assert project == PROJECT
        return SimpleNamespace(rows=rows, total=len(rows), limit=limit, offset=offset)

    monkeypatch.setattr(WebReadClient, "list_my_forms", fake)
    return calls


def step(key: str, code: str, web: str, label: str | None = None) -> MyFormRow:
    return MyFormRow(
        kind="step",
        form_code=code,
        label=label or key,
        due_time=None,
        links=MyFormLinks(web=web, message=False),
        key=key,
    )


# --- the real route -------------------------------------------------------------------------------


def test_a_person_in_the_audience_sees_the_heading_the_time_and_an_open_link(
    forms_world: Any, htmlkit: ModuleType
) -> None:
    fw = forms_world
    _distribute(fw, ["account:bob"])
    got = page(fw, "bob")
    assert got.status_code == 200
    assert HEADING in got.text and "due 06:30" in got.text and "also by text" not in got.text
    (row,) = [r for r in route_rows(fw, "bob") if r.kind == "distribution"]
    assert (row.links.web, "Open") in [(h, t.strip()) for h, t in links(htmlkit, got)]


def test_a_person_not_in_the_audience_sees_nothing_is_due(
    forms_world: Any, htmlkit: ModuleType
) -> None:
    fw = forms_world
    _distribute(fw, ["account:bob"])
    got = page(fw, "amy")
    assert got.status_code == 200
    assert "Nothing is due." in got.text
    assert HEADING not in got.text
    assert not [h for h, _ in links(htmlkit, got) if h.startswith("/web/forms/t/")]


def test_a_draft_shows_under_your_drafts_and_another_persons_draft_does_not(
    forms_world: Any, htmlkit: ModuleType
) -> None:
    fw = forms_world
    made = fw.run("boss", "DraftFormTemplate", scope="company", title="Site walk",
                  fields=[_field("topic")])  # fmt: skip
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=made.stream_id)
    fw.run("bob", "SaveFormDraft", template_id=str(made.stream_id),
           answers=[{"q": "topic", "value": "gate"}])  # fmt: skip
    mine = page(fw, "bob")
    assert "Your drafts" in mine.text and "Site walk" in mine.text
    assert any(h.startswith("/web/forms/t/") and t == "Continue" for h, t in links(htmlkit, mine))
    theirs = page(fw, "amy")
    assert "Site walk" not in theirs.text and "Your drafts" not in theirs.text


# --- the rows (a fake read of real row values) ---------------------------------------------------


def test_two_step_rows_of_one_key_are_both_shown_with_their_form_codes(
    monkeypatch: pytest.MonkeyPatch, forms_world: Any
) -> None:
    rows = [
        step("P123-PTW-0007", "sign-on", "/web/forms/for/P123-PTW-0007?project=P123&stage=sign"),
        step("P123-PTW-0007", "hand-back", "/web/forms/for/P123-PTW-0007?project=P123&stage=hand"),
    ]  # fmt: skip
    fake_rows(monkeypatch, rows)
    got = page(forms_world, "bob")
    assert "On your records" in got.text
    assert got.text.count("P123-PTW-0007 · sign-on") == 1
    assert got.text.count("P123-PTW-0007 · hand-back") == 1


def test_a_stage_link_holds_an_escaped_ampersand_and_nothing_unescaped(
    monkeypatch: pytest.MonkeyPatch, forms_world: Any, htmlkit: ModuleType
) -> None:
    web = "/web/forms/for/P123-PTW-0007?project=P123&stage=sign_on"
    fake_rows(monkeypatch, [step("P123-PTW-0007", "sign-on", web)])
    got = page(forms_world, "bob")
    assert 'href="/web/forms/for/P123-PTW-0007?project=P123&amp;stage=sign_on"' in got.text
    assert "&stage=" not in got.text
    assert (web, "Open") in [(h, t.strip()) for h, t in links(htmlkit, got)]


def test_a_link_that_is_not_a_web_path_renders_as_text_only(
    monkeypatch: pytest.MonkeyPatch, forms_world: Any, htmlkit: ModuleType
) -> None:
    fake_rows(monkeypatch, [step("P123-PTW-0009", "sign-on", "https://elsewhere.example/x")])
    got = page(forms_world, "bob")
    assert "P123-PTW-0009" in got.text
    assert "elsewhere.example" not in got.text
    assert not [h for h, _ in links(htmlkit, got) if "elsewhere" in h]


def test_a_heading_holding_script_is_escaped_and_the_page_has_no_script_or_style(
    monkeypatch: pytest.MonkeyPatch, forms_world: Any
) -> None:
    hostile = MyFormRow(
        kind="distribution",
        form_code="daily-prestart",
        label="<script>alert(1)</script>",
        due_time="06:30",
        links=MyFormLinks(web="/web/forms/t/T-1?project=P123", message=True),
        key="P123-FDS-0001",
    )
    fake_rows(monkeypatch, [hostile])
    got = page(forms_world, "bob")
    assert "<script>alert(1)</script>" not in got.text
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in got.text
    assert "style=" not in got.text
    assert not any(a in got.text for a in (" onclick=", " onload=", " onerror="))


def test_the_page_calls_the_one_read_and_shows_what_it_returns(
    monkeypatch: pytest.MonkeyPatch, forms_world: Any
) -> None:
    calls = fake_rows(
        monkeypatch, [step("P123-PTW-0011", "sign-on", "/web/forms/t/T-1?project=P123")]
    )
    got = page(forms_world, "bob")
    assert got.status_code == 200
    assert len(calls) == 1
    assert "P123-PTW-0011" in got.text


# --- the closed guard and the miss ----------------------------------------------------------------


def test_an_agent_gets_the_closed_guards_answer_as_the_other_forms_pages(
    forms_world: Any,
) -> None:
    bot = forms_world.world.web("bot").client
    mine = bot.get("/web/forms/my", params={"project": PROJECT})
    listed = bot.get("/web/forms", params={"project": PROJECT})
    assert mine.status_code == listed.status_code
    assert mine.status_code != 200


def test_a_missing_or_bad_project_is_the_one_404_page(
    forms_world: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TL_PROJECT", raising=False)
    client = forms_world.world.web("bob").client
    missing = client.get("/web/forms/my")
    bad = client.get("/web/forms/my", params={"project": "../x"})
    assert missing.status_code == bad.status_code == 404
    assert missing.text == bad.text


def test_the_page_is_on_the_mirror_of_the_route(forms_world: Any) -> None:
    fw = forms_world
    _distribute(fw, ["account:bob"])
    mirrored = fw.world.reads("bob").list_my_forms(PROJECT)
    assert [r.label for r in mirrored.rows] == [HEADING]
    assert all(isinstance(r, MyFormRow) for r in mirrored.rows)


# --- five readers and the agent -------------------------------------------------------------------

#: The seeded records a source may report a step for (each has a key; the class says who reads it).
SEEDED = ("open", "restricted", "privileged", "secret_rfi")


def test_five_readers_each_see_only_the_step_rows_of_records_they_may_read(
    monkeypatch: pytest.MonkeyPatch, forms_world_ro: Any, k: Any
) -> None:
    """A stub source answers as a real one must (a step row for each seeded record the viewer may
    read, ``is_hidden`` under the viewer; none for a hidden one). The page, through the real route
    and the real mirror, shows each of ``bob``, ``ctl``, ``boss`` and ``amy`` the keys of the
    classes they may read and no other key; the agent is closed."""
    from tl_core import confidentiality as cf
    from tl_mod_forms import my_forms as my_forms_module

    world = forms_world_ro.world
    keys = {name: world.numbers[name] for name in SEEDED}
    record = {world.ids[name]: name for name in SEEDED}

    class Stub:
        record_type = "x.Seeded"

        def my_rows(self, conn: Any, viewer: Any, now: Any, scope: str) -> list[dict[str, Any]]:
            return [
                {"record_id": rid, "key": keys[name], "stage": "sign_on", "form_code": "sign-on",
                 "kind": "permit_stage"}
                for rid, name in record.items()
                if not cf.is_hidden(conn, rid, viewer)
            ]  # fmt: skip

    monkeypatch.setattr(my_forms_module, "load_form_sources", lambda: {"x.Seeded": Stub()})
    seen: dict[str, set[str]] = {}
    for reader in ("bob", "ctl", "boss", "amy"):
        got = page(forms_world_ro, reader)
        assert got.status_code == 200
        allowed = {keys[name] for name in SEEDED if name in k.MAY_READ[reader]}
        shown = {key for key in keys.values() if key in got.text}
        assert shown == allowed, reader
        assert {r.key for r in route_rows(forms_world_ro, reader)} == allowed, reader
        seen[reader] = shown
    assert len({frozenset(v) for v in seen.values()}) > 1  # the classes do differ in this world
    bot = world.web("bot").client.get("/web/forms/my", params={"project": PROJECT})
    assert bot.status_code != 200
    assert not [key for key in keys.values() if key in bot.text]
