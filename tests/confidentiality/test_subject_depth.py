"""No record sits further from its root than the hidden statement follows (P2-QUAL U2c).

The statement follows a record's subject twice. Each writer of a link refuses a target whose own
chain would leave the new record (or what hangs on it) further than that, after its readable
check, with a fixed text. Chains are made by the modules' own commands. A record written before
this piece is made by appending its events, and is a known limit.

``dora`` (cleared, every word) writes. ``zed`` holds every module word and no clearance; ``uma``
is a plain user. The root of a chain is an internal correspondence item that is restricted after
the chain exists: its class at the time of the write does not matter.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import pytest
from tl_adapters.db import DbTarget, create_schema, open_uow
from tl_core import confidentiality as cf
from tl_core import subject_chain
from tl_core.auth import sessions
from tl_core.auth.module_grants import GrantModuleRole, grant_module_role
from tl_core.auth.module_roles import require_command_access
from tl_core.auth.queries import find_account
from tl_core.intent import check_intent, intent_scope
from tl_core.ledger import NewEvent
from tl_core.qr import registry
from tl_core.qr.codes import new_code
from tl_core.schema_provider import use_provider
from tl_core.services.commands import Command
from tl_core.services.errors import RecordNotFoundError
from tl_core.settings import resolver
from tl_core.util import new_ulid
from tl_mod_correspondence.handlers.confidentiality import (
    SetCorrespondenceConfidentiality,
    handle_set_confidentiality,
)
from tl_mod_correspondence.handlers.create import create_item
from tl_mod_correspondence.handlers.models import Recipient
from tl_mod_correspondence.testing import frozen_today
from tl_mod_forms.errors import FormRuleError
from tl_mod_permits.errors import IsolationRuleError, PermitRuleError
from tl_mod_permits.module import COMMANDS as PERMIT_COMMANDS
from tl_mod_qr import service
from tl_mod_qr.commands import IssueScanCode, RotateScanCode
from tl_mod_qr.errors import QrRuleError
from tl_mod_quality.errors import InspectionRuleError
from tl_mod_quality.handlers.inspection import MSG_CHAIN
from tl_testkit.api.harness import Harness
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.models.world import World as Models
from tl_testkit.models.world import write_viewpoint
from tl_testkit.permits.permit_world import shared_provider
from tl_testkit.qr.qr_world import BASE, FakeProvider, providers_of
from tl_testkit.quality.insp_world import SCOPE, InspWorld, answers

PASSWORD = "correct horse battery"
PROJECT = "P123"
PERMIT_SPEC = {c.model.__name__: c for c in PERMIT_COMMANDS}
#: Every type a case issues a scan code on, so that the depth rule and not a missing card provider
#: answers.
CARD_TYPES = (
    "permits.Permit",
    "quality.Inspection",
    "quality.PunchItem",
    "core.Constraint",
    "models.Viewpoint",
    "models.Scope",
    "correspondence.Correspondence",
)
TEXTS: dict[str, tuple[type[Exception], str]] = {
    "permit": (PermitRuleError, "a permit cannot name that record"),
    "isolation": (IsolationRuleError, "an isolation cannot name that record"),
    "intake": (FormRuleError, "an intake code cannot be issued on that record"),
    "scan": (QrRuleError, "a scan code cannot be issued on that record"),
    "inspection": (InspectionRuleError, MSG_CHAIN),
    "submit": (FormRuleError, "that record cannot be a form's subject"),
    "draft": (FormRuleError, "that record cannot be a form's subject"),
}
#: The room of each writer: the most hops the target's own chain may have.
ROOM = {
    "permit": 0,
    "intake": 0,
    "isolation": 1,
    "scan": 1,
    "inspection": 1,
    "submit": 1,
    "draft": 1,
}
#: The depth of each kind of target; 4 is the maximum (the statement does not follow it).
DEPTH = {
    "punch": 1,
    "inspection": 1,
    "inspection_of_punch": 2,
    "punch_of_punch": 2,
    "viewpoint": 2,
    "constraint": 4,
    "scope_with_document": 4,
    "viewpoint_of_scope": 4,
}


class Chains:
    def __init__(self, db: DbTarget) -> None:
        self.db = db
        self.w = InspWorld(db)
        self.w.people()
        self.w.person("zed", ("user",))
        self.forms = Forms(db)
        with open_uow(db) as uow:
            for who in ("dora", "zed"):
                account = find_account(uow.conn(), username=who)
                assert account is not None
                for module in ("quality", "permits", "qr", "forms", "models", "documents"):
                    grant_module_role(
                        uow,
                        GrantModuleRole(
                            actor="user:ada",
                            source="test",
                            account_id=account.account_id,
                            project=SCOPE,
                            module=module,
                            role="superuser",
                            reason="test",
                        ),
                    )
        self.template = self.forms.intake_template()
        self.form = self.forms.template()
        self._models: Models | None = None
        self._checklist: str | None = None
        self.codes: dict[str, str] = {}  # scan code record -> its secret

    # --- roots ------------------------------------------------------------------------------

    def root(self) -> str:
        """An internal correspondence item (``restrict`` hides it later)."""
        cmd = Command(actor="user:dora", source="test", scope=SCOPE)
        with cf.system_view(), frozen_today("2026-10-19"), open_uow(self.db) as uow:
            made = create_item(
                uow,
                cmd,
                subject="Secret",
                direction="in",
                medium="letter",
                received_via="manual",
                to=[Recipient(name="Someone")],
                body="Body",
                received_on="2026-10-19",
                received=True,
            )
        return str(made.stream_id)

    def restrict(self, root: str) -> None:
        with cf.system_view(), frozen_today("2026-10-19"), open_uow(self.db) as uow:
            handle_set_confidentiality(
                uow,
                SetCorrespondenceConfidentiality(
                    actor="user:dora",
                    source="test",
                    scope=SCOPE,
                    stream_id=root,
                    to_class="restricted",
                    reason="test",
                ),
            )

    # --- the writers ------------------------------------------------------------------------

    def _run(self, who: str, model: Any, handler: Any, **fields: Any) -> Any:
        cmd = model(actor=f"user:{who}", source="test", scope=SCOPE, **fields)
        permits = model.__name__ in PERMIT_SPEC
        kinds = use_provider(shared_provider()) if permits else nullcontext()
        with kinds, open_uow(self.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            viewer = cf.viewer_for_actor(conn, cmd.actor)
            cmd = check_intent(cmd, conn, viewer)
            with cf.use_viewer(viewer), intent_scope(cmd.intent):
                return handler(uow, cmd)

    def _permits(self, who: str, name: str, **fields: Any) -> str:
        spec = PERMIT_SPEC[name]
        return str(self._run(who, spec.model, spec.handler, **fields).stream_id)

    def permit(self, about: str | None, who: str = "dora") -> str:
        return self._permits(
            who,
            "RequestPermit",
            permit_kind="hot_work",
            for_record_id=about,
            work_description="Weld the bracket",
            area="A1",
            location_text="Deck",
            needed_from="2026-12-01",
            needed_until="2027-12-02",
            holder="Rob",
        )

    def approve(self, permit: str) -> None:
        self._permits("zed", "ApprovePermit", permit=permit)

    def gas(self, permit: str, who: str = "dora") -> str:
        return self._permits(
            who, "RecordGasTest", permit=permit, instrument_text="MX4", o2_pct="20.9"
        )

    def isolation(self, about: str, who: str = "dora") -> str:
        return self._permits(
            who,
            "ApplyIsolation",
            point_record_id=about,
            point_text="Breaker 4",
            energy="electrical",
            method="Lock off",
            lock_number="1",
            tag_number="1",
        )

    def intake(self, about: str, who: str = "dora") -> str:
        return self.forms.issue(self.template, who=who, context_id=about)[1]

    def scan(self, about: str, who: str = "dora") -> str:
        issued = self._run(who, IssueScanCode, service.issue, target_id=about)
        made = str(issued.result.stream_id)
        self.codes[made] = issued.code
        return made

    def rotate(self, code_id: str, who: str = "dora") -> Any:
        return self._run(who, RotateScanCode, service.rotate, code_id=code_id, reason="torn")

    def inspection(self, about: str, who: str = "dora") -> str:
        return self.w.plan(about, who=who)

    def submit(self, about: str, who: str = "dora") -> str:
        made = self.forms.submit(who, self.form, subject_id=about)
        return str(made.stream_id)

    def draft(self, about: str, who: str = "dora") -> str:
        made = self.forms.save(who, self.form, subject_id=about)
        return str(made.stream_id)

    def writer(self, name: str) -> Callable[..., str]:
        return getattr(self, name)

    def punch(self, source: str) -> str:
        return self.w.raise_item("dora", subject="Rail loose", from_record_id=source)

    def failed(self, inspection: str) -> str:
        """Fail ``inspection``; the punch item that raises (its source is the subject)."""
        if self._checklist is None:
            self._checklist = self.w.checklist()
        self.w.call(
            "dora",
            "ScheduleInspection",
            inspection=inspection,
            checklist=self._checklist,
            scheduled_for="2026-12-01",
            inspector="M. Okafor",
        )
        self.w.call(
            "dora", "RecordInspectionResult", inspection=inspection, answers=answers(q1="no")
        )
        found = self.w.rows(
            "SELECT from_id FROM cur_links WHERE to_id = :i AND relation = 'raised_against'",
            i=inspection,
        )
        return str(found[-1]["from_id"])

    def constraint(self, about: str) -> str:
        return self.w.advisory(about, who="dora")

    @property
    def models(self) -> Models:
        if self._models is None:
            made = Models.__new__(Models)  # the people are this world's
            made.db = self.db
            self._models = made
        return self._models

    def target(self, kind: str, root: str) -> str:
        """A target of ``kind`` (``DEPTH``) over ``root``; the model kinds end at a restricted
        document of their own."""
        if kind == "punch":
            return self.punch(root)
        if kind == "inspection":
            return self.inspection(root)
        if kind == "inspection_of_punch":
            return self.inspection(self.punch(root))
        if kind == "punch_of_punch":
            return self.failed(self.inspection(self.punch(root)))
        if kind == "constraint":
            return self.constraint(root)
        m = self.models
        document = m.document(f"DOC-{new_ulid()[-8:]}", restricted=True)
        if kind == "viewpoint":
            return str(write_viewpoint(m, "dora", m.stored("dora", document)).stream_id)
        model = m.register("dora", "External")
        scope = str(
            m.call(
                "dora",
                "AddScope",
                model_id=model,
                title="Mini",
                storage="stored",
                document_id=document,
            ).stream_id
        )
        if kind == "scope_with_document":
            return scope
        assert kind == "viewpoint_of_scope"
        return str(write_viewpoint(m, "dora", model, model_scope_id=scope).stream_id)

    # --- records written before this piece ---------------------------------------------------

    def append(self, stream: str, record_type: str, events: list[NewEvent]) -> None:
        with open_uow(self.db) as uow:
            uow.append(
                stream_id=stream,
                stream_type=record_type,
                scope=SCOPE,
                expected_version=0,
                events=events,
                actor="user:dora",
                source="test",
                correlation_id=new_ulid(),
            )

    def hidden(self, record: str, who: str) -> bool:
        with open_uow(self.db, readonly=True) as uow:
            viewer = cf.viewer_for_actor(uow.conn(), f"user:{who}")
            return cf.is_hidden(uow.conn(), record, viewer)

    def depth(self, record: str) -> int:
        with open_uow(self.db, readonly=True) as uow:
            return subject_chain.chain_depth(uow.conn(), record)


@pytest.fixture
def target_db(new_db: Callable[[], DbTarget]) -> DbTarget:
    target = new_db()
    create_schema(target)
    return target


@pytest.fixture
def chains(target_db: DbTarget, monkeypatch: pytest.MonkeyPatch) -> Iterator[Chains]:
    real = resolver.value_of

    def value_of(conn: Any, key: str, **kwargs: Any) -> Any:
        return BASE if key == service.BASE_URL else real(conn, key, **kwargs)

    monkeypatch.setattr(service, "value_of", value_of)
    cards = providers_of(*(FakeProvider(t) for t in CARD_TYPES))
    monkeypatch.setattr(registry, "load_scan_cards", lambda *a, **k: cards)
    yield Chains(target_db)


# --- 1: each proof -----------------------------------------------------------------------------


@pytest.mark.parametrize("kind", list(DEPTH))
def test_a_target_deeper_than_the_writers_room_is_refused_with_its_text(
    chains: Chains, kind: str
) -> None:
    target = chains.target(kind, chains.root())
    assert chains.depth(target) == DEPTH[kind]
    refused = [name for name, room in ROOM.items() if DEPTH[kind] > room]
    assert refused  # every kind is too deep for a permit and an intake code at least
    for name in refused:
        error, text_ = TEXTS[name]
        before = chains.w.count()
        with pytest.raises(error) as caught:
            chains.writer(name)(target)
        assert (name, str(caught.value)) == (name, text_)
        assert chains.w.count() == before, name


@pytest.mark.parametrize("name", list(ROOM))
def test_a_hidden_target_answers_as_an_id_that_never_was(chains: Chains, name: str) -> None:
    """The readable check comes first: the depth of a hidden record is not told."""
    root = chains.root()
    deep = chains.target("inspection_of_punch", root)
    chains.restrict(root)
    seen: list[tuple[type[Exception], str]] = []
    for target in (deep, new_ulid()):
        before = chains.w.count()
        with pytest.raises(RecordNotFoundError) as caught:
            chains.writer(name)(target, who="zed")
        seen.append((type(caught.value), str(caught.value).replace(target, "<id>")))
        assert chains.w.count() == before
    assert seen[0] == seen[1]


def test_a_target_with_an_empty_subject_column_is_depth_zero_and_stays_allowed(
    chains: Chains,
) -> None:
    bare = [chains.permit(None), chains.w.raise_item("dora")]
    for target in bare:
        assert chains.depth(target) == 0
        chains.intake(target)
        chains.isolation(target)
    chains.permit(bare[1])


# --- 2: the longest allowed chain of each writer ------------------------------------------------


def _gas(c: Chains, root: str) -> tuple[str, str]:
    permit = c.permit(root)
    c.approve(permit)
    return permit, c.gas(permit)


def _item(c: Chains, root: str) -> tuple[str, str]:
    code = c.intake(root)
    return code, c.forms.stage_item(code)


def _isolation(c: Chains, root: str) -> tuple[str, str]:
    middle = c.punch(root)
    return middle, c.isolation(middle)


def _scan_inspection(c: Chains, root: str) -> tuple[str, str]:
    middle = c.inspection(root)
    return middle, c.scan(middle)


def _scan_permit(c: Chains, root: str) -> tuple[str, str]:
    middle = c.permit(root)
    return middle, c.scan(middle)


def _inspection(c: Chains, root: str) -> tuple[str, str]:
    middle = c.punch(root)
    return middle, c.inspection(middle)


def _punch(c: Chains, root: str) -> tuple[str, str]:
    middle = c.punch(root)
    return middle, c.failed(c.inspection(middle))


def _submission(c: Chains, root: str) -> tuple[str, str]:
    middle = c.punch(root)
    return middle, c.submit(middle)


LONGEST: dict[str, Callable[[Chains, str], tuple[str, str]]] = {
    "gas": _gas,
    "intake_item": _item,
    "isolation": _isolation,
    "scan_of_inspection": _scan_inspection,
    "scan_of_permit": _scan_permit,
    "inspection": _inspection,
    "punch_of_punch": _punch,
    "submission": _submission,
}


def _module_reads(c: Chains, name: str, middle: str, last: str) -> list[tuple[str, dict[str, Any]]]:
    """The module's own routes for the last record; ``{}`` stands for its id or key."""
    project: dict[str, Any] = {"project": PROJECT}
    key = c.w.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=last)
    if name == "gas":
        middle_key = c.w.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=middle)
        return [("/permits", project), (f"/permits/{middle_key}", project),
                (f"/permits/{middle_key}/gas-tests", project)]  # fmt: skip
    if name == "intake_item":
        return [("/forms/intake/items", project), (f"/forms/intake/items/{last}", project),
                ("/forms/intake/codes", project)]  # fmt: skip
    if name == "isolation":
        return [("/permits/isolations", project), (f"/permits/isolations/{key}", project)]
    if name.startswith("scan"):
        middle_key = c.w.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=middle)
        register = ("/qr/codes", {**project, "record": middle_key})
        return [register, (f"/qr/resolve/{c.codes[last]}", {})]
    if name == "inspection":
        return [("/quality/inspections", project), (f"/quality/inspections/{key}", project)]
    if name == "punch_of_punch":
        return [(f"/projects/{PROJECT}/punch", {}), (f"/projects/{PROJECT}/punch/{key}", {})]
    return [("/forms/submissions", project), (f"/forms/submissions/{key}", project)]


