"""Embedded `ClientInterface`: calls `tl_core` services in process (brief 4, local mode).

Each call opens one unit of work (read-only for queries), runs one service function, and closes
it. There is no logic here beyond that; the remote client (`tl_tui.remote`) is the same interface
over HTTP. `for_target` opens the ledger as a `tl_adapters.backend` backend (a SQLite file or a
`postgresql://` URL) and keeps its one engine and one in-process bus for the life of the client, so
`change_feed()` can hand the app this process's own writes at once and other processes' by polling.
"""

from __future__ import annotations

import dataclasses
import hashlib
import mimetypes
from collections.abc import Callable, Generator, Iterator, Mapping, Sequence
from contextlib import AbstractContextManager, contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, BinaryIO, Literal, cast

from sqlalchemy import Connection, text
from tl_api.auth import AGENT_MUST_PROPOSE
from tl_api.client.files import save_download
from tl_api.insights_sources import sources_for
from tl_api.routes import constraints as constraint_routes
from tl_api.routes import insp as insp_routes
from tl_api.routes import punch as punch_routes
from tl_api.routes import registers as register_routes
from tl_api.routes import requisitions as requisition_routes
from tl_api.routes import scaffold as scaffold_routes
from tl_api.routes.awp import CheckBody, CwpDetailView, ReadinessBody, TimelineRow, _note
from tl_api.routes.awp_progress import IwpHash, IwpProgress, ProgressItem, RollupBody
from tl_api.routes.constraints import (
    ConstraintGroupRow,
    ConstraintGroups,
    ConstraintList,
    ConstraintRow,
)
from tl_api.routes.locations import LocationsBody, ReferrersBody, read_locations, read_referrers
from tl_api.routes.requisitions import (
    RequisitionDetailBody,
    RequisitionList,
    WorkOrderDetailBody,
    WorkOrderList,
)
from tl_api.thread_runner import thread_runner
from tl_core import confidentiality, shown_state
from tl_core.actions import ActionOffer, Holds, Level, RecordActions, allowed_actions
from tl_core.addable import AddableProperties, addable_properties
from tl_core.auth import accounts as account_services
from tl_core.auth import queries as account_queries
from tl_core.auth.author_names import author_names
from tl_core.auth.env import current_env, demo_allowed
from tl_core.auth.errors import ForbiddenError
from tl_core.auth.module_grants import (
    GrantModuleRole,
    ModuleRoleResult,
    RevokeModuleRole,
    grant_module_role,
    may_grant_on,
    revoke_module_role,
)
from tl_core.auth.module_role_views import (
    EffectiveRoleView,
    ModuleRoleGrantView,
    effective_role_views,
    list_module_roles,
)
from tl_core.auth.module_roles import (
    holder_for_actor,
    normalise_word,
    require_command_access,
    require_word,
)
from tl_core.auth.password import prepare_password
from tl_core.auth.project_admin import PersonRef, find_person
from tl_core.auth.project_people import PersonView, project_people
from tl_core.auth.provider import PasswordIdentityProvider
from tl_core.auth.types import (
    DEMO_USERNAME,
    AccountKind,
    AccountView,
    AgentTokenView,
    Principal,
    Role,
)
from tl_core.constraints import commands as constraint_commands
from tl_core.constraints import queries as constraint_queries
from tl_core.constraints import review as constraint_review
from tl_core.extypes import body as extype_bodies
from tl_core.extypes import registry as extype_registry
from tl_core.extypes.errors import BodyNotFoundError, BodyStoreUnavailableError
from tl_core.extypes.provider import attach as attach_extension_types
from tl_core.extypes.service import (
    BodyStoredOut,
    BodyView,
    TypeDetail,
    TypeSummary,
    summarise,
    type_detail,
)
from tl_core.extypes.types import TypeStatus
from tl_core.files.queries import FileInfo, list_files
from tl_core.files.service import CompleteUpload, FileResult, FileService, RegisterUpload
from tl_core.files.types import ObjectStore
from tl_core.forms.types import FormBinding
from tl_core.insights.activity import record_activity
from tl_core.insights.checks import record_checks, record_facts
from tl_core.insights.types import ActivityPage, CheckFinding
from tl_core.integration import registry as integration_registry
from tl_core.integration.actor_access import held_access
from tl_core.integration.contract import SERVER_SET_FIELDS, Access
from tl_core.intent import redact_for_viewer
from tl_core.kit.common import due_day
from tl_core.kit.reads import KitDetail, KitPage, RecordOption
from tl_core.ledger import Event
from tl_core.links.expected import MissingLink, missing_expected_links
from tl_core.links.provider import get_vocabulary
from tl_core.links.vocabulary import default_relation
from tl_core.numbering.detect import KeyChip, suggest_chips
from tl_core.offline import RecordTypeRow, record_type_rows
from tl_core.query import QuerySpec, count_query, parse, run_query
from tl_core.services import (
    agent_stop,
    feed_completion,
    feed_queries,
    link_queries,
    link_trace,
    links,
    psets,
    queries,
)
from tl_core.services.commands import Command, CommandResult, CreateRecord, UpdateRecord
from tl_core.services.edit import EditRecord, handle_edit_record
from tl_core.services.errors import RecordNotFoundError, ReservedIdentifierError, UnknownFileError
from tl_core.services.feed import EditPost, PostToFeed, handle_edit_post, handle_post
from tl_core.services.feed_actions import (
    ReactToPost,
    RetractPost,
    handle_react_to_post,
    handle_retract_post,
)
from tl_core.services.feed_queries import Completion, FeedPage
from tl_core.services.link_queries import LinkCounts, LinkTarget, LinkView
from tl_core.services.link_trace import TraceDirection, TraceNode
from tl_core.services.links import (
    AcceptLink,
    AddLink,
    DeclineLink,
    FlagLink,
    RepinLink,
    RetractLink,
    SuggestLink,
    VerifyLink,
)
from tl_core.services.psets import SetPsetValues
from tl_core.services.records import handle_create_record, handle_update_record
from tl_core.services.workflow import (
    TransitionWorkflow,
    WorkflowStatus,
    handle_transition_workflow,
    workflow_status,
)
from tl_core.settings import history as settings_history
from tl_core.settings import lock_setting as lock_in_force
from tl_core.settings import reset_setting as reset_in_force
from tl_core.settings import revert_setting as revert_in_force
from tl_core.settings import set_setting as set_in_force
from tl_core.settings.permission import (
    WritableLayers,
    require_layer_writer,
    require_lock_writer,
    writable_layers,
)
from tl_core.settings.types import SettingChange
from tl_core.settings.views import SettingView, get_view, list_views, view_at
from tl_core.telemetry import note_need, role_word
from tl_core.threads.contract import ParseProblem
from tl_core.threads.dispatch import DispatchFromThread, handle_dispatch_from_thread
from tl_core.threads.holds import account_holds
from tl_core.threads.messages import (
    EditThreadMessage,
    PostThreadMessage,
    RetractThreadMessage,
    handle_edit_thread_message,
    handle_post_thread_message,
    handle_retract_thread_message,
)
from tl_core.threads.planner import PreviewResult, ThreadPlanner
from tl_core.threads.queries import ThreadPage, read_thread
from tl_core.threads.visibility import readable_record
from tl_core.uow import UnitOfWork
from tl_core.util import utcnow
from tl_core.workflow.roles import workflow_roles
from tl_mod_awp import iwp_views, week_views
from tl_mod_awp import views as awp_views
from tl_mod_awp.commands import AWP_COMMANDS
from tl_mod_awp.handlers.signoff import iwp_record_hash
from tl_mod_awp.iwp_counts import IwpCountRow, iwp_counts
from tl_mod_awp.kpis import KpiTile, kpi_rows
from tl_mod_awp.look_ahead_view import LookAheadView
from tl_mod_awp.look_ahead_view import look_ahead_view as awp_look_ahead_view
from tl_mod_awp.progress import engine as awp_progress_engine
from tl_mod_awp.progress.rollup import progress_rollup
from tl_mod_awp.readiness.views import visible_readiness
from tl_mod_correspondence import evidence as correspondence_evidence
from tl_mod_correspondence import reports_commercial, reports_technical
from tl_mod_correspondence import views as correspondence_views
from tl_mod_correspondence import views_domain as correspondence_domain_views
from tl_mod_correspondence.commands import API_COMMANDS as CORRESPONDENCE_COMMANDS
from tl_mod_cost import views as cost_views
from tl_mod_documents import reports as document_reports
from tl_mod_documents import views as document_views
from tl_mod_documents.commands import API_COMMANDS as DOCUMENT_COMMANDS
from tl_mod_documents.derivation import views as derivation_views
from tl_mod_documents.derivation.derived import (
    CancelJob,
    OpenDerivedDocument,
    StartExtraction,
    ValidateDerived,
    VoidDerivedDocument,
    handle_cancel_job,
    handle_open_derived_document,
    handle_start_extraction,
    handle_validate_derived,
    handle_void_derived_document,
)
from tl_mod_documents.derivation.diff import DerivedDiff
from tl_mod_documents.derivation.publish import (
    CompensatePublication,
    CompensationPlan,
    PublishDerivedDocuments,
    PublishDerivedTags,
    PublishPlan,
    handle_compensate_publication,
    handle_publish_derived_documents,
    handle_publish_derived_tags,
)
from tl_mod_documents.derivation.validation import ValidationReport
from tl_mod_documents.handlers.transmittals import (
    CreateTransmittal,
    IssueTransmittal,
    handle_create_transmittal,
    handle_issue_transmittal,
)
from tl_mod_documents.resolver import RepinDocumentLink, handle_repin_document_link
from tl_mod_engineering import codelists as engineering_codelists
from tl_mod_engineering import registry as engineering_registry
from tl_mod_engineering.commands import API_COMMANDS as ENGINEERING_COMMANDS
from tl_mod_engineering.names import COMPANY as ENGINEERING_COMPANY
from tl_mod_engineering.views import TagView, tag_view, tag_views
from tl_mod_forms import MODULE as FORMS_MODULE
from tl_mod_forms import intake_read as forms_intake_read
from tl_mod_forms import intake_views as forms_intake_views
from tl_mod_forms import read as forms_read
from tl_mod_forms import routes as forms_routes
from tl_mod_forms import views as forms_views
from tl_mod_forms.module import FORMS_COMMANDS
from tl_mod_forms.names import VIEW as FORMS_VIEW
from tl_mod_materials import views as materials_views
from tl_mod_materials import views_detail as materials_detail
from tl_mod_materials.commands import MATERIALS_COMMANDS
from tl_mod_permits import MODULE as PERMIT_MODULE
from tl_mod_permits import iso_views as permit_iso_views
from tl_mod_permits import routes as permit_routes
from tl_mod_permits import views as permit_views
from tl_mod_permits.module import COMMANDS as PERMIT_COMMANDS
from tl_mod_quality import MODULE as QUALITY_MODULE
from tl_mod_quality import insp_views
from tl_mod_quality import views as punch_views
from tl_mod_quality.module import QUALITY_COMMANDS
from tl_mod_requisitions import views as requisition_views
from tl_mod_requisitions.api import RequisitionRow
from tl_mod_scaffold import MODULE as SCAFFOLD_MODULE
from tl_mod_scaffold import views as scaffold_views
from tl_mod_schedule import views as schedule_views
from tl_mod_schedule.compare import Comparison
from tl_mod_schedule.handlers.activity import LinkActivity, handle_link_activity
from tl_mod_schedule.handlers.publish import (
    PublishScheduleSnapshot,
    handle_publish_schedule_snapshot,
)
from tl_mod_schedule.lookahead import LookAhead
from tl_mod_schedule.resolver import ActivityLink, OrphanedLink, Resolution
from tl_mod_schemareg import analysis as schemareg_analysis
from tl_mod_schemareg import views as schemareg_views
from tl_mod_schemareg.commands import API_COMMANDS as SCHEMAREG_COMMANDS
from tl_mod_schemareg.impact_types import ImpactReport, redact_names
from tl_schema.forms import ConformanceReport, FormMetadata

from tl_tui.client import RelationInfo
from tl_tui.live import ChangeFeed, EmbeddedFeed, OwnWrites
from tl_tui.sign_in import SignedIn

#: The actor of settings changes when none is given (the dev person; the header shows the same).
DEFAULT_ACTOR = "user:dev"
#: The ``source`` recorded on settings this client changes.
SOURCE = "tui"

# A callable that opens a unit of work: `factory(readonly)` returns a context manager yielding it.
UowFactory = Callable[[bool], AbstractContextManager[UnitOfWork]]


def target_uow_factory(target: str | Path) -> UowFactory:
    """A factory over the ledger ``target`` (a SQLite file or a Postgres URL), one engine per unit
    of work."""
    from tl_adapters.db import as_target, open_uow

    where = as_target(target)

    def factory(readonly: bool) -> AbstractContextManager[UnitOfWork]:
        return open_uow(where, readonly=readonly)

    return factory


class _ViewingFactory:
    """A unit-of-work factory whose every unit reads as one person (ADR-0016).

    The viewer is read from the account projection each time a unit is opened, so a role taken
    away or a clearance withdrawn applies to the next call. An actor with no active account (a
    dev actor in a test) reads as the lowest clearance. Attributes of the wrapped factory (its
    ledger, bus, ``close``) are passed through.
    """

    def __init__(self, inner: UowFactory, actor: str) -> None:
        self._inner = inner
        self._actor = actor

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)

    def __call__(self, readonly: bool = False) -> AbstractContextManager[UnitOfWork]:
        return self._scope(readonly)

    @contextmanager
    def _scope(self, readonly: bool) -> Generator[UnitOfWork]:
        with self._inner(readonly) as uow:
            viewer = confidentiality.viewer_for_actor(uow.conn(), self._actor)
            with confidentiality.use_viewer(viewer):
                yield uow


