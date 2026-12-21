"""The definition page ``/web/forms/define`` (P2-SITEFORMS T1): paste, check, draft, publish.

Check writes nothing; Save draft makes a Draft company template; Publish is the administrator's
command, and a refusal is the command's own text on the status line. A paste that is not a template
is one fixed line; no pasted value is put in a status line.
"""

from __future__ import annotations

import json
import re
from types import ModuleType
from typing import Any

from sqlalchemy import text

MARK = "zq-marker-7741"
NEVER = "01J000000000000000000000"  # an id nothing has
TOO_LONG = "the template did not come through; reload the page and try again"
NOT_A_TEMPLATE = "the template is not a JSON object with a title and a list of fields"
DRAFT = "/web/forms/define/draft"
CHECK = "/web/forms/define/check"
PUBLISH = "/web/forms/define/publish"


def question(fid: str, label: str, kind: str, **more: Any) -> dict[str, Any]:
    """One format 3 question with every key written out."""
    base: dict[str, Any] = {
        "id": fid, "text": label, "kind": kind, "required": True, "unit": None, "min": None,
        "max": None, "choices": None, "fails_when": None, "section": None, "help": None,
        "visible_when": None,
    }  # fmt: skip
    base.update(more)
    return base


def template(title: str, fields: list[dict[str, Any]], **more: Any) -> str:
    return json.dumps({"title": title, "fields": fields, **more})


CLEAN = template("Pre-start", [question("topic", "What is the topic?", "text")])


def post(web: Any, path: str, **fields: str) -> Any:
    return web.client.post(path, headers=web.headers(), data={"csrf": web.csrf, **fields})


def events(fw: Any) -> int:
    return fw.world.events()


def state(fw: Any, template_id: str) -> str:
    """The template's state as the module's view reads it (a Draft has no status row value)."""
    with fw.world.backend(True) as uow:
        row = uow.conn().execute(
            text("SELECT COALESCE(status, 'Draft') FROM cur_core_record WHERE id = :i"),
            {"i": template_id},
        )
        return str(row.scalar_one())


def status_line(got: Any) -> str:
    """The text of the refusal's status line (the element carries the error class)."""
    found = re.search(r'<p class="tl-status tl-error"[^>]*>(.*?)</p>', got.text, re.S)
    assert found is not None, got.text[:400]
    return found.group(1)


def problem_items(htmlkit: ModuleType, got: Any) -> list[str]:
    return [n.text() for n in htmlkit.parse(got.text).all() if n.tag == "li"]


# --- the page ------------------------------------------------------------------------------------


def test_the_page_is_one_text_area_two_buttons_and_no_script(
    forms_world_ro: Any, htmlkit: ModuleType, k: Any
) -> None:
    got = forms_world_ro.world.web("bob").client.get("/web/forms/define")
    assert got.status_code == 200
    doc = htmlkit.parse(got.text)
    areas = [n.attrs.get("name") for n in doc.all() if n.tag == "textarea"]
    assert areas == ["template_json"]
    buttons = [n.text().strip() for n in doc.all() if n.tag == "button"]
    assert "Check" in buttons and "Save draft" in buttons
    assert doc.inline_problems() == []
    assert not re.search(r"\son[a-z]+\s*=", got.text, re.I)
    assert "style=" not in got.text
    for header, value in (
        ("content-security-policy", k.CSP),
        ("x-content-type-options", "nosniff"),
        ("referrer-policy", "same-origin"),
        ("cache-control", "no-store"),
    ):
        assert got.headers[header] == value


def test_an_agent_token_gets_the_closed_answer_on_every_define_route(forms_world: Any) -> None:
    fw = forms_world
    bot = fw.world.web("bot")
    before = events(fw)
    answers = {
        bot.client.get("/web/forms/define").status_code,
        post(bot, CHECK, template_json=CLEAN).status_code,
        post(bot, DRAFT, template_json=CLEAN).status_code,
        post(bot, PUBLISH, template_id="TPL-0001", template_json=CLEAN).status_code,
    }
    assert answers == {401}
    assert events(fw) == before


# --- check ---------------------------------------------------------------------------------------


def test_check_lists_a_record_question_with_no_lookup_by_its_id_and_writes_nothing(
    forms_world: Any, htmlkit: ModuleType
) -> None:
    fw = forms_world
    before = events(fw)
    bad = template("Needs a lookup", [question("scaffold", "Which scaffold?", "record")])
    got = post(fw.world.web("boss"), CHECK, template_json=bad)
    assert got.status_code == 200
    assert any("scaffold" in item for item in problem_items(htmlkit, got)), got.text[:400]
    assert events(fw) == before


def test_a_clean_template_checks_to_no_problems_and_writes_nothing(forms_world: Any) -> None:
    fw = forms_world
    before = events(fw)
    got = post(fw.world.web("boss"), CHECK, template_json=CLEAN)
    assert got.status_code == 200 and "No problems" in got.text
    assert events(fw) == before


