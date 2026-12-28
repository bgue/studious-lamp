"""An offer that shows lines and carries inputs, on the web (P2-QUAL-K6). The offer is the real
one with ``shows`` and ``carries`` added; the command the route would run is caught."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest import mock

import pytest
from tl_core.actions import RecordActions
from tl_web import actions as web_actions
from tl_web import present
from tl_web.reads import WebReadClient

P = "/web/p/P123"
ANSWERS = {"cost_impact": "yes", "schedule_impact": "no"}
LINES = ["<b>Signed</b> by Uma & Sue", "x" * 300, *(f"Line {n}" for n in range(3, 21))]


@contextmanager
def offering(**extra: dict[str, Any]) -> Iterator[None]:
    """Every offer of a command in ``extra`` also has those fields."""
    real = WebReadClient.allowed_actions

    def offers(self: WebReadClient, record_id: str) -> RecordActions:
        found = real(self, record_id)
        changed = [o.model_copy(update=extra.get(o.command, {})) for o in found.actions]
        return found.model_copy(update={"actions": changed})

    with mock.patch.object(WebReadClient, "allowed_actions", offers):
        yield


def form(w: Any, key: str = "waiting", command: str = "AnswerTechnical") -> Any:
    return w.web("bob").client.get(f"{P}/records/{w.ids[key]}/do/{command}/form")


def post(w: Any, key: str, command: str, **values: str) -> Any:
    web = w.web("bob")
    url = f"{P}/records/{w.ids[key]}/do/{command}"
    return web.client.post(url, data=values or None, headers=web.headers())


def test_the_form_lists_the_lines_and_hides_a_carried_input(fresh_world: Any, htmlkit: Any) -> None:
    w = fresh_world
    extra = {"shows": LINES, "carries": {"answer": 'As <shown> "4"'}}
    with offering(AnswerTechnical=extra):
        found = form(w)
    assert found.status_code == 200
    html = found.text
    assert html.count("<li>") == 20 and "<li>" + "x" * 300 + "</li>" in html
    assert "<li>&lt;b&gt;Signed&lt;/b&gt; by Uma &amp; Sue</li>" in html and "<b>" not in html
    assert html.index("<li>") < html.index('name="cost_impact"')  # read before the questions
    assert '<input type="hidden" name="answer" value="As &lt;shown&gt; &#34;4&#34;">' in html
    assert 'id="f-answer"' not in html and "<textarea" not in html
    assert htmlkit.parse(html).field_names().count("answer") == 1


def test_an_offer_without_them_draws_the_form_as_before(fresh_world: Any) -> None:
    w = fresh_world
    plain = form(w).text
    assert "tl-shows" not in plain and 'id="f-answer"' in plain
    assert plain.count('type="hidden"') == 1  # the CSRF token
    with offering(AnswerTechnical={"shows": [], "carries": {}}):
        assert form(w).text.count("\n") == plain.count("\n")


def test_the_value_sent_is_the_one_shown_not_the_one_offered_now(fresh_world: Any) -> None:
    w = fresh_world
    with (
        offering(AnswerTechnical={"carries": {"answer": "read again"}}),
        mock.patch.object(web_actions, "run_command") as run,
    ):
        done = post(w, "waiting", "AnswerTechnical", answer="shown", **ANSWERS)
    assert done.status_code == 200
    assert run.call_args.args[2].answer == "shown"


def test_a_carried_input_missing_from_the_post_is_not_filled_in(fresh_world: Any) -> None:
    w = fresh_world
    before = w.events()
    with offering(AnswerTechnical={"carries": {"answer": "read again"}}):
        refused = post(w, "waiting", "AnswerTechnical", **ANSWERS)
    assert refused.status_code == 422 and w.events() == before


@pytest.mark.parametrize("extra", [{"shows": ["Read me"]}, {"carries": {"answer": "v"}}])
def test_an_action_that_shows_or_carries_opens_its_form(
    fresh_world: Any, htmlkit: Any, extra: dict[str, Any]
) -> None:
    """``SubmitTechnical`` asks nothing: its button posts at once unless the offer shows."""
    w = fresh_world
    command, key = ("SubmitTechnical", "draft") if "shows" in extra else ("AnswerTechnical", "w")
    key = "draft" if key == "draft" else "waiting"
    url = f"{P}/rfis?sel={w.numbers[key]}"
    with offering(**{command: extra}):
        page = w.web("bob").client.get(url).text
        shown = form(w, key, command).text
    button = next(b for b in page.split("<button") if f'data-command="{command}"' in b)
    assert f"/do/{command}/form" in button and "hx-get" in button.split(">")[0]
    assert ("<li>Read me</li>" in shown) is ("shows" in extra)


def test_a_carried_name_that_is_no_input_is_refused_and_nothing_is_sent(
    fresh_world: Any, htmlkit: Any
) -> None:
    w = fresh_world
    before = w.events()
    with offering(SubmitTechnical={"carries": {"no_such": "1"}}):
        drawn = form(w, "draft", "SubmitTechnical")
        sent = post(w, "draft", "SubmitTechnical", no_such="1")
    for answer in (drawn, sent):
        assert answer.status_code == 409 and "no_such" in htmlkit.parse(answer.text).status()
    assert w.events() == before


def test_a_carried_record_is_left_to_the_command_not_to_the_picker() -> None:
    """The picker lists a first page only; the command decides on a carried id."""
    fields = (present.FormField("item", "Item", kind="record"),)
    entry = present.ActionUi("i", fields, build=lambda *_: None, carries={"item": "ID-9"})  # type: ignore[arg-type,return-value]
    answers = web_actions._answers(entry, {"item": "ID-9"}, {})  # pyright: ignore[reportPrivateUsage]
    assert answers == ({"item": "ID-9"}, None)