@pytest.mark.parametrize("name", list(LONGEST))
def test_the_longest_allowed_chain_is_hidden_with_its_root_on_every_path(
    chains: Chains, target_db: DbTarget, tmp_path: Path, name: str
) -> None:
    root = chains.root()
    middle, last = LONGEST[name](chains, root)
    assert not chains.hidden(last, "uma")
    chains.restrict(root)
    for who in ("uma", "zed"):
        assert chains.hidden(last, who)
    assert not chains.hidden(last, "dora")

    kind = chains.w.scalar("SELECT type FROM cur_core_record WHERE id = :i", i=last)
    key = chains.w.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=last)
    ghost = new_ulid()
    words = [last, *([str(key)] if key else [])]
    harness = Harness.build(tmp_path, target=target_db)
    try:
        client = harness.client_for(None)
        tokens = {
            who: sessions.sign_in(harness.backend, username=who, password=PASSWORD)[1]
            for who in ("uma", "zed", "dora")
        }

        def get(who: str, path: str, **params: Any) -> Any:
            headers = {"Authorization": f"Bearer {tokens[who]}"}
            return client.get(path, params=params, headers=headers)

        def names(answer: Any) -> bool:
            return any(word in answer.text for word in words)

        for who in ("uma", "zed"):
            for path in ("/records/{}", "/records/{}/history", "/records/{}/links"):
                real, never = get(who, path.format(last)), get(who, path.format(ghost))
                assert real.status_code == never.status_code, (who, path)
                assert real.text.replace(last, "<id>") == never.text.replace(ghost, "<id>")
            listed = get(who, "/records", scope=SCOPE, record_type=kind, limit=100)
            assert listed.status_code == 200 and not names(listed)
            counted = get(who, "/records/count", scope=SCOPE, record_type=kind).json()
            every = get("dora", "/records/count", scope=SCOPE, record_type=kind).json()
            assert counted["count"] == len(listed.json()) < every["count"]
            for word in words:
                for path, more in (("/records", {"q": word}), ("/links/search", {"q": word})):
                    found = get(who, path, scope=SCOPE, **more)
                    assert found.status_code == 200 and last not in found.text, (who, path)
            for path in ("/events", "/feed"):
                real = get(who, path, scope=SCOPE, record_id=last, limit=100)
                never = get(who, path, scope=SCOPE, record_id=ghost, limit=100)
                assert real.status_code == never.status_code, (who, path)
                assert real.text.replace(last, "<id>") == never.text.replace(ghost, "<id>")
                everything = get(who, path, scope=SCOPE, limit=1000 if path == "/events" else 100)
                assert everything.status_code == 200 and last not in everything.text
        for path, params in _module_reads(chains, name, middle, last):
            found = get("zed", path, **params)
            assert not names(found), (path, found.text[:300])
            full = get("dora", path, **params)
            assert full.status_code == 200, (path, full.text[:300])
            if name.startswith("scan"):
                if "resolve" in path:
                    never = get("zed", f"/qr/resolve/{new_code()}")
                    assert (found.status_code, found.text) == (never.status_code, never.text)
                else:
                    assert names(full), path
            else:
                assert found.status_code in (200, 404), (path, found.text[:300])
                if not path.endswith("codes"):
                    assert names(full) or middle in full.text, path
    finally:
        harness.close()


