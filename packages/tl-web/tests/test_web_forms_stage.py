"""The stage of a record's form on the web (P2-SITEFORMS S9, part A): ``?stage=`` on the page, its
POST and the JSON route, as the person.

The inspection source is wrapped with a ``stage_binding`` of its own (what the permits source has:
a sign-on form, a private ``_context`` in ``fixed_args`` that ``arguments`` drops), so the page,
the POST and ``bound.record(stage=)`` are walked without a permit ledger; the permits half is
``packages/tl-modules/permits/tests/test_stage_bindings.py``. A record that is hidden, absent, of
a source with no stages, or asked for a stage it does not know, answers the one 404, byte for byte.
"""

from __future__ import annotations

import json
from datetime import datetime
from types import ModuleType
from typing import Any
from unittest import mock

import pytest
from sqlalchemy import Connection, text
from tl_core.confidentiality import Viewer
from tl_core.forms.registry import load_form_sources
from tl_core.forms.types import FormBinding
from tl_mod_forms import bound, views

PROJECT = "P123"
CONTEXT_MARK = "ctx-mark-4471"
YES = [{"q": "q1", "value": "yes", "note": None}]


class Staged:
    """The real inspection source, plus ``stage_binding`` for ``sign_on`` only."""

    def __init__(self, inner: Any) -> None:
        self.inner = inner
        self.record_type = inner.record_type
        self.view_word = inner.view_word

    def binding(self, conn: Connection, record_id: str, viewer: Viewer, now: datetime) -> Any:
        return self.inner.binding(conn, record_id, viewer, now)

    def fields(self, conn: Connection, binding: FormBinding, viewer: Viewer) -> Any:
        return self.inner.fields(conn, binding, viewer)

    def problems(self, fields: Any, answers: Any) -> Any:
        return self.inner.problems(fields, answers)

    def arguments(self, binding: FormBinding, answers: Any) -> Any:
        clean = binding.model_copy(
            update={"fixed_args": {k: v for k, v in binding.fixed_args.items() if k != "_context"}}
        )
        return self.inner.arguments(clean, answers)

    def stage_binding(
        self, conn: Connection, record_id: str, stage: str, viewer: Viewer, now: datetime
    ) -> FormBinding | None:
        if stage != "sign_on":
            return None
        found = self.inner.binding(conn, record_id, viewer, now)
        if found is None:
            return None
        context = {"_context": {"form_code": CONTEXT_MARK}}
        return found.model_copy(update={"fixed_args": {**found.fixed_args, **context}})


@pytest.fixture
def staged(monkeypatch: pytest.MonkeyPatch) -> None:
    real = load_form_sources()
    wrapped = {**real, "quality.Inspection": Staged(real["quality.Inspection"])}
    monkeypatch.setattr(bound, "load_form_sources", lambda: wrapped)
    monkeypatch.setattr(views, "load_form_sources", lambda: wrapped)


def get(web: Any, path: str, **params: str) -> Any:
    return web.client.get(path, params={"project": PROJECT, **params})


def post(web: Any, path: str, answers: Any, **params: str) -> Any:
    return web.client.post(
        path,
        params={"project": PROJECT, **params},
        headers=web.headers(),
        data={"csrf": web.csrf, "answers_json": json.dumps(answers), "draft_id": ""},
    )


def same(a: Any, b: Any) -> None:
    assert a.status_code == b.status_code
    assert a.content == b.content
    ignored = {"date", "set-cookie"}
    assert {k: v for k, v in a.headers.items() if k not in ignored} == {
        k: v for k, v in b.headers.items() if k not in ignored
    }


def event_count(fw: Any) -> int:
    with fw.world.backend(True) as uow:
        return int(uow.conn().execute(text("SELECT count(*) FROM events")).scalar_one())


def test_the_stage_page_is_the_form_of_the_stage_and_carries_the_stage_to_its_post(
    forms_world_ro: Any, staged: None, htmlkit: ModuleType
) -> None:
    fw = forms_world_ro
    key = fw.keys["insp_open"]
    got = get(fw.world.web("bob"), f"/web/forms/for/{key}", stage="sign_on")
    assert got.status_code == 200
    doc = htmlkit.parse(got.text)
    form = doc.by_id("fill-form")
    assert form is not None
    assert form.attrs["action"] == f"/web/forms/for/{key}/submit?project={PROJECT}&stage=sign_on"
    block = doc.by_id("form-model")
    assert block is not None
    assert [e["name"] for e in json.loads(block.text())["pages"][0]["elements"]] == ["q1", "q2"]
    plain = get(fw.world.web("bob"), f"/web/forms/for/{key}")  # no stage: the record's own form
    assert f'/submit?project={PROJECT}"' in plain.text and "stage=" not in plain.text


def test_the_private_context_is_in_no_page_and_no_json_body(
    forms_world_ro: Any, staged: None
) -> None:
    fw = forms_world_ro
    key = fw.keys["insp_open"]
    page = get(fw.world.web("bob"), f"/web/forms/for/{key}", stage="sign_on")
    api = fw.world.api("bob").get(
        f"/forms/for/{key}", params={"project": PROJECT, "stage": "sign_on"}
    )
    assert api.status_code == 200
    body = api.json()
    assert body["command"] and body["fixed_args"] and body["available"] is True
    for text_ in (page.text, api.text):
        assert CONTEXT_MARK not in text_ and "_context" not in text_
    assert "_context" not in json.dumps(body)
    assert all(not k.startswith("_") for k in body["fixed_args"])


