"""``WebReadClient``: the server's own read functions behind the terminal's read method names.

The renderers of the terminal (``labels_load.load_labels``, ``rfi_text``, ``correspondence_text``,
``document_text`` and the ``tl_tui.details`` of the RFI, correspondence and document types) read
through ``tl_tui.client.ClientInterface``. A web page reads through this class instead: every method
calls the **JSON route function** of the API (never a ``tl_core`` query) with the caller's actor and
principal, so a page can show nothing the JSON route would not (spec web-client-i1, sections 5, 6).

* **Viewer.** ``AuthenticationMiddleware`` sets the ADR-0016 viewer for the whole request (a context
  variable). The client is built inside the request and keeps a copy of that context; every read
  runs in it, so a read from another thread still sees the request's viewer, never the default one.
* **Guard.** A route's ``guard(action)`` is a dependency and a direct call skips it; ``_call`` reads
  the action off the route function and asks the same authorizer first, so an admin-only read stays
  admin-only here.
* **Errors.** A route's ``HTTPException`` or domain error passes through. The three terminal reads
  whose contract says "or ``None``" / "``[]``" for a missing or hidden record (``get_record``,
  ``get_record_by_id``, ``history``, ``list_record_files``) answer that way, as ``ApiClient`` does.
* **No other read.** Any other attribute raises ``UnsupportedRead``: a read a page needs and the
  client lacks is a failing check, never a new query.

``MIRRORS`` maps each method to the ``operation_id`` of the route it mirrors (for
``list_code_lists``, the one that reads each list's values; it first reads the list names).
"""

from __future__ import annotations

import contextvars
import functools
import json
from collections.abc import Callable, Mapping, Sequence
from datetime import date
from typing import TYPE_CHECKING, Any, Literal, get_type_hints

from fastapi import Request, Response
from tl_api.context import ApiContext
from tl_api.errors import body_for
from tl_api.routes import actions as actions_routes
from tl_api.routes import admin as admin_routes
from tl_api.routes import assign as assign_routes
from tl_api.routes import auth as auth_routes
from tl_api.routes import awp as awp_routes
from tl_api.routes import awp_weeks as awp_week_routes
from tl_api.routes import constraints as constraint_routes
from tl_api.routes import correspondence as correspondence_routes
from tl_api.routes import documents as documents_routes
from tl_api.routes import engineering as engineering_routes
from tl_api.routes import feed as feed_routes
from tl_api.routes import files as files_routes
from tl_api.routes import insp as insp_routes
from tl_api.routes import links as links_routes
from tl_api.routes import locations as locations_routes
from tl_api.routes import materials as materials_routes
from tl_api.routes import proposals as proposals_routes
from tl_api.routes import punch as punch_routes
from tl_api.routes import records as records_routes
from tl_api.routes import reference as reference_routes
from tl_api.routes import registers as register_routes
from tl_api.routes import requisitions as requisitions_routes
from tl_api.routes import route as route_routes
from tl_api.routes import schedule as schedule_routes
from tl_api.routes import settings as settings_routes
from tl_api.routes import threads as threads_routes
from tl_core.auth.module_roles import holder_for_principal
from tl_core.auth.types import Principal
from tl_mod_forms import routes as forms_routes
from tl_mod_models import routes as models_routes
from tl_mod_permits import routes as permits_routes
from tl_schema.forms import ConformanceReport, FormMetadata

if TYPE_CHECKING:  # annotations only: tl-web does not declare these packages as dependencies
    from tl_api.routes.assign import AssignmentDetail, AssignmentPage, AssignmentRow
    from tl_api.routes.awp_weeks import LookAheadBody
    from tl_api.routes.engineering import TagDetail, TagOut
    from tl_api.routes.locations import LocationsBody, ReferrersBody
    from tl_api.routes.requisitions import (
        RequisitionDetailBody,
        RequisitionList,
        WorkOrderDetailBody,
        WorkOrderList,
    )
    from tl_api.routes.route import (
        DuePage,
        ReconfigurationPreview,
        TravelerDetail,
        TravelerPage,
    )
    from tl_core.proposals.types import ProposalStatus, ProposalView
    from tl_core.services.feed_queries import FeedPage
    from tl_core.services.link_trace import TraceNode
    from tl_mod_awp import week_views
    from tl_mod_correspondence import reports_commercial, reports_technical
    from tl_mod_correspondence import views as correspondence_views
    from tl_mod_correspondence import views_domain as correspondence_domain_views
    from tl_mod_documents import views as document_views
    from tl_mod_models.routes import ModelBody, ModelDetail
    from tl_mod_permits import iso_views as permit_iso_views
    from tl_mod_permits import views as permit_views
    from tl_mod_quality import insp_views as inspection_views
    from tl_mod_schedule import views as schedule_views

#: Link counts are asked in chunks, as ``ApiClient`` does (the route takes at most 500 ids).
COUNTS_CHUNK = 200

