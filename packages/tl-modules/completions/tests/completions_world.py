"""A ledger, the people and the published completions package the S2 tests share.

The package file is published and adopted for P123 through the schema registry, so its form and its
route are the ledger's, as in a project. Every person has the account role ``user``. ``uma`` and
``rob`` (create systems, record steps), ``ann`` with ``route`` read only, ``vera`` a viewer of
everything, ``rco`` a route superuser (confirms, holds no sign word), ``con`` and ``con2``
superusers of route and completions. Commands run as the dispatcher runs them (``RtWorld.call``).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from tl_adapters.db import open_uow
from tl_core import confidentiality as cf
from tl_core.auth.module_roles import require_command_access
from tl_core.intent import check_intent, intent_scope
from tl_core.schema_provider import DirectorySchemaProvider, use_provider
from tl_core.services.links import AddLink, handle_add_link
from tl_mod_assign.testing import RtWorld
from tl_mod_completions.module import COMMANDS
from tl_mod_completions.testing import PACKAGE_FILE
from tl_mod_engineering.handlers.tags import (
    CreateTag,
    RenameTag,
    handle_create_tag,
    handle_rename_tag,
)
from tl_mod_route.views import traveler_detail
from tl_mod_schemareg.analysis import parse_content
from tl_mod_schemareg.handlers.adoption import AdoptSchemaPackage, handle_adopt_schema_package
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.source import LedgerRegistrySource
from tl_mod_schemareg.testing import ADMIN, BASE, RegistryWorld
from tl_testkit.forms.forms_world import World as Forms
from tl_testkit.forms.forms_world import answer
from tl_testkit.quality.punch_world import SCOPE

_SPEC = {c.model.__name__: c for c in COMMANDS}


@contextmanager
def ledger_registry(world: CompletionsWorld) -> Iterator[None]:
    """The committed fixtures with this ledger's registry, as the process-wide provider."""
    provider = DirectorySchemaProvider()
    provider.attach_registry(
        LedgerRegistrySource(lambda readonly=False: open_uow(world.db, readonly=readonly), ttl=0)
    )
    with use_provider(provider):
        yield


