"""The ``record`` lookup at submit and in display (P2-SITEFORMS S4; ADR-0080 decision 1)."""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import text
from test_form_cli_distribution import Cli
from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.services import proposals
from tl_core.services.errors import InvalidProposalError
from tl_core.text import MSG_RECORD_ID
from tl_core.util import new_ulid
from tl_mod_forms import views
from tl_mod_forms.commands import SubmitForm
from tl_mod_forms.errors import MSG_LOOKUP_UNKNOWN, FormRuleError
from tl_mod_forms.lookups import NOT_AVAILABLE, lookup_display
from tl_mod_forms.names import PROPOSE_SUBMISSION
from tl_testkit.forms.forms_world import SCOPE, World, answer, field
from tl_testkit.subjects import fill_subjects

ADA = cf.Viewer(actor="user:ada", level=1, account="user:ada")
UMA = cf.Viewer(actor="user:uma", level=0, account="user:uma")
DORA = cf.Viewer(actor="user:dora", level=1, account="user:dora")


def lookup_field(record_type: str = "awp.IWP") -> dict[str, Any]:
    return field("target", "record", lookup={"record_type": record_type})


_codes = itertools.count(1)


def make_form(world: World, record_type: str = "awp.IWP", **more: Any) -> str:
    """A Published format 3 form with one ``record`` question, a form code of its own."""
    return world.template(
        form_code=f"lookup-form-{next(_codes)}",
        format_version=3,
        fields=[field("topic"), lookup_field(record_type)],
        **more,
    )


def scaffold_about(world: World, subject: str, key: str = "SCF-1", scope: str = SCOPE) -> str:
    """A scaffold record whose subject (``for_record_id``) is ``subject``: hidden with it."""
    record = world.record("scaffold.Scaffold", key, scope)
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text(
                "INSERT INTO cur_scaffold_scaffold (id, scope, request_id, for_record_id, "
                "last_seq) VALUES (:i, :s, :r, :f, 1)"
            ),
            {"i": record, "s": scope, "r": new_ulid(), "f": subject},
        )
        fill_subjects(uow.conn(), [record])
    return record


def reclass(world: World, scaffold: str, subject: str) -> None:
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_scaffold_scaffold SET for_record_id = :f WHERE id = :i"),
            {"f": subject, "i": scaffold},
        )
        fill_subjects(uow.conn(), [scaffold])


def answers(target: str) -> list[dict[str, Any]]:
    return [answer("topic", "Ladders"), answer("target", target)]


def submit_refusal(world: World, who: str, template: str, target: str, **more: Any) -> str:
    """The text of a refused submit; nothing is written (no submission row)."""
    before = world.count("cur_forms_submission")
    with pytest.raises(FormRuleError) as caught:
        world.submit(who, template, answers=answers(target), **more)
    assert world.count("cur_forms_submission") == before
    return str(caught.value)


def test_a_readable_target_is_accepted_and_only_its_id_is_stored(world: World) -> None:
    form = make_form(world)
    target = world.record("awp.IWP", "IWP-1")
    made = world.submit("uma", form, answers=answers(target))
    stored = world.events(made.stream_id, "Submission.Submitted")[0]["payload"]["answers"]
    assert {a["q"]: a["value"] for a in stored}["target"] == target
    assert "IWP-1" not in str(stored)
    assert world.submission(made.stream_id)["answers_json"].count("IWP-1") == 0


def test_five_refusals_have_byte_identical_text(world: World) -> None:
    """Missing, of another type, of another project, hidden to the submitter and hidden to the
    lowest reader all answer ``no record <given> found for you``: nothing tells them apart."""
    iwp_form = make_form(world, "awp.IWP")
    scaffold_form = make_form(world, "scaffold.Scaffold")
    secret = world.hidden_record("restricted")
    hidden = scaffold_about(
        world, secret, "SCF-1"
    )  # dora reads it; uma and an internal form do not
    refused: dict[str, tuple[str, str]] = {
        "missing": (submit_refusal(world, "uma", iwp_form, given := new_ulid()), given),
        "wrong type": (
            submit_refusal(
                world, "uma", iwp_form, given := world.record("scaffold.Scaffold", "S2")
            ),
            given,
        ),
        "other project": (
            submit_refusal(
                world, "uma", iwp_form, given := world.record("awp.IWP", "I9", "project:P999")
            ),
            given,
        ),
        "hidden to the submitter": (submit_refusal(world, "uma", scaffold_form, hidden), hidden),
        "hidden to the lowest reader": (
            submit_refusal(world, "dora", scaffold_form, hidden),
            hidden,
        ),
    }
    assert len(refused) == 5
    shapes = {name: text_.replace(given, "<given>") for name, (text_, given) in refused.items()}
    assert set(shapes.values()) == {"no record <given> found for you"}
    assert all(text_ == MSG_LOOKUP_UNKNOWN.format(given=given) for text_, given in refused.values())