#: method name -> ``operation_id`` of the JSON route it mirrors. A test pins this to the methods.
MIRRORS: dict[str, str] = {
    "list_rfis": "list_rfis",
    "get_rfi": "get_rfi",
    "list_correspondence": "list_correspondence",
    "get_correspondence": "get_correspondence",
    "list_documents": "list_documents",
    "get_document": "get_document",
    "list_clocks": "list_clocks",
    "get_clock": "get_clock",
    "list_correspondence_domains": "list_correspondence_domains",
    "list_code_lists": "list_code_values",
    "list_accounts": "admin_list_accounts",
    "form_metadata": "get_form_metadata",
    "workflow_status": "get_workflow_status",
    "allowed_actions": "get_record_actions",
    "history": "get_record_history",
    "links_of": "get_record_links",
    "link_counts": "get_link_counts",
    "list_record_files": "list_record_files",
    "file_info": "get_file_info",
    "thread_page": "get_record_thread",
    "get_record": "lookup_record",
    "get_record_by_id": "get_record",
    "conformance": "get_conformance",
    "trace": "get_record_trace",
    "list_cwps": "list_cwps",
    "get_cwp": "get_cwp",
    "list_cwas": "list_cwas",
    "wbs_tree": "wbs_tree",
    "get_wbs_node": "get_wbs_node",
    "get_path": "get_path",
    "list_path_versions": "list_path_versions",
    "list_packages": "list_packages",
    "list_materials_stock": "list_materials_stock",
    "get_materials_lot": "get_materials_lot",
    "list_materials_movements": "list_materials_movements",
    "list_materials_receipts": "list_materials_receipts",
    "get_materials_receipt": "get_materials_receipt",
    "list_materials_locations": "list_materials_locations",
    "list_materials_mto_lines": "list_materials_mto_lines",
    "get_materials_mto_line": "get_materials_mto_line",
    "list_materials_items": "list_materials_items",
    "list_materials_item_projects": "list_materials_item_projects",
    "list_iwps": "list_iwps",
    "get_iwp": "get_iwp",
    "list_iwp_scope": "list_iwp_scope",
    "list_constraints": "list_constraints_api",
    "get_constraint": "get_constraint_api",
    "get_iwp_readiness": "get_iwp_readiness",
    "list_form_templates": "list_form_templates",
    "get_form_template_version": "get_form_template_version",
    "get_form_for_record": "get_form_for_record",
    "list_form_submissions": "list_form_submissions",
    "list_my_forms": "list_my_forms",
    "get_form_submission": "get_form_submission",
    "get_setting": "get_setting",
    "project_people": "project_people",
    "list_requisitions": "list_requisitions",
    "get_requisition": "get_requisition",
    "list_work_orders": "list_work_orders",
    "get_work_order": "get_work_order",
    "list_models": "models_list",
    "get_model": "models_get",
    "locations": "get_record_locations",
    "referrers": "get_referrers",
    "list_travelers": "list_travelers",
    "get_traveler": "get_traveler",
    "preview_reconfiguration": "preview_reconfiguration",
    "list_reconfiguration_due": "list_reconfiguration_due",
    "list_assignments": "list_assignments",
    "get_assignment": "get_assignment",
    "my_work_today": "my_work_today",
    "my_roles": "my_module_roles",
    "list_registers": "list_registers",
    "list_register": "list_register",
    "get_register_record": "get_register_record",
    "export_register": "export_register",
    "register_options": "list_register_options",
    "list_inspections": "list_inspections",
    "get_inspection": "get_inspection",
    "list_permits": "list_permits",
    "get_permit_board": "get_permit_board",
    "get_permit": "get_permit",
    "list_gas_tests": "list_gas_tests",
    "feed_page": "get_feed",
    "list_proposals": "list_proposals",
    "get_proposal": "get_proposal",
    "list_weekly_plans": "list_weekly_plans",
    "get_weekly_plan": "get_weekly_plan",
    "list_miss_reasons": "list_miss_reasons",
    "get_awp_look_ahead": "get_awp_look_ahead",
    "list_commercial": "list_commercial",
    "get_commercial": "get_commercial",
    "list_tags": "list_tags",
    "get_tag": "get_tag",
    "list_schedules": "list_schedules",
}


class UnsupportedRead(AttributeError):
    """The web client has no such read: a page that needs it is incomplete, not a new query."""

    def __init__(self, name: str) -> None:
        super().__init__(f"WebReadClient has no read named {name!r}")
        self.name = name


@functools.cache
def guard_action(route: Callable[..., Any]) -> str | None:
    """The action of the ``guard(...)`` dependency on a route function's ``actor`` parameter."""
    hint = get_type_hints(route, include_extras=True).get("actor")
    for meta in getattr(hint, "__metadata__", ()):
        action = getattr(getattr(meta, "dependency", None), "action", None)
        if isinstance(action, str):
            return action
    return None


def _missing(exc: BaseException) -> bool:
    """True for the table's ``record_not_found`` (a record that is absent or hidden)."""
    mapped = body_for(exc)
    return mapped is not None and mapped[1].error == "record_not_found"


