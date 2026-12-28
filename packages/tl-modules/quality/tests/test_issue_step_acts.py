"""Act on the steps of an issue from the issue (P2-QUAL Q3b), on the shipped quality routes."""

from __future__ import annotations

import dataclasses
import hashlib
import io
import json
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from test_issue_commands import raise_issue, row, schema_dir, traveler_of
from test_issue_hold import FIXTURES, make_world
from tl_adapters.db import DbTarget, open_uow
from tl_adapters.objectstore import FsObjectStore
from tl_core import confidentiality as cf
from tl_core.actions import ActionOffer, allowed_actions
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_roles import holder_for_actor, require_command_access
from tl_core.files.service import CompleteUpload, FileService, RegisterUpload
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.errors import RecordNotFoundError
from tl_core.util import new_ulid
from tl_mod_assign.testing import SPEC, RtWorld
from tl_mod_quality.errors import PunchRuleError, PunchStateError, StaleVersionError
from tl_mod_quality.handlers import issue_steps as steps
from tl_mod_quality.testing import PACKAGE
from tl_mod_route.errors import MSG_DOER, MSG_LINKED, RouteRuleError, RouteStateError
from tl_mod_route.handlers.common import facts_of
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer
from tl_testkit.quality.punch_world import SCOPE

__all__ = ["schema_dir"]

SHIPPED = FIXTURES / "packages" / "co.acme.quality-routes@1.0.0.yaml"
ACTS = tuple(name for name, _, _ in steps.ACTS)
NCR_KEYS = ("disposition", "client-concurrence", "correct", "verify", "close")
PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 32
REASON: dict[str, dict[str, Any]] = {
    "RefuseIssueStep": {"reason": "Again"},
    "WaiveIssueStep": {"reason": "n/a"},
}


class _Done(Exception):
    def __init__(self, result: Any) -> None:
        self.result = result