class EmbeddedAuthenticator:
    """Sign-in on the ledger: checks a username and password against its accounts.

    The `Authenticator` of the embedded TUI. A failure raises the `tl_core.auth.errors` class
    (`InvalidCredentialsError`, `AccountLockedError`, `AccountDisabledError`...); lockout and the
    audit trail work as for the API. No session is created: the TUI process is the session.
    """

    def __init__(self, uow_factory: UowFactory) -> None:
        self._uow = uow_factory

    @classmethod
    def for_target(cls, target: str | Path) -> EmbeddedAuthenticator:
        """An authenticator over the ledger ``target`` (a SQLite file or a Postgres URL)."""
        return cls(target_uow_factory(target))

    @classmethod
    def for_sqlite(cls, path: str | Path) -> EmbeddedAuthenticator:
        """The same as :meth:`for_target` (the name from before Postgres support)."""
        return cls.for_target(path)

    def __call__(self, username: str, password: str) -> SignedIn:
        provider = PasswordIdentityProvider(lambda readonly=False: self._uow(readonly))
        principal = provider.authenticate_password(username, password)
        with self._uow(True) as uow:
            found = account_queries.find_account(uow.conn(), account_id=principal.account_id)
        return SignedIn(
            actor=principal.actor,
            username=principal.actor.partition(":")[2],
            roles=tuple(principal.roles),
            display_name="" if found is None else found.display_name,
        )

    def demo_hint(self) -> str | None:
        """A line for the sign-in screen while the demo account can be used, else None."""
        if not demo_allowed(current_env()):
            return None
        with self._uow(True) as uow:
            usable = account_queries.demo_account_enabled(uow.conn())
        return f"dev setup: sign in as {DEMO_USERNAME} / {DEMO_USERNAME}" if usable else None


def _hash_file(path: Path) -> tuple[str, int]:
    """SHA-256 hex digest and byte count of the file at ``path``, read in blocks."""
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        while block := handle.read(1024 * 1024):
            digest.update(block)
            size += len(block)
    return digest.hexdigest(), size


def _copy(source: BinaryIO, out: BinaryIO) -> None:
    """Copy a stream in blocks (a file can be larger than memory)."""
    while block := source.read(1024 * 1024):
        out.write(block)


def _principal_for(conn: Connection, actor: str) -> Principal:
    """The principal of the embedded client's actor (P2-MOD2 D30): one that gives back the same
    holder, so the route's checks and the embedded client's agree on who asks. Only a person's or
    a sim's holder is built; any other kind is refused."""
    holder = holder_for_actor(conn, actor)
    if holder.kind not in ("person", "sim"):
        raise ForbiddenError("the embedded client acts for a person")
    return Principal(
        actor=holder.actor,
        account_id=holder.account_id or "",
        kind=holder.kind,
        roles=cast(list[Role], list(holder.account_roles)),
        via="dev_token",
    )