class WebReadClient:
    """The read methods of ``ClientInterface`` that the web pages and renderers call.

    Build one per request, inside the request (see the module docstring on the viewer).
    """

    def __init__(
        self,
        ctx: ApiContext,
        principal: Principal,
        *,
        path: str = "/web",
        referrers_key: bytes | None = None,
    ) -> None:
        self._ctx = ctx
        self._principal = principal
        self._path = path
        self._referrers_key = referrers_key  # the cursor key of ``referrers``; none: unavailable
        self._request_context = contextvars.copy_context()  # holds the request's viewer

    def __getattr__(self, name: str) -> Any:
        raise UnsupportedRead(name)

    # --- the one door to a route function ------------------------------------------------------

    def _call(self, route: Callable[..., Any], **params: Any) -> Any:
        """``route(ctx=…, actor=…, **params)`` in the request's context, after its guard."""
        action = guard_action(route)

        def run() -> Any:
            if action is not None:
                self._ctx.authorizer.authorize(self._principal, action, self._path)
                self._ctx.authorize(self._principal.actor, action, self._path)
            return route(ctx=self._ctx, actor=self._principal.actor, **params)

        return self._request_context.copy().run(run)

    # --- the RFI log (correspondence module) ---------------------------------------------------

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
        found: reports_technical.RfiLog = self._call(
            correspondence_routes.list_rfis,
            project=project,
            subtype=subtype,
            state=state,
            discipline=discipline,
            only_open=only_open,
            only_overdue=only_overdue,
            only_impact=only_impact,
            limit=limit,
        )
        return found

    def get_rfi(self, project: str, number: str) -> correspondence_domain_views.TechnicalView:
        found: correspondence_domain_views.TechnicalView = self._call(
            correspondence_routes.get_rfi, project=project, number=number
        )
        return found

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
        found: list[correspondence_views.RegisterLineView] = self._call(
            correspondence_routes.list_correspondence,
            project=project,
            state=state,
            direction=direction,
            domain=domain,
            subtype=subtype,
            awaiting_response=awaiting_response,
            include_void=include_void,
            sources=sources,
            limit=limit,
            offset=offset,
        )
        return found

    def get_correspondence(self, project: str, number: str) -> correspondence_views.ItemView:
        found: correspondence_views.ItemView = self._call(
            correspondence_routes.get_correspondence, project=project, number=number
        )
        return found

    def list_clocks(
        self,
        project: str,
        *,
        open_only: bool = True,
        overdue_only: bool = False,
        due_to: date | None = None,
    ) -> list[correspondence_views.ClockView]:
        found: list[correspondence_views.ClockView] = self._call(
            correspondence_routes.list_clocks,
            project=project,
            open_only=open_only,
            overdue_only=overdue_only,
            due_to=due_to,
        )
        return found

    def get_clock(self, project: str, clock_id: str) -> correspondence_views.ClockView:
        found: correspondence_views.ClockView = self._call(
            correspondence_routes.get_clock, project=project, clock_id=clock_id
        )
        return found

    def list_correspondence_domains(self, project: str) -> list[correspondence_views.DomainView]:
        found: list[correspondence_views.DomainView] = self._call(
            correspondence_routes.list_domains, project=project
        )
        return found

    # --- documents -----------------------------------------------------------------------------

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
        found: list[document_views.DocumentView] = self._call(
            documents_routes.list_documents,
            project=project,
            doc_type=doc_type,
            discipline=discipline,
            state=state,
            include_void=include_void,
            limit=limit,
        )
        return found

    def get_document(self, project: str, number: str) -> document_views.DocumentView:
        found: document_views.DocumentView = self._call(
            documents_routes.get_document, project=project, number=number
        )
        return found

    # --- labels --------------------------------------------------------------------------------

    def list_code_lists(self, scope: str) -> dict[str, dict[str, str]]:
        """``{list name: {code: label}}`` as ``scope`` sees them (usable values only)."""
        project = scope.removeprefix("project:") if scope.startswith("project:") else None
        names = self._call(
            engineering_routes.list_standards, kind="code_list", include_closed=False
        )
        found: dict[str, dict[str, str]] = {}
        for item in names:
            name = str(item.code)
            values = self._call(
                engineering_routes.list_code_values, name=name, project=project, include_all=False
            )
            found[name] = {str(v.code): str(v.label) for v in values}
        return found

    def list_accounts(self) -> Any:
        """Every account: an admin's read; any other principal is refused by the route's guard."""
        return self._call(admin_routes.list_accounts)

    def form_metadata(
        self, scope: str, record_type: str, record_id: str | None = None
    ) -> FormMetadata:
        found: FormMetadata = self._call(
            reference_routes.get_form_metadata,
            scope=scope,
            record_type=record_type,
            record_id=record_id,
        )
        return found

    def conformance(self, record_id: str) -> ConformanceReport:
        """The record's conformance against its scope's effective schema."""
        found: ConformanceReport = self._call(reference_routes.get_conformance, record_id=record_id)
        return found

    # --- one record ----------------------------------------------------------------------------

    def get_record(self, scope: str, key: str) -> dict[str, Any] | None:
        """The record with this key in ``scope``, or ``None`` (absent and hidden alike)."""
        try:
            row = self._call(
                records_routes.lookup_record, scope=scope, key=key, response=Response()
            )
        except Exception as exc:
            if _missing(exc):
                return None
            raise
        return dict(row.model_dump())

    def get_record_by_id(self, record_id: str) -> dict[str, Any] | None:
        """The record with this id, or ``None`` (absent and hidden alike)."""
        try:
            row = self._call(records_routes.get_record, record_id=record_id, response=Response())
        except Exception as exc:
            if _missing(exc):
                return None
            raise
        return dict(row.model_dump())

    def history(self, record_id: str) -> Any:
        """Every event of the record's stream, oldest first; ``[]`` for a missing or hidden one."""
        try:
            return self._call(records_routes.get_record_history, record_id=record_id)
        except Exception as exc:
            if _missing(exc):
                return []
            raise

    def allowed_actions(self, record_id: str) -> Any:
        """What this principal may do on the record now (``RecordActions``); a hidden record is
        the route's ``record_not_found``."""
        return self._call(
            actions_routes.get_record_actions, principal=self._principal, record_id=record_id
        )

    def workflow_status(self, record_id: str) -> Any:
        return self._call(
            reference_routes.get_workflow_status, principal=self._principal, record_id=record_id
        )

    def links_of(self, record_id: str, *, include_retracted: bool = False) -> Any:
        return self._call(
            links_routes.get_record_links, record_id=record_id, include_retracted=include_retracted
        )

    def link_counts(self, record_ids: Sequence[str]) -> Any:
        ids = list(record_ids)
        counts: dict[str, Any] = {}
        for start in range(0, len(ids), COUNTS_CHUNK):
            counts.update(
                self._call(
                    links_routes.get_link_counts, record_id=ids[start : start + COUNTS_CHUNK]
                )
            )
        return counts

    def list_record_files(self, record_id: str) -> Any:
        """The current files of the record the caller may read; ``[]`` if missing or hidden."""
        row = self.get_record_by_id(record_id)
        if row is None:
            return []
        return self._call(
            files_routes.list_record_files,
            record_id=record_id,
            scope=str(row["scope"]),
            slot=None,
            current_only=True,
        )

    def file_info(self, scope: str, file_id: str) -> Any:
        """One file's metadata (``FileInfo``); a hidden or unknown file raises the route's 404."""
        return self._call(files_routes.get_file_info, file_id=file_id, scope=scope)

    def trace(self, record_id: str, *, depth: int = 2, direction: str = "both") -> TraceNode:
        """The tree of records within ``depth`` link hops (``direction``: both, out or in)."""
        found: TraceNode = self._call(
            links_routes.get_record_trace, record_id=record_id, depth=depth, direction=direction
        )
        return found

    def thread_page(self, record_id: str, *, limit: int = 50, before_seq: int | None = None) -> Any:
        return self._call(
            threads_routes.get_thread, record_id=record_id, limit=limit, before_seq=before_seq
        )

    # --- awp (M3): CWPs, areas, WBS, path of construction, packages ---------------------------

    def list_cwps(self, project: str, **filters: Any) -> Any:
        return self._call(awp_routes.list_cwps, project=project, **filters)

    def get_cwp(self, project: str, number: str) -> Any:
        return self._call(awp_routes.get_cwp, project=project, number=number)

    def list_cwas(self, project: str) -> Any:
        return self._call(awp_routes.list_cwas, project=project)

    def wbs_tree(self, project: str, *, depth: int | None = None) -> Any:
        return self._call(awp_routes.wbs_tree, project=project, depth=depth)

    def get_wbs_node(self, project: str, code: str) -> Any:
        return self._call(awp_routes.get_wbs_node, project=project, code=code)

    def get_path(self, project: str, version: int | None = None) -> Any:
        return self._call(awp_routes.get_path, project=project, version=version)

    def list_path_versions(self, project: str) -> Any:
        return self._call(awp_routes.list_path_versions, project=project)

    def list_packages(self, project: str, *, kind: str | None = None) -> Any:
        return self._call(awp_routes.list_packages, project=project, kind=kind)

    # --- materials (M4): stock, movements, receipts, take-off lines, items, locations ---------

    def list_materials_stock(self, project: str, **filters: Any) -> Any:
        return self._call(materials_routes.list_materials_stock, project=project, **filters)

    def get_materials_lot(self, project: str, key: str) -> Any:
        return self._call(materials_routes.get_materials_lot, project=project, key=key)

    def list_materials_movements(self, project: str, **filters: Any) -> Any:
        return self._call(materials_routes.list_materials_movements, project=project, **filters)

    def list_materials_receipts(self, project: str, **filters: Any) -> Any:
        return self._call(materials_routes.list_materials_receipts, project=project, **filters)

    def get_materials_receipt(self, project: str, number: str) -> Any:
        return self._call(materials_routes.get_materials_receipt, project=project, number=number)

    def list_materials_locations(self, project: str, **filters: Any) -> Any:
        return self._call(materials_routes.list_materials_locations, project=project, **filters)

    def list_materials_mto_lines(self, project: str, **filters: Any) -> Any:
        return self._call(materials_routes.list_materials_mto_lines, project=project, **filters)

    def get_materials_mto_line(self, project: str, key: str) -> Any:
        return self._call(materials_routes.get_materials_mto_line, project=project, key=key)

    def list_materials_items(self, **filters: Any) -> Any:
        return self._call(materials_routes.list_materials_items, **filters)

    def list_materials_item_projects(self, code: str) -> Any:
        return self._call(materials_routes.list_materials_item_projects, code=code)

    # --- iwp (P2-I2): the IWP log and an IWP's page -------------------------------------------

    def list_iwps(self, project: str, **filters: Any) -> Any:
        return self._call(awp_routes.list_iwps, project=project, **filters)

    def get_iwp(self, project: str, number: str) -> Any:
        return self._call(awp_routes.get_iwp, project=project, number=number)

    def list_iwp_scope(self, project: str, number: str, **filters: Any) -> Any:
        return self._call(awp_routes.list_iwp_scope, project=project, number=number, **filters)

    # --- constraints (P2-I2): the constraint log and one constraint's page --------------------

    def _call_viewed(self, route: Callable[..., Any], **params: Any) -> Any:
        """A constraint route: its ``guard(VIEW_WORD)`` runs first, in the request's context. The
        route's ``Reader`` nests that guard, so ``guard_action`` cannot see it: this runs the same
        authorizer checks and then the route's own access-word check (``_view_reader``)."""
        word = "core.constraint.view"  # tl_core.constraints.commands.VIEW_WORD (pinned by a test)
        principal = self._principal

        def run() -> Any:
            self._ctx.authorizer.authorize(principal, word, self._path)
            self._ctx.authorize(principal.actor, word, self._path)
            actor = constraint_routes._view_reader(
                params["project"], self._ctx, principal.actor, principal
            )
            return route(ctx=self._ctx, actor=actor, **params)

        return self._request_context.copy().run(run)

    def list_constraints(self, project: str, **filters: Any) -> Any:
        return self._call_viewed(constraint_routes.list_constraints_api, project=project, **filters)

    def get_constraint(self, project: str, key: str) -> Any:
        return self._call_viewed(constraint_routes.get_constraint_api, project=project, key=key)

    # --- readiness (P2-I2 TW3): one IWP's last readiness evaluation -------------------------------

    def get_iwp_readiness(self, project: str, number: str) -> Any:
        return self._call(awp_routes.get_iwp_readiness, project=project, number=number)

    # --- forms (V3-F3): the routes of ``tl_mod_forms`` behind the web fill page -----------------

    def _call_forms(self, route: Callable[..., Any], within: str | None, **params: Any) -> Any:
        """A forms route: ``guard("forms.read")`` (closed to agents), then the route's own reader
        (``forms.view`` on the company for templates, on ``within`` for the rest), in the request's
        context. The routes name their reader as ``_actor``, which ``guard_action`` cannot see."""
        principal = self._principal

        def run() -> Any:
            self._ctx.authorizer.authorize(principal, forms_routes.READ_ACTION, self._path)
            self._ctx.authorize(principal.actor, forms_routes.READ_ACTION, self._path)
            if within is None:
                actor = forms_routes._template_reader(  # pyright: ignore[reportPrivateUsage]
                    self._ctx, principal.actor, principal
                )
            else:
                actor = forms_routes._project_reader(  # pyright: ignore[reportPrivateUsage]
                    self._ctx, principal.actor, principal, within
                )
            return route(ctx=self._ctx, _actor=actor, **params)

        return self._request_context.copy().run(run)

    def list_form_templates(
        self,
        *,
        state: str | None = None,
        intake: str | None = None,
        limit: int = 500,
        offset: int = 0,
    ) -> Any:
        return self._call_forms(
            forms_routes.list_form_templates,
            None,
            state=state,
            intake=intake,
            limit=limit,
            offset=offset,
        )

    def get_form_template_version(
        self, key: str, version: int, projection: str | None = None
    ) -> Any:
        """The JSON body of the route (the detail, or ``surveyjs`` or ``jsonschema``)."""
        stub = Request({"type": "http", "headers": []})  # no ``If-None-Match``: never a 304
        answer = self._call_forms(
            forms_routes.get_form_template_version,
            None,
            key=key,
            version=version,
            request=stub,
            projection=projection,
        )
        return json.loads(bytes(answer.body))

    def get_form_for_record(self, project: str, key: str, stage: str | None = None) -> Any:
        return self._call_forms(
            forms_routes.get_form_for_record, project, key=key, project=project, stage=stage
        )

    def list_form_submissions(self, project: str, **filters: Any) -> Any:
        return self._call_forms(
            forms_routes.list_form_submissions, project, project=project, **filters
        )

    def get_form_submission(self, project: str, key: str) -> Any:
        return self._call_forms(forms_routes.get_form_submission, project, key=key, project=project)

    def list_my_forms(self, project: str, *, limit: int = 100, offset: int = 0) -> Any:
        return self._call_forms(
            forms_routes.list_my_forms, project, project=project, limit=limit, offset=offset
        )

    # --- people names and the settings that choose them (U1b, SW1) ------------------------------

    def get_setting(self, key: str, *, project: str | None = None) -> Any:
        """One setting as seen at ``project`` (the labels read ``ui.people_source``). The route's
        ``user`` layer is not offered: a page never reads another person's layer."""
        return self._call(settings_routes.get_setting, key=key, project=project, user=None)

    def project_people(self, project: str) -> Any:
        """The names of the people on a project: the route's own answer for this caller (a caller
        not on the project, and no admin, gets the caller alone, as for a missing project)."""
        return self._call(auth_routes.people_of_project, project=project, me=self._principal)

    # --- requisitions (P2-VP1): the requisition log, the work order log and their records -------

    def _call_requisitions(self, route: Callable[..., Any], **params: Any) -> Any:
        """A requisitions route: its ``guard(requisitions.view)`` runs first, in the request's
        context. The route's ``Reader`` nests that guard, so ``guard_action`` cannot see it: this
        runs the same authorizer checks and then the route's own access-word check
        (``_view_reader``: ``requisitions.view`` on the project)."""
        word = requisitions_routes.VIEW_WORD
        principal = self._principal

        def run() -> Any:
            self._ctx.authorizer.authorize(principal, word, self._path)
            self._ctx.authorize(principal.actor, word, self._path)
            actor = requisitions_routes._view_reader(  # pyright: ignore[reportPrivateUsage]
                params["project"], self._ctx, principal.actor, principal
            )
            return route(ctx=self._ctx, actor=actor, **params)

        return self._request_context.copy().run(run)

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
        """The requisitions a viewer may read, by key; ``for_key`` is the IWP or CWP they serve."""
        found: RequisitionList = self._call_requisitions(
            requisitions_routes.list_requisitions,
            project=project,
            kind=kind,
            state=state,
            requester=requester,
            for_=for_key,
            limit=limit,
        )
        return found

    def get_requisition(self, project: str, key: str) -> RequisitionDetailBody:
        """One requisition with its kind fields and its work order (or None)."""
        found: RequisitionDetailBody = self._call_requisitions(
            requisitions_routes.get_requisition, project=project, key=key
        )
        return found

    def list_work_orders(
        self,
        project: str,
        *,
        state: str | None = None,
        assigned_to: str | None = None,
        limit: int = 200,
    ) -> WorkOrderList:
        """The work orders a viewer may read, by key."""
        found: WorkOrderList = self._call_requisitions(
            requisitions_routes.list_work_orders,
            project=project,
            state=state,
            assigned_to=assigned_to,
            limit=limit,
        )
        return found

    def get_work_order(self, project: str, key: str) -> WorkOrderDetailBody:
        """One work order with the key of its requisition."""
        found: WorkOrderDetailBody = self._call_requisitions(
            requisitions_routes.get_work_order, project=project, key=key
        )
        return found

    # --- the route and assign modules (P2-RT1): travelers, assignments and my work today -------

    def _call_view(
        self, route: Callable[..., Any], reader: Callable[..., str], word: str, **params: Any
    ) -> Any:
        """A route read of a module (``route.view``, ``assign.view``): the ``guard`` of its
        ``reader``, whose action is ``word`` (a closed one where agents may not read),
        runs first, in the request's context. The route's ``Reader`` nests that guard, so
        ``guard_action`` cannot see it: this runs the same authorizer checks and then the route
        module's own access-word check (its public ``view_reader``)."""
        principal = self._principal

        def run() -> Any:
            self._ctx.authorizer.authorize(principal, word, self._path)
            self._ctx.authorize(principal.actor, word, self._path)
            actor = reader(params["project"], self._ctx, principal.actor, principal)
            return route(ctx=self._ctx, actor=actor, **params)

        return self._request_context.copy().run(run)

    def list_travelers(
        self,
        project: str,
        *,
        state: str | None = None,
        subject_key: str | None = None,
        limit: int = 200,
    ) -> TravelerPage:
        """The travelers a viewer may read, by key; hidden ones are left out."""
        found: TravelerPage = self._call_view(
            route_routes.list_travelers,
            route_routes.view_reader,
            route_routes.VIEW_WORD,
            project=project,
            state=state,
            subject_key=subject_key,
            limit=limit,
        )
        return found

    def get_traveler(self, project: str, key: str) -> TravelerDetail:
        """One traveler with its steps; a hidden or missing one raises the route's 404."""
        found: TravelerDetail = self._call_view(
            route_routes.get_traveler,
            route_routes.view_reader,
            route_routes.VIEW_WORD,
            project=project,
            key=key,
        )
        return found

    def preview_reconfiguration(
        self, project: str, key: str, target_version: int | None = None
    ) -> ReconfigurationPreview:
        """What a reconfigure of one traveler would do (``route.view``, no agent); a hidden or
        missing one raises the route's 404, a refused plan the command's own error."""
        found: ReconfigurationPreview = self._call_view(
            route_routes.preview_reconfiguration,
            route_routes.reconfiguration_reader,
            route_routes.RECONFIGURATION_ACTION,
            project=project,
            key=key,
            target_version=target_version,
        )
        return found

    def list_reconfiguration_due(
        self, project: str, *, after: str | None = None, limit: int = 50
    ) -> DuePage:
        """The travelers behind their route, by key (``route.view``, no agent), a page of at most
        ``limit`` the viewer may read; ``next`` is the last key examined, ``None`` at the end."""
        found: DuePage = self._call_view(
            route_routes.list_reconfiguration_due,
            route_routes.reconfiguration_reader,
            route_routes.RECONFIGURATION_ACTION,
            project=project,
            after=after,
            limit=limit,
        )
        return found

    def list_assignments(
        self,
        project: str,
        *,
        state: str | None = None,
        assignee: str | None = None,
        on: date | None = None,
        limit: int = 200,
    ) -> AssignmentPage:
        """The assignments a viewer may read, by key; hidden ones are left out."""
        found: AssignmentPage = self._call_view(
            assign_routes.list_assignments,
            assign_routes.view_reader,
            assign_routes.VIEW_WORD,
            project=project,
            state=state,
            assignee=assignee,
            on=on,
            limit=limit,
        )
        return found

    def get_assignment(self, project: str, key: str) -> AssignmentDetail:
        """One assignment with its lines; a hidden or missing one raises the route's 404."""
        found: AssignmentDetail = self._call_view(
            assign_routes.get_assignment,
            assign_routes.view_reader,
            assign_routes.VIEW_WORD,
            project=project,
            key=key,
        )
        return found

    def assignment_acts(
        self, project: str, rows: Sequence[AssignmentRow]
    ) -> dict[str, tuple[str, ...]]:
        """By key, the acts the caller may do now; ``rows`` came from a
        read above, so they are the caller's to see."""
        return assign_routes.acts_of(self._ctx, project, list(rows), self._principal.actor)

    def open_step_keys(self, project: str, traveler_id: str) -> frozenset[str]:
        """The step keys of a traveler read above that are on open work."""
        return assign_routes.open_step_keys(self._ctx, project, traveler_id)

    def working_steps(self, project: str, traveler_id: str) -> dict[str, str]:
        """By step key of a traveler read above, the assignment the caller may record it under."""
        actor = self._principal.actor
        return assign_routes.working_steps(self._ctx, project, traveler_id, actor)

    def my_work_today(self, project: str, *, today: date | None = None) -> list[AssignmentDetail]:
        """The caller's open work whose window holds ``today`` (the server date when absent)."""
        found: list[AssignmentDetail] = self._call_view(
            assign_routes.my_work_today,
            assign_routes.my_work_reader,
            assign_routes.MY_WORK_ACTION,
            project=project,
            today=today,
        )
        return found

    # --- models (P2-VP2) ---

    def _call_models(self, route: Callable[..., Any], **params: Any) -> Any:
        """A models route: its ``guard(models.view)`` runs first, in the request's context. The
        route's ``Reader`` nests that guard, so this runs the same authorizer checks and then the
        route's own access-word check (``_view_reader``: ``models.view`` on the project)."""
        word = models_routes.VIEW_WORD
        principal = self._principal

        def run() -> Any:
            self._ctx.authorizer.authorize(principal, word, self._path)
            self._ctx.authorize(principal.actor, word, self._path)
            actor = models_routes._view_reader(  # pyright: ignore[reportPrivateUsage]
                params["project"], self._ctx, principal.actor, principal
            )
            return route(ctx=self._ctx, actor=actor, **params)

        return self._request_context.copy().run(run)

    def list_models(
        self,
        project: str,
        *,
        status: Literal["active", "retired"] | None = None,
        storage: Literal["stored", "external"] | None = None,
        limit: int = 50,
        after: str | None = None,
    ) -> list[ModelBody]:
        """The models a viewer may read, oldest first, one page (no total)."""
        found: list[ModelBody] = self._call_models(
            models_routes.list_models,
            project=project,
            status=status,
            storage=storage,
            limit=limit,
            after=after,
        )
        return found

    def get_model(self, project: str, model_id: str) -> ModelDetail:
        """One model with its revisions and scopes, as the viewer may read them."""
        found: ModelDetail = self._call_models(
            models_routes.get_model, project=project, model_id=model_id
        )
        return found

    # --- locations (P2-MOD2) ---

    def locations(
        self,
        record_id: str,
        *,
        kinds: Sequence[Literal["model", "drawing"]] | None = None,
        limit: int = 20,
        cursor: str | None = None,
    ) -> LocationsBody:
        """Where a record sits for this viewer: one page (no total). The route function runs, so a
        hidden record, a missing word and a bad cursor raise what the route answers."""
        found: LocationsBody = self._call(
            locations_routes.get_record_locations,
            principal=self._principal,
            record_id=record_id,
            kinds=list(kinds) if kinds else None,
            limit=limit,
            cursor=cursor,
        )
        return found

    def referrers(self, project: str, fragment: str, cursor: str | None = None) -> ReferrersBody:
        """The records this viewer may read that sit at a model fragment, one page of 50 (no total).

        Same answers as ``ClientInterface.referrers``: raises ``FragmentMalformed`` when the
        grammar refuses the fragment, ``FragmentNotAvailable`` for every other refusal (a hidden
        or missing model, navigation off for the reader, an agent), ``BadCursor`` for a bad
        cursor, ``ForbiddenError`` without ``models.view`` and ``LocatorUnavailable`` when no
        cursor key was given. The route's guard runs first, as ``_call`` does; the key comes
        from the constructor (``referrers_key``), never from the request."""
        action = guard_action(locations_routes.get_referrers)
        principal = self._principal
        key = self._referrers_key

        def run() -> ReferrersBody:
            if action is not None:
                self._ctx.authorizer.authorize(principal, action, self._path)
                self._ctx.authorize(principal.actor, action, self._path)
            with self._ctx.backend(True) as uow:
                return locations_routes.read_referrers(
                    uow, principal, project, fragment, cursor, key
                )

        return self._request_context.copy().run(run)

    # --- the registers of the kit modules (P2-KIT-S10) --------------------------------------

    def my_roles(self, project: str) -> Any:
        """The caller's own roles per module on ``project`` (``company`` or ``project:<id>``)."""
        return self._call(auth_routes.my_roles, me=self._principal, project=project)

    def _call_registers(self, route: Callable[..., Any], **params: Any) -> Any:
        """A register route: ``guard("document.read")``, then the route with the caller as its
        ``holder`` (it checks the register's own word). The route names no ``actor``, so
        ``guard_action`` cannot see its guard."""
        principal = self._principal

        def run() -> Any:
            self._ctx.authorizer.authorize(principal, "document.read", self._path)
            self._ctx.authorize(principal.actor, "document.read", self._path)
            return route(ctx=self._ctx, holder=holder_for_principal(principal), **params)

        return self._request_context.copy().run(run)

    def list_registers(self, project: str) -> Any:
        """The registers whose view word the caller holds on the project."""
        return self._call_registers(register_routes.list_registers, project=project)

    def list_register(
        self,
        project: str,
        slug: str,
        *,
        list_name: str = "all",
        filters: Mapping[str, str] | None = None,
        limit: int = 200,
        offset: int = 0,
    ) -> Any:
        """One page of a register (``KitPage``)."""
        return self._call_registers(
            register_routes.list_register,
            project=project,
            slug=slug,
            list_name=list_name,
            filters=[f"{n}:{v}" for n, v in (filters or {}).items()],
            limit=limit,
            offset=offset,
        )

    def get_register_record(
        self, project: str, slug: str, key: str, *, sections: bool = True
    ) -> Any:
        """One record with its child rows (``KitDetail``); missing or hidden raises."""
        return self._call_registers(
            register_routes.get_register_record,
            project=project,
            slug=slug,
            key=key,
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
        """The visible rows that match as csv or jsonl text."""
        answer = self._call_registers(
            register_routes.export_register,
            project=project,
            slug=slug,
            format_=fmt,
            list_name=list_name,
            filters=[f"{n}:{v}" for n, v in (filters or {}).items()],
        )
        return bytes(answer.body).decode()

    def register_options(self, project: str, command: str, field: str, *, query: str = "") -> Any:
        """The records a command's input may name (``RecordOption``)."""
        return self._call_registers(
            register_routes.list_register_options,
            project=project,
            slug=register_routes.command_slug(command),
            command=command,
            field=field,
            q=query,
        )

    # --- inspections, permits and the feed (P2-WEB A-T02): read mirrors ------------------------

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
    ) -> inspection_views.InspectionPage:
        """The inspections a viewer may read, by key; hidden ones are left out."""
        found: inspection_views.InspectionPage = self._call_view(
            insp_routes.list_inspections,
            punch_routes._view_reader,
            "document.read",
            project=project,
            state=state,
            point=point,
            area=area,
            inspector=inspector,
            subject=subject,
            for_=for_key,
            limit=limit,
        )
        return found

    def get_inspection(self, project: str, key: str) -> inspection_views.InspectionDetail:
        """One inspection with its answers; a hidden or missing one raises the route's 404."""
        found: inspection_views.InspectionDetail = self._call_view(
            insp_routes.get_inspection,
            punch_routes._view_reader,
            "document.read",
            project=project,
            key=key,
            principal=self._principal,
        )
        return found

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
        """The permits a viewer may read, by key; hidden ones are left out."""
        found: permit_views.PermitPage = self._call_view(
            permits_routes.list_permits,
            permits_routes._view_reader,
            "document.read",
            project=project,
            state=state,
            permit_kind=permit_kind,
            area=area,
            holder=holder,
            limit=limit,
            offset=offset,
        )
        return found

    def get_permit_board(
        self, project: str, *, area: str | None = None
    ) -> permit_views.PermitBoard:
        """The live permits of a project by area, as the board route answers them."""
        found: permit_views.PermitBoard = self._call_view(
            permits_routes.get_permit_board,
            permits_routes._view_reader,
            "document.read",
            project=project,
            area=area,
        )
        return found

    def get_permit(self, project: str, key: str) -> permit_views.PermitDetail:
        """One permit with its fields; a hidden or missing one raises the route's 404."""
        found: permit_views.PermitDetail = self._call_view(
            permits_routes.get_permit,
            permits_routes._view_reader,
            "document.read",
            project=project,
            key=key,
            principal=self._principal,
        )
        return found

    def list_gas_tests(self, project: str, permit_key: str) -> list[permit_iso_views.GasRow]:
        """The gas tests of one permit, newest first (the JSON list, not the export text)."""
        found: list[permit_iso_views.GasRow] = self._call_view(
            permits_routes.list_gas_tests,
            permits_routes._view_reader,
            "document.read",
            project=project,
            key=permit_key,
            fmt=None,
        )
        return found

    def feed_page(
        self,
        scope: str,
        *,
        record_id: str | None = None,
        include_linked: bool = False,
        tag: str | None = None,
        item_type: str | None = None,
        limit: int = 50,
        before_seq: int | None = None,
    ) -> FeedPage:
        """One page of a scope's feed, newest first, as ``GET /feed`` answers it."""
        found: FeedPage = self._call(
            feed_routes.get_feed,
            scope=scope,
            record_id=record_id,
            include_linked=include_linked,
            tag=tag,
            item_type=item_type,
            limit=limit,
            before_seq=before_seq,
        )
        return found

    # --- the office pages (P2-WEB B): proposals, weeks, commercial, tags, schedules ---------------

    def list_proposals(
        self,
        scope: str,
        *,
        status: ProposalStatus = "pending",
        all_statuses: bool = False,
        limit: int = 200,
    ) -> list[ProposalView]:
        """Proposals of a scope, oldest first; the route's viewer filter applies."""
        found: list[ProposalView] = self._call(
            proposals_routes.list_proposals,
            scope=scope,
            status=status,
            agent=None,
            all_statuses=all_statuses,
            limit=limit,
        )
        return found

    def get_proposal(self, proposal_id: str, *, scope: str) -> ProposalView:
        found: ProposalView = self._call(
            proposals_routes.get_proposal, proposal_id=proposal_id, scope=scope
        )
        return found

    def list_weekly_plans(self, project: str, *, limit: int = 60) -> list[week_views.WeekRow]:
        found: list[week_views.WeekRow] = self._call(
            awp_week_routes.list_weekly_plans, project=project, limit=limit
        )
        return found

    def get_weekly_plan(self, project: str, week: str) -> week_views.WeekDetail:
        found: week_views.WeekDetail = self._call(
            awp_week_routes.get_weekly_plan, project=project, week=week
        )
        return found

    def list_miss_reasons(self, project: str) -> list[str]:
        found: list[str] = self._call(awp_week_routes.list_miss_reasons, project=project)
        return found

    def get_awp_look_ahead(
        self, project: str, schedule: str, *, snapshot: int | None = None, weeks: int = 4
    ) -> LookAheadBody:
        """The route's body model, unchanged (the terminal's client converts it to its view)."""
        found: LookAheadBody = self._call(
            awp_week_routes.get_awp_look_ahead,
            project=project,
            schedule=schedule,
            snapshot=snapshot,
            weeks=weeks,
        )
        return found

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
        found: reports_commercial.CommercialRegister = self._call(
            correspondence_routes.list_commercial,
            project=project,
            subtype=subtype,
            state=state,
            only_open=only_open,
            time_bars_only=time_bars_only,
            limit=limit,
        )
        return found

    def get_commercial(
        self, project: str, number: str
    ) -> correspondence_domain_views.CommercialView:
        found: correspondence_domain_views.CommercialView = self._call(
            correspondence_routes.get_commercial, project=project, number=number
        )
        return found

    def list_tags(
        self,
        project: str,
        *,
        class_code: str | None = None,
        status: str | None = None,
        mnemonic: str | None = None,
        area: str | None = None,
        number_status: Literal["ok", "violation"] | None = None,
        include_ended: bool = False,
        limit: int = 1000,
        offset: int = 0,
    ) -> list[TagOut]:
        found: list[TagOut] = self._call(
            engineering_routes.list_tags,
            project=project,
            class_code=class_code,
            status=status,
            mnemonic=mnemonic,
            area=area,
            number_status=number_status,
            include_ended=include_ended,
            limit=limit,
            offset=offset,
        )
        return found

    def get_tag(self, project: str, number: str) -> TagDetail:
        found: TagDetail = self._call(engineering_routes.get_tag, project=project, number=number)
        return found

    def list_schedules(self, project: str) -> list[schedule_views.ScheduleView]:
        found: list[schedule_views.ScheduleView] = self._call(
            schedule_routes.list_schedules, project=project
        )
        return found