class CompletionsWorld(RtWorld):
    def people(self) -> None:
        self.person("ada", ("admin",))
        self.person("vera", ("user",))
        self.grant("vera", "*", "viewer")
        for name in ("uma", "rob", "ann"):
            self.person(name, ("user",))
        self.grant("ann", "route", "viewer")
        for name, grants in {
            "rco": ("route",),
            "con": ("route", "completions"),
            "con2": ("route", "completions"),
        }.items():
            self.person(name, ("user",))
            for module in grants:
                self.grant(name, module, "superuser")

    def call(self, who: str, name: str, scope: str = SCOPE, **fields: Any) -> Any:
        spec = _SPEC.get(name)
        if spec is None:
            return super().call(who, name, **fields)
        cmd = spec.model(actor=f"user:{who}", source="test", scope=scope, **fields)
        with open_uow(self.db) as uow:
            conn = uow.conn()
            require_command_access(conn, cmd)
            viewer = cf.viewer_for_actor(conn, cmd.actor)
            cmd = check_intent(cmd, conn, viewer)
            with cf.use_viewer(viewer), intent_scope(cmd.intent):
                return spec.handler(uow, cmd)

    def publish(self, *, adopt: bool = True) -> str:
        """Draft to publication of the package file, adopted for P123 unless told not to."""
        registry = RegistryWorld(self.db)
        content = PACKAGE_FILE.read_text(encoding="utf-8")
        package_id = str(registry.do(DraftSchemaPackage, content=content).stream_id)
        registry.do(AnalyseSchemaPackage, package_id=package_id)
        registry.do(SubmitSchemaPackage, package_id=package_id)
        registry.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
        registry.do(PublishSchemaPackage, ADMIN, package_id=package_id)
        if adopt:
            self.adopt()
        return package_id

    def adopt(self) -> None:
        command = AdoptSchemaPackage(
            **{**BASE, "actor": ADMIN},
            project=SCOPE.partition(":")[2],
            package="co.acme.completions",
            version="1.0.0",
        )
        with open_uow(self.db) as uow:
            handle_adopt_schema_package(uow, command)

    def system(self, who: str = "uma", key: str = "200", **more: Any) -> str:
        fields: dict[str, Any] = {"kind": "system", "key": key, "title": "Cooling water", **more}
        return str(self.call(who, "CreateSystem", **fields).stream_id)

    def subsystem(self, parent: str, who: str = "uma", key: str = "200-01") -> str:
        return self.system(who, key, kind="subsystem", title="Pumps", parent_id=parent)

    def traveler_of(self, subject: str) -> str:
        return str(
            self.scalar("SELECT id FROM cur_route_traveler WHERE subject_id = :s", s=subject)
        )

    def code(self, traveler: str, key: str = "mc", who: str = "uma") -> str | None:
        """The sign code ``who`` reads on the traveler; ``None`` when none is shown."""
        found = self.scalar("SELECT key FROM cur_core_record WHERE id = :i", i=traveler)
        with open_uow(self.db, readonly=True) as uow:
            conn = uow.conn()
            viewer = cf.viewer_for_actor(conn, f"user:{who}")
            with cf.use_viewer(viewer):
                detail = traveler_detail(conn, SCOPE, str(found), viewer=viewer)
        steps = [] if detail is None else detail.steps
        return next((s.attest.hash for s in steps if s.step_key == key and s.attest), None)

    def tag(self, number: str, class_code: str, scope: str = SCOPE) -> str:
        """A tag of a class of the standards (``editions`` loads them)."""
        cmd = CreateTag(
            actor="user:uma", source="test", scope=scope, number=number, class_code=class_code
        )
        with open_uow(self.db) as uow:
            return str(handle_create_tag(uow, cmd).stream_id)

    def rename(self, tag: str, number: str) -> None:
        """The tag is superseded by a new one with ``number``."""
        cmd = RenameTag(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            stream_id=tag,
            new_number=number,
            reason="renumbered",
        )
        with open_uow(self.db) as uow:
            handle_rename_tag(uow, cmd)

    def manual_link(self, from_id: str, to_id: str) -> None:
        cmd = AddLink(
            actor="user:uma",
            source="test",
            scope=SCOPE,
            from_id=from_id,
            to_id=to_id,
            relation="belongs_to",
        )
        with open_uow(self.db) as uow:
            handle_add_link(uow, cmd)

    def walkdown(self, traveler: str, who: str = "rob", value: str = "yes") -> str:
        """The walkdown form of the package, submitted on the traveler: the submission id."""
        template = self.scalar(
            "SELECT id FROM cur_forms_template WHERE form_code = :c", c="mc-walkdown"
        )
        made = Forms(self.db).call(
            who,
            "SubmitForm",
            template_id=str(template),
            subject_id=traveler,
            answers=[answer("boundary_checked", value)],
        )
        return str(made.stream_id)

    def itr_step(
        self,
        traveler: str,
        key: str,
        *,
        confirm: bool = True,
        about: str | None = None,
        sheet: str | None = None,
        by: str = "rob",
    ) -> str:
        """One ITR step of a tag's traveler: its check sheet, recorded and by default confirmed. The
        sheet is about the traveler or about ``about``; ``sheet`` is one sent before."""
        row = self.traveler_row(traveler)
        doc = parse_content(PACKAGE_FILE.read_text(encoding="utf-8"))
        [route] = [r for r in doc.routes if r.id == row["route_id"]]
        [step] = [s for s in route.steps if s.key == key]
        assert step.evidence is not None
        [form] = [f for f in doc.forms if f.form_code == step.evidence.form]
        template = self.scalar(
            "SELECT id FROM cur_forms_template WHERE form_code = :c", c=form.form_code
        )
        if sheet is None:
            sent = Forms(self.db).call(
                by,
                "SubmitForm",
                template_id=str(template),
                subject_id=about or traveler,
                answers=[answer(q["id"], "yes") for q in form.fields],
            )
            sheet = str(sent.stream_id)
        self.step(by, traveler, key, evidence={"submission_id": sheet})
        if confirm:
            self.call(
                "con",
                "ConfirmStep",
                traveler_id=traveler,
                step_key=key,
                attempt=1,
                seen_fact_event_ids=self.fact_ids(traveler, key),
            )
        return sheet

    def itr_keys(self, traveler: str) -> list[str]:
        raw = self.traveler_row(traveler)["steps_json"]
        steps = json.loads(raw) if isinstance(raw, str) else raw
        return [s["key"] for s in steps if s["included"]]

    def finish_itrs(self, *tags: str) -> None:
        """Every ITR step of each tag recorded and confirmed."""
        for tag in tags:
            traveler = self.traveler_of(tag)
            for key in self.itr_keys(traveler):
                self.itr_step(traveler, key)