def do(
    world: RtWorld,
    who: str,
    name: str,
    *,
    scope: str = SCOPE,
    actor: str | None = None,
    dry: bool = False,
    **fields: Any,
) -> Any:
    """Run a command as the dispatcher does; with ``dry`` nothing is kept."""
    spec = SPEC[name]
    cmd = spec.model(actor=actor or f"user:{who}", source="test", scope=scope, **fields)
    try:
        with open_uow(world.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            with cf.use_viewer(cf.viewer_for_actor(conn, cmd.actor)):
                result = spec.handler(uow, cmd)
            if dry:
                raise _Done(result)
    except _Done as done:
        return done.result
    return result


def offers(world: RtWorld, issue: str, who: str) -> dict[str, ActionOffer]:
    with open_uow(world.db) as uow:
        conn = uow.conn()
        with cf.use_viewer(cf.viewer_for_actor(conn, f"user:{who}")):
            found = allowed_actions(
                uow,
                issue,
                actor=f"user:{who}",
                holds=lambda level: False,
                holder=holder_for_actor(conn, f"user:{who}"),
            )
    return {o.command: o for o in found.actions}


def refused(run: Callable[[], Any], error: type[Exception], message: str) -> None:
    with pytest.raises(error) as caught:
        run()
    assert str(caught.value) == message


class Site:
    """The route world with the shipped routes, their forms published and a place for photos."""

    def __init__(self, world: RtWorld, tmp: Path) -> None:
        self.world = world
        self.forms = Forms(world.db)
        self.files = FileService(FsObjectStore(tmp / "objects", secret=b"s"), secret=b"s")
        package = yaml.safe_load(SHIPPED.read_text("utf-8"))
        self.fields = {f["form_code"]: f["fields"] for f in package["forms"]}
        self.templates = {code: self.template(code) for code in self.fields}

    def template(self, code: str, **more: Any) -> str:
        return self.forms.template(fields=self.fields[code], form_code=code, **more)

    def form(
        self, code: str, issue: str | None, who: str = "rob", template: str | None = None
    ) -> str:
        given = [
            answer(f["id"], _value(f))
            for f in self.fields[code]
            if f["required"]  # the optional comment stays away
        ]
        more = {} if issue is None else {"subject_id": issue}
        used = template or self.templates[code]
        return str(self.forms.submit(who, used, answers=given, **more).stream_id)

    def photo(self, record: str, content_type: str = "image/png", who: str = "rob") -> str:
        body = PNG + new_ulid().encode()
        common: dict[str, Any] = {"actor": f"user:{who}", "source": "test", "scope": SCOPE}
        cmd = RegisterUpload(
            **common,
            record_id=record,
            filename="photo.png",
            content_type=content_type,
            size=len(body),
            sha256=hashlib.sha256(body).hexdigest(),
        )
        with open_uow(self.world.db) as uow:
            ticket = self.files.register_upload(uow, cmd)
        with open_uow(self.world.db) as uow:
            done = self.files.complete_upload(
                uow, CompleteUpload(**common, upload_id=ticket.upload_id), io.BytesIO(body)
            )
        return str(done.file_id)

    # --- one step -------------------------------------------------------------------------------

    def evidence(self, issue: str, key: str) -> None:
        """What the step asks for, about the issue."""
        codes = {"disposition": "ncr-disposition", "correct": "ncr-correction"}
        codes |= {"client-concurrence": "ncr-concurrence", "verify": "ncr-verify"}
        codes |= {"root-cause": "car-root-cause", "actions": "car-actions"}
        codes |= {"effectiveness": "car-effectiveness"}
        if key in codes:
            self.form(codes[key], issue)
        if key == "correct":
            self.photo(issue)

    def record(self, issue: str, key: str, who: str = "rob") -> Any:
        self.evidence(issue, key)
        return do(self.world, who, "RecordIssueStep", issue=issue, step=key)

    def sign(self, issue: str, key: str, who: str = "con") -> Any:
        version = self.version(issue)
        return do(self.world, who, "SignIssueStep", issue=issue, step=key, traveler_version=version)

    def pass_step(self, issue: str, key: str) -> None:
        self.record(issue, key)
        self.sign(issue, key)

    def version(self, issue: str) -> int:
        sql = "SELECT version FROM cur_core_record WHERE id = :i"
        return int(self.world.scalar(sql, i=traveler_of(self.world, issue)))

    def recorded(self, issue: str, key: str) -> dict[str, Any]:
        """The evidence of the latest fact of a step."""
        found = [
            json.loads(p) if isinstance(p, str) else p
            for p in (
                r["payload"]
                for r in self.world.rows(
                    "SELECT payload FROM events WHERE stream_id = :i AND event_type = "
                    "'Step.Recorded' ORDER BY stream_version",
                    i=traveler_of(self.world, issue),
                )
            )
        ]
        return [p for p in found if p["step_key"] == key][-1]["evidence"]

    def state(self, issue: str, key: str) -> str:
        return str(self.world.views(traveler_of(self.world, issue), "con")[key].state)

    def set(self, table: str, column: str, value: Any, record: str) -> None:
        """A projection write, for what no command does."""
        with open_uow(self.world.db) as uow:
            uow.conn().execute(
                text(f"UPDATE {table} SET {column} = :v WHERE id = :i"),
                {"v": value, "i": record},
            )


def _value(field: dict[str, Any]) -> Any:
    if field["kind"] == "choice":
        return field["choices"][1]
    if field["kind"] == "date":
        return "2026-12-01"
    if field["kind"] == "yes_no_na":
        return "yes"
    return f"Said for {field['id']}"


@pytest.fixture
def site(new_db: Callable[[], DbTarget], schema_dir: Path, tmp_path: Path) -> Any:
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    shutil.copy(SHIPPED, schema_dir / SHIPPED.name)
    with use_provider(DirectorySchemaProvider(schema_dir)):
        world = make_world(new_db())
        for name, grants in (
            ("routeonly", {"route": "superuser", "quality": "viewer"}),
            ("qualonly", {"route": "viewer", "quality": "superuser"}),
        ):
            world.person(name, ("user",))
            for module, role in grants.items():
                world.grant(name, module, role)
        yield Site(world, tmp_path)


# --- the walks ---------------------------------------------------------------------------------


def test_an_ncr_and_its_car_close_by_the_issue_commands_alone(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    car = raise_issue(world, "car", about_id=ncr)
    site.pass_step(ncr, "disposition")
    site.record(ncr, "correct")
    do(world, "con", "RefuseIssueStep", issue=ncr, reason="Cracks remain")
    assert site.state(ncr, "correct") == "ready"
    # the evidence of the refused attempt is not taken again
    with pytest.raises(PunchRuleError, match="ncr-correction"):
        do(world, "rob", "RecordIssueStep", issue=ncr, step="correct")
    site.pass_step(ncr, "correct")
    do(world, "con", "ReopenIssueStep", issue=ncr, step="correct")
    assert site.state(ncr, "correct") == "ready"
    site.pass_step(ncr, "correct")
    site.pass_step(ncr, "verify")
    with pytest.raises(RouteStateError, match=MSG_LINKED):
        do(world, "rob", "RecordIssueStep", issue=ncr, step="close")
    for key in ("root-cause", "actions", "actions-done", "effectiveness", "close"):
        site.pass_step(car, key)
    assert row(world, car)["issue_status"] == "Closed"
    result = site.record(ncr, "close")
    assert (result.stream_id, result.key) == (ncr, result.key) and result.events
    assert result.key.startswith("P123-NCR-")
    site.sign(ncr, "close")
    assert row(world, ncr)["issue_status"] == "Closed"


def test_the_correction_is_waived_and_the_step_is_found_when_only_one_can_take_it(
    site: Site,
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.form("ncr-disposition", ncr)
    do(world, "rob", "RecordIssueStep", issue=ncr)  # the only step that is ready
    do(world, "con", "SignIssueStep", issue=ncr, traveler_version=site.version(ncr))
    with pytest.raises(PunchRuleError, match=steps.MSG_WHICH_STEP):
        do(world, "con", "WaiveIssueStep", issue=ncr, reason="n/a")  # correct, verify or close
    do(world, "con", "WaiveIssueStep", issue=ncr, step="correct", reason="n/a")
    assert site.state(ncr, "correct") == "waived"
    site.pass_step(ncr, "verify")
    site.pass_step(ncr, "close")
    assert row(world, ncr)["issue_status"] == "Closed"
    for name in ACTS:
        refused(
            lambda name=name: do(
                world, "con", name, issue=ncr, step="close", **REASON.get(name, {})
            ),
            PunchStateError,
            "only an open issue can be changed",
        )


def test_an_empty_step_with_none_to_take_is_one_refusal(site: Site) -> None:
    ncr = raise_issue(site.world, "ncr")
    for name in ("SignIssueStep", "RefuseIssueStep"):
        refused(
            lambda name=name: do(site.world, "con", name, issue=ncr, **REASON.get(name, {})),
            PunchStateError,
            steps.MSG_NO_STEP_NOW,
        )


# --- who ---------------------------------------------------------------------------------------


def _every(world: RtWorld, who: str, issue: str, **more: Any) -> list[tuple[type, str]]:
    said: list[tuple[type, str]] = []
    for name in ACTS:
        with pytest.raises(Exception) as caught:  # noqa: PT011 - the answers are compared
            do(world, who, name, issue=issue, step="disposition", **REASON.get(name, {}), **more)
        said.append((type(caught.value), str(caught.value)))
    return said


def test_each_word_alone_is_refused(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    events = world.count("events")
    for who, needs in (("routeonly", "for quality"), ("qualonly", "for route")):
        for kind, message in _every(world, who, ncr):
            assert kind is ForbiddenError and needs in message
    assert world.count("events") == events


def test_the_doer_neither_signs_nor_waives_and_an_agent_does_nothing(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition", who="con")
    events = world.count("events")
    version = site.version(ncr)
    refused(
        lambda: do(
            world,
            "con",
            "SignIssueStep",
            issue=ncr,
            step="disposition",
            traveler_version=version,
        ),
        ForbiddenError,
        MSG_DOER,
    )
    refused(
        lambda: do(world, "con", "WaiveIssueStep", issue=ncr, step="disposition", reason="n/a"),
        ForbiddenError,
        MSG_DOER,
    )
    assert "SignIssueStep" not in offers(world, ncr, "con")
    assert "SignIssueStep" in offers(world, ncr, "con2")
    for name in ACTS:
        with pytest.raises(ForbiddenError):
            do(
                world,
                "con2",
                name,
                actor="agent:bot",
                issue=ncr,
                step="disposition",
                **REASON.get(name, {}),
            )
    assert world.count("events") == events


def test_a_hidden_or_foreign_issue_answers_as_a_missing_one(site: Site) -> None:
    world = site.world
    hidden = raise_issue(world, "ncr", who="dora", about_id=world.hidden_record())
    foreign = raise_issue(world, "ncr")
    events = world.count("events")
    missing = _every(world, "con", new_ulid())
    assert [kind for kind, _ in missing] == [RecordNotFoundError] * 5
    assert _every(world, "con", hidden) == missing
    assert _every(world, "con", foreign, scope="project:P999") == missing
    assert offers(world, foreign, "con") and world.count("events") == events


# --- evidence ----------------------------------------------------------------------------------


def test_only_the_newest_fitting_form_and_photos_are_taken(site: Site) -> None:
    world = site.world
    ncr, other = raise_issue(world, "ncr"), raise_issue(world, "ncr")
    site.form("ncr-correction", ncr)  # older than the signature below
    site.photo(ncr)
    site.pass_step(ncr, "disposition")

    def record() -> Any:
        return do(world, "rob", "RecordIssueStep", issue=ncr, step="correct")

    none = steps.MSG_NO_FORM.format(form="ncr-correction")
    refused(record, PunchRuleError, none)  # older
    site.form("ncr-correction", other)  # about another issue
    refused(record, PunchRuleError, none)
    revised = str(
        site.forms.call(
            "ada", "ReviseFormTemplate", template_id=site.templates["ncr-correction"]
        ).stream_id
    )
    site.forms.call("ada", "PublishFormTemplate", template_id=revised)
    site.form("ncr-correction", ncr, template=revised)  # another version
    refused(record, PunchRuleError, none)
    site.forms.save(
        "rob",
        site.templates["ncr-correction"],
        subject_id=ncr,
        answers=[answer("work_done", "half")],
    )  # a draft
    refused(record, PunchRuleError, none)

    def restricted() -> None:  # no template of the form is restricted: a projection write
        form = site.form("ncr-correction", ncr)
        site.set("cur_forms_submission", "answer_class", "restricted", form)

    restricted()
    refused(record, PunchRuleError, none)
    voided = site.form("ncr-correction", ncr)
    site.forms.call("ada", "VoidFormSubmission", submission_id=voided, reason="Wrong job")
    refused(record, PunchRuleError, none)

    good = site.form("ncr-correction", ncr)
    photos = steps.MSG_NO_PHOTOS.format(count=1)
    refused(record, PunchRuleError, photos)  # the photo there is older
    site.photo(other)
    site.photo(ncr, content_type="text/plain")
    refused(record, PunchRuleError, photos)
    first, second = site.photo(ncr), site.photo(ncr)
    restricted()  # newer than the good one, and hidden
    record()
    assert site.recorded(ncr, "correct") == {
        "submission_id": good,
        "file_ids": [second, first],
        "lot_ids": [],
    }


def test_at_most_the_evidence_limit_of_photos_is_taken(site: Site) -> None:
    ncr = raise_issue(site.world, "ncr")
    site.pass_step(ncr, "disposition")
    taken = [site.photo(ncr) for _ in range(11)]
    site.record(ncr, "correct")  # one more
    assert len(site.recorded(ncr, "correct")["file_ids"]) == 10
    assert taken[0] not in site.recorded(ncr, "correct")["file_ids"]


# --- the signature -----------------------------------------------------------------------------


def test_a_sign_covers_what_was_shown_and_no_newer_fact(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    offer = offers(world, ncr, "con")["SignIssueStep"]
    version = site.version(ncr)
    assert offer.carries == {"step": "disposition", "traveler_version": str(version)}
    assert offer.shows[0].startswith("Disposition: recorded by Rob at 2")
    assert offer.shows[1].startswith("form P123-FRM-")
    assert "(Submitted): Disposition: Repair; Technical reason: Said for" in offer.shows[1]
    events = world.count("events")
    with pytest.raises(PunchRuleError) as caught:
        do(world, "con", "SignIssueStep", issue=ncr)
    said = str(caught.value)
    assert said.startswith(steps.MSG_READ_FIRST.format(version=version))
    assert said.endswith(" | ".join(offer.shows))
    assert world.count("events") == events

    site.record(ncr, "disposition", who="ria")  # after the page was drawn
    events = world.count("events")
    refused(
        lambda: do(world, "con", "SignIssueStep", issue=ncr, traveler_version=version),
        StaleVersionError,
        "the record changed since it was read",
    )
    assert world.count("events") == events
    again = offers(world, ncr, "con")["SignIssueStep"]
    assert [line for line in again.shows if "recorded by Ria" in line]
    site.sign(ncr, "disposition")
    seen = [
        json.loads(r["payload"]) if isinstance(r["payload"], str) else r["payload"]
        for r in world.rows(
            "SELECT payload FROM events WHERE event_type = 'Step.Confirmed' AND stream_id = :i",
            i=traveler_of(world, ncr),
        )
    ][0]["seen_fact_event_ids"]
    assert seen == world.fact_ids(traveler_of(world, ncr), "disposition") and len(seen) == 2


def test_facts_that_disagree_are_signed_on_the_traveler_only(site: Site) -> None:
    world = site.world
    car = raise_issue(world, "car")
    site.pass_step(car, "root-cause")
    site.pass_step(car, "actions")
    do(world, "rob", "RecordIssueStep", issue=car, step="actions-done")
    lot = site.forms.record("materials.StockLot", "LOT-1")
    world.step("ria", traveler_of(world, car), "actions-done", evidence={"lot_ids": [lot]})
    offered = offers(world, car, "con")
    assert "SignIssueStep" not in offered and "RefuseIssueStep" in offered
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler_of(world, car))
    for version in (site.version(car), None):
        refused(
            lambda version=version: do(
                world, "con", "SignIssueStep", issue=car, traveler_version=version
            ),
            PunchStateError,
            steps.MSG_DISAGREE.format(key=key),
        )


@pytest.mark.parametrize("what", ["form", "photo", "lot"])
def test_evidence_the_signer_may_not_read_is_not_named_and_not_signed(
    site: Site, what: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
    site.record(ncr, "correct")
    assert "SignIssueStep" in offers(world, ncr, "con")
    if what == "form":
        form = site.recorded(ncr, "correct")["submission_id"]
        site.set("cur_forms_submission", "answer_class", "restricted", form)
    elif what == "photo":  # the file now belongs to a record that only the cleared read
        secret = world.hidden_record()
        with open_uow(world.db) as uow:
            uow.conn().execute(text("UPDATE cur_files SET record_id = :s"), {"s": secret})
    else:  # no command attaches a lot here and no source classes one: the reader is patched
        lot = site.forms.record("materials.StockLot", "LOT-1")
        real = facts_of
        monkeypatch.setattr(
            steps,
            "facts_of",
            lambda conn, traveler: [
                dataclasses.replace(f, lot_ids=frozenset({lot})) if f.step_key == "correct" else f
                for f in real(conn, traveler)
            ],
        )
        hidden = cf.is_hidden
        monkeypatch.setattr(
            cf,
            "is_hidden",
            lambda conn, record, viewer=None: record == lot or hidden(conn, record, viewer),
        )
    assert "SignIssueStep" not in offers(world, ncr, "con")
    events = world.count("events")
    for version in (site.version(ncr), None):
        refused(
            lambda version=version: do(
                world, "con", "SignIssueStep", issue=ncr, traveler_version=version
            ),
            PunchStateError,
            steps.MSG_UNREADABLE,
        )
    assert world.count("events") == events


@pytest.mark.parametrize("mark", ["long", "lines"])
def test_a_shown_line_is_one_plain_line_of_at_most_300_characters(site: Site, mark: str) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    form = site.recorded(ncr, "disposition")["submission_id"]
    value = "x" * 900 if mark == "long" else "one\ntwo\u202eeerht\u2028four"
    answers = [{"q": "technical_reason", "value": value}]
    site.set("cur_forms_submission", "answers_json", json.dumps(answers), form)
    (line,) = offers(world, ncr, "con")["SignIssueStep"].shows[1:]
    if mark == "long":
        assert len(line) == 300 and line.endswith("xxx...")
    else:
        assert line.endswith("Technical reason: one two eerht four")


def test_two_steps_to_sign_are_both_shown_and_the_step_is_asked(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
    site.record(ncr, "correct")
    site.record(ncr, "verify")
    offer = offers(world, ncr, "con")["SignIssueStep"]
    assert offer.carries == {"traveler_version": str(site.version(ncr))}
    assert {line.split(":")[0] for line in offer.shows} >= {"Correction", "Verification"}
    refused(
        lambda: do(world, "con", "SignIssueStep", issue=ncr, traveler_version=site.version(ncr)),
        PunchRuleError,
        steps.MSG_WHICH_STEP,
    )


def test_more_than_an_offer_shows_is_signed_on_the_traveler(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    monkeypatch.setattr(steps, "MAX_SHOWN", 1)
    assert "SignIssueStep" not in offers(world, ncr, "con")
    with pytest.raises(PunchStateError, match="too much recorded"):
        do(world, "con", "SignIssueStep", issue=ncr, traveler_version=site.version(ncr))


# --- the offers --------------------------------------------------------------------------------


def _check_offers(site: Site, issue: str) -> None:
    """For five people: an offered command runs (evidence may be missing), a withheld one is
    refused for every step."""
    world = site.world
    version = site.version(issue)
    for who in ("uma", "rob", "con", "walt", "qualonly"):
        offered = offers(world, issue, who)
        for name in ACTS:
            more: dict[str, Any] = dict(REASON.get(name, {}))
            if name == "SignIssueStep":
                more["traveler_version"] = version
            ran: list[str] = []
            for key in NCR_KEYS:
                try:
                    do(world, who, name, dry=True, issue=issue, step=key, **more)
                except PunchRuleError as exc:  # only the evidence may be missing
                    assert "this step needs" in str(exc), (who, name, key, exc)
                except (ForbiddenError, RouteStateError, RouteRuleError, PunchStateError):
                    continue
                ran.append(key)
            if name not in offered:
                assert not ran, f"{name} is withheld from {who} and takes {ran}"
                continue
            assert ran, f"{name} is offered to {who} and takes no step"
            carried = offered[name].carries
            if "step" in carried:
                do(world, who, name, dry=True, issue=issue, **{**more, **carried})


def test_every_offered_command_runs_and_every_withheld_one_is_refused(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    _check_offers(site, ncr)
    for key in ("disposition", "correct", "verify"):
        site.record(ncr, key)
        _check_offers(site, ncr)
        site.sign(ncr, key)
        _check_offers(site, ncr)
    car = raise_issue(world, "car", about_id=ncr)
    _check_offers(site, ncr)
    held = offers(world, ncr, "con")
    assert not {"RecordIssueStep", "SignIssueStep", "WaiveIssueStep"} & set(held)
    do(world, "con", "VoidIssue", issue=car, reason="no")
    site.record(ncr, "close")
    _check_offers(site, ncr)
    assert "RefuseIssueStep" in offers(world, ncr, "con")


def test_a_held_close_recorded_before_the_car_offers_only_its_refusal(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
    for key in ("correct", "verify", "close"):
        site.record(ncr, key)
    site.sign(ncr, "correct")
    raise_issue(world, "car", about_id=ncr)
    offer = offers(world, ncr, "con")["SignIssueStep"]
    assert offer.carries["step"] == "verify"  # not the act that would complete the traveler
    site.sign(ncr, "verify")
    held = offers(world, ncr, "con")
    assert "RefuseIssueStep" in held
    assert not {"RecordIssueStep", "SignIssueStep", "WaiveIssueStep"} & set(held)
    with pytest.raises(PunchStateError, match=steps.MSG_NO_STEP_NOW):
        do(world, "rob", "RecordIssueStep", issue=ncr)
    with pytest.raises(RouteStateError, match=MSG_LINKED):
        do(
            world,
            "con",
            "SignIssueStep",
            issue=ncr,
            step="close",
            traveler_version=site.version(ncr),
        )


def test_a_waive_that_would_complete_a_held_traveler_is_not_offered(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
    site.record(ncr, "correct")
    do(world, "con", "WaiveIssueStep", issue=ncr, step="close", reason="n/a")
    raise_issue(world, "car", about_id=ncr)
    site.sign(ncr, "correct")
    site.record(ncr, "verify")
    held = offers(world, ncr, "con")
    assert not {"SignIssueStep", "WaiveIssueStep"} & set(held)
    with pytest.raises(PunchStateError, match=steps.MSG_NO_STEP_NOW):
        do(world, "con", "WaiveIssueStep", issue=ncr, reason="n/a")
