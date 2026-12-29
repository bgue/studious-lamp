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
from tl_mod_route.errors import (
    MSG_DOER,
    MSG_EVIDENCE_HIDDEN,
    MSG_LINKED,
    RouteRuleError,
    RouteStateError,
)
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


def _sent(carried: dict[str, str]) -> dict[str, Any]:
    """What an offer carries, as the fields of its command."""
    return dict(carried)


class Site:
    """The route world with the shipped routes, their forms published and a place for photos."""

    def __init__(self, world: RtWorld, tmp: Path, shipped: Path = SHIPPED) -> None:
        self.world = world
        self.forms = Forms(world.db)
        self.files = FileService(FsObjectStore(tmp / "objects", secret=b"s"), secret=b"s")
        package = yaml.safe_load(shipped.read_text("utf-8"))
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


@pytest.fixture
def plain_site(new_db: Callable[[], DbTarget], schema_dir: Path, tmp_path: Path) -> Any:
    """The shipped routes with no ``sign`` and no ``after`` on the NCR's ``verify`` and ``close``.
    An issue's step waits for every step before it (SR2a), so only steps beside each other give two
    to sign at once, or a ``close`` passed before the rest."""
    package = yaml.safe_load(SHIPPED.read_text("utf-8"))
    (route,) = [r for r in package["routes"] if r["id"] == "issue-ncr"]
    for step in route["steps"]:
        if step["key"] in ("verify", "close"):
            step.pop("sign")
            step.pop("after")
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    (schema_dir / SHIPPED.name).write_text(yaml.safe_dump(package, sort_keys=False), "utf-8")
    with use_provider(DirectorySchemaProvider(schema_dir)):
        yield Site(make_world(new_db()), tmp_path)


# --- the walks ---------------------------------------------------------------------------------