# --- 3: records written before this piece (the known limit) -------------------------------------


def _old_permit(c: Chains, about: str) -> str:
    """A Requested permit about ``about`` as the ledger held it before the rule."""
    like = c.w.rows(
        "SELECT payload FROM events WHERE stream_id = :i AND event_type = 'Permit.Requested'",
        i=c.permit(None),
    )[0]["payload"]
    payload = dict(json.loads(like) if isinstance(like, str) else like)
    permit = new_ulid()
    created = NewEvent(
        event_type="Record.Created",
        payload={
            "record_type": "permits.Permit",
            "key": f"OLD-{permit[-6:]}",
            "title": "Old",
            "description": None,
            "psets": {},
        },
    )
    requested = NewEvent(
        event_type="Permit.Requested",
        payload={**payload, "record_id": permit, "for_record_id": about},
    )
    c.append(permit, "permits.Permit", [created, requested])
    return permit


def test_known_limit_a_gas_test_on_an_old_deep_permit_is_still_recorded(chains: Chains) -> None:
    """A safety act is never refused by this rule. The permit and its test stay readable until the
    statement follows more hops (ADR-0016 note, DEFERRED)."""
    root = chains.root()
    permit = _old_permit(chains, chains.punch(root))
    chains.approve(permit)
    test = chains.gas(permit)
    chains.restrict(root)
    assert chains.depth(permit) == 2
    assert not chains.hidden(test, "uma")  # the known limit


