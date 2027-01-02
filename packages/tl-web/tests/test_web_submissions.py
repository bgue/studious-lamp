"""The submissions log: ``GET /web/p/{project}/submissions`` (P2-WEB B-T05), read only.

The rows are the sent forms and the viewer's own drafts. A submission of a ``restricted`` template
and another person's draft are in no row, no count and no panel for ``bob``: their panels answer
as a key that never existed does. The panel shows each question's text and each answer; a record
answer shows the record's key, never its id; a script in an answer is escaped; and the page has no
button, since accept and return are not built.
"""

from __future__ import annotations

from typing import Any

import pytest
from sqlalchemy import text
from tl_web import routers
from tl_web.log import LOGS

PROJECT = "P123"
P = f"/web/p/{PROJECT}/submissions"
SENT_MARK = "sent-talk-mark-3310"
REST_MARK = "restmark-5521"
CTL_DRAFT = "ctl-draft-mark-7120"
SCRIPT = "<script>alert('sub-x')</script>"
NEVER = "01J000000000000000000000"
IGNORED_HEADERS = {"date", "set-cookie"}


def same(hidden: Any, never: Any) -> None:
    assert hidden.status_code == never.status_code
    a = {k: v for k, v in hidden.headers.items() if k not in IGNORED_HEADERS}
    b = {k: v for k, v in never.headers.items() if k not in IGNORED_HEADERS}
    assert a == b, "the headers of a hidden thing differ from those of a missing one"
    assert hidden.content == never.content


def field(fid: str, kind: str = "text", **more: Any) -> dict[str, Any]:
    """One format 2 question with every key written out (as the forms walk writes them)."""
    base: dict[str, Any] = {
        "id": fid, "text": f"Question {fid}", "kind": kind, "required": True, "unit": None,
        "min": None, "max": None, "choices": None, "fails_when": None, "section": None,
        "help": None, "visible_when": None,
    }  # fmt: skip
    base.update(more)
    return base


def record_key(world: Any, record: str) -> str:
    with world.backend(True) as uow:
        found = (
            uow.conn()
            .execute(text("SELECT key FROM cur_core_record WHERE id = :i"), {"i": record})
            .scalar_one()
        )
    return str(found)


@pytest.fixture(scope="module")
def subs(forms_world_ro: Any) -> dict[str, str]:
    """Sent forms by bob and ctl, a restricted one by ctl, a draft by ctl, and a record answer
    (an IWP, looked up) by bob. Ids by name; ``key`` for the sent ones that have a key."""
    fw = forms_world_ro
    out: dict[str, str] = {}
    sent = fw.run(
        "bob", "SubmitForm", template_id=fw.ids["talk"],
        answers=[{"q": "topic", "value": SENT_MARK}],
    )  # fmt: skip
    out["sent_key"] = str(sent.key)
    script = fw.run(
        "bob", "SubmitForm", template_id=fw.ids["talk"], answers=[{"q": "topic", "value": SCRIPT}]
    )  # fmt: skip
    out["script_key"] = str(script.key)
    made = fw.run(
        "boss", "DraftFormTemplate", scope="company", title="Restricted talk",
        answer_class="restricted", fields=[field("topic")],
    )  # fmt: skip
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=made.stream_id)
    hidden = fw.run(
        "ctl", "SubmitForm", template_id=str(made.stream_id),
        answers=[{"q": "topic", "value": REST_MARK}],
    )  # fmt: skip
    out["restricted_key"] = str(hidden.key)
    draft = fw.run(
        "ctl", "SaveFormDraft", template_id=fw.ids["talk"],
        answers=[{"q": "topic", "value": CTL_DRAFT}],
    )  # fmt: skip
    out["draft"] = str(draft.stream_id)
    out["tpl_restricted"] = str(made.stream_id)
    # a record answer: an IWP (``awp.IWP`` is a looked-up type), shown as its key
    from tl_testkit.awp import awp_world

    awp = awp_world.World(fw.world.target)
    awp.editions()
    iwp = awp.iwp("IWP for the lookup")
    out["iwp_id"] = str(iwp)
    out["iwp_key"] = record_key(fw.world, iwp)
    lookup = fw.run(
        "boss", "DraftFormTemplate", scope="company", title="Lookup form",
        fields=[field("topic"), field("target", "record", lookup={"record_type": "awp.IWP"})],
    )  # fmt: skip
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=lookup.stream_id)
    answers = [
        {"q": "topic", "value": "about a lookup"},
        {"q": "target", "value": out["iwp_id"]},
    ]
    looked = fw.run(
        "bob", "SubmitForm", template_id=str(lookup.stream_id), answers=answers
    )  # fmt: skip
    out["looked_key"] = str(looked.key)
    return out


