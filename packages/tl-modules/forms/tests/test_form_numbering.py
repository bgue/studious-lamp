"""Per-form numbering: a lineage with a numbering code numbers its submissions
``P200-PSC-0001`` (P2-SITEFORMS S4; ADR-0080 decision 6). The allocator is unchanged."""

from __future__ import annotations

from typing import Any

import pytest
from tl_core.numbering.config import get_numbering
from tl_mod_forms.errors import FormTemplateError
from tl_mod_forms.handlers.submission import CODED_PATTERN
from tl_testkit.forms.forms_world import World


def coded(world: World, code: str, form_code: str, **more: Any) -> str:
    return world.template(numbering_code=code, form_code=form_code, **more)


def test_first_second_and_per_code_numbers(world: World) -> None:
    psc = coded(world, "PSC", "daily-prestart")
    tbt = coded(world, "TBT", "toolbox-talk")
    assert world.submit("uma", psc).key == "P123-PSC-0001"
    assert world.submit("rob", psc).key == "P123-PSC-0002"
    assert world.submit("uma", tbt).key == "P123-TBT-0001"
    assert world.submit("uma", psc).key == "P123-PSC-0003"
    assert world.submit("uma", tbt).key == "P123-TBT-0002"


def test_the_counter_is_per_project(world: World) -> None:
    psc = coded(world, "PSC", "daily-prestart")
    assert world.submit("uma", psc).key == "P123-PSC-0001"
    assert world.submit("uma", psc, scope="project:P200").key == "P200-PSC-0001"
    assert world.submit("uma", psc, scope="project:P200").key == "P200-PSC-0002"
    assert world.submit("uma", psc).key == "P123-PSC-0002"


def test_a_draft_takes_its_number_at_submit_and_a_resubmit_keeps_it(world: World) -> None:
    psc = coded(world, "PSC", "daily-prestart")
    draft = world.save("uma", psc)
    assert draft.key is None
    other = world.submit("rob", psc)
    submitted = world.submit("uma", draft_id=draft.stream_id)
    assert (other.key, submitted.key) == ("P123-PSC-0001", "P123-PSC-0002")
    assert world.key(draft.stream_id) == "P123-PSC-0002"
    world.call("bea", "ReturnFormSubmission", submission_id=draft.stream_id, note="again")
    again = world.submit("uma", draft_id=draft.stream_id)
    assert again.key == "P123-PSC-0002"
    assert world.submit("rob", psc).key == "P123-PSC-0003"


def test_a_lineage_without_a_code_keeps_frm_and_counts_on_its_own(world: World) -> None:
    plain = world.template(form_code="plain-form")
    psc = coded(world, "PSC", "daily-prestart")
    assert world.submit("uma", plain).key == "P123-FRM-0001"
    assert world.submit("uma", psc).key == "P123-PSC-0001"
    assert world.submit("uma", plain).key == "P123-FRM-0002"
    draft = world.save("uma", plain)
    assert world.submit("uma", draft_id=draft.stream_id).key == "P123-FRM-0003"


def test_a_coded_key_reads_back_through_parse(world: World) -> None:
    psc = coded(world, "PSC", "daily-prestart")
    key = world.submit("uma", psc).key
    with_pattern = get_numbering().get(CODED_PATTERN)
    assert with_pattern is not None and key is not None
    parsed = with_pattern.compiled().parse(key)
    assert parsed is not None
    assert parsed.fields == {"project": "P123", "form": "PSC"}
    assert parsed.sequence == 1


def test_the_coded_pattern_is_not_the_one_find_answers(world: World) -> None:
    registry = get_numbering()
    found = registry.find("project:P123", "forms.Submission")
    assert found is not None and found.id == "forms.Submission"
    coded_pattern = registry.get(CODED_PATTERN)
    assert coded_pattern is not None
    assert coded_pattern.record_type == "forms.Submission"
    assert coded_pattern.template == "{project}-{form}-{seq:4}"
    assert registry.find("project:P123", "forms.Distribution") is not None


def test_a_code_equal_to_the_distribution_key_code_is_refused_at_publish(world: World) -> None:
    made = coded(world, "FDS", "clash-form", publish=False)
    with pytest.raises(FormTemplateError) as caught:
        world.call("ada", "PublishFormTemplate", template_id=made)
    assert any("FDS" in p and "key code" in p for p in caught.value.problems)
    assert world.state(made) == "Draft"