class EmbeddedClient:
    """`ClientInterface` over in-process services. Errors from the services propagate unchanged.

    ``own_writes`` remembers the events of every command this client ran, so a screen can tell its
    user's own saves from other writers' changes in the live feed.
    """

    def __init__(
        self,
        uow_factory: UowFactory,
        *,
        object_store: ObjectStore | None = None,
        actor: str = DEFAULT_ACTOR,
        prime_types: bool = True,
        files: FileService | None = None,
        referrers_key: bytes | None = None,
    ) -> None:
        if actor.startswith("agent:"):
            raise ValueError(
                f"{AGENT_MUST_PROPOSE}: an agent cannot use the embedded client to change records"
            )
        self._uow: UowFactory = _ViewingFactory(uow_factory, actor)
        self._objects = object_store
        self._files = files
        self._file_scopes: dict[str, str] = {}  # file id -> scope, from ``list_record_files``
        self.actor = actor  # recorded on the writes that take no command (settings, bodies)
        self._referrers_key = referrers_key  # the cursor key of ``referrers``; none: unavailable
        self.own_writes = OwnWrites()
        # the registered extension types of this ledger join the effective schema (brief 31)
        # prime_types: read the settings keys of the registered types now (the ledger must exist)
        attach_extension_types(lambda readonly=False: uow_factory(readonly), prime=prime_types)

    @classmethod
    def for_target(
        cls,
        target: str | Path,
        *,
        object_store: ObjectStore | None = None,
        actor: str = DEFAULT_ACTOR,
    ) -> EmbeddedClient:
        """A client on the ledger ``target`` (a SQLite file or a ``postgresql://`` URL).

        It keeps one engine and one in-process bus for its life (``tl_adapters.backend``). Record
        bodies of extension types need an object store: the one given, else the one the
        environment names (``TL_OBJECT_STORE``...), else none (body calls then say so).
        ``BackendUnavailableError`` says a Postgres server cannot be reached.
        """
        from tl_adapters.backend import ledger_exists, open_backend
        from tl_adapters.db import as_target
        from tl_adapters.objectstore import make_object_store

        where = as_target(target)
        store = object_store
        if store is None:
            try:
                store = make_object_store()
            except ValueError:
                store = None
        exists = ledger_exists(where)
        backend = open_backend(where)
        try:
            return cls(backend, object_store=store, actor=actor, prime_types=exists)
        except BaseException:
            backend.close()
            raise

    @classmethod
    def for_sqlite(
        cls,
        path: str | Path,
        *,
        object_store: ObjectStore | None = None,
        actor: str = DEFAULT_ACTOR,
    ) -> EmbeddedClient:
        """The same as :meth:`for_target` (the name from before Postgres support)."""
        return cls.for_target(path, object_store=object_store, actor=actor)

    def change_feed(self, scope: str | None = None) -> ChangeFeed | None:
        """The live feed for this ledger, or ``None`` when the factory has no ledger and bus."""
        ledger = getattr(self._uow, "ledger", None)
        bus = getattr(self._uow, "bus", None)
        if ledger is None or bus is None:
            return None
        return EmbeddedFeed(ledger, bus, scope=scope)

    def close(self) -> None:
        """Release the engine when the factory owns one (``for_target``)."""
        close = getattr(self._uow, "close", None)
        if callable(close):
            close()

    def list_records(
        self,
        scope: str,
        *,
        record_type: str | None = None,
        status: str | None = None,
        include_voided: bool = False,
        limit: int = 500,
        offset: int = 0,
        order_by: list[tuple[str, Literal["asc", "desc"]]] | None = None,
    ) -> list[dict[str, Any]]:
        now = shown_state.utcnow()
        with self._uow(True) as uow:
            rows = queries.list_records(
                uow,
                scope,
                status=status,
                include_voided=include_voided,
                record_type=record_type,
                limit=limit,
                offset=offset,
                order_by=order_by,
            )
            shown_state.apply_to_envelopes(uow.conn(), rows, now)
            return rows

    def query_records(
        self,
        scope: str,
        q: str,
        *,
        limit: int = 500,
        offset: int = 0,
        order_by: list[tuple[str, Literal["asc", "desc"]]] | None = None,
    ) -> list[dict[str, Any]]:
        spec = QuerySpec(
            scope=scope,
            where=parse(q),  # a syntax error is raised before a transaction is opened
            order_by=list(order_by or []),
            limit=limit,
            offset=offset,
        )
        now = shown_state.utcnow()
        with self._uow(True) as uow:
            rows = run_query(uow, spec)
            shown_state.apply_to_envelopes(uow.conn(), rows, now)
            return rows

    def count_records(self, scope: str, q: str) -> int:
        spec = QuerySpec(scope=scope, where=parse(q))
        with self._uow(True) as uow:
            return count_query(uow, spec)

    def get_record(self, scope: str, key: str) -> dict[str, Any] | None:
        now = shown_state.utcnow()
        with self._uow(True) as uow:
            row = queries.get_record(uow, scope, key)
            if row is not None:
                shown_state.apply_to_envelopes(uow.conn(), [row], now)
            return row

    def get_record_by_id(self, record_id: str) -> dict[str, Any] | None:
        now = shown_state.utcnow()
        with self._uow(True) as uow:
            row = queries.get_record_by_id(uow, record_id)
            if row is not None:
                shown_state.apply_to_envelopes(uow.conn(), [row], now)
            return row

    def locations(
        self,
        record_id: str,
        *,
        kinds: Sequence[Literal["model", "drawing"]] | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> LocationsBody:
        with self._uow(True) as uow:
            principal = _principal_for(uow.conn(), self.actor)
            return read_locations(uow, principal, record_id, tuple(kinds or ()), limit, cursor)

    def referrers(self, project: str, fragment: str, cursor: str | None = None) -> ReferrersBody:
        with self._uow(True) as uow:
            principal = _principal_for(uow.conn(), self.actor)
            return read_referrers(uow, principal, project, fragment, cursor, self._referrers_key)

    def history(self, record_id: str) -> list[Event]:
        with self._uow(True) as uow:
            return redact_for_viewer(uow.conn(), queries.record_history(uow, record_id))

    def activity(
        self,
        record_id: str,
        *,
        revisions_only: bool = False,
        related: bool = True,
        before_seq: int | None = None,
        limit: int = 120,
    ) -> ActivityPage:
        with self._uow(True) as uow:
            return record_activity(
                uow,
                record_id,
                revisions_only=revisions_only,
                related=related,
                before_seq=before_seq,
                limit=limit,
            )

    def create_record(self, cmd: CreateRecord) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(handle_create_record(uow, cmd))

    def update_record(self, cmd: UpdateRecord) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(handle_update_record(uow, cmd))

    def set_pset_values(self, cmd: SetPsetValues) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(psets.handle_set_pset_values(uow, cmd))

    def edit_record(self, cmd: EditRecord) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(handle_edit_record(uow, cmd))

    def form_metadata(
        self, scope: str, record_type: str, record_id: str | None = None
    ) -> FormMetadata:
        with self._uow(True) as uow:
            if record_id is not None and queries.get_record_by_id(uow, record_id) is None:
                record_id = None  # hidden reads as missing (ADR-0016)
            return psets.form_metadata(uow, scope, record_type, record_id)

    def conformance(self, record_id: str) -> ConformanceReport:
        with self._uow(True) as uow:
            return psets.conformance(uow, record_id)

    # --- what a record offers, and its files (P1-UX2) -------------------------------------------

    def _gate_holds(self, uow: UnitOfWork) -> Holds:
        """Whether this client's person holds a level, as the command gates decide it: ``user``
        needs nothing (the gates check no account for it), the others the account's roles."""

        def holds(level: Level) -> bool:
            gate = {"admin": self._admin_gate, "controller": self._controller_gate}.get(level)
            if gate is None:
                return True
            try:
                gate(uow)
            except ForbiddenError:
                return False
            return True

        return holds

    def allowed_actions(self, record_id: str) -> RecordActions:
        with self._uow(True) as uow:
            return allowed_actions(
                uow,
                record_id,
                actor=self.actor,
                holds=self._gate_holds(uow),
                holder=holder_for_actor(uow.conn(), self.actor),
            )

    def _offers_for(self, uow: UnitOfWork, record_id: str) -> list[ActionOffer]:
        """The offers of a record the detail read just found, in the same unit of work."""
        return allowed_actions(
            uow,
            record_id,
            actor=self.actor,
            holds=self._gate_holds(uow),
            holder=holder_for_actor(uow.conn(), self.actor),
        ).actions

    def addable_properties(self, record_id: str) -> AddableProperties:
        with self._uow(True) as uow:
            return addable_properties(
                uow,
                record_id,
                actor=self.actor,
                holds=self._gate_holds(uow),
                holder=holder_for_actor(uow.conn(), self.actor),
            )

    def list_record_files(self, record_id: str) -> list[FileInfo]:
        with self._uow(True) as uow:
            record = queries.get_record_by_id(uow, record_id)  # a hidden record reads as missing
            if record is None:
                return []
            found = list_files(uow, str(record["scope"]), record_id, current_only=True)
        self._file_scopes.update({info.file_id: info.scope for info in found})
        return found

    def _file_service(self) -> FileService:
        """The file service reads go through: the one given, else the one this process set for
        derivation, else one on this client's object store. Never a store of our own making."""
        if self._files is not None:
            return self._files
        from tl_adapters.objectstore import object_secret
        from tl_mod_documents.derivation import store as derivation_store

        configured = derivation_store.configured()
        if configured is not None:
            return configured
        if self._objects is not None:
            try:
                return FileService(self._objects, secret=object_secret())
            except ValueError:
                pass
        raise BodyStoreUnavailableError("no file storage is configured, so files cannot be read")

    def fetch_file(self, file_id: str, dest_dir: Path) -> Path:
        service = self._file_service()
        missing = UnknownFileError(f"no file {file_id!r}")
        scope = self._file_scopes.get(file_id)
        if scope is None:
            raise missing
        with self._uow(True) as uow:
            try:
                opened = service.open_file(uow, scope, file_id, actor=self.actor)
            except UnknownFileError:
                raise missing from None  # a hidden file reads as one that does not exist
        try:
            return save_download(dest_dir, opened.info, lambda out: _copy(opened.data, out))
        finally:
            opened.data.close()

    def attach_record_file(
        self,
        record_id: str,
        path: Path,
        *,
        slot: str | None = None,
        content_type: str | None = None,
    ) -> FileResult:
        """The upload flow of ``/uploads`` run in process: register, then complete with the bytes
        unless the store already holds them. The access words are the service's own checks."""
        service = self._file_service()
        digest, size = _hash_file(path)  # an unreadable path raises before any write
        media = content_type or mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        with self._uow(True) as uow:
            record = queries.get_record_by_id(uow, record_id)  # a hidden record reads as missing
        if record is None:
            raise RecordNotFoundError(f"no record {record_id!r}")
        scope = str(record["scope"])  # from the record, never from the caller
        with self._uow(False) as uow:
            ticket = service.register_upload(
                uow,
                RegisterUpload(
                    actor=self.actor,
                    source="tui",
                    scope=scope,
                    record_id=record_id,
                    slot=slot,
                    filename=path.name,
                    content_type=media,
                    size=size,
                    sha256=digest,
                ),
            )
        done = CompleteUpload(
            actor=self.actor, source="tui", scope=scope, upload_id=ticket.upload_id
        )
        with self._uow(False) as uow:
            if ticket.exists:
                result = service.complete_upload(uow, done)
            else:
                with path.open("rb") as handle:
                    result = service.complete_upload(uow, done, handle)
        self.own_writes.note(
            CommandResult(stream_id=result.file_id, key=None, version=1, events=result.events)
        )
        return result

    # --- extension record types ---------------------------------------------------------------

    def _store(self) -> ObjectStore:
        if self._objects is None:
            raise BodyStoreUnavailableError("no object store is configured for record bodies")
        return self._objects

    @contextmanager
    def _store_errors(self) -> Iterator[None]:
        """An operating-system failure of the store (no space, no permission, a missing root).

        Shown as ``BodyStoreUnavailableError``: the message names no path, which the OS error
        would, and the TUI shows ``ServiceError`` instead of stopping.
        """
        try:
            yield
        except OSError as exc:
            raise BodyStoreUnavailableError("the object store is unavailable") from exc

    def _factory(self, readonly: bool = False) -> AbstractContextManager[UnitOfWork]:
        return self._uow(readonly)

    def record_types(self) -> list[RecordTypeRow]:
        return record_type_rows()

    def list_types(self, status: TypeStatus | None = None) -> list[TypeSummary]:
        with self._uow(True) as uow:
            return [summarise(v) for v in extype_registry.list_types(uow.conn(), status=status)]

    def get_type(self, type_ref: str) -> TypeDetail:
        with self._uow(True) as uow:
            return type_detail(uow, type_ref)

    def create_instance(
        self,
        type_name: str,
        *,
        scope: str,
        title: str,
        key: str | None = None,
        description: str | None = None,
        psets: dict[str, Any] | None = None,
        body: dict[str, Any] | None = None,
        numbering: dict[str, str] | None = None,
    ) -> CommandResult:
        cmd = CreateRecord(
            actor=self.actor,
            source="tui",
            scope=scope,
            record_type=type_name,
            title=title,
            key=key,
            description=description,
            psets=psets or {},
            numbering=numbering or {},
        )
        if body is None:
            with self._uow(False) as uow:
                return self.own_writes.note(handle_create_record(uow, cmd))
        store = self._store()
        with self._store_errors(), self._uow(False) as uow:
            return self.own_writes.note(
                extype_bodies.create_extension_record(uow, store, cmd, body)
            )

    def get_record_body(self, record_id: str) -> BodyView:
        store = self._store()
        with self._uow(True) as uow:
            pointer = extype_bodies.body_pointer(uow.conn(), record_id)
        if pointer is None:
            raise BodyNotFoundError(f"record {record_id!r} has no stored body")
        with self._store_errors():
            stored = extype_bodies.read_body(self._factory, store, stream_id=record_id)
        return BodyView(record_id=record_id, pointer=pointer, body=stored)

    def put_record_body(
        self,
        record_id: str,
        *,
        scope: str,
        body: dict[str, Any],
        expected_version: int | None = None,
    ) -> BodyStoredOut:
        store = self._store()
        with self._store_errors(), self._uow(False) as uow:
            return extype_bodies.store_record_body(
                uow,
                store,
                record_id=record_id,
                scope=scope,
                body=body,
                actor=self.actor,
                source="tui",
                expected_version=expected_version,
            )

    # --- links ----------------------------------------------------------------------------------

    def links_of(self, record_id: str, *, include_retracted: bool = False) -> list[LinkView]:
        with self._uow(True) as uow:
            return link_queries.links_of(uow, record_id, include_retracted=include_retracted)

    def link_counts(self, record_ids: Sequence[str]) -> dict[str, LinkCounts]:
        with self._uow(True) as uow:
            return link_queries.link_counts(uow, record_ids)

    def expected_links(self, record_id: str) -> list[MissingLink]:
        with self._uow(True) as uow:
            return missing_expected_links(uow, record_id)

    def checks(self, record_id: str) -> list[CheckFinding]:
        with self._uow(True) as uow:
            facts = record_facts(uow.conn(), record_id)
            if facts is None:  # unknown and hidden answer alike
                return []
            holder = holder_for_actor(uow.conn(), self.actor)
            return record_checks(uow.conn(), facts, sources_for(uow.conn(), holder, facts.scope))

    def note_need(
        self, *, request_kind: str, trigger: str, record_type: str, record_id: str | None = None
    ) -> None:
        """Append one telemetry row as this client's person. Never raises (an agent actor is
        refused at construction; a bad value or a database error is dropped)."""
        if self.actor.startswith("agent:"):
            return
        try:
            with self._uow(False) as uow:
                conn = uow.conn()
                scope: str | None = None
                if record_id is not None:
                    row = conn.execute(
                        text("SELECT scope FROM cur_core_record WHERE id = :id"), {"id": record_id}
                    ).first()
                    if row is None or confidentiality.is_hidden(conn, record_id):
                        record_id = None
                    else:
                        scope = str(row.scope)
                account = account_queries.find_account(conn, username=self.actor.partition(":")[2])
                note_need(
                    conn,
                    request_kind=request_kind,
                    trigger=trigger,
                    record_type=record_type,
                    viewer_role=role_word(account.roles) if account is not None else "unknown",
                    outcome="shown",
                    scope=scope,
                    record_id=record_id,
                )
        except Exception:
            return

    def search_linkable(
        self,
        scope: str,
        query: str,
        *,
        record_type: str | None = None,
        exclude_id: str | None = None,
        limit: int = 20,
    ) -> list[LinkTarget]:
        with self._uow(True) as uow:
            return link_queries.search_linkable(
                uow, scope, query, record_type=record_type, exclude_id=exclude_id, limit=limit
            )

    def trace(
        self, record_id: str, *, depth: int = 2, direction: TraceDirection = "both"
    ) -> TraceNode:
        with self._uow(True) as uow:
            return link_trace.trace(uow, record_id, depth=depth, direction=direction)

    def detect_keys(self, scope: str, text: str, *, linked_to: str | None = None) -> list[KeyChip]:
        with self._uow(True) as uow:
            return suggest_chips(uow, scope, text, linked_to=linked_to)

    def relations(self) -> list[RelationInfo]:
        vocabulary = get_vocabulary()
        found = (vocabulary.get(code) for code in vocabulary.codes())
        return [
            RelationInfo(
                code=r.code,
                label=r.label,
                inverse_code=r.inverse_code,
                inverse_label=r.inverse_label,
            )
            for r in found
        ]

    def default_relation(self, from_type: str, to_type: str) -> str:
        return default_relation(from_type, to_type)

    def add_link(self, cmd: AddLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_add_link(uow, cmd))

    def suggest_link(self, cmd: SuggestLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_suggest_link(uow, cmd))

    def accept_link(self, cmd: AcceptLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_accept_link(uow, cmd))

    def decline_link(self, cmd: DeclineLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_decline_link(uow, cmd))

    def repin_link(self, cmd: RepinLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_repin_link(uow, cmd))

    def verify_link(self, cmd: VerifyLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_verify_link(uow, cmd))

    def flag_link(self, cmd: FlagLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_flag_link(uow, cmd))

    def retract_link(self, cmd: RetractLink) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(links.handle_retract_link(uow, cmd))

    # --- workflow -------------------------------------------------------------------------------

    def _workflow_roles(self, uow: UnitOfWork, actor: str) -> tuple[str, ...]:
        """The workflow roles of this client's own active account, derived from the ledger.

        Nothing the caller or a command says is used (ADR-0013, addendum P1-SEC1). The account is
        looked up by this client's actor and must be the same character for character and active;
        anything else (no such account, a disabled one, another actor in the command) holds no
        roles, so every ``roles`` guard fails.
        """
        if actor != self.actor:
            return ()
        found = account_queries.find_account(uow.conn(), username=actor.partition(":")[2])
        if found is None or account_queries.actor_of(found) != actor or found.status != "active":
            return ()
        return workflow_roles(found)

    def workflow_status(self, record_id: str) -> WorkflowStatus:
        with self._uow(True) as uow:
            return workflow_status(uow, record_id, roles=self._workflow_roles(uow, self.actor))

    def transition(self, cmd: TransitionWorkflow) -> CommandResult:
        with self._uow(False) as uow:
            roles = self._workflow_roles(uow, cmd.actor)
            return self.own_writes.note(handle_transition_workflow(uow, cmd, roles=roles))

    # --- feed -----------------------------------------------------------------------------------

    def feed_page(
        self,
        scope: str,
        *,
        record_id: str | None = None,
        include_linked: bool = False,
        tag: str | None = None,
        item_type: Literal["post", "card"] | None = None,
        limit: int = 50,
        before_seq: int | None = None,
    ) -> FeedPage:
        with self._uow(True) as uow:
            page = feed_queries.list_feed(
                uow,
                scope,
                record_id=record_id,
                include_linked=include_linked,
                tag=tag,
                item_type=item_type,
                limit=limit,
                before_seq=before_seq,
            )
            suggestions = feed_completion.feed_suggestions(uow, page.items)
            return dataclasses.replace(page, suggestions=suggestions)

    def feed_post(self, cmd: PostToFeed) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(handle_post(uow, cmd))

    def feed_edit(self, cmd: EditPost) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(handle_edit_post(uow, cmd))

    def feed_retract(self, cmd: RetractPost) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(handle_retract_post(uow, cmd))

    def feed_react(self, cmd: ReactToPost) -> CommandResult:
        with self._uow(False) as uow:
            return self.own_writes.note(handle_react_to_post(uow, cmd))

    def feed_complete(
        self, scope: str, sigil: Literal["#", "@"], prefix: str, *, limit: int = 8
    ) -> list[Completion]:
        with self._uow(True) as uow:
            return feed_completion.complete_tags(uow, scope, sigil, prefix, limit=limit)

    # --- record threads (P1-I7 WS-B) --------------------------------------------------------------

    def _holds(self, uow: UnitOfWork) -> Callable[[Access], bool]:
        """What the signed-in person holds, read from their account now (``account_holds``)."""
        return account_holds(uow.conn(), self.actor)

    def _signed_in_only(self, actor: str) -> None:
        """A thread write is made as the signed-in person, nobody else."""
        if actor != self.actor:
            raise ForbiddenError("a thread message is written as the signed-in person")

    def thread_page(
        self, record_id: str, *, limit: int = 50, before_seq: int | None = None
    ) -> ThreadPage:
        with self._uow(True) as uow:
            return read_thread(uow, record_id, actor=self.actor, limit=limit, before_seq=before_seq)

    def thread_post(self, cmd: PostThreadMessage) -> CommandResult:
        self._signed_in_only(cmd.actor)
        with self._uow(False) as uow:
            return self.own_writes.note(handle_post_thread_message(uow, cmd))

    def thread_edit(self, cmd: EditThreadMessage) -> CommandResult:
        self._signed_in_only(cmd.actor)
        with self._uow(False) as uow:
            return self.own_writes.note(handle_edit_thread_message(uow, cmd))

    def thread_retract(self, cmd: RetractThreadMessage) -> CommandResult:
        self._signed_in_only(cmd.actor)
        with self._uow(False) as uow:
            return self.own_writes.note(handle_retract_thread_message(uow, cmd))

    def thread_preview(self, record_id: str, text: str) -> PreviewResult:
        planner = ThreadPlanner(factory=lambda readonly=False: self._uow(readonly))
        with self._uow(True) as uow:
            found = planner.preview(
                uow,
                record_id=record_id,
                text=text,
                actor=self.actor,
                holds=self._holds(uow),
                runner=thread_runner(),
            )
        if isinstance(found, ParseProblem):
            return PreviewResult(problem=found)
        return PreviewResult(preview=found)

    def thread_dispatch(self, cmd: DispatchFromThread) -> CommandResult:
        if cmd.actor != self.actor:  # the person this client was signed in as, nobody else
            raise ForbiddenError("a dispatch is made as the signed-in person")
        with self._uow(False) as uow:
            record = readable_record(uow, cmd.record_id, actor=self.actor)
            command = cmd.model_copy(update={"scope": record.scope, "source": SOURCE})
            return self.own_writes.note(
                handle_dispatch_from_thread(
                    uow, command, holds=self._holds(uow), runner=thread_runner()
                )
            )

    # --- engineering tags (P1-I1) -------------------------------------------------------------

    def list_tags(
        self,
        project: str,
        *,
        class_code: str | None = None,
        status: str | None = None,
        number_status: str | None = None,
        include_ended: bool = False,
        limit: int = 1000,
    ) -> list[TagView]:
        with self._uow(True) as uow:
            return tag_views(
                uow.conn(),
                f"project:{project}",
                class_code=class_code,
                status=status,
                number_status=number_status,
                include_ended=include_ended,
                limit=limit,
            )

    def get_tag(self, project: str, number: str) -> TagView:
        with self._uow(True) as uow:
            return tag_view(uow, f"project:{project}", number)

    def list_code_lists(self, scope: str) -> dict[str, dict[str, str]]:
        with self._uow(True) as uow:
            conn = uow.conn()
            lists = engineering_registry.find_standards(
                conn, scope=ENGINEERING_COMPANY, kind="code_list", active_only=True
            )
            return {
                row.code: {
                    value.code: value.label
                    for value in engineering_codelists.values(conn, scope, row.code)
                }
                for row in lists
            }

    # --- documents (P1-I2) --------------------------------------------------------------------

    def list_documents(
        self,
        project: str,
        *,
        doc_type: str | None = None,
        discipline: str | None = None,
        state: str | None = None,
        include_void: bool = False,
        limit: int = 1000,
    ) -> list[document_views.DocumentView]:
        with self._uow(True) as uow:
            return document_views.document_views(
                uow.conn(),
                f"project:{project}",
                doc_type=doc_type,
                discipline=discipline,
                state=state,
                include_void=include_void,
                limit=limit,
            )

    def get_document(self, project: str, number: str) -> document_views.DocumentView:
        with self._uow(True) as uow:
            return document_views.document_view(uow.conn(), f"project:{project}", number)

    def document_diff(
        self, project: str, number: str, from_code: str, to_code: str
    ) -> document_views.RevisionDiffView:
        with self._uow(True) as uow:
            return document_views.revision_diff_view(
                uow.conn(), f"project:{project}", number, from_code, to_code
            )

    def list_stale_links(self, project: str) -> list[document_reports.StalePinLine]:
        with self._uow(True) as uow:
            return document_views.stale_links(uow.conn(), f"project:{project}")

    def list_overdue_reviews(
        self, project: str, *, on: date | None = None
    ) -> list[document_reports.OverdueLine]:
        with self._uow(True) as uow:
            return document_views.overdue_reviews(uow.conn(), f"project:{project}", on=on)

    def list_transmittals(
        self,
        project: str,
        *,
        state: str | None = None,
        direction: str | None = None,
        limit: int = 500,
    ) -> list[document_views.TransmittalView]:
        with self._uow(True) as uow:
            return document_views.transmittal_views(
                uow.conn(), f"project:{project}", state=state, direction=direction, limit=limit
            )

    def get_transmittal(self, project: str, number: str) -> document_views.TransmittalView:
        with self._uow(True) as uow:
            return document_views.transmittal_view(uow.conn(), f"project:{project}", number)

    def repin_document_link(self, cmd: RepinDocumentLink) -> CommandResult:
        with self._uow(False) as uow:
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_repin_document_link(uow, cmd))

    def create_transmittal(self, cmd: CreateTransmittal) -> CommandResult:
        with self._uow(False) as uow:
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_create_transmittal(uow, cmd))

    def issue_transmittal(self, cmd: IssueTransmittal) -> CommandResult:
        with self._uow(False) as uow:
            if cmd.actor != self.actor:  # the gate checked this client's actor, so must the command
                raise ForbiddenError("the command names an actor other than the signed-in person")
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_issue_transmittal(uow, cmd))

    # --- correspondence (P1-I5) ---------------------------------------------------------------
    #
    # Reads go through ``tl_mod_correspondence.views`` under the signed-in person's viewer (the
    # ``_ViewingFactory`` sets it for every unit of work, ADR-0016). Commands run by name from the
    # module's command table; the access word of each is checked here as the API checks it.

    def list_correspondence(
        self,
        project: str,
        *,
        state: str | None = None,
        direction: str | None = None,
        domain: str | None = None,
        subtype: str | None = None,
        awaiting_response: bool = False,
        include_void: bool = False,
        sources: bool = True,
        limit: int = 500,
        offset: int = 0,
    ) -> list[correspondence_views.RegisterLineView]:
        with self._uow(True) as uow:
            return correspondence_views.register(
                uow.conn(),
                f"project:{project}",
                state=state,
                direction=direction,
                domain=domain,
                subtype=subtype,
                awaiting_response=awaiting_response,
                include_void=include_void,
                include_sources=sources,
                limit=limit,
                offset=offset,
            )

    def get_correspondence(self, project: str, number: str) -> correspondence_views.ItemView:
        with self._uow(True) as uow:
            return correspondence_views.item_view(uow.conn(), f"project:{project}", number)

    def get_correspondence_suggestion(
        self, project: str, number: str
    ) -> correspondence_views.SuggestionView:
        with self._uow(True) as uow:
            return correspondence_views.suggestion_for_item(
                uow.conn(), f"project:{project}", number
            )

    def suggest_domain(
        self, project: str, subject: str, body: str | None = None
    ) -> correspondence_views.SuggestionView:
        return correspondence_views.suggestion_for_text(f"project:{project}", subject, body)

    def list_threads(
        self, project: str, *, state: str | None = None
    ) -> list[correspondence_views.ThreadView]:
        with self._uow(True) as uow:
            return correspondence_views.thread_views(uow.conn(), f"project:{project}", state=state)

    def get_thread(self, project: str, number: str) -> correspondence_views.ThreadView:
        with self._uow(True) as uow:
            return correspondence_views.thread_view(uow.conn(), f"project:{project}", number)

    def list_clocks(
        self,
        project: str,
        *,
        open_only: bool = True,
        overdue_only: bool = False,
        due_to: date | None = None,
    ) -> list[correspondence_views.ClockView]:
        with self._uow(True) as uow:
            return correspondence_views.clock_views(
                uow.conn(),
                f"project:{project}",
                open_only=open_only,
                overdue_only=overdue_only,
                due_to=due_to.isoformat() if due_to else None,
            )

    def get_clock(self, project: str, clock_id: str) -> correspondence_views.ClockView:
        with self._uow(True) as uow:
            return correspondence_views.clock_view_by_id(uow.conn(), f"project:{project}", clock_id)

    def list_parties(
        self, project: str, *, include_inactive: bool = False
    ) -> list[correspondence_views.PartyView]:
        with self._uow(True) as uow:
            return correspondence_views.party_views(
                uow.conn(), f"project:{project}", include_inactive=include_inactive
            )

    def get_party(self, project: str, code: str) -> correspondence_views.PartyView:
        with self._uow(True) as uow:
            return correspondence_views.party_view(uow.conn(), f"project:{project}", code)

    def list_clauses(
        self, project: str, *, include_inactive: bool = False
    ) -> list[correspondence_views.ClauseView]:
        with self._uow(True) as uow:
            return correspondence_views.clause_views(
                uow.conn(), f"project:{project}", include_inactive=include_inactive
            )

    def list_correspondence_domains(self, project: str) -> list[correspondence_views.DomainView]:
        return correspondence_views.domain_views(f"project:{project}")

    def list_rfis(
        self,
        project: str,
        *,
        subtype: str | None = None,
        state: str | None = None,
        discipline: str | None = None,
        only_open: bool = False,
        only_overdue: bool = False,
        only_impact: bool = False,
        limit: int = 500,
    ) -> reports_technical.RfiLog:
        with self._uow(True) as uow:
            return reports_technical.rfi_log(
                uow.conn(),
                f"project:{project}",
                subtype=subtype,
                state=state,
                discipline=discipline,
                only_open=only_open,
                only_overdue=only_overdue,
                only_impact=only_impact,
                limit=limit,
            )

    def get_rfi(self, project: str, number: str) -> correspondence_domain_views.TechnicalView:
        with self._uow(True) as uow:
            return correspondence_domain_views.technical_view(
                uow.conn(), f"project:{project}", number
            )

    def list_commercial(
        self,
        project: str,
        *,
        subtype: str | None = None,
        state: str | None = None,
        only_open: bool = False,
        time_bars_only: bool = False,
        limit: int = 500,
    ) -> reports_commercial.CommercialRegister:
        with self._uow(True) as uow:
            return reports_commercial.commercial_register(
                uow.conn(),
                f"project:{project}",
                subtype=subtype,
                state=state,
                only_open=only_open,
                time_bars_only=time_bars_only,
                limit=limit,
            )

    def get_commercial(
        self, project: str, number: str
    ) -> correspondence_domain_views.CommercialView:
        with self._uow(True) as uow:
            return correspondence_domain_views.commercial_view(
                uow.conn(), f"project:{project}", number
            )

    def get_evidence_trail(
        self,
        project: str,
        number: str,
        *,
        as_of: date | None = None,
        depth: int = 2,
        max_nodes: int = 100,
    ) -> correspondence_evidence.EvidenceTrail:
        with self._uow(True) as uow:
            return correspondence_evidence.evidence_trail(
                uow.conn(),
                f"project:{project}",
                number,
                as_of.isoformat() if as_of else None,
                depth=depth,
                max_nodes=max_nodes,
            )

    def correspondence_command(self, name: str, cmd: Command) -> CommandResult:
        spec = next((c for c in CORRESPONDENCE_COMMANDS if c.model.__name__ == name), None)
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not a correspondence command")
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(spec.handler(uow, cmd))

    def document_command(self, name: str, cmd: Command) -> CommandResult:
        return self._module_command(name, cmd, DOCUMENT_COMMANDS, "documents")

    def engineering_command(self, name: str, cmd: Command) -> CommandResult:
        return self._module_command(name, cmd, ENGINEERING_COMMANDS, "engineering")

    def _module_command(
        self, name: str, cmd: Command, table: Sequence[Any], module: str
    ) -> CommandResult:
        """Run a command of a module's own table with the access word that row names: the same
        gates as ``correspondence_command``, the actor checked, the result noted in own_writes."""
        spec = next((c for c in table if c.model.__name__ == name), None)
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not a {module} command")
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(spec.handler(uow, cmd))

    # --- derivation (P1-I3) -------------------------------------------------------------------
    #
    # Rows, reports and the publication read and write files, so a process that embeds this client
    # must have said which file service to use (``tl_mod_documents.derivation.store.configure``);
    # without one those calls raise ``DerivationNotConfiguredError``.

    def list_derived_documents(
        self,
        project: str,
        *,
        state: str | None = None,
        document: str | None = None,
        schema: str | None = None,
        include_void: bool = False,
        limit: int = 200,
    ) -> list[derivation_views.DerivedSummary]:
        with self._uow(True) as uow:
            return derivation_views.derived_summaries(
                uow.conn(),
                f"project:{project}",
                state=state,
                document=document,
                schema_code=schema,
                include_void=include_void,
                limit=limit,
            )

    def get_derived_document(self, project: str, ref: str) -> derivation_views.DerivedView:
        with self._uow(True) as uow:
            return derivation_views.derived_view(uow.conn(), f"project:{project}", ref)

    def list_processing_jobs(
        self,
        project: str,
        *,
        state: str | None = None,
        derived: str | None = None,
        limit: int = 200,
    ) -> list[derivation_views.JobView]:
        with self._uow(True) as uow:
            return derivation_views.job_views(
                uow.conn(), f"project:{project}", state=state, derived=derived, limit=limit
            )

    def get_processing_job(self, project: str, job_id: str) -> derivation_views.JobView:
        with self._uow(True) as uow:
            return derivation_views.job_view(uow.conn(), f"project:{project}", job_id)

    def get_derived_rows(
        self,
        project: str,
        ref: str,
        *,
        content_rev: int | None = None,
        offset: int = 0,
        limit: int = 100,
    ) -> derivation_views.RowsPage:
        with self._uow(True) as uow:
            return derivation_views.derived_rows(
                uow, f"project:{project}", ref, content_rev=content_rev, offset=offset, limit=limit
            )

    def get_derived_report(
        self, project: str, ref: str, *, content_rev: int | None = None
    ) -> ValidationReport:
        with self._uow(True) as uow:
            return derivation_views.derived_report(
                uow, f"project:{project}", ref, content_rev=content_rev
            )

    def get_derived_diff(
        self,
        project: str,
        ref: str,
        *,
        against: str = "previous_pass",
        content_rev: int | None = None,
    ) -> DerivedDiff:
        with self._uow(True) as uow:
            return derivation_views.derived_diff(
                uow, f"project:{project}", ref, against=against, content_rev=content_rev
            )

    def get_publish_preview(
        self, project: str, ref: str, *, target: str | None = None
    ) -> PublishPlan:
        with self._uow(True) as uow:
            return derivation_views.publish_preview(uow, f"project:{project}", ref, target=target)

    def get_compensation_preview(self, project: str, ref: str) -> CompensationPlan:
        with self._uow(True) as uow:
            return derivation_views.compensation_preview(uow, f"project:{project}", ref)

    def open_derived_document(self, cmd: OpenDerivedDocument) -> CommandResult:
        with self._uow(False) as uow:
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_open_derived_document(uow, cmd))

    def start_extraction(self, cmd: StartExtraction) -> CommandResult:
        with self._uow(False) as uow:
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_start_extraction(uow, cmd))

    def validate_derived(self, cmd: ValidateDerived) -> CommandResult:
        with self._uow(False) as uow:
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_validate_derived(uow, cmd))

    def cancel_job(self, cmd: CancelJob) -> CommandResult:
        with self._uow(False) as uow:
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_cancel_job(uow, cmd))

    def void_derived_document(self, cmd: VoidDerivedDocument) -> CommandResult:
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_void_derived_document(uow, cmd))

    def publish_derived_tags(self, cmd: PublishDerivedTags) -> CommandResult:
        with self._uow(False) as uow:
            self._admin_gate(uow)
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_publish_derived_tags(uow, cmd))

    def publish_derived_documents(self, cmd: PublishDerivedDocuments) -> CommandResult:
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_publish_derived_documents(uow, cmd))

    def compensate_publication(self, cmd: CompensatePublication) -> CommandResult:
        with self._uow(False) as uow:
            self._admin_gate(uow)
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_compensate_publication(uow, cmd))

    def _own_command(self, actor: str) -> None:
        """The gate checked this client's actor, so the command must name the same one."""
        if actor != self.actor:
            raise ForbiddenError("the command names an actor other than the signed-in person")

    # --- schedules and cost (P1-I4) -----------------------------------------------------------

    def list_schedules(self, project: str) -> list[schedule_views.ScheduleView]:
        with self._uow(True) as uow:
            return schedule_views.schedule_views(uow.conn(), f"project:{project}")

    def get_schedule(
        self,
        project: str,
        code: str,
        *,
        limit: int = schedule_views.DEFAULT_SNAPSHOT_PAGE,
        offset: int = 0,
    ) -> schedule_views.ScheduleDetailView:
        with self._uow(True) as uow:
            return schedule_views.schedule_detail(
                uow.conn(), f"project:{project}", code, limit=limit, offset=offset
            )

    def get_schedule_snapshot(
        self, project: str, code: str, number: int
    ) -> schedule_views.SnapshotView:
        with self._uow(True) as uow:
            return schedule_views.snapshot_view(uow.conn(), f"project:{project}", code, number)

    def list_activities(
        self,
        project: str,
        code: str,
        *,
        snapshot: int | None = None,
        critical: bool | None = None,
        status: str | None = None,
        q: str | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> schedule_views.ActivityPage:
        with self._uow(True) as uow:
            return schedule_views.activity_page(
                uow.conn(),
                f"project:{project}",
                code,
                snapshot,
                critical=critical,
                status=status,
                search=q,
                limit=limit,
                offset=offset,
            )

    def compare_snapshots(
        self,
        project: str,
        code: str,
        *,
        new: int | None = None,
        old: int | None = None,
        limit: int = schedule_views.DEFAULT_COMPARE_LIMIT,
    ) -> Comparison:
        with self._uow(True) as uow:
            return schedule_views.comparison(
                uow.conn(), f"project:{project}", code, new, old, limit=limit
            )

    def get_look_ahead(
        self, project: str, code: str, *, snapshot: int | None = None, weeks: int = 4
    ) -> LookAhead:
        with self._uow(True) as uow:
            return schedule_views.look_ahead_view(
                uow.conn(), f"project:{project}", code, snapshot, weeks
            )

    def list_orphaned_links(self, project: str, code: str) -> list[OrphanedLink]:
        with self._uow(True) as uow:
            return schedule_views.orphans(uow.conn(), f"project:{project}", code)

    def get_schedule_activity(
        self, project: str, code: str, activity_id: str, *, snapshot: int | None = None
    ) -> schedule_views.ActivityDetail:
        with self._uow(True) as uow:
            return schedule_views.activity_detail(
                uow.conn(), f"project:{project}", code, activity_id, snapshot
            )

    def get_activity_trend(
        self, project: str, code: str, activity_id: str
    ) -> list[schedule_views.TrendPoint]:
        with self._uow(True) as uow:
            return schedule_views.float_trend(uow.conn(), f"project:{project}", code, activity_id)

    def resolve_activity(
        self, project: str, code: str, activity_id: str, *, as_of: str | None = None
    ) -> Resolution:
        with self._uow(True) as uow:
            return schedule_views.resolution(
                uow.conn(),
                f"project:{project}",
                code,
                activity_id,
                schedule_views.as_of_of(as_of),
            )

    def list_activity_links(self, project: str, record_id: str) -> list[ActivityLink]:
        with self._uow(True) as uow:
            return schedule_views.activity_links(uow.conn(), f"project:{project}", record_id)

    def link_activity(self, cmd: LinkActivity) -> CommandResult:
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_link_activity(uow, cmd))

    def publish_schedule_snapshot(self, cmd: PublishScheduleSnapshot) -> CommandResult:
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(handle_publish_schedule_snapshot(uow, cmd))

    def list_cost_snapshots(self, project: str) -> list[cost_views.CostSnapshotView]:
        with self._uow(True) as uow:
            return cost_views.cost_snapshots(uow.conn(), f"project:{project}")

    def list_cost_codes(
        self,
        project: str,
        *,
        parent: str | None = None,
        q: str | None = None,
        limit: int = 1000,
    ) -> list[cost_views.CostCodeView]:
        with self._uow(True) as uow:
            return cost_views.cost_codes(
                uow.conn(), f"project:{project}", parent=parent, search=q, limit=limit
            )

    def get_cost_code(self, project: str, code: str) -> cost_views.CostCodeDetailView:
        with self._uow(True) as uow:
            return cost_views.cost_code_detail(uow.conn(), f"project:{project}", code)

    # --- materials (P2-I3) ---------------------------------------------------------------------

    def list_materials_stock(
        self,
        project: str,
        *,
        lot: str | None = None,
        location: str | None = None,
        item: str | None = None,
        heat: str | None = None,
        subtree: bool = False,
        limit: int = 1000,
    ) -> list[materials_views.StockRowView]:
        with self._uow(True) as uow:
            return materials_views.stock(
                uow.conn(),
                f"project:{project}",
                lot=lot,
                location=location,
                item=item,
                heat=heat,
                subtree=subtree,
                limit=limit,
            )

    def get_materials_lot(self, project: str, key: str) -> materials_views.LotDetailView:
        with self._uow(True) as uow:
            return materials_views.lot_detail(uow.conn(), f"project:{project}", key)

    def list_materials_movements(
        self,
        project: str,
        *,
        lot: str | None = None,
        since: str | None = None,
        until: str | None = None,
        kind: str | None = None,
        limit: int = 1000,
    ) -> list[materials_views.MovementView]:
        with self._uow(True) as uow:
            return materials_views.movements(
                uow.conn(),
                f"project:{project}",
                lot=lot,
                since=since,
                until=until,
                kind=kind,
                limit=limit,
            )

    def list_materials_receipts(
        self,
        project: str,
        *,
        open_only: bool = False,
        missing_mtr: bool = False,
        limit: int = 1000,
    ) -> list[materials_views.ReceiptView]:
        with self._uow(True) as uow:
            return materials_views.receipts(
                uow.conn(),
                f"project:{project}",
                open_only=open_only,
                missing_mtr=missing_mtr,
                limit=limit,
            )

    def get_materials_receipt(self, project: str, number: str) -> materials_views.ReceiptDetailView:
        with self._uow(True) as uow:
            return materials_views.receipt_detail(uow.conn(), f"project:{project}", number)

    def list_materials_locations(
        self, project: str, *, limit: int = 1000
    ) -> list[materials_views.LocationView]:
        with self._uow(True) as uow:
            return materials_views.locations_tree(uow.conn(), f"project:{project}", limit=limit)

    def list_materials_po_lines(
        self, project: str, *, q: str | None = None, limit: int = 1000
    ) -> list[materials_views.PoLineView]:
        with self._uow(True) as uow:
            return materials_views.po_lines(uow.conn(), f"project:{project}", q, limit=limit)

    def list_materials_mto_lines(
        self,
        project: str,
        *,
        work_package: str | None = None,
        short_only: bool = False,
        limit: int = 1000,
    ) -> list[materials_views.MtoLineView]:
        with self._uow(True) as uow:
            return materials_views.mto_lines(
                uow.conn(),
                f"project:{project}",
                work_package=work_package,
                short_only=short_only,
                limit=limit,
            )

    def list_materials_items(
        self, *, project: str | None = None, limit: int = 1000
    ) -> list[materials_views.MaterialItemView]:
        with self._uow(True) as uow:
            return materials_views.items(
                uow.conn(), project=f"project:{project}" if project else None, limit=limit
            )

    def get_materials_mto_line(self, project: str, key: str) -> materials_detail.MtoLineDetailView:
        with self._uow(True) as uow:
            return materials_detail.mto_line_detail(uow.conn(), f"project:{project}", key)

    def list_materials_item_projects(self, code: str) -> list[materials_detail.ItemProjectView]:
        with self._uow(True) as uow:
            return materials_detail.item_projects(uow.conn(), code)

    def materials_command(self, name: str, cmd: Command) -> CommandResult:
        spec = next((c for c in MATERIALS_COMMANDS if c.model.__name__ == name), None)
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not a materials command")
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(spec.handler(uow, cmd))

    # --- quality: the punch list (P2-PUNCH-T04) ------------------------------------------------
    #
    # The same calls the routes make (``tl_api.routes.punch``), under the signed-in person's viewer
    # (``_uow`` sets it), after the same ``quality.view`` check. A missing or hidden item is one
    # ``RecordNotFoundError``, with the route's text.

    def _require_punch_view(self, uow: UnitOfWork, project: str) -> None:
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), self.actor),
            scope=f"project:{project}",
            module=QUALITY_MODULE,
            word=normalise_word(punch_routes.VIEW_WORD),
            what=punch_routes.VIEW_WORD,
        )

    def list_punch_items(
        self,
        project: str,
        *,
        state: str | None = None,
        area: str | None = None,
        system: str | None = None,
        assignee: str | None = None,
        category: str | None = None,
        from_key: str | None = None,
        overdue: bool = False,
        limit: int = 200,
    ) -> punch_views.PunchPage:
        with self._uow(True) as uow:
            self._require_punch_view(uow, project)
            return punch_views.punch_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                area=area,
                system=system,
                assignee=assignee,
                category=category,
                source_key=from_key,
                overdue=overdue,
                today=due_day(uow.conn(), f"project:{project}"),
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )

    def get_punch_item(self, project: str, key: str) -> punch_views.PunchDetail:
        with self._uow(True) as uow:
            self._require_punch_view(uow, project)
            detail = punch_views.punch_detail(
                uow.conn(), f"project:{project}", key, viewer=confidentiality.current_viewer()
            )
            if detail is None:
                raise RecordNotFoundError(punch_routes.MSG_NOT_FOUND)
            return detail

    def get_punch_counts(self, project: str) -> dict[str, int]:
        with self._uow(True) as uow:
            self._require_punch_view(uow, project)
            return punch_views.punch_counts(
                uow.conn(), f"project:{project}", viewer=confidentiality.current_viewer()
            )

    def quality_command(self, name: str, cmd: Command) -> CommandResult:
        """Run a quality command by name (a model of ``QUALITY_COMMANDS``, as the person)."""
        return self._module_command(name, cmd, QUALITY_COMMANDS, "quality")

    # --- quality: inspections and checklists (P2-INSP-T08) -----------------------------------
    #
    # The same calls the routes make (``tl_api.routes.insp``), under the signed-in person's viewer,
    # after the same ``quality.view`` check (``_require_punch_view``). A bad state or point is the
    # views' ``ValueError``, as the punch reads raise theirs.

    def list_inspections(
        self,
        project: str,
        *,
        state: str | None = None,
        point: str | None = None,
        area: str | None = None,
        inspector: str | None = None,
        subject: str | None = None,
        for_key: str | None = None,
        limit: int = 200,
    ) -> insp_views.InspectionPage:
        with self._uow(True) as uow:
            self._require_punch_view(uow, project)
            return insp_views.inspection_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                point=point,
                area=area,
                inspector=inspector,
                subject_key=subject,
                for_key=for_key,
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )

    def get_inspection(self, project: str, key: str) -> insp_views.InspectionDetail:
        with self._uow(True) as uow:
            self._require_punch_view(uow, project)
            detail = insp_views.inspection_detail(
                uow.conn(), f"project:{project}", key, viewer=confidentiality.current_viewer()
            )
            if detail is None:
                raise RecordNotFoundError(insp_routes.MSG_INSPECTION_NOT_FOUND)
            return dataclasses.replace(detail, actions=self._offers_for(uow, detail.row.id))

    def list_checklists(
        self,
        project: str,
        *,
        state: str | None = None,
        discipline: str | None = None,
        limit: int = 200,
    ) -> insp_views.ChecklistPage:
        with self._uow(True) as uow:
            self._require_punch_view(uow, project)
            return insp_views.checklist_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                discipline=discipline,
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )

    def get_checklist(self, project: str, key: str) -> insp_views.ChecklistDetail:
        with self._uow(True) as uow:
            self._require_punch_view(uow, project)
            detail = insp_views.checklist_detail(
                uow.conn(), f"project:{project}", key, viewer=confidentiality.current_viewer()
            )
            if detail is None:
                raise RecordNotFoundError(insp_routes.MSG_CHECKLIST_NOT_FOUND)
            return detail

    # --- the scaffold module: the register's reads (P2-I4B-T09b2) -------------------------------
    #
    # The same calls the routes make (``tl_api.routes.scaffold``), under the signed-in person's
    # viewer (``_uow`` sets it), after the same ``scaffold.view`` check. A missing or hidden
    # scaffold is one ``RecordNotFoundError``, with the route's text. ``today`` is the site's day.

    def _require_scaffold_view(self, uow: UnitOfWork, project: str) -> None:
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), self.actor),
            scope=f"project:{project}",
            module=SCAFFOLD_MODULE,
            word=normalise_word(scaffold_routes.VIEW_WORD),
            what=scaffold_routes.VIEW_WORD,
        )

    def list_scaffolds(
        self,
        project: str,
        *,
        state: str | None = None,
        tag: str | None = None,
        overdue: bool = False,
        limit: int = 200,
    ) -> scaffold_views.ScaffoldPage:
        with self._uow(True) as uow:
            self._require_scaffold_view(uow, project)
            return scaffold_views.scaffold_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                tag=tag,
                overdue=overdue,
                today=due_day(uow.conn(), f"project:{project}"),
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )

    def get_scaffold(self, project: str, key: str) -> scaffold_views.ScaffoldDetail:
        with self._uow(True) as uow:
            self._require_scaffold_view(uow, project)
            detail = scaffold_views.scaffold_detail(
                uow.conn(), f"project:{project}", key, viewer=confidentiality.current_viewer()
            )
            if detail is None:
                raise RecordNotFoundError(scaffold_routes.MSG_NOT_FOUND)
            return detail

    def list_scaffolds_due(
        self, project: str, *, limit: int = 200
    ) -> list[scaffold_views.ScaffoldRow]:
        with self._uow(True) as uow:
            self._require_scaffold_view(uow, project)
            return scaffold_views.due_list(
                uow.conn(),
                f"project:{project}",
                due_day(uow.conn(), f"project:{project}"),
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )

    def export_scaffolds(
        self,
        project: str,
        *,
        fmt: str = "csv",
        state: str | None = None,
        tag: str | None = None,
        overdue: bool = False,
    ) -> str:
        if fmt not in scaffold_views.EXPORT_FORMATS:
            raise ValueError(scaffold_views.MSG_FORMAT)
        with self._uow(True) as uow:
            self._require_scaffold_view(uow, project)
            page = scaffold_views.scaffold_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                tag=tag,
                overdue=overdue,
                today=due_day(uow.conn(), f"project:{project}"),
                limit=scaffold_views.MAX_LIMIT,
                viewer=confidentiality.current_viewer(),
            )
        return scaffold_views.export_rows(page.rows, fmt)

    # --- the registers of the kit modules (P2-KIT-S5) -------------------------------------------
    #
    # The calls the routes make (``tl_api.routes.registers``), with the same gates in the same
    # order, under the signed-in person's viewer (``_uow`` sets it).

    def list_register(
        self,
        project: str,
        slug: str,
        *,
        list_name: str = "all",
        filters: Mapping[str, str] | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> KitPage:
        with self._uow(True) as uow:
            return register_routes.list_rows(
                uow.conn(),
                holder_for_actor(uow.conn(), self.actor),
                f"project:{project}",
                slug,
                list_name=list_name,
                filters=list((filters or {}).items()),
                limit=limit,
                offset=offset,
                viewer=confidentiality.current_viewer(),
            )

    def get_register_record(
        self, project: str, slug: str, key: str, *, sections: bool = True
    ) -> KitDetail:
        with self._uow(True) as uow:
            return register_routes.record_detail(
                uow.conn(),
                holder_for_actor(uow.conn(), self.actor),
                f"project:{project}",
                slug,
                key,
                viewer=confidentiality.current_viewer(),
                sections=sections,
            )

    def export_register(
        self,
        project: str,
        slug: str,
        *,
        fmt: str,
        list_name: str = "all",
        filters: Mapping[str, str] | None = None,
    ) -> str:
        with self._uow(True) as uow:
            return register_routes.export_text(
                uow.conn(),
                holder_for_actor(uow.conn(), self.actor),
                f"project:{project}",
                slug,
                fmt=fmt,
                list_name=list_name,
                filters=list((filters or {}).items()),
                viewer=confidentiality.current_viewer(),
            )

    def register_options(
        self, project: str, command: str, field: str, *, query: str = ""
    ) -> list[RecordOption]:
        slug = register_routes.command_slug(command)
        with self._uow(True) as uow:
            return register_routes.record_choices(
                uow.conn(),
                holder_for_actor(uow.conn(), self.actor),
                f"project:{project}",
                slug,
                command,
                field,
                query=query,
                viewer=confidentiality.current_viewer(),
            )

    def kit_command(self, name: str, cmd: Command) -> CommandResult:
        return self._module_command(name, cmd, register_routes.kit_commands(), "kit")

    # --- permits: permits, isolations and gas tests (P2-PTW-T10) -----------------------------
    #
    # The same calls the routes make (``tl_mod_permits.routes``), under the signed-in person's
    # viewer (``_uow`` sets it), after the same ``permits.view`` check on the project. Lapsed is
    # read at ``utcnow()``. A missing or hidden permit or isolation is one ``RecordNotFoundError``,
    # with the route's text.

    def _require_permit_view(self, uow: UnitOfWork, project: str) -> None:
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), self.actor),
            scope=f"project:{project}",
            module=PERMIT_MODULE,
            word=normalise_word(permit_routes.VIEW_WORD),
            what=permit_routes.VIEW_WORD,
        )

    def list_permits(
        self,
        project: str,
        *,
        state: str | None = None,
        permit_kind: str | None = None,
        area: str | None = None,
        holder: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> permit_views.PermitPage:
        with self._uow(True) as uow:
            self._require_permit_view(uow, project)
            return permit_views.permit_list(
                uow.conn(),
                f"project:{project}",
                now=utcnow(),
                state=state,
                permit_kind=permit_kind,
                area=area,
                holder=holder,
                limit=limit,
                offset=offset,
                viewer=confidentiality.current_viewer(),
            )

    def get_permit(self, project: str, key: str) -> permit_views.PermitDetail:
        with self._uow(True) as uow:
            self._require_permit_view(uow, project)
            detail = permit_views.permit_detail(
                uow.conn(),
                f"project:{project}",
                key,
                now=utcnow(),
                viewer=confidentiality.current_viewer(),
            )
            if detail is None:
                raise RecordNotFoundError(permit_routes.MSG_NOT_FOUND)
            return dataclasses.replace(detail, actions=self._offers_for(uow, detail.row.id))

    def get_permit_board(
        self, project: str, *, area: str | None = None
    ) -> permit_views.PermitBoard:
        with self._uow(True) as uow:
            self._require_permit_view(uow, project)
            return permit_views.permit_board(
                uow.conn(),
                f"project:{project}",
                area,
                now=utcnow(),
                viewer=confidentiality.current_viewer(),
            )

    def list_isolations(
        self,
        project: str,
        *,
        state: str | None = None,
        energy: str | None = None,
        limit: int = 100,
    ) -> permit_iso_views.IsolationPage:
        with self._uow(True) as uow:
            self._require_permit_view(uow, project)
            return permit_iso_views.isolation_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                energy=energy,
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )

    def get_isolation(self, project: str, key: str) -> permit_iso_views.IsolationDetail:
        with self._uow(True) as uow:
            self._require_permit_view(uow, project)
            detail = permit_iso_views.isolation_detail(
                uow.conn(),
                f"project:{project}",
                key,
                viewer=confidentiality.current_viewer(),
            )
            if detail is None:
                raise RecordNotFoundError(permit_routes.MSG_NO_ISOLATION)
            return detail

    def list_gas_tests(self, project: str, permit_key: str) -> list[permit_iso_views.GasRow]:
        with self._uow(True) as uow:
            self._require_permit_view(uow, project)
            viewer = confidentiality.current_viewer()
            permit = permit_views.permit_detail(
                uow.conn(), f"project:{project}", permit_key, now=utcnow(), viewer=viewer
            )
            if permit is None:
                raise RecordNotFoundError(permit_routes.MSG_NOT_FOUND)
            return permit_iso_views.gas_tests_for(uow.conn(), permit.row.id, viewer=viewer)

    def permit_command(self, name: str, cmd: Command) -> CommandResult:
        """Run a permit command by name (a model of ``tl_mod_permits.module.COMMANDS``, as the
        person)."""
        return self._module_command(name, cmd, PERMIT_COMMANDS, "permit")

    # --- forms: templates, submissions and intake (V3-F1a) -----------------------------------
    #
    # The same calls the routes make (``tl_mod_forms.routes``), under the signed-in person's
    # viewer (``_uow`` sets it), after the same ``forms.view`` check (the company for templates,
    # the project for the rest). A missing or hidden record is one ``RecordNotFoundError``, with
    # the route's text.

    def _require_forms_view(self, uow: UnitOfWork, scope: str) -> None:
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), self.actor),
            scope=scope,
            module=FORMS_MODULE,
            word=normalise_word(FORMS_VIEW),
            what=FORMS_VIEW,
        )

    def list_form_templates(
        self,
        *,
        state: str | None = None,
        intake: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> forms_views.Page[forms_views.TemplateRow]:
        with self._uow(True) as uow:
            self._require_forms_view(uow, forms_routes.COMPANY)
            return forms_views.template_list(
                uow.conn(),
                state=state,
                intake=intake,
                limit=limit,
                offset=offset,
                viewer=confidentiality.current_viewer(),
            )

    def get_form_template(self, key: str, version: int, *, projection: str | None = None) -> Any:
        if projection not in (None, *forms_read.PROJECTIONS):
            raise ValueError("projection must be jsonschema or surveyjs")
        with self._uow(True) as uow:
            self._require_forms_view(uow, forms_routes.COMPANY)
            made = forms_read.version_body(
                uow.conn(),
                key,
                version,
                cast("forms_read.Projection | None", projection),
                confidentiality.current_viewer(),
            )
        if made is None:
            raise RecordNotFoundError(forms_routes.MSG_TEMPLATE)
        return made[1]

    def get_form_for(self, project: str, key: str) -> FormBinding:
        with self._uow(True) as uow:
            self._require_forms_view(uow, f"project:{project}")
            found = queries.get_record(uow, f"project:{project}", key)
            binding = (
                None
                if found is None
                else forms_views.form_for(
                    uow.conn(),
                    str(found["id"]),
                    now=utcnow(),
                    viewer=confidentiality.current_viewer(),
                )
            )
        if binding is None:
            raise RecordNotFoundError(forms_routes.MSG_FORM)
        return binding

    def list_form_submissions(
        self,
        project: str,
        *,
        state: str | None = None,
        template: str | None = None,
        subject: str | None = None,
        author: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> forms_views.SubmissionListPage:
        with self._uow(True) as uow:
            self._require_forms_view(uow, f"project:{project}")
            page = forms_views.submission_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                template_id=template,
                subject_id=subject,
                author=author,
                limit=limit,
                offset=offset,
                viewer=confidentiality.current_viewer(),
            )
            return dataclasses.replace(page, as_of=due_day(uow.conn(), f"project:{project}"))

    def get_form_submission(self, project: str, key: str) -> forms_views.SubmissionDetail:
        with self._uow(True) as uow:
            self._require_forms_view(uow, f"project:{project}")
            detail = forms_views.submission_detail(
                uow.conn(),
                f"project:{project}",
                key,
                viewer=confidentiality.current_viewer(),
            )
            if detail is None:
                raise RecordNotFoundError(forms_routes.MSG_SUBMISSION)
            return dataclasses.replace(detail, as_of=due_day(uow.conn(), f"project:{project}"))

    def form_command(self, name: str, cmd: Command) -> CommandResult:
        """Run a forms command by name (a model of ``FORMS_COMMANDS``, as the person)."""
        return self._module_command(name, cmd, FORMS_COMMANDS, "forms")

    def list_intake_items(self, project: str, *, state: str | None = None, limit: int = 100) -> Any:
        with self._uow(True) as uow:
            forms_intake_read.require_review(uow.conn(), self.actor, f"project:{project}")
            return forms_intake_views.item_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )

    def get_intake_item(self, project: str, item_id: str) -> Any:
        with self._uow(True) as uow:
            forms_intake_read.require_review(uow.conn(), self.actor, f"project:{project}")
            found = forms_intake_read.item_detail(
                uow.conn(), f"project:{project}", item_id, confidentiality.current_viewer()
            )
        if found is None:
            raise RecordNotFoundError(forms_intake_read.MSG_ITEM)
        return found

    # --- the awp module (P2-I1 T03b): the reads the API routes serve, under the viewer's filter --

    def list_cwps(
        self,
        project: str,
        *,
        state: str | None = None,
        discipline: str | None = None,
        cwa: str | None = None,
    ) -> list[awp_views.CwpRow]:
        with self._uow(True) as uow:
            return awp_views.cwp_list(
                uow.conn(), f"project:{project}", state=state, discipline=discipline, cwa=cwa
            )

    def get_cwp(self, project: str, number: str) -> CwpDetailView:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            detail = awp_views.cwp_detail(uow.conn(), scope, number)
            if detail is None:
                raise RecordNotFoundError(f"no CWP {number!r}")
            links = len(link_queries.links_of(uow, detail.id))
            files = len(list_files(uow, scope, detail.id))
            timeline = [
                TimelineRow(
                    date=event.recorded_at.date().isoformat(),
                    who=event.actor,
                    event=event.event_type,
                    note=_note(event.payload),
                )
                for event in queries.record_history(uow, detail.id)
            ]
            return CwpDetailView(
                **detail.model_dump(),
                link_count=links,
                file_count=files,
                timeline=timeline,
            )

    def list_cwas(self, project: str) -> list[awp_views.CwaRow]:
        with self._uow(True) as uow:
            return awp_views.cwa_list(uow.conn(), f"project:{project}")

    def wbs_tree(self, project: str, *, depth: int | None = None) -> list[awp_views.WbsRow]:
        with self._uow(True) as uow:
            return awp_views.wbs_tree(uow.conn(), f"project:{project}", depth=depth)

    def get_wbs_node(self, project: str, code: str) -> awp_views.WbsRow:
        with self._uow(True) as uow:
            node = awp_views.wbs_detail(uow.conn(), f"project:{project}", code)
            if node is None:
                raise RecordNotFoundError(f"no WBS node {code!r}")
            return node

    def get_path(self, project: str, version: int | None = None) -> awp_views.PathView:
        with self._uow(True) as uow:
            found = awp_views.path(uow.conn(), f"project:{project}", version=version)
            if found is None:
                raise RecordNotFoundError(f"no path {project!r} at version {version!r}")
            return found

    def list_path_versions(self, project: str) -> list[awp_views.PathVersion]:
        with self._uow(True) as uow:
            return awp_views.path_versions(uow.conn(), f"project:{project}")

    def list_packages(
        self, project: str, *, kind: Literal["EWP", "PWP"] | None = None
    ) -> list[awp_views.PackageRow]:
        with self._uow(True) as uow:
            return awp_views.package_list(uow.conn(), f"project:{project}", kind=kind)

    # --- the IWP, constraint and readiness reads (P2-I2 T04c2): the reads the API routes serve ---

    def list_iwps(
        self,
        project: str,
        *,
        state: str | None = None,
        discipline: str | None = None,
        foreman: str | None = None,
        limit: int = 200,
    ) -> list[iwp_views.IwpRow]:
        with self._uow(True) as uow:
            return iwp_views.iwp_list(
                uow.conn(),
                f"project:{project}",
                state=state,
                discipline=discipline,
                foreman=foreman,
                limit=limit,
            )

    def get_iwp(self, project: str, number: str) -> iwp_views.IwpDetail:
        with self._uow(True) as uow:
            detail = iwp_views.iwp_detail(uow.conn(), f"project:{project}", number)
            if detail is None:
                raise RecordNotFoundError(f"no IWP {number!r}")
            return detail

    def list_iwp_scope(
        self, project: str, number: str, *, limit: int = 200
    ) -> list[iwp_views.ScopeRow]:
        with self._uow(True) as uow:
            found = iwp_views.iwp_scope(uow.conn(), f"project:{project}", number, limit=limit)
            if found is None:
                raise RecordNotFoundError(f"no IWP {number!r}")
            return found

    def get_iwp_readiness(self, project: str, number: str) -> ReadinessBody:
        with self._uow(True) as uow:
            view = visible_readiness(uow.conn(), f"project:{project}", number)
            if view is None:
                raise RecordNotFoundError(f"no IWP {number!r}")
            return ReadinessBody(
                iwp_id=view.iwp_id,
                evaluated_at=view.evaluated_at,
                today=view.today,
                ready=view.ready,
                checks=[CheckBody(**c.model_dump()) for c in view.checks],
            )

    def _require_constraint_view(self, uow: UnitOfWork, scope: str) -> None:
        """The access word of every constraint read, as the routes and the CLI check it: the
        signed-in person holds ``core.constraint.view`` on the project (else ``ForbiddenError``)."""
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), self.actor),
            scope=scope,
            module=constraint_commands.ACCESS_MODULE,
            word=normalise_word(constraint_commands.VIEW_WORD),
            what=constraint_commands.VIEW_WORD,
        )

    def list_constraints(
        self,
        project: str,
        *,
        subject: str | None = None,
        state: str | None = None,
        category: str | None = None,
        phase: str | None = None,
        blocking: bool | None = None,
        owner: str | None = None,
        limit: int = 200,
    ) -> ConstraintList:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            self._require_constraint_view(uow, scope)
            subject_id: str | None = None
            if subject is not None:
                found = conn.execute(
                    constraint_routes._ANY_KEY_SQL, {"scope": scope, "key": subject}
                ).scalar_one_or_none()
                if found is None:
                    return ConstraintList(rows=[], total=0)
                subject_id = str(found)
            filters = {
                "subject_id": subject_id,
                "state": state,
                "category": category,
                "phase": phase,
                "blocking": blocking,
                "owner": owner,
            }
            rows = constraint_queries.list_constraints(conn, scope, limit=limit, **filters)
            return ConstraintList(
                rows=constraint_routes._rows(conn, rows),
                total=constraint_queries.count_constraints(conn, scope, **filters),
            )

    def constraint_groups(self, project: str, by: str) -> ConstraintGroups:
        if by not in constraint_review.BY_WORDS:
            raise ValueError(f"by must be one of {', '.join(constraint_review.BY_WORDS)}")
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            self._require_constraint_view(uow, scope)
            views = constraint_queries.list_constraints(
                conn, scope, limit=constraint_queries.MAX_LIMIT
            )
            by_key = {r.key: r for r in constraint_routes._rows(conn, views)}
            total = constraint_queries.count_constraints(conn, scope)
        groups = [
            ConstraintGroupRow(
                label=group.label,
                count=group.count,
                blocking=group.blocking,
                aging=group.aging,
                keys=list(group.keys),
                members=[by_key[k] for k in group.keys if k in by_key],
            )
            for group in constraint_review.review_groups(views, by)
        ]
        return ConstraintGroups(groups=groups, truncated=total > constraint_queries.MAX_LIMIT)

    def get_constraint(self, project: str, key: str) -> ConstraintRow:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            self._require_constraint_view(uow, scope)
            record_id = conn.execute(
                constraint_routes._KEY_SQL,
                {"scope": scope, "type": constraint_commands.RECORD_TYPE, "key": key},
            ).scalar_one_or_none()
            found = (
                None
                if record_id is None
                else constraint_queries.get_constraint(conn, str(record_id))
            )
            if found is None:
                raise RecordNotFoundError(f"no constraint {key!r}")
            return constraint_routes._rows(conn, [found])[0]

    # --- the awp progress, weekly-plan and look-ahead reads (P2-I5 T11b) and the two command doors
    #
    # The same calls the API routes make (``tl_api.routes.awp_progress``, ``awp_weeks``), under the
    # signed-in viewer. A missing or hidden IWP or week answers the one error text of its route.

    def list_iwp_counts(self, project: str) -> list[IwpCountRow]:
        with self._uow(True) as uow:
            return iwp_counts(uow.conn(), f"project:{project}")

    def get_iwp_progress(self, project: str, number: str) -> IwpProgress:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            detail = iwp_views.iwp_detail(conn, scope, number)
            if detail is None:
                raise RecordNotFoundError(f"no IWP {number!r}")
            earned = awp_progress_engine.earned_fraction(
                conn, detail.id, viewer=confidentiality.current_viewer()
            )
            return IwpProgress(
                number=detail.number,
                pct=earned.pct,
                edition=earned.edition,
                items=[
                    ProgressItem(key=i.key, pct=i.pct, steps=list(i.steps), hours=i.hours)
                    for i in earned.items
                ],
                notes=list(earned.notes),
            )

    def get_progress_rollup(self, project: str) -> RollupBody:
        with self._uow(True) as uow:
            found = progress_rollup(
                uow.conn(), f"project:{project}", viewer=confidentiality.current_viewer()
            )
            return RollupBody.model_validate(dataclasses.asdict(found))

    def get_iwp_hash(self, project: str, number: str) -> IwpHash:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            detail = iwp_views.iwp_detail(conn, scope, number)
            if detail is None:
                raise RecordNotFoundError(f"no IWP {number!r}")
            return IwpHash(number=detail.number, record_hash=iwp_record_hash(conn, detail.id))

    def list_kpis(self, project: str) -> list[KpiTile]:
        with self._uow(True) as uow:
            return kpi_rows(uow.conn(), f"project:{project}", confidentiality.current_viewer())

    def list_weekly_plans(self, project: str, *, limit: int = 60) -> list[week_views.WeekRow]:
        with self._uow(True) as uow:
            return week_views.list_weeks(
                uow.conn(), f"project:{project}", confidentiality.current_viewer(), limit=limit
            )

    def get_weekly_plan(self, project: str, week: str) -> week_views.WeekDetail:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            viewer = confidentiality.current_viewer()
            found = [
                r
                for r in week_views.list_weeks(conn, scope, viewer, limit=week_views.MAX_WEEKS)
                if r.week == week
            ]
            if not found:
                raise RecordNotFoundError(f"no week {week!r}")
            return week_views.week_detail(conn, found[0].id, viewer)

    def list_miss_reasons(self, project: str) -> list[str]:
        with self._uow(True) as uow:
            return week_views.miss_reasons(uow.conn(), f"project:{project}")

    def get_awp_look_ahead(
        self, project: str, schedule: str, *, snapshot: int | None = None, weeks: int = 4
    ) -> LookAheadView:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            found = schedule_views.find_snapshot(
                conn, schedule_views.find_schedule(conn, scope, schedule), snapshot, built=True
            )
            return awp_look_ahead_view(
                conn, scope, found, confidentiality.current_viewer(), weeks=weeks
            )

    def awp_command(self, name: str, cmd: Command) -> CommandResult:
        spec = next((c for c in AWP_COMMANDS if c.model.__name__ == name), None)
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not an awp command")
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(spec.handler(uow, cmd))

    def constraint_command(self, name: str, cmd: Command) -> CommandResult:
        spec = next(
            (c for c in constraint_commands.command_table() if c.model.__name__ == name), None
        )
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not a constraint command")
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(spec.handler(uow, cmd))

    # --- the requisition and work order reads (P2-I4A T04c2): the reads the API routes serve ---

    def _require_requisition_view(self, uow: UnitOfWork, scope: str) -> None:
        """The access word of every requisition read, as the routes check it: the signed-in person
        holds ``requisitions.view`` on the project (else ``ForbiddenError``)."""
        require_word(
            uow.conn(),
            holder_for_actor(uow.conn(), self.actor),
            scope=scope,
            module=requisition_routes.ACCESS_MODULE,
            word=normalise_word(requisition_routes.VIEW_WORD),
            what=requisition_routes.VIEW_WORD,
        )

    def list_requisitions(
        self,
        project: str,
        *,
        kind: Literal["labor", "material", "general", "scaffold"] | None = None,
        state: str | None = None,
        requester: str | None = None,
        for_key: str | None = None,
        limit: int = 200,
    ) -> RequisitionList:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            conn = uow.conn()
            self._require_requisition_view(uow, scope)
            viewer = confidentiality.current_viewer()
            if for_key is None:
                rows = requisition_views.requisition_list(
                    conn,
                    scope,
                    kind=kind,
                    state=state,
                    requester=requester,
                    limit=limit,
                    viewer=viewer,
                )
            else:
                found: list[RequisitionRow] = []
                for record_id in requisition_routes._for_record_ids(conn, scope, for_key, viewer):
                    found.extend(
                        requisition_views.requisition_list(
                            conn,
                            scope,
                            kind=kind,
                            state=state,
                            requester=requester,
                            for_record=record_id,
                            limit=limit,
                            viewer=viewer,
                        )
                    )
                rows = sorted(found, key=lambda r: (r.key, r.id))[:limit]
        return RequisitionList(rows=rows, total=len(rows))

    def get_requisition(self, project: str, key: str) -> RequisitionDetailBody:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            self._require_requisition_view(uow, scope)
            viewer = confidentiality.current_viewer()
            detail = requisition_views.requisition_detail(uow.conn(), scope, key, viewer=viewer)
            if detail is not None:
                filled = requisition_views.fulfilment(uow, detail, viewer=viewer)
                detail = dataclasses.replace(detail, fulfilment=filled)
        if detail is None:
            raise RecordNotFoundError(f"no requisition {key!r}")
        return RequisitionDetailBody(
            row=detail.row,
            fields=detail.fields,
            work_order=detail.work_order,
            fulfilment=detail.fulfilment,
        )

    def list_work_orders(
        self,
        project: str,
        *,
        state: str | None = None,
        assigned_to: str | None = None,
        limit: int = 200,
    ) -> WorkOrderList:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            self._require_requisition_view(uow, scope)
            rows = requisition_views.work_order_list(
                uow.conn(),
                scope,
                state=state,
                assigned_to=assigned_to,
                limit=limit,
                viewer=confidentiality.current_viewer(),
            )
        return WorkOrderList(rows=rows, total=len(rows))

    def get_work_order(self, project: str, key: str) -> WorkOrderDetailBody:
        scope = f"project:{project}"
        with self._uow(True) as uow:
            self._require_requisition_view(uow, scope)
            detail = requisition_views.work_order_detail(
                uow.conn(), scope, key, viewer=confidentiality.current_viewer()
            )
        if detail is None:
            raise RecordNotFoundError(f"no work order {key!r}")
        return WorkOrderDetailBody(row=detail.row, requisition_key=detail.requisition_key)

    # --- the schema workbench (P1-I8) ---------------------------------------------------------

    def list_schema_packages(
        self,
        *,
        scope: str | None = None,
        state: str | None = None,
        package: str | None = None,
        limit: int = 200,
    ) -> list[schemareg_views.PackageSummary]:
        with self._uow(True) as uow:
            return schemareg_views.package_summaries(
                uow.conn(), scope=scope, state=state, package=package, limit=limit
            )

    def _is_admin(self, uow: UnitOfWork) -> bool:
        try:
            self._admin_gate(uow)
        except ForbiddenError:
            return False
        return True

    def get_schema_package(self, ref: str) -> schemareg_views.PackageDetail:
        with self._uow(True) as uow:
            return schemareg_views.package_detail(uow.conn(), ref, names=self._is_admin(uow))

    def sample_test_schema_package(
        self, ref: str, sample: int = 1000
    ) -> schemareg_views.SampleTestView:
        with self._uow(True) as uow:
            return schemareg_views.sample_test(uow.conn(), ref, sample)

    def list_schema_adoptions(
        self, project: str | None = None
    ) -> list[schemareg_views.AdoptionView]:
        with self._uow(True) as uow:
            return schemareg_views.adoption_views(uow.conn(), project)

    def list_schema_waivers(
        self, project: str | None = None, state: str | None = None
    ) -> list[schemareg_views.WaiverView]:
        with self._uow(True) as uow:
            return schemareg_views.waiver_views(uow.conn(), project, state)

    def get_schema_drift(self, project: str) -> list[schemareg_views.DriftView]:
        return schemareg_views.drift_views(project)

    def get_project_schema_impact(self, project: str, package: str, version: str) -> ImpactReport:
        with self._uow(True) as uow:
            report, _before, _after = schemareg_analysis.project_impact(
                uow.conn(), project, package, version
            )
            return report if self._is_admin(uow) else redact_names(report)

    def schemareg_command(self, name: str, cmd: Command) -> CommandResult:
        spec = next((c for c in SCHEMAREG_COMMANDS if c.model.__name__ == name), None)
        if spec is None or type(cmd) is not spec.model:
            raise ForbiddenError(f"{name} is not a schema registry command")
        with self._uow(False) as uow:
            self._own_command(cmd.actor)
            self._command_gate(uow, cmd)
            return self.own_writes.note(spec.handler(uow, cmd))

    # --- settings (P0-I8) ---------------------------------------------------------------------

    def list_settings(
        self,
        *,
        project: str | None = None,
        user: str | None = None,
        prefix: str | None = None,
        modified_only: bool = False,
    ) -> list[SettingView]:
        with self._uow(True) as uow:
            return list_views(
                uow.conn(), project=project, user=user, prefix=prefix, modified_only=modified_only
            )

    def get_setting(
        self, key: str, *, project: str | None = None, user: str | None = None
    ) -> SettingView:
        with self._uow(True) as uow:
            return get_view(uow.conn(), key, project=project, user=user)

    def setting_history(self, key: str, *, layer: str | None = None) -> list[SettingChange]:
        with self._uow(True) as uow:
            return settings_history(uow.conn(), key, layer=layer)

    def writable_layers(self, *, project: str | None = None) -> WritableLayers:
        """The layers this client's person may write (what the forms offer)."""
        with self._uow(True) as uow:
            return writable_layers(uow.conn(), self.actor, project=project)

    def set_setting(
        self,
        key: str,
        *,
        layer: str,
        value: Any,
        reason: str | None = None,
        accept_risk: bool = False,
        applies_at: datetime | None = None,
    ) -> SettingView:
        """Set a key at a layer; the answer is the key as seen there."""
        with self._uow(False) as uow:
            require_layer_writer(uow.conn(), self.actor, layer)
            set_in_force(
                uow,
                key=key,
                layer=layer,
                value=value,
                actor=self.actor,
                source=SOURCE,
                reason=reason,
                accept_risk=accept_risk,
                applies_at=applies_at,
            )
            return view_at(uow.conn(), key, layer)

    def reset_setting(
        self,
        key: str,
        *,
        layer: str,
        reason: str | None = None,
        accept_risk: bool = False,
        applies_at: datetime | None = None,
    ) -> SettingView:
        """Take the layer's own value away; the answer is the key as seen there."""
        with self._uow(False) as uow:
            require_layer_writer(uow.conn(), self.actor, layer)
            reset_in_force(
                uow,
                key=key,
                layer=layer,
                actor=self.actor,
                source=SOURCE,
                reason=reason,
                accept_risk=accept_risk,
                applies_at=applies_at,
            )
            return view_at(uow.conn(), key, layer)

    def lock_setting(
        self,
        key: str,
        *,
        locked: bool,
        reason: str,
        bounds: dict[str, Any] | None = None,
    ) -> SettingView:
        """Lock a key for projects (or unlock it) and bound their values; company layer."""
        with self._uow(False) as uow:
            require_lock_writer(uow.conn(), self.actor)
            lock_in_force(
                uow,
                key=key,
                locked=locked,
                bounds=bounds,
                actor=self.actor,
                source=SOURCE,
                reason=reason,
            )
            return view_at(uow.conn(), key, "company")

    def revert_setting(
        self,
        key: str,
        *,
        layer: str,
        seq: int,
        reason: str | None = None,
        accept_risk: bool = False,
    ) -> SettingView:
        """Undo the latest change at a layer (a change of its own in the history)."""
        with self._uow(False) as uow:
            require_layer_writer(uow.conn(), self.actor, layer)
            revert_in_force(
                uow,
                key=key,
                layer=layer,
                seq=seq,
                actor=self.actor,
                source=SOURCE,
                reason=reason,
                accept_risk=accept_risk,
            )
            return view_at(uow.conn(), key, layer)

    # --- accounts and agent tokens (P1-I0; ADR-0009) ------------------------------------------

    def _admin_gate(self, uow: UnitOfWork) -> None:
        """Only an active account with the admin role may use the calls below (as the API says)."""
        name = self.actor.partition(":")[2]
        found = account_queries.find_account(uow.conn(), username=name)
        # the actor must be the account's own, character for character: `svc:root` and
        # `USER:ROOT` are not `user:root`, whatever the name lookup folds them to
        if (
            found is None
            or account_queries.actor_of(found) != self.actor
            or found.status != "active"
            or "admin" not in found.roles
        ):
            raise ForbiddenError("this action needs the admin role")

    def _grantor_gate(self, uow: UnitOfWork, project: str | None) -> None:
        """A platform admin, or the admin of ``project`` (P2-UX2-PA1); else the admin refusal."""
        try:
            self._admin_gate(uow)
        except ForbiddenError:
            if project is None or not may_grant_on(uow.conn(), self.actor, project):
                raise

    def _command_gate(self, uow: UnitOfWork, cmd: Command) -> None:
        """The module-role gate of one command: its access word for its module on its scope, held
        by this client's person (``require_command_access``, the only access function; the dev
        rule for an account-less ``user:dev`` lives in core). Run it before the handler."""
        require_command_access(uow.conn(), cmd, holder=holder_for_actor(uow.conn(), self.actor))

    def _controller_gate(self, uow: UnitOfWork) -> None:
        """Only an active admin or document controller may run a controlling act (ADR-0013)."""
        name = self.actor.partition(":")[2]
        found = account_queries.find_account(uow.conn(), username=name)
        if (
            found is None
            or account_queries.actor_of(found) != self.actor
            or found.status != "active"
            or found.kind == "agent"
            or not ({"admin", "document_controller"} & set(found.roles))
        ):
            raise ForbiddenError("this action needs the document_controller or admin role")

    def list_accounts(self) -> list[AccountView]:
        with self._uow(True) as uow:
            self._admin_gate(uow)
            return account_queries.list_accounts(uow.conn())

    def get_account(self, account_id: str) -> AccountView:
        with self._uow(True) as uow:
            self._admin_gate(uow)
            return account_queries.get_account(uow.conn(), account_id)

    def create_account(
        self,
        username: str,
        display_name: str,
        *,
        kind: AccountKind = "person",
        roles: Sequence[str] = ("user",),
        password: str | None = None,
    ) -> AccountView:
        with self._uow(True) as uow:
            self._admin_gate(uow)
        # the policy and the slow hash run before the write transaction opens (one global writer)
        prepared = None if password is None else prepare_password(password, username=username)
        with self._uow(False) as uow:
            self._admin_gate(uow)
            return account_services.create_account(
                uow,
                username=username,
                display_name=display_name,
                kind=kind,
                roles=list(roles),
                password=prepared,
                by=self.actor,
            )

    def set_roles(
        self,
        account_id: str,
        roles: Sequence[str],
        *,
        reason: str | None = None,
        expected_roles: Sequence[str] | None = None,
    ) -> AccountView:
        with self._uow(False) as uow:
            self._admin_gate(uow)
            return account_services.set_roles(
                uow,
                account_id=account_id,
                roles=list(roles),
                by=self.actor,
                reason=reason,
                expected_roles=expected_roles,
            )

    def disable_account(self, account_id: str, *, reason: str | None = None) -> AccountView:
        with self._uow(False) as uow:
            self._admin_gate(uow)
            return account_services.disable(
                uow, account_id=account_id, by=self.actor, reason=reason
            )

    def enable_account(self, account_id: str, *, reason: str | None = None) -> AccountView:
        with self._uow(False) as uow:
            self._admin_gate(uow)
            return account_services.enable(uow, account_id=account_id, by=self.actor, reason=reason)

    def reset_password(self, account_id: str, new_password: str) -> AccountView:
        with self._uow(True) as uow:
            self._admin_gate(uow)
            account = account_queries.get_account(uow.conn(), account_id)
        prepared = prepare_password(new_password, username=account.username)
        with self._uow(False) as uow:
            self._admin_gate(uow)
            account_services.change_password(
                uow, account_id=account_id, new_password=prepared, by=self.actor
            )
            return account_queries.get_account(uow.conn(), account_id)

    def list_agent_tokens(
        self, account_id: str | None = None, *, include_revoked: bool = True
    ) -> list[AgentTokenView]:
        with self._uow(True) as uow:
            self._admin_gate(uow)
            return account_queries.list_agent_tokens(
                uow.conn(), account_id=account_id, include_revoked=include_revoked
            )

    def list_stopped_agents(self, limit: int = 200) -> list[agent_stop.StoppedAgent]:
        with self._uow(True) as uow:
            self._admin_gate(uow)
            return agent_stop.list_stopped(
                uow.conn(), confidentiality.current_viewer(), limit=limit
            )

    def issue_agent_token(
        self, account_id: str, label: str, *, expires_in_days: int | None = 90
    ) -> tuple[AgentTokenView, str]:
        expires = None if expires_in_days is None else utcnow() + timedelta(days=expires_in_days)
        with self._uow(False) as uow:
            self._admin_gate(uow)
            return account_services.issue_agent_token(
                uow, account_id=account_id, label=label, expires_at=expires, by=self.actor
            )

    def revoke_agent_token(self, token_id: str, *, reason: str | None = None) -> AgentTokenView:
        with self._uow(False) as uow:
            self._admin_gate(uow)
            return account_services.revoke_agent_token(
                uow, token_id=token_id, by=self.actor, reason=reason
            )

    # --- module roles (RM-S3; ADR-0021) -------------------------------------------------------

    def list_module_roles(
        self,
        project: str | None = None,
        *,
        module: str | None = None,
        account_id: str | None = None,
    ) -> list[ModuleRoleGrantView]:
        with self._uow(True) as uow:
            self._grantor_gate(uow, project)
            return list_module_roles(
                uow.conn(), project=project, module=module, account_id=account_id
            )

    def effective_roles(self, account_id: str, project: str) -> list[EffectiveRoleView]:
        with self._uow(True) as uow:
            self._admin_gate(uow)
            return effective_role_views(uow.conn(), account_id, project)

    def grant_module_role(
        self, account_id: str, project: str, module: str, role: str, reason: str
    ) -> ModuleRoleResult:
        with self._uow(False) as uow:
            self._grantor_gate(uow, project)
            return grant_module_role(
                uow,
                GrantModuleRole(
                    actor=self.actor,
                    source=SOURCE,
                    account_id=account_id,
                    project=project,
                    module=module,
                    role=role,
                    reason=reason,
                ),
            )

    def revoke_module_role(
        self, account_id: str, project: str, module: str, role: str, reason: str
    ) -> ModuleRoleResult:
        with self._uow(False) as uow:
            self._grantor_gate(uow, project)
            return revoke_module_role(
                uow,
                RevokeModuleRole(
                    actor=self.actor,
                    source=SOURCE,
                    account_id=account_id,
                    project=project,
                    module=module,
                    role=role,
                    reason=reason,
                ),
            )

    def may_grant_module_roles(self, project: str) -> bool:
        """Whether this person may grant and revoke module roles on ``project`` (a capability)."""
        with self._uow(True) as uow:
            return may_grant_on(uow.conn(), self.actor, project)

    def find_person(self, project: str, username: str) -> PersonRef:
        """One active person by exact username or email, for a grantor of ``project``."""
        with self._uow(True) as uow:
            self._grantor_gate(uow, project)
            return find_person(uow.conn(), username)

    def my_roles(self, project: str) -> list[EffectiveRoleView]:
        """Any signed-in person's own roles; the holder is this client's actor, not a parameter."""
        with self._uow(True) as uow:
            holder = holder_for_actor(uow.conn(), self.actor)
            return effective_role_views(uow.conn(), holder.account_id or "", project, holder=holder)

    def project_people(self, project: str) -> list[PersonView]:
        """The named people on ``project`` for this client's actor (U1b); never an agent's."""
        with self._uow(True) as uow:
            return project_people(uow.conn(), actor=self.actor, project=project)

    def author_names(self, record_ids: Sequence[str]) -> list[PersonView]:
        """The named authors of the readable records among ``record_ids`` (U1c); the unit's
        viewer is this client's actor, so a hidden id answers as a missing one."""
        with self._uow(True) as uow:
            return author_names(uow.conn(), actor=self.actor, record_ids=record_ids)

    # --- the integration layer (P1-I7) --------------------------------------------------------

    def list_integration(
        self, kind: str, *, state: str | None = None, limit: int = 200
    ) -> list[dict[str, Any]]:
        with self._uow(True) as uow:
            if kind == "deliveries":  # the error queue is the admin's, as the API says
                self._admin_gate(uow)
            return integration_registry.list_registry(
                uow.conn(),
                kind,
                state=state,
                limit=limit,
                include_shadow=held_access(uow.conn(), self.actor) == "admin",
            )

    def integration_command(self, name: str, scope: str, **fields: Any) -> CommandResult:
        """One of ``SCREEN_COMMANDS`` through the command table, as this client's actor.

        The runner judges the access the table declares for the command against what the actor
        holds in the ledger (an admin for a switch, a person for an accept), so an actor with no
        account, or the wrong roles, is refused, exactly as the API refuses it.
        """
        from tl_api.client.integration import SCREEN_COMMANDS
        from tl_api.commands import command_runner

        if name not in SCREEN_COMMANDS:
            raise ValueError(f"{name} is not a command a screen runs")
        named = sorted(SERVER_SET_FIELDS & fields.keys())
        if named:  # the server sets these; a caller naming one is refused, as the API refuses it
            raise ReservedIdentifierError(f"{', '.join(named)} may not be set: the server sets it")
        runner = command_runner()
        model = runner.model_of(name)
        if model is None:
            raise ValueError(f"{name} is not a command of this server")
        command = model(actor=self.actor, source="tui", scope=scope, **fields)
        with self._uow(False) as uow:
            return self.own_writes.note(runner.run(uow, command))