def get(web: Any, path: str) -> Any:
    return web.client.get(path)


def panel(web: Any, number: str) -> Any:
    return web.client.get(f"{P}/panel/{number}")


def test_the_page_is_mounted_and_registered() -> None:
    import tl_web.pages.submissions as mod

    assert any(r is mod.router for r in routers.page_routers())
    assert LOGS["submissions"].SLUG == "submissions"


def test_a_sent_form_is_listed_and_its_panel_has_the_questions_and_the_answers(
    world: Any, subs: dict[str, str], htmlkit: Any
) -> None:
    bob = world.web("bob")
    page = htmlkit.parse(get(bob, P).text)
    assert page.regions() == list(htmlkit.LOG_REGIONS)
    assert subs["sent_key"] in [r.get("data-number") for r in page.log_rows()]
    body = htmlkit.parse(panel(bob, subs["sent_key"]).text)
    shown = body.visible_text()
    assert "Question topic" in shown and SENT_MARK in shown


def test_a_restricted_submission_and_another_persons_draft_are_in_no_row_for_bob(
    world: Any, subs: dict[str, str], htmlkit: Any
) -> None:
    bob = world.web("bob")
    page = htmlkit.parse(get(bob, P).text)
    numbers = [r.get("data-number") for r in page.log_rows()]
    assert subs["restricted_key"] not in numbers
    assert subs["draft"] not in numbers
    # bob's own two sent forms and his lookup form: three rows, and the count says three
    assert len(numbers) == 3
    assert "3 form submissions" in page.status()
    assert REST_MARK not in page.visible_text() and CTL_DRAFT not in page.visible_text()


@pytest.mark.parametrize("hidden_key", ["restricted_key", "draft"])
def test_a_hidden_panel_for_bob_is_the_panel_of_a_missing_key(
    world: Any, subs: dict[str, str], hidden_key: str
) -> None:
    bob = world.web("bob")
    hidden = panel(bob, subs[hidden_key])
    never = panel(bob, NEVER)
    same(hidden, never)
    assert REST_MARK not in hidden.text and CTL_DRAFT not in hidden.text
    assert subs[hidden_key] not in hidden.text


def test_the_author_sees_the_own_draft_as_draft_with_no_id_in_panel_or_crumb(
    world: Any, subs: dict[str, str]
) -> None:
    ctl = world.web("ctl")
    got = panel(ctl, subs["draft"])
    assert got.status_code == 200
    assert "(draft)" in got.text and CTL_DRAFT in got.text
    assert subs["draft"] not in got.text  # the panel and the crumb carry no id


def test_a_record_answer_shows_the_key_and_never_the_id(
    world: Any, subs: dict[str, str], htmlkit: Any
) -> None:
    got = panel(world.web("bob"), subs["looked_key"])
    assert got.status_code == 200
    assert subs["iwp_key"] in got.text
    assert subs["iwp_id"] not in got.text


def test_a_script_in_an_answer_is_escaped(world: Any, subs: dict[str, str]) -> None:
    got = panel(world.web("bob"), subs["script_key"])
    assert got.status_code == 200
    assert "&lt;script&gt;" in got.text
    assert "<script>alert('sub-x')" not in got.text


