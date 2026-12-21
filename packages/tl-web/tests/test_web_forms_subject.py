"""A general form about a record on the web (P2-SITEFORMS S9, part B): ``?subject=<key>``.

The page resolves the key as the person (``WebReadClient.get_record``), puts the id in a hidden
``subject_id`` and the draft and submit POSTs send it to the command; the POST reads the hidden id
again as the person (never trusted as sent). An unreadable or absent subject is the one 404 page.
The subject's own checks (project, class, depth) stay the command's.
"""

from __future__ import annotations

import json
from types import ModuleType
from typing import Any
from unittest import mock

import pytest
from sqlalchemy import text
from tl_web.reads import WebReadClient

PROJECT = "P123"
NEVER = "01J000000000000000000000"
MISSING_KEY = "P123-RFI-9999"


def get(web: Any, path: str, **params: str) -> Any:
    return web.client.get(path, params={"project": PROJECT, **params})


def post(web: Any, path: str, subject_id: str | None, answers: Any = None) -> Any:
    data = {"csrf": web.csrf, "draft_id": "", "answers_json": json.dumps(answers or GOOD)}
    if subject_id is not None:
        data["subject_id"] = subject_id
    return web.client.post(path, params={"project": PROJECT}, headers=web.headers(), data=data)


GOOD = [{"q": "topic", "value": "Ladders"}]


def events(fw: Any, kind: str) -> list[dict[str, Any]]:
    with fw.world.backend(True) as uow:
        rows = uow.conn().execute(
            text("SELECT payload FROM events WHERE event_type = :k ORDER BY rowid"), {"k": kind}
        )
        return [json.loads(r[0]) for r in rows]


def hidden_subject(htmlkit: ModuleType, response: Any) -> str | None:
    node = htmlkit.parse(response.text).by_id("subject_id")
    return None if node is None else node.attrs.get("value")


def test_the_page_with_a_readable_subject_carries_its_id_in_a_hidden_input(
    forms_world_ro: Any, htmlkit: ModuleType
) -> None:
    fw = forms_world_ro
    web = fw.world.web("bob")
    key = fw.world.numbers["open"]
    got = get(web, f"/web/forms/t/{fw.ids['talk']}", subject=key)
    assert got.status_code == 200
    assert hidden_subject(htmlkit, got) == fw.world.ids["open"]
    plain = get(web, f"/web/forms/t/{fw.ids['talk']}")
    assert hidden_subject(htmlkit, plain) == ""  # no subject: the input is there and empty


def test_a_draft_and_a_submit_send_the_subject_to_the_command(forms_world: Any) -> None:
    fw = forms_world
    web = fw.world.web("bob")
    subject = fw.world.ids["open"]
    saved = post(web, f"/web/forms/t/{fw.ids['talk']}/draft", subject)
    assert saved.status_code == 200, saved.text
    sent = post(web, f"/web/forms/t/{fw.ids['talk']}/submit", subject)
    assert sent.status_code == 303, sent.text
    assert [e["subject_id"] for e in events(fw, "Submission.DraftSaved")] == [subject]
    assert [e["subject_id"] for e in events(fw, "Submission.Submitted")] == [subject]
    none = post(web, f"/web/forms/t/{fw.ids['talk']}/submit", None)  # a form with no subject
    assert none.status_code == 303
    assert [e["subject_id"] for e in events(fw, "Submission.Submitted")][-1] is None


@pytest.mark.parametrize("who", ["boss", "ctl", "bob", "amy"])
def test_an_unreadable_or_absent_subject_is_the_one_404_page(forms_world_ro: Any, who: str) -> None:
    fw = forms_world_ro
    web = fw.world.web(who)
    path = f"/web/forms/t/{fw.ids['talk']}"
    never = get(web, path, subject=MISSING_KEY)
    assert never.status_code == 404
    for name in ("restricted_rfi", "secret_rfi", "other"):  # hidden to some, another project
        got = get(web, path, subject=fw.world.numbers[name])
        if got.status_code == 404:
            assert (got.content, dict(got.headers).keys()) == (never.content, never.headers.keys())
        else:  # a reader of the hidden one sees the form
            assert who in ("ctl", "boss", "amy") and name != "other"
    assert get(web, path, subject=fw.world.numbers["other"]).status_code == 404  # no echo of it
    assert fw.world.numbers["other"] not in get(web, path, subject=fw.world.numbers["other"]).text


def test_a_hidden_subject_is_a_404_for_a_plain_user_and_a_form_for_a_cleared_one(
    forms_world_ro: Any, htmlkit: ModuleType
) -> None:
    fw = forms_world_ro
    path = f"/web/forms/t/{fw.ids['talk']}"
    key = fw.world.numbers["restricted_rfi"]
    assert get(fw.world.web("bob"), path, subject=key).status_code == 404  # control: not a 200
    seen = get(fw.world.web("ctl"), path, subject=key)
    assert seen.status_code == 200
    assert hidden_subject(htmlkit, seen) == fw.world.ids["restricted_rfi"]


def test_a_forged_hidden_subject_stops_at_the_404_page_and_writes_nothing(
    forms_world: Any,
) -> None:
    fw = forms_world
    web = fw.world.web("bob")
    submit = f"/web/forms/t/{fw.ids['talk']}/submit"
    draft = f"/web/forms/t/{fw.ids['talk']}/draft"
    real = WebReadClient.get_record_by_id
    never = post(web, submit, NEVER)
    assert never.status_code == 404
    for path in (submit, draft):
        for name in ("restricted_rfi", "secret_rfi", "other"):  # not readable, or other project
            with mock.patch.object(
                WebReadClient, "get_record_by_id", autospec=True, side_effect=real
            ) as spy:
                got = post(web, path, fw.world.ids[name])
            assert got.status_code == 404 and got.content == never.content, (path, name)
            assert spy.call_count == 1  # read again as this person, not trusted as posted
    assert post(web, submit, "x" * 65).status_code == 404  # longer than any id
    assert events(fw, "Submission.Submitted") == [] and events(fw, "Submission.DraftSaved") == []


def test_the_subject_checks_that_stay_the_commands_are_not_skipped(forms_world: Any) -> None:
    """A submission is never the subject of another record: the command says no."""
    fw = forms_world
    web = fw.world.web("bob")
    made = post(web, f"/web/forms/t/{fw.ids['talk']}/submit", None)
    assert made.status_code == 303
    sub_id = events_streams(fw)[0]
    got = post(web, f"/web/forms/t/{fw.ids['talk']}/submit", sub_id)
    assert got.status_code in (404, 422)


def events_streams(fw: Any) -> list[str]:
    with fw.world.backend(True) as uow:
        rows = uow.conn().execute(
            text("SELECT stream_id FROM events WHERE event_type = 'Submission.Submitted'")
        )
        return [str(r[0]) for r in rows]