def test_the_stage_post_runs_bound_record_with_the_stage_as_the_person(
    forms_world: Any, staged: None
) -> None:
    fw = forms_world
    web = fw.world.web("bob")
    key = fw.keys["insp_open"]
    with mock.patch.object(bound, "record", wraps=bound.record) as spy:
        got = post(web, f"/web/forms/for/{key}/submit", YES, stage="sign_on")
    assert got.status_code == 303, got.text
    assert got.headers["location"] == f"/web/p/{PROJECT}/records/{fw.ids['insp_open']}"
    assert spy.call_count == 1
    sent = spy.call_args.kwargs
    assert sent["stage"] == "sign_on" and sent["actor"] == "user:bob" and sent["source"] == "web"
    assert sent["record_id"] == fw.ids["insp_open"]
    with fw.world.backend(True) as uow:
        state = uow.conn().execute(
            text("SELECT state FROM cur_workflow_state WHERE record_id = :i"),
            {"i": fw.ids["insp_open"]},
        )
        assert state.scalar_one() == "Done"


def test_a_refusal_of_the_stage_post_is_the_status_line_and_writes_nothing(
    forms_world: Any, staged: None
) -> None:
    fw = forms_world
    web = fw.world.web("bob")
    key = fw.keys["insp_open"]
    before = event_count(fw)
    got = post(
        web, f"/web/forms/for/{key}/submit", [{"q": "q1", "value": "maybe"}], stage="sign_on"
    )
    assert got.status_code == 422 and "! the answers have problems: q1:" in got.text
    assert "maybe" not in got.text and CONTEXT_MARK not in got.text
    assert event_count(fw) == before


@pytest.mark.parametrize("who", ["boss", "ctl", "bob", "amy"])
def test_every_cause_of_no_such_stage_form_is_the_one_404(
    forms_world_ro: Any, staged: None, who: str
) -> None:
    fw = forms_world_ro
    web = fw.world.web(who)
    never = get(web, "/web/forms/for/P123-INS-9999", stage="sign_on")
    assert never.status_code == 404
    causes = {
        "an unknown stage": get(web, f"/web/forms/for/{fw.keys['insp_open']}", stage="bogus"),
        "a stage of a source with none": get(
            web, f"/web/forms/for/{fw.keys['insp_open']}", stage="hand_back"
        ),
    }
    if who not in ("ctl", "amy"):  # the readers of the privileged item may see the hidden one
        causes["a hidden record"] = get(
            web, f"/web/forms/for/{fw.keys['insp_hidden']}", stage="sign_on"
        )
    for name, got in causes.items():
        same(got, never) if got.status_code == 404 else pytest.fail(name)
    for stage in ("sign_on", "bogus"):  # the POST is the same page
        posted = post(web, "/web/forms/for/P123-INS-9999/submit", YES, stage=stage)
        again = post(web, f"/web/forms/for/{fw.keys['insp_open']}/submit", YES, stage="bogus")
        assert posted.status_code == 404
        same(again, posted)


def test_a_source_with_no_stage_binding_answers_every_stage_as_a_missing_record(
    forms_world_ro: Any,
) -> None:
    """No stub here: the inspection source has no ``stage_binding``."""
    fw = forms_world_ro
    web = fw.world.web("bob")
    never = get(web, "/web/forms/for/P123-INS-9999", stage="sign_on")
    for stage in ("sign_on", "hand_back"):
        same(get(web, f"/web/forms/for/{fw.keys['insp_open']}", stage=stage), never)
    api = fw.world.api("bob")
    absent = api.get("/forms/for/P123-INS-9999", params={"project": PROJECT, "stage": "sign_on"})
    plain = api.get(
        f"/forms/for/{fw.keys['insp_open']}", params={"project": PROJECT, "stage": "sign_on"}
    )
    assert (absent.status_code, plain.status_code) == (404, 404) and absent.content == plain.content


@pytest.mark.parametrize("who", ["boss", "ctl", "bob", "amy"])
def test_the_json_route_gives_a_hidden_record_and_a_bad_stage_the_same_404(
    forms_world_ro: Any, staged: None, who: str
) -> None:
    fw = forms_world_ro
    api = fw.world.api(who)

    def ask(key: str, stage: str) -> Any:
        return api.get(f"/forms/for/{key}", params={"project": PROJECT, "stage": stage})

    never = ask("P123-INS-9999", "sign_on")
    assert never.status_code == 404
    assert ask(fw.keys["insp_open"], "bogus").content == never.content  # not a 422
    assert ask("P123-INS-9999", "bogus").content == never.content  # a bad stage on an absent one
    if who not in ("ctl", "amy"):
        for stage in ("sign_on", "bogus"):
            hidden = ask(fw.keys["insp_hidden"], stage)
            assert (hidden.status_code, hidden.content) == (404, never.content), stage
    else:
        assert ask(fw.keys["insp_hidden"], "sign_on").status_code == 200