def test_rotate_is_refused_on_an_old_code_of_a_deep_target(
    chains: Chains, monkeypatch: pytest.MonkeyPatch
) -> None:
    deep = chains.target("inspection_of_punch", chains.root())
    with monkeypatch.context() as patched:  # the code as it could be issued before the rule
        patched.setattr(service, "require_depth", lambda *a, **k: None)
        old = chains.scan(deep)
    before = chains.w.count()
    with pytest.raises(QrRuleError) as caught:
        chains.rotate(old)
    assert str(caught.value) == TEXTS["scan"][1]
    assert chains.w.count() == before


def test_reinspect_and_a_failed_result_are_refused_on_an_old_deep_inspection(
    chains: Chains, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both write a subject column from the old inspection's subject."""
    from tl_mod_quality.handlers import inspection as handlers

    root = chains.root()
    subject = chains.target("inspection_of_punch", root)
    with monkeypatch.context() as patched:
        patched.setattr(handlers, "require_depth", lambda *a, **k: None)
        old = chains.inspection(subject)
        failed = chains.inspection(subject)
        chains.failed(failed)
    for act in (
        lambda: chains.w.call("dora", "ReinspectInspection", inspection=failed),
        lambda: chains.failed(old),
    ):
        punches = chains.w.count("cur_quality_punch_item")
        with pytest.raises(InspectionRuleError) as caught:
            act()
        assert str(caught.value) == MSG_CHAIN
        assert chains.w.count("cur_quality_punch_item") == punches
    # a result that raises nothing is still recorded
    chains.w.call("dora", "RecordInspectionResult", inspection=old, answers=answers(q1="yes"))


# --- the record types ----------------------------------------------------------------------------


def test_a_submission_counts_as_if_its_subject_were_set(chains: Chains) -> None:
    """Its subject can be changed by a later save or resubmission, to a record one hop deep."""
    made = str(chains.forms.submit("dora", chains.forms.template()).stream_id)
    assert chains.depth(made) == 2