def test_a_target_the_submitter_reads_but_the_lowest_reader_does_not_is_refused(
    world: World,
) -> None:
    form = make_form(world, "scaffold.Scaffold")
    secret = world.hidden_record("restricted")
    target = scaffold_about(world, secret)
    # dora reads restricted; an internal form can be read by everyone: refused
    text_ = submit_refusal(world, "dora", form, target)
    assert text_ == MSG_LOOKUP_UNKNOWN.format(given=target)
    # a restricted form is read by restricted readers only: the same target is accepted
    restricted = make_form(world, "scaffold.Scaffold", answer_class="restricted")
    # (a second template of another form code is a second lineage)
    assert world.submit("dora", restricted, answers=answers(target)).key == "P123-FRM-0001"


def test_a_privileged_form_takes_no_lookup_at_all(world: World) -> None:
    form = make_form(world, answer_class="privileged")
    target = world.record("awp.IWP", "IWP-1")
    assert submit_refusal(world, "dora", form, target) == MSG_LOOKUP_UNKNOWN.format(given=target)


def test_a_hidden_subject_of_the_form_raises_the_lowest_reader(world: World) -> None:
    # the form is about a restricted record: only restricted readers read it, so a target that
    # restricted readers read is accepted for a restricted submitter
    secret = world.hidden_record("restricted")
    form = make_form(world, "scaffold.Scaffold")
    target = scaffold_about(world, secret)
    made = world.submit("dora", form, answers=answers(target), subject_id=secret)
    assert made.key is not None


def test_a_draft_may_hold_an_id_that_is_not_valid_yet(world: World) -> None:
    form = make_form(world)
    saved = world.save("uma", form, answers=answers(new_ulid()))
    assert saved.stream_id
    with pytest.raises(FormRuleError):
        world.submit("uma", draft_id=saved.stream_id, answers=answers(new_ulid()))


def test_a_lookup_adds_no_subject(world: World) -> None:
    form = make_form(world)
    target = world.record("awp.IWP", "IWP-1")
    made = world.submit("uma", form, answers=answers(target))
    assert world.submission(made.stream_id)["subject_id"] is None


def detail(world: World, who: cf.Viewer, record: str) -> views.SubmissionDetail:
    with open_uow(world.db, readonly=True) as uow:
        found = views.submission_detail(uow.conn(), SCOPE, record, viewer=who)
    assert found is not None
    return found


def test_display_shows_the_key_then_not_available_after_a_reclass(world: World) -> None:
    form = make_form(world, "scaffold.Scaffold")
    open_subject = world.record("awp.IWP", "IWP-1")
    target = scaffold_about(world, open_subject, "SCF-1")
    made = world.submit("uma", form, answers=answers(target))
    for who in (UMA, DORA, ADA):
        assert detail(world, who, made.stream_id).lookups == {"target": "SCF-1"}
    secret = world.hidden_record("restricted")
    reclass(world, target, secret)
    assert detail(world, UMA, made.stream_id).lookups == {"target": NOT_AVAILABLE}
    assert detail(world, DORA, made.stream_id).lookups == {"target": "SCF-1"}


def test_the_command_line_prints_what_the_reader_may_see_never_the_id(
    world: World, tmp_path: Path
) -> None:
    form = make_form(world, "scaffold.Scaffold")
    target = scaffold_about(world, world.record("awp.IWP", "IWP-1"), "SCF-1")
    made = world.submit("uma", form, answers=answers(target))

    def shown(who: str) -> str:
        args = ("show", made.stream_id, "--submission", "--project", "P123")
        result = Cli(world, tmp_path).run(*args, who=who)
        assert result.exit_code == 0, result.output
        assert target not in result.output
        return result.output

    assert 'target  "SCF-1"' in shown("uma")
    reclass(world, target, world.hidden_record("restricted"))
    assert f'target  "{NOT_AVAILABLE}"' in shown("uma")
    assert 'target  "SCF-1"' in shown("dora")


def test_display_says_not_available_for_a_voided_or_a_retired_or_a_gone_target(
    world: World,
) -> None:
    form = make_form(world)
    voided = world.record("awp.IWP", "IWP-1")
    retired = world.record("awp.IWP", "IWP-2")
    shown: dict[str, str] = {}
    for name, target in (("voided", voided), ("retired", retired)):
        made = world.submit("uma", form, answers=answers(target))
        shown[name] = made.stream_id
    with open_uow(world.db) as uow:
        uow.conn().execute(
            text("UPDATE cur_core_record SET voided = :yes WHERE id = :i"),
            {"i": voided, "yes": True},
        )
        uow.conn().execute(
            text("UPDATE cur_core_record SET status = 'Retired' WHERE id = :i"), {"i": retired}
        )
    assert detail(world, UMA, shown["voided"]).lookups == {"target": NOT_AVAILABLE}
    assert detail(world, UMA, shown["retired"]).lookups == {"target": NOT_AVAILABLE}
    with open_uow(world.db, readonly=True) as uow:
        fields = [field("target", "record", lookup={"record_type": "awp.IWP"})]
        gone = lookup_display(uow.conn(), UMA, fields, [answer("target", new_ulid())], SCOPE)
        wrong_type = lookup_display(
            uow.conn(), UMA, [lookup_field("scaffold.Scaffold")], [answer("target", retired)], SCOPE
        )
    assert gone == {"target": NOT_AVAILABLE}
    assert wrong_type == {"target": NOT_AVAILABLE}


