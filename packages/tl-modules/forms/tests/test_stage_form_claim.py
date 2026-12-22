"""A form a permit kind names for a stage is not a general form (P2-SITEFORMS S11, finding F5).

``DistributeForm``, ``SaveFormDraft`` and ``SubmitForm`` refuse it with one fixed text, for every
version of the code, for a draft made before the claim, and for a code that only the version an
unfinished permit is pinned to names."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_mod_forms.errors import MSG_STEP_FORM, FormRuleError
from tl_mod_permits.handlers import permit as permit_handlers
from tl_testkit.forms.forms_world import World, answer
from tl_testkit.permits.permit_world import (
    SHIPPED,
    kinds_provider,
    pack_text,
    shared_provider,
)
from tl_testkit.permits.permit_world import World as PermitWorld

#: One code per stage of the shipped pack (the issue form is the "checks" stage).
STAGE_CODES = {
    "request": "ptw-hot-work-request",
    "issue": "ptw-hot-work-checks",
    "sign_on": "ptw-sign-on",
    "hand_back": "ptw-hand-back",
}


@pytest.fixture
def claimed() -> Iterator[None]:
    """The shipped permit pack in force for every project."""
    with use_provider(shared_provider()):
        yield


def distribute(world: World, code: str, **more: Any) -> Any:
    fields: dict[str, Any] = {
        "form_code": code,
        "audience": ["account:uma"],
        "cadence": "daily",
        "active_from": "2026-12-21",
        "heading": "Stage form",
    }
    return world.call("ada", "DistributeForm", **{**fields, **more})


def refused(call: Any) -> str:
    with pytest.raises(FormRuleError) as caught:
        call()
    return str(caught.value)


def test_the_fixed_text_names_no_value() -> None:
    assert MSG_STEP_FORM == "this form belongs to a record's own step"


@pytest.mark.parametrize("stage", list(STAGE_CODES))
def test_a_stage_form_is_not_distributed_drafted_or_submitted(
    world: World, claimed: None, stage: str
) -> None:
    code = STAGE_CODES[stage]
    template = world.template(form_code=code)
    before = int(world.scalar("SELECT COUNT(*) FROM events"))
    answers = [answer("topic", "Ladders")]
    assert refused(lambda: distribute(world, code)) == MSG_STEP_FORM
    assert refused(lambda: world.save(template=template)) == MSG_STEP_FORM
    assert refused(lambda: world.submit(template=template, answers=answers)) == MSG_STEP_FORM
    assert int(world.scalar("SELECT COUNT(*) FROM events")) == before


def test_a_general_form_still_passes(world: World, claimed: None) -> None:
    template = world.template(form_code="daily-prestart")
    distribute(world, "daily-prestart")
    world.save(template=template)
    world.submit(template=template, answers=[answer("topic", "Ladders"), answer("count", 2)])


def test_every_version_of_a_claimed_code_is_refused(world: World, claimed: None) -> None:
    first = world.template(form_code="ptw-sign-on")
    made = world.call("ada", "ReviseFormTemplate", template_id=first)
    world.call("ada", "PublishFormTemplate", template_id=made.stream_id)
    assert refused(lambda: distribute(world, "ptw-sign-on", version_policy=1)) == MSG_STEP_FORM
    for template in (first, str(made.stream_id)):
        assert refused(lambda t=template: world.save(template=t)) == MSG_STEP_FORM


def test_a_draft_made_before_the_claim_takes_no_save_and_no_submit(
    world: World, tmp_path: Path
) -> None:
    with use_provider(DirectorySchemaProvider(tmp_path)):  # no kind in force
        template = world.template(form_code="ptw-hand-back")
        draft = str(world.save(template=template).stream_id)
        distribute(world, "ptw-hand-back")
    with use_provider(shared_provider()):
        version = world.version(draft)
        answers = [answer("topic", "Ladders"), answer("count", 2)]
        more: dict[str, Any] = {"draft_id": draft, "expected_version": version}
        assert refused(lambda: world.save(answers=answers, **more)) == MSG_STEP_FORM
        assert refused(lambda: world.submit(answers=answers, **more)) == MSG_STEP_FORM
    assert world.submission(draft)["template_id"] == template  # it stays readable
    assert world.version(draft) == version


def test_a_code_an_earlier_version_of_the_pack_names_stays_claimed(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """While a permit pinned to that version is unfinished; a finished one frees the code."""
    body: dict[str, Any] = yaml.safe_load(pack_text(SHIPPED))
    body["version"] = "1.1.0"
    for kind in body["permits.kinds"]:
        del kind["forms"]["sign_on"]
    later = {"co.throughline.permits@1.1.0.yaml": yaml.safe_dump(body, sort_keys=False)}
    world.template(form_code="ptw-sign-on")
    permits = PermitWorld(world.db)
    monkeypatch.setattr(permit_handlers, "now", lambda: permits.at)
    permit = permits.request()  # pinned to 1.0.0
    with use_provider(kinds_provider(SHIPPED, extra=later)):
        assert refused(lambda: distribute(world, "ptw-sign-on")) == MSG_STEP_FORM
        permits.person("sam", ("user",), grant="superuser")
        permits.call("sam", "CancelPermit", permit=permit, reason="not needed")
        distribute(world, "ptw-sign-on")


def test_a_hidden_permit_changes_nothing_for_who_cannot_read_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    body: dict[str, Any] = yaml.safe_load(pack_text(SHIPPED))
    body["version"] = "1.1.0"
    for kind in body["permits.kinds"]:
        del kind["forms"]["sign_on"]
    later = {"co.throughline.permits@1.1.0.yaml": yaml.safe_dump(body, sort_keys=False)}
    template = world.template(form_code="ptw-sign-on")
    permits = PermitWorld(world.db)
    monkeypatch.setattr(permit_handlers, "now", lambda: permits.at)
    permits.person("sam", ("user", "document_controller"), grant="superuser")
    secret = permits.hidden_record()
    permits.request(who="sam", for_record_id=secret)  # pinned to 1.0.0
    with use_provider(kinds_provider(SHIPPED, extra=later)):
        world.save(who="uma", template=template)
        assert refused(lambda: world.save(who="sam", template=template)) == MSG_STEP_FORM