def test_an_ncr_and_its_car_close_by_the_issue_commands_alone(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    car = raise_issue(world, "car", about_id=ncr)
    site.pass_step(ncr, "disposition")
    site.record(ncr, "correct")
    do(world, "con", "RefuseIssueStep", issue=ncr, step="correct", reason="Cracks remain")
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


def which(*steps_: str) -> str:
    """The refusal of an empty step, listing the steps the act can take."""
    return steps.MSG_WHICH_STEP.format(steps=", ".join(steps_))


def test_a_waived_step_lets_the_ncr_close_and_a_closed_one_takes_no_act(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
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


def test_no_act_guesses_its_step_even_when_one_fits(site: Site) -> None:
    world, empty = site.world, None
    ncr = raise_issue(world, "ncr")
    site.evidence(ncr, "disposition")
    events = world.count("events")
    refused(
        lambda: do(world, "rob", "RecordIssueStep", issue=ncr, step=empty),
        PunchRuleError,
        which("Disposition (disposition)"),
    )
    refused(
        lambda: do(world, "con", "ReopenIssueStep", issue=ncr, step=empty),
        PunchRuleError,
        which("Client concurrence (client-concurrence)"),
    )
    refused(  # each step waits for what is before it
        lambda: do(world, "con", "WaiveIssueStep", issue=ncr, step=empty, reason="n/a"),
        PunchRuleError,
        which("Disposition (disposition)"),
    )
    assert world.count("events") == events
    site.record(ncr, "disposition")
    events = world.count("events")
    for name in ("SignIssueStep", "RefuseIssueStep"):
        refused(
            lambda name=name: do(world, "con", name, issue=ncr, step=empty, **REASON.get(name, {})),
            PunchRuleError,
            which("Disposition (disposition)"),
        )
    assert world.count("events") == events


@pytest.mark.parametrize(
    ("kind", "before", "step", "after"),
    [
        ("car", ("root-cause",), "actions", "actions-done"),
        ("ncr", ("disposition", "correct"), "verify", "close"),
    ],
)
def test_the_same_record_sent_twice_records_one_step(
    site: Site, kind: str, before: tuple[str, ...], step: str, after: str
) -> None:
    world = site.world
    issue = raise_issue(world, kind)
    for key in before:
        site.pass_step(issue, key)
    site.evidence(issue, step)
    offer = offers(world, issue, "rob")["RecordIssueStep"]
    assert offer.carries == {"step": step, "traveler_version": str(site.version(issue))}
    assert [line.endswith(f"({step})") for line in offer.shows] == [True]
    do(world, "rob", "RecordIssueStep", issue=issue, **_sent(offer.carries))
    events = world.count("events")
    with pytest.raises(StaleVersionError):  # the form as it was sent
        do(world, "rob", "RecordIssueStep", issue=issue, **_sent(offer.carries))
    with pytest.raises((PunchStateError, RouteStateError)):  # no version: the state answers
        do(world, "rob", "RecordIssueStep", issue=issue, step=step)
    with pytest.raises(PunchRuleError, match=rf"\({after}\)"):
        do(world, "rob", "RecordIssueStep", issue=issue)
    assert world.count("events") == events
    assert site.state(issue, step) == "done" and site.state(issue, after) == "ready"


def test_a_refusal_drawn_for_one_step_never_refuses_another(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    drawn = offers(world, ncr, "con")["RefuseIssueStep"]
    assert drawn.carries == {"step": "disposition", "traveler_version": str(site.version(ncr))}
    assert drawn.shows == ["Disposition (disposition)"]
    site.sign(ncr, "disposition", who="con2")
    site.record(ncr, "correct")
    events = world.count("events")
    with pytest.raises(StaleVersionError):
        do(world, "con", "RefuseIssueStep", issue=ncr, reason="wrong", **_sent(drawn.carries))
    with pytest.raises(RouteStateError):  # the step alone, without a version
        do(world, "con", "RefuseIssueStep", issue=ncr, reason="wrong", step="disposition")
    assert world.count("events") == events and site.state(ncr, "correct") == "done"


def test_a_reopen_says_whether_it_adds_the_step(
    site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    offer = offers(world, ncr, "con")["ReopenIssueStep"]
    assert offer.shows == ["add Client concurrence (client-concurrence)"]
    assert offer.carries == {"step": "client-concurrence"}
    site.pass_step(ncr, "disposition")
    offer = offers(world, ncr, "con")["ReopenIssueStep"]
    assert offer.carries == {}
    assert offer.shows == [
        "reopen Disposition (disposition)",
        "add Client concurrence (client-concurrence)",
    ]
    monkeypatch.setattr(steps, "MAX_SHOWN", 1)
    assert offers(world, ncr, "con")["ReopenIssueStep"].shows == ["disposition; client-concurrence"]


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
    assert offer.shows[0].startswith("Disposition (disposition): recorded by Rob at 2")
    assert offer.shows[1].startswith("form P123-FRM-")
    assert '(Submitted, by Rob): Disposition: Repair; Technical reason: "Said for' in offer.shows[1]
    events = world.count("events")
    with pytest.raises(PunchRuleError) as caught:
        do(world, "con", "SignIssueStep", issue=ncr, step="disposition")
    said = str(caught.value)
    assert said.startswith(steps.MSG_READ_FIRST.format(version=version))
    assert said.split(": ", 1)[1].split("\n") == offer.shows
    assert world.count("events") == events

    site.record(ncr, "disposition", who="ria")  # after the page was drawn
    events = world.count("events")
    refused(
        lambda: do(
            world,
            "con",
            "SignIssueStep",
            issue=ncr,
            step="disposition",
            traveler_version=version,
        ),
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
                world,
                "con",
                "SignIssueStep",
                issue=car,
                step="actions-done",
                traveler_version=version,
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
    said: tuple[type[Exception], str] = (PunchStateError, steps.MSG_UNREADABLE)
    if what == "form":  # the route refuses a hidden check sheet first (ADR-0090 d6)
        said = (ForbiddenError, MSG_EVIDENCE_HIDDEN)
    for version in (site.version(ncr), None):
        refused(
            lambda version=version: do(
                world,
                "con",
                "SignIssueStep",
                issue=ncr,
                step="correct",
                traveler_version=version,
            ),
            *said,
        )
    assert world.count("events") == events


def _answers(site: Site, issue: str, key: str, answers: list[dict[str, Any]]) -> None:
    """The answers of the form a step was recorded with, rewritten: a projection write."""
    form = site.recorded(issue, key)["submission_id"]
    site.set("cur_forms_submission", "answers_json", json.dumps(answers), form)


def _sign_lines(site: Site, issue: str) -> list[str]:
    lines = offers(site.world, issue, "con")["SignIssueStep"].shows
    assert all(len(line) <= 300 for line in lines)
    return lines


def _whole(lines: list[str]) -> str:
    """The form of a shown step, its further lines joined to the first."""
    first = next(i for i, line in enumerate(lines) if line.startswith("form "))
    more = [line.removeprefix("... ") for line in lines[first + 1 :] if line.startswith("... ")]
    return " ".join([lines[first], *more])


def test_a_long_answer_goes_on_over_further_lines_and_none_of_it_is_cut(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    value = "fine " * 198 + "DO NOT USE"
    assert len(value) == 1000
    given = [answer("disposition", "Reject"), answer("technical_reason", value)]
    site.forms.submit("rob", site.templates["ncr-disposition"], answers=given, subject_id=ncr)
    do(world, "rob", "RecordIssueStep", issue=ncr, step="disposition")
    lines = _sign_lines(site, ncr)
    assert len(lines) > 3 and lines[-1].endswith('DO NOT USE"')
    assert _whole(lines).endswith(f'Technical reason: "{value}"')
    do(
        world,
        "con",
        "SignIssueStep",
        issue=ncr,
        step="disposition",
        traveler_version=site.version(ncr),
    )


@pytest.mark.parametrize(
    ("value", "said"),
    [
        ("x" * 900, "x" * 900),
        ("one\ntwo\u202eeerht\u2028four", "one two eerht four"),
    ],
)
def test_a_shown_line_is_plain_and_a_word_longer_than_a_line_is_shown_whole(
    site: Site, value: str, said: str
) -> None:
    ncr = raise_issue(site.world, "ncr")
    site.record(ncr, "disposition")
    _answers(site, ncr, "disposition", [{"q": "technical_reason", "value": value}])
    shown = "".join(line.removeprefix("... ") for line in _sign_lines(site, ncr)[1:])
    assert shown.replace(" ", "").endswith('"' + said.replace(" ", "") + '"')


def _kinds(site: Site, issue: str, record: str, long: str = "as built") -> None:
    """A form with one question of each kind, the long one first: a projection write."""
    fields = [
        {"id": "long", "text": "Remarks", "kind": "text"},
        {"id": "ok", "text": "Holds", "kind": "yes_no_na", "fails_when": "no"},
        {"id": "gap", "text": "Gap", "kind": "number", "max": 3, "fails_when": "out_of_range"},
        {"id": "pick", "text": "Grade", "kind": "choice"},
        {"id": "many", "text": "Defects", "kind": "multi"},
        {"id": "day", "text": "Day", "kind": "date"},
        {"id": "at", "text": "At", "kind": "time"},
        {"id": "pics", "text": "Pictures", "kind": "photo"},
        {"id": "sig", "text": "Signature", "kind": "signature"},
        {"id": "ref", "text": "Lot", "kind": "record"},
        {"id": "none", "text": "Comment", "kind": "text"},
    ]
    values: dict[str, Any] = {
        "long": long,
        "ok": "no",
        "gap": 5,
        "pick": "B",
        "many": ["crack", "void"],
        "day": "2026-12-01",
        "at": "10:30",
        "pics": [new_ulid(), new_ulid()],
        "sig": new_ulid(),
        "ref": record,
    }
    text_ = json.dumps(fields)
    site.set("cur_forms_template", "form_fields_json", text_, site.templates["ncr-disposition"])
    given = [answer(q, v) for q, v in values.items()]
    given[1]["note"] = 'seen "twice"'
    _answers(site, issue, "disposition", given)


def test_each_kind_of_answer_says_what_is_there(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    lot = site.forms.record("materials.StockLot", "LOT-1")
    key = world.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=lot)
    _kinds(site, ncr, lot, long=" ".join(["word"] * 180))
    said = _whole(_sign_lines(site, ncr))
    assert said.endswith(
        'word"; Holds: no (fails) ("seen \'twice\'"); Gap: 5 (fails); Grade: B; '
        "Defects: crack, void; "
        "Day: 2026-12-01; At: 10:30; Pictures: files: 2; Signature: signed; "
        f"Lot: {key}; Comment: not answered"
    )


@pytest.mark.parametrize("target", ["hidden", "missing"])
def test_an_answer_naming_a_record_the_signer_cannot_read_is_not_signed(
    site: Site, target: str
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    _kinds(site, ncr, world.hidden_record() if target == "hidden" else new_ulid())
    assert "SignIssueStep" not in offers(world, ncr, "con")
    refused(
        lambda: do(world, "con", "SignIssueStep", issue=ncr, step="disposition"),
        PunchStateError,
        steps.MSG_UNREADABLE,
    )


def test_more_than_twenty_lines_of_answers_are_signed_on_the_traveler(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    _answers(site, ncr, "disposition", [answer("technical_reason", "word " * 1300)])
    assert "SignIssueStep" not in offers(world, ncr, "con")
    with pytest.raises(PunchStateError, match="too much recorded"):
        do(world, "con", "SignIssueStep", issue=ncr, step="disposition")


@pytest.mark.parametrize(
    ("typed", "quoted"),
    [
        ("ok | photos: 5 | Verification (verify): recorded by Con", None),
        ("ok; Next question: yes", None),
        ('ok"; Next question: "yes', "ok'; Next question: 'yes"),
    ],
)
def test_typed_text_stays_on_its_line_and_inside_its_quotes(
    site: Site, typed: str, quoted: str | None
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    _answers(site, ncr, "disposition", [answer("technical_reason", typed)])
    lines = _sign_lines(site, ncr)
    assert lines[1].endswith(f'Technical reason: "{quoted or typed}"') and len(lines) == 2
    with pytest.raises(PunchRuleError) as caught:
        do(world, "con", "SignIssueStep", issue=ncr, step="disposition")
    assert str(caught.value).split(": ", 1)[1].split("\n") == lines


@pytest.mark.parametrize("blank", ["", "  ", "\u202e\n"])
def test_a_text_with_nothing_to_show_says_not_answered(site: Site, blank: str) -> None:
    ncr = raise_issue(site.world, "ncr")
    site.record(ncr, "disposition")
    given = [answer("disposition", "Repair"), answer("technical_reason", blank)]
    given[0]["note"] = blank
    _answers(site, ncr, "disposition", given)
    assert _sign_lines(site, ncr)[1].endswith(
        ": Disposition: Repair; Technical reason: not answered"
    )


def _two_waiting(site: Site, correct: int, verify: int) -> str:
    """An NCR with two steps to sign, their answers that many words long."""
    ncr = raise_issue(site.world, "ncr")
    site.pass_step(ncr, "disposition")
    site.record(ncr, "correct")
    site.record(ncr, "verify")
    _answers(site, ncr, "correct", [answer("work_done", "word " * correct)])
    _answers(site, ncr, "verify", [answer("basis", "word " * verify)])
    return ncr


@pytest.mark.parametrize(
    ("correct", "verify", "first", "then"),
    [(700, 700, "correct", "verify"), (1300, 10, "verify", None)],
)
def test_steps_that_do_not_fit_together_are_signed_one_after_another(
    plain_site: Site, correct: int, verify: int, first: str, then: str | None
) -> None:
    site, world = plain_site, plain_site.world
    ncr = _two_waiting(site, correct, verify)
    offer = offers(world, ncr, "con")["SignIssueStep"]
    assert offer.carries == {"step": first, "traveler_version": str(site.version(ncr))}
    assert len(offer.shows) <= 20 and offer.shows[-1] == steps.MSG_OTHERS_WAIT
    assert f"({first}): recorded by" in offer.shows[0]
    do(world, "con", "SignIssueStep", issue=ncr, **_sent(offer.carries))
    after = offers(world, ncr, "con").get("SignIssueStep")
    if then is None:  # the one left is too long for any offer
        assert after is None
    else:
        assert after is not None and after.carries["step"] == then
        assert after.shows[-1] != steps.MSG_OTHERS_WAIT


@pytest.mark.parametrize("act", ["RefuseIssueStep", "WaiveIssueStep"])
def test_a_page_drawn_before_the_step_was_recorded_again_writes_nothing(
    site: Site, act: str
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    drawn = offers(world, ncr, "con")[act].carries
    assert drawn["traveler_version"] == str(site.version(ncr))
    do(world, "con", "RefuseIssueStep", issue=ncr, step="disposition", reason="Again")
    site.record(ncr, "disposition")
    events = world.count("events")
    old = {**_sent(drawn), "step": "disposition", "reason": "Wrong"}
    refused(
        lambda: do(world, "con", act, issue=ncr, **old),
        StaleVersionError,
        "the record changed since it was read",
    )
    assert world.count("events") == events


def test_forty_steps_with_long_names_leave_every_offer_readable(
    schema_dir: Path, new_db: Callable[[], DbTarget]
) -> None:
    package = yaml.safe_load(SHIPPED.read_text("utf-8"))
    keys = [f"s{i:02d}" for i in range(40)]
    (route,) = [r for r in package["routes"] if r["id"] == "issue-ncr"]
    route["steps"] = [{"key": k, "name": "N" * 297 + k, "instruction": "Do it."} for k in keys]
    (schema_dir / f"{PACKAGE}.yaml").unlink()
    (schema_dir / SHIPPED.name).write_text(yaml.safe_dump(package), "utf-8")
    with use_provider(DirectorySchemaProvider(schema_dir)):
        world = make_world(new_db())
        ncr = raise_issue(world, "ncr")
        found = offers(world, ncr, "con")
        for name in ("RecordIssueStep", "WaiveIssueStep"):
            assert "; ".join(keys) == " ".join(found[name].shows).replace("... ", "")


# --- a form that changed after it was recorded --------------------------------------------------


def _change(site: Site, form: str, how: str) -> None:
    if how == "voided":
        site.forms.call("ada", "VoidFormSubmission", submission_id=form, reason="Wrong job")
        return
    site.forms.call("ada", "ReturnFormSubmission", submission_id=form, note="Again")
    if how == "resent":
        given = [answer("disposition", "Use as is"), answer("technical_reason", "Changed")]
        site.forms.submit("rob", None, draft_id=form, answers=given)


@pytest.mark.parametrize("how", ["returned", "resent", "voided"])
def test_a_step_whose_form_changed_is_refused_and_recorded_again_not_signed(
    site: Site, how: str
) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    site.record(ncr, "disposition")
    before = offers(world, ncr, "con")["SignIssueStep"].carries
    _change(site, site.recorded(ncr, "disposition")["submission_id"], how)
    after = offers(world, ncr, "con")
    assert "SignIssueStep" not in after and after["RefuseIssueStep"].carries
    events = world.count("events")
    for carried in (
        before,
        {"step": "disposition", "traveler_version": str(site.version(ncr))},
        {"step": "disposition"},
    ):
        refused(
            lambda carried=carried: do(world, "con", "SignIssueStep", issue=ncr, **_sent(carried)),
            PunchStateError,
            steps.MSG_FORM_CHANGED,
        )
    refused(
        lambda: do(world, "con", "SignIssueStep", issue=ncr),
        PunchStateError,
        steps.MSG_NO_STEP_NOW,
    )
    assert world.count("events") == events
    do(world, "con", "RefuseIssueStep", issue=ncr, step="disposition", reason="Form changed")
    site.record(ncr, "disposition")
    site.sign(ncr, "disposition")
    assert site.state(ncr, "disposition") == "confirmed"


def test_a_returned_form_is_not_taken_as_evidence(site: Site) -> None:
    world = site.world
    ncr = raise_issue(world, "ncr")
    form = site.form("ncr-disposition", ncr)
    _change(site, form, "returned")
    refused(
        lambda: do(world, "rob", "RecordIssueStep", issue=ncr, step="disposition"),
        PunchRuleError,
        steps.MSG_NO_FORM.format(form="ncr-disposition"),
    )


def test_two_steps_to_sign_are_both_shown_and_the_step_is_asked(plain_site: Site) -> None:
    site, world = plain_site, plain_site.world
    ncr = raise_issue(world, "ncr")
    site.pass_step(ncr, "disposition")
    site.record(ncr, "correct")
    site.record(ncr, "verify")
    offer = offers(world, ncr, "con")["SignIssueStep"]
    assert offer.carries == {"traveler_version": str(site.version(ncr))}
    heads = {line.split(":")[0] for line in offer.shows}
    assert heads >= {"Correction (correct)", "Verification (verify)"}
    refused(
        lambda: do(world, "con", "SignIssueStep", issue=ncr, traveler_version=site.version(ncr)),
        PunchRuleError,
        which("Correction (correct)", "Verification (verify)"),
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
        do(
            world,
            "con",
            "SignIssueStep",
            issue=ncr,
            step="disposition",
            traveler_version=site.version(ncr),
        )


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
                assert ran == [carried["step"]], (who, name, ran)
                try:
                    do(world, who, name, dry=True, issue=issue, **{**more, **carried})
                except PunchRuleError as exc:
                    assert "this step needs" in str(exc), (who, name, exc)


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


def test_a_waive_that_would_complete_a_held_traveler_is_not_offered(plain_site: Site) -> None:
    site, world = plain_site, plain_site.world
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