def test_the_page_has_no_button_in_the_panel_or_the_actions(
    world: Any, subs: dict[str, str], htmlkit: Any
) -> None:
    bob = world.web("bob")
    page = htmlkit.parse(get(bob, P).text)
    fragment = htmlkit.parse(panel(bob, subs["sent_key"]).text)
    for doc in (page, fragment):
        for region in ("log-panel", "log-actions"):
            node = doc.by_id(region)
            assert node is None or node.find_all("button") == []
    assert "Open" not in fragment.visible_text()


def test_a_record_answer_keeps_its_key_when_a_later_version_drops_the_question(
    world: Any, subs: dict[str, str], forms_world_ro: Any
) -> None:
    fw = forms_world_ro
    made = fw.run(
        "boss", "DraftFormTemplate", scope="company", title="Dropped lookup",
        fields=[field("topic"), field("target", "record", lookup={"record_type": "awp.IWP"})],
    )  # fmt: skip
    template = str(made.stream_id)
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=template)
    answers = [{"q": "topic", "value": "kept"}, {"q": "target", "value": subs["iwp_id"]}]
    sent = fw.run("bob", "SubmitForm", template_id=template, answers=answers)
    revised = fw.run("boss", "ReviseFormTemplate", scope="company", template_id=template)
    later = str(revised.stream_id)
    fw.run(
        "boss", "EditFormTemplate", scope="company", template_id=later, fields=[field("topic")]
    )  # fmt: skip
    fw.run("boss", "PublishFormTemplate", scope="company", template_id=later)
    got = panel(world.web("bob"), str(sent.key))
    assert got.status_code == 200 and "kept" in got.text
    assert subs["iwp_key"] in got.text and subs["iwp_id"] not in got.text


# --- a sheet older than the page of rows (P2-READY S4) -------------------------------------------


def numbers(htmlkit: Any, answer: Any) -> tuple[list[str], list[str]]:
    """The numbers of the rows, and of those among them that are selected."""
    rows = htmlkit.parse(answer.text).log_rows()
    return (
        [str(r.get("data-number")) for r in rows],
        [str(r.get("data-number")) for r in rows if r.get("aria-selected") == "true"],
    )


@pytest.fixture
def two_rows(monkeypatch: pytest.MonkeyPatch) -> None:
    import tl_web.pages.submissions as mod

    monkeypatch.setattr(mod, "SUBMISSION_LIMIT", 2)


def older(htmlkit: Any, bob: Any, subs: dict[str, str]) -> str:
    """A sheet of bob's that is not among the two rows read."""
    read, _ = numbers(htmlkit, get(bob, P))
    assert len(read) == 2
    return next(subs[k] for k in ("sent_key", "script_key", "looked_key") if subs[k] not in read)


def test_a_selected_sheet_older_than_the_rows_read_is_added_and_selected(
    world: Any, subs: dict[str, str], htmlkit: Any, two_rows: None
) -> None:
    bob = world.web("bob")
    wanted = older(htmlkit, bob, subs)
    read, selected = numbers(htmlkit, get(bob, f"{P}?sel={wanted}"))
    assert len(read) == 3 and selected == [wanted]
    assert panel(bob, wanted).status_code == 200  # and its row opens


@pytest.mark.parametrize("which", ["restricted_key", "draft", "unknown", "prefix"])
def test_a_sel_that_is_not_found_selects_nothing(
    world: Any, subs: dict[str, str], htmlkit: Any, two_rows: None, which: str
) -> None:
    bob = world.web("bob")
    plain, first = numbers(htmlkit, get(bob, P))
    assert first == plain[:1]
    sel = {"unknown": NEVER, "prefix": plain[0][:-1]}.get(which) or subs[which]
    got = get(bob, f"{P}?sel={sel}")
    assert got.status_code == 200
    assert numbers(htmlkit, got) == (plain, [])
    assert "Nothing here." in got.text
    assert REST_MARK not in got.text and CTL_DRAFT not in got.text