def test_display_ignores_answers_of_other_questions(world: World) -> None:
    form = make_form(world)
    target = world.record("awp.IWP", "IWP-1")
    made = world.submit("uma", form, answers=answers(target))
    assert set(detail(world, UMA, made.stream_id).lookups) == {"target"}
    plain = world.template(form_code="plain")
    again = world.submit("uma", plain)
    assert detail(world, UMA, again.stream_id).lookups == {}


def test_display_says_not_available_for_a_record_of_another_project(world: World) -> None:
    """A stored id that names a record outside the submission's project shows as missing (the
    submit check refuses it, but display does not trust what is stored)."""
    form = make_form(world)
    inside = world.record("awp.IWP", "IWP-1")
    outside = world.record("awp.IWP", "IWP-9", "project:P999")
    made = world.submit("uma", form, answers=answers(inside))
    with open_uow(world.db, readonly=True) as uow:
        fields = [lookup_field()]
        here = lookup_display(uow.conn(), UMA, fields, [answer("target", inside)], SCOPE)
        there = lookup_display(uow.conn(), UMA, fields, [answer("target", outside)], SCOPE)
    assert here == {"target": "IWP-1"}
    assert there == {"target": NOT_AVAILABLE}
    assert detail(world, UMA, made.stream_id).lookups == {"target": "IWP-1"}


def test_an_agent_proposes_an_id_only_for_a_record_question(world: World) -> None:
    """S3b: the template says which answers are references, never the value."""
    world.agent("triage")
    form = make_form(world)
    open_one = world.record("awp.IWP", "IWP-1")
    secret = world.hidden_record("restricted")
    hidden = scaffold_about(world, secret, "SCF-1")
    hidden_form = make_form(world, "scaffold.Scaffold")

    def factory(readonly: bool = False) -> Any:
        return open_uow(world.db, readonly=readonly)

    def propose(template: str, given: list[dict[str, Any]], summary: str = "a form") -> Any:
        command = SubmitForm(
            actor="agent:triage", source="mcp:triage", scope=SCOPE, template_id=template,
            answers=given,
        )  # fmt: skip
        return proposals.submit(
            factory, tool=PROPOSE_SUBMISSION, agent="agent:triage",
            command=command, summary=summary,
        )  # fmt: skip

    made = propose(form, answers(open_one), summary=f"target {open_one}")
    assert made.status == "pending"
    events = world.count("events")
    for ident in (secret, new_ulid()):
        for given in (
            [answer("topic", ident), answer("target", open_one)],
            [answer("topic", "x"), answer("target", f"see {ident}")],
            [answer("topic", "x"), {**answer("target", open_one), "note": ident}],
            [answer("topic", "x"), answer("nowhere", ident)],
        ):
            with pytest.raises(InvalidProposalError) as caught:
                propose(form, given)
            assert MSG_RECORD_ID in str(caught.value) and ident not in str(caught.value)
        with pytest.raises(InvalidProposalError, match="record's key"):
            propose(new_ulid(), answers(ident))  # an unknown template gives no path
    said = []
    for ident in (hidden, new_ulid()):
        with pytest.raises(FormRuleError) as refusal:
            propose(hidden_form, answers(ident))
        said.append(str(refusal.value).replace(ident, "<id>"))
    assert said[0] == said[1] == MSG_LOOKUP_UNKNOWN.format(given="<id>")
    assert world.count("events") == events


def test_an_unreadable_template_answers_as_an_unknown_one(world: World) -> None:
    """S3b F9: a template of a class the proposer may not read gives no reference path."""
    world.agent("triage")
    closed = make_form(world, answer_class="restricted")
    open_one = world.record("awp.IWP", "IWP-1")

    def factory(readonly: bool = False) -> Any:
        return open_uow(world.db, readonly=readonly)

    said = []
    for template in (closed, new_ulid()):
        command = SubmitForm(
            actor="agent:triage", source="mcp:triage", scope=SCOPE, template_id=template,
            answers=answers(open_one),
        )  # fmt: skip
        with pytest.raises(InvalidProposalError) as caught:
            proposals.submit(
                factory, tool=PROPOSE_SUBMISSION, agent="agent:triage",
                command=command, summary="a form",
            )  # fmt: skip
        said.append(str(caught.value))
    assert said[0] == said[1] and MSG_RECORD_ID in said[0]