def test_the_pasted_text_comes_back_escaped(forms_world: Any) -> None:
    raw = template("Escape", [question("topic", "<script>alert(1)</script>", "text")])
    got = post(forms_world.world.web("boss"), CHECK, template_json=raw)
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in got.text
    assert "<script>alert(1)</script>" not in got.text


# --- draft and publish ---------------------------------------------------------------------------


def test_a_draft_then_a_publish_as_an_administrator(forms_world: Any) -> None:
    fw = forms_world
    boss = fw.world.web("boss")
    got = post(boss, DRAFT, template_json=CLEAN)
    assert got.status_code == 200, got.text[:400]
    key = re.search(r"Saved (TPL-\d+) as a draft", got.text)
    template_id = re.search(r'name="template_id" value="([^"]+)"', got.text)
    assert key is not None and template_id is not None
    assert state(fw, template_id.group(1)) == "Draft"
    got = post(boss, PUBLISH, template_id=template_id.group(1), template_json=CLEAN)
    assert got.status_code == 200 and f"Published {key.group(1)}" in got.text
    assert state(fw, template_id.group(1)) == "Published"


def test_a_plain_user_publish_answers_the_commands_refusal_and_stays_draft(
    forms_world: Any,
) -> None:
    fw = forms_world
    got = post(fw.world.web("boss"), DRAFT, template_json=CLEAN)
    template_id = re.search(r'name="template_id" value="([^"]+)"', got.text)
    assert template_id is not None
    refused = post(
        fw.world.web("bob"), PUBLISH, template_id=template_id.group(1), template_json=CLEAN
    )
    assert refused.status_code == 403
    assert status_line(refused) == (
        "control.command.PublishFormTemplate needs the controller access word or the admin role"
    )
    assert state(fw, template_id.group(1)) == "Draft"


def test_publish_with_an_absent_template_answers_one_status_line(forms_world: Any) -> None:
    fw = forms_world
    got = post(fw.world.web("boss"), PUBLISH, template_id=NEVER, template_json=CLEAN)
    assert got.status_code == 422
    assert status_line(got) == "no such template"


def test_publish_of_a_draft_changed_since_saved_is_stale(forms_world: Any) -> None:
    fw = forms_world
    boss = fw.world.web("boss")
    got = post(boss, DRAFT, template_json=CLEAN)
    template_id = re.search(r'name="template_id" value="([^"]+)"', got.text)
    version = re.search(r'name="expected_version" value="([^"]+)"', got.text)
    assert template_id is not None and version is not None
    fw.run(
        "boss",
        "EditFormTemplate",
        scope="company",
        template_id=template_id.group(1),
        title="Changed",
    )
    got = post(
        boss,
        PUBLISH,
        template_id=template_id.group(1),
        template_json=CLEAN,
        expected_version=version.group(1),
    )
    assert got.status_code == 409
    assert status_line(got) == "the record changed since it was read"
    assert state(fw, template_id.group(1)) == "Draft"


# --- refusals: one fixed line, nothing written ---------------------------------------------------


def test_a_paste_that_is_not_a_template_gets_its_fixed_line_and_writes_nothing(
    forms_world: Any,
) -> None:
    fw = forms_world
    boss = fw.world.web("boss")
    before = events(fw)
    cases = {
        "{nope": NOT_A_TEMPLATE,
        "[]": NOT_A_TEMPLATE,
        json.dumps({"title": "x", "fields": [], "zzz": 1}): (
            "the template has a key the page does not know: zzz"
        ),
        "x" * 60_001: TOO_LONG,
    }
    for raw, line in cases.items():
        for path in (CHECK, DRAFT):
            got = post(boss, path, template_json=raw)
            assert got.status_code == 422, (path, got.status_code)
            assert line in status_line(got)
    assert events(fw) == before


def test_a_missing_csrf_token_is_refused_before_anything_runs(forms_world: Any) -> None:
    fw = forms_world
    boss = fw.world.web("boss")
    before = events(fw)
    got = boss.client.post(
        DRAFT, headers={"Origin": boss.headers()["Origin"]}, data={"template_json": CLEAN}
    )
    assert got.status_code == 403
    assert events(fw) == before


def test_a_command_refusal_never_echoes_a_pasted_value(forms_world: Any) -> None:
    """The template parses, so the command refuses it (a record question with no lookup); the
    pasted question text (the marker) is not in the status line."""
    fw = forms_world
    before = events(fw)
    raw = template("x", [question("topic", MARK, "record")])
    got = post(fw.world.web("boss"), DRAFT, template_json=raw)
    assert got.status_code == 422
    assert status_line(got) == (
        "the template is not complete: topic: a record question needs a lookup"
    )
    assert MARK not in status_line(got)
    assert events(fw) == before


def test_an_unknown_key_name_is_echoed_at_most_80_characters(forms_world: Any) -> None:
    fw = forms_world
    long_key = "k" * 200
    raw = json.dumps({"title": "x", "fields": [], long_key: 1})
    got = post(fw.world.web("boss"), CHECK, template_json=raw)
    assert status_line(got) == (f"the template has a key the page does not know: {'k' * 80}")
