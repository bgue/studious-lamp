"""The one-use review link on the fill page (P2-SITEFORMS-S7b; plan Sec-16): ``?fill=<token>`` on
the one route of a general form fills the page with the answers of the person's own fill, once.
Every other case (another account, a second use, an expired link, a fill that was dropped, a link
for another form) is the one 404 page of a missing form: the same bytes."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime, timedelta
from types import ModuleType
from typing import Any

import pytest
from sqlalchemy import text
from tl_core.channels.formfill import link, store
from tl_core.channels.formplan import store as plan_store
from tl_core.channels.notify.send import binding as bound_of
from tl_testkit.channels.fake_chat import FakeChat
from tl_testkit.channels.fake_sms import FakeSms
from tl_testkit.channels.notify_world import Clock, Lab

PROJECT = "P123"
MARKER = "zq-rail-7731"
DIGEST = "ab" * 32


class Link:
    """A binding of ``bob``, a fill of the ``talk`` form in its review, and a plan."""

    def __init__(self, fw: Any) -> None:
        self.fw = fw
        clock = Clock(datetime.now(UTC))
        self.lab = Lab(fw.world.target, None, clock, FakeSms(clock=clock), FakeChat(clock=clock))
        self.binding_id = self.lab.bind("bob", self.lab.sms)
        self.now = datetime.now(UTC)
        self.template = fw.ids["talk"]

    def fill(self, template: str | None = None) -> Any:
        pin = {
            "template_id": template or self.template,
            "version": 1,
            "fmt": 2,
            "scope": f"project:{PROJECT}",
            "code": "talk",
        }
        answers = [{"q": "topic", "value": MARKER, "note": None}]
        with self.fw.world.backend(False) as uow:
            conn = uow.conn()
            made = store.create(
                conn,
                self.binding_id,
                pin,
                {},
                {"fmt": 2, "at": None, "phase": "review"},
                answers,
                self.now,
            )
            assert made is not None
            plan_store.save(
                conn, self.binding_id, made.fill_id, DIGEST, self.now, timedelta(minutes=30)
            )
            return made

    def issue(self, fill: Any, when: datetime | None = None) -> str:
        with self.fw.world.backend(False) as uow:
            conn = uow.conn()
            bound = bound_of(conn, self.binding_id)
            assert bound is not None
            return link.issue(conn, bound, fill, DIGEST, when or self.now).token

    def rows(self) -> int:
        with self.fw.world.backend(True) as uow:
            return int(uow.conn().execute(text("SELECT COUNT(*) FROM ch_form_link")).scalar_one())


@pytest.fixture
def made(forms_world: Any) -> Link:
    return Link(forms_world)


def get(fw: Any, who: str, template: str, token: str | None = None, **more: str) -> Any:
    params = {"project": PROJECT, **more, **({} if token is None else {"fill": token})}
    sessions = fw.world.__dict__.setdefault("_link_webs", {})  # one sign-in a person: one CSRF
    if who not in sessions:
        sessions[who] = fw.world.web(who)
    web = sessions[who]
    return web.client.get(f"/web/forms/t/{template}", params=params)


def answers_in(response: Any, htmlkit: ModuleType) -> list[dict[str, Any]]:
    field = htmlkit.parse(response.text).by_id("answers_json") or next(
        n
        for n in htmlkit.parse(response.text).all()
        if n.tag == "input" and n.attrs.get("name") == "answers_json"
    )
    return json.loads(field.attrs.get("value", "[]"))


def test_the_signed_in_owner_sees_the_answers_of_the_fill_once(
    forms_world: Any, made: Link, htmlkit: ModuleType
) -> None:
    token = made.issue(made.fill())
    got = get(forms_world, "bob", made.template, token)
    assert got.status_code == 200
    assert answers_in(got, htmlkit) == [{"q": "topic", "value": MARKER}]
    assert token not in got.text  # the page never echoes the link
    assert got.headers["cache-control"] == "no-store"
    again = get(forms_world, "bob", made.template, token)
    assert again.status_code == 404 and MARKER not in again.text


def test_every_refusal_is_the_one_404_of_a_missing_form(forms_world: Any, made: Link) -> None:
    fill = made.fill()
    token = made.issue(fill)
    expired = made.issue(fill, made.now - link.LINK_LIFE - timedelta(seconds=1))  # voids `token`
    missing = get(forms_world, "bob", "01J000000000000000000000")
    assert missing.status_code == 404
    other = get(forms_world, "ctl", made.template, expired)  # another account
    theirs = get(forms_world, "ctl", "01J000000000000000000000")  # (a page holds its CSRF token)
    assert other.status_code == 404 and other.content == theirs.content
    never = get(forms_world, "bob", made.template, "0" * 20)
    gone = get(forms_world, "bob", made.template, token)  # replaced by the second issue
    late = get(forms_world, "bob", made.template, expired)  # past its ten minutes
    for answer in (never, gone, late):
        assert answer.status_code == 404
        assert answer.content == missing.content


def test_another_account_does_not_burn_the_link(forms_world: Any, made: Link) -> None:
    token = made.issue(made.fill())
    assert get(forms_world, "ctl", made.template, token).status_code == 404
    assert get(forms_world, "boss", made.template, token).status_code == 404
    assert get(forms_world, "bob", made.template, token).status_code == 200


def test_a_dropped_fill_leaves_a_dead_link(forms_world: Any, made: Link) -> None:
    token = made.issue(made.fill())
    with forms_world.world.backend(False) as uow:
        store.delete(uow.conn(), made.binding_id)
    assert get(forms_world, "bob", made.template, token).status_code == 404


def test_a_link_for_another_form_is_refused_and_still_works_where_it_was_meant(
    forms_world: Any, made: Link
) -> None:
    token = made.issue(made.fill())
    assert get(forms_world, "bob", forms_world.ids["plant"], token).status_code == 404
    assert get(forms_world, "bob", made.template, token).status_code == 200


def test_a_link_and_a_draft_together_and_a_link_for_another_project_are_refused(
    forms_world: Any, made: Link
) -> None:
    token = made.issue(made.fill())
    assert get(forms_world, "bob", made.template, token, draft="x").status_code == 404
    other = get(forms_world, "bob", made.template, token, project="P999")
    assert other.status_code == 404
    assert get(forms_world, "bob", made.template, token).status_code == 200


def test_the_page_with_a_link_holds_no_inline_script_but_the_data_block(
    forms_world: Any, made: Link, htmlkit: ModuleType
) -> None:
    got = get(forms_world, "bob", made.template, made.issue(made.fill()))
    doc = htmlkit.parse(got.text)
    assert [p for p in doc.inline_problems() if p != "script without src"] == ["script with a body"]
    assert re.search(r"\son[a-z]+=", got.text) is None and "style=" not in got.text
