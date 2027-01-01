"""What a draft changes: the trial schema, the classification and the impact (brief 27.4, 27.5).

Everything here answers "what if" and writes nothing. ``analyse`` is what ``AnalyseSchemaPackage``
stores; ``project_impact`` is what an adopter reads before pinning a version. Both need the
process schema provider (``DirectorySchemaProvider``): the registry of packages in force is its.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from datetime import date, timedelta
from typing import Any

from sqlalchemy import Connection, text
from tl_core import confidentiality
from tl_core.auth.access_words import load_access_words
from tl_core.forms.message import message_problems, numbering_code_problem
from tl_core.forms.registry import UNCHECKED_STEP_KINDS
from tl_core.forms.rules import validate_questions
from tl_core.forms.types import FORMAT_3
from tl_core.modules import load_modules
from tl_core.numbering.config import get_numbering
from tl_core.routes import condition_problems
from tl_core.schema_provider import DirectorySchemaProvider, get_provider
from tl_schema.classify import ClassificationReport, classify_packages
from tl_schema.compile import SchemaCompileError
from tl_schema.effective import EffectiveSchema
from tl_schema.lint import LintIssue, lint_documents
from tl_schema.packages import PackageDoc, RouteDef, version_tuple
from tl_schema.registry import PackageError, PackageRegistry, parse_package

from tl_mod_schemareg.errors import InvalidSchemaPackageError
from tl_mod_schemareg.impact import impact_report
from tl_mod_schemareg.impact_types import ImpactFacts, ImpactReport, Reference, RouteReach
from tl_mod_schemareg.limits import MAX_CONTENT_BYTES, MAX_PROJECT, WAIVER_MAX_DAYS

_PROJECT = re.compile(r"[A-Za-z0-9_.-]+")
_PATH = re.compile(r"psets\.[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+")
#: The codes of ``classify`` for a route change that reaches travelers already made.
_ROUTE_CODES = frozenset({"route_changed", "route_removed", "route_version_added"})
#: The open travelers of a scope, by the route they are on, that ``due`` of
#: ``tl_mod_route.reconfigure_reads`` would take: read from its tables, as schemareg does not
#: depend on the route module. Not of an issue or a system, and not long.
_TRAVELERS = (
    "SELECT t.route_package, t.route_id, t.route_version, COUNT(*) AS n "
    "FROM cur_route_traveler t JOIN cur_core_record r ON r.id = t.id "
    "LEFT JOIN cur_core_subject ss ON ss.id = t.subject_id "
    "LEFT JOIN cur_core_record up ON up.id = ss.subject_id "
    "WHERE r.scope = :scope AND r.voided = :no "
    "AND COALESCE(r.status, 'Open') IN ('Open', 'In progress') "
    "AND t.subject_type NOT IN ('quality.Issue', 'completions.System') AND up.id IS NULL "
    "AND {visible} GROUP BY t.route_package, t.route_id, t.route_version"
)


@dataclass(frozen=True)
class Analysis:
    """The two reports of one draft, and what they were made against."""

    base_ref: str | None
    classification: ClassificationReport
    impact: ImpactReport


def provider() -> DirectorySchemaProvider:
    """The process schema provider, which must keep a package registry."""
    found = get_provider()
    if not isinstance(found, DirectorySchemaProvider):
        raise InvalidSchemaPackageError("this process has no package registry to compare with")
    return found


def parse_content(content: str) -> PackageDoc:
    """The package a text holds. Raises ``InvalidSchemaPackageError`` (size, YAML, shape)."""
    if len(content.encode("utf-8")) > MAX_CONTENT_BYTES:
        raise InvalidSchemaPackageError(
            f"the package is larger than {MAX_CONTENT_BYTES} bytes; split it or trim it"
        )
    try:
        doc = parse_package(content, source="package")
    except PackageError as exc:
        raise InvalidSchemaPackageError(str(exc)) from exc
    if doc.project is not None and (
        _PROJECT.fullmatch(doc.project) is None or len(doc.project) > MAX_PROJECT
    ):
        raise InvalidSchemaPackageError(f"project {doc.project!r} is not a usable project id")
    return doc


def package_waiver_problems(doc: PackageDoc, today: date) -> list[str]:
    """Why the waivers a package declares break the rules of a waiver (FANOUT D5).

    A waiver asked for through ``RequestWaiver`` ends on a date at most 366 days ahead. A waiver
    that a package carries must too: without an expiry it would relax a property for ever, and
    without a limit it would do so for years, with none of the approval a request goes through.
    """
    if doc.conformance is None:
        return []
    last = today + timedelta(days=WAIVER_MAX_DAYS)
    found: list[str] = []
    for waiver in doc.conformance.waivers:
        if waiver.expires is None:
            found.append(f"the waiver for {waiver.path} has no expiry")
        elif waiver.expires > last:
            found.append(f"the waiver for {waiver.path} ends after {last.isoformat()}")
    return found


def scope_of(doc: PackageDoc) -> str:
    """``company`` for a company package, ``project:<id>`` for the others."""
    return "company" if doc.kind == "company" else f"project:{doc.project}"


def base_of(registry: PackageRegistry, doc: PackageDoc) -> PackageDoc | None:
    """The highest version of the package below ``doc`` that is in force (file or published)."""
    below = [
        v for v in registry.versions(doc.package) if version_tuple(v) < version_tuple(doc.version)
    ]
    return registry.get(doc.package, below[-1]) if below else None


def lint_errors(doc: PackageDoc) -> list[LintIssue]:
    """The error-level lint issues of the package on its own: the lint rules of ``tl_schema`` and,
    for the ``when`` of a route step, the condition grammar of ``tl_core`` (R007), for its
    ``sign`` the access words (R008), the rules of
    the stage forms of a permit kind (K004 to K007) and of the forms themselves (F005)."""
    found = [issue for issue in lint_documents([doc]) if issue.severity == "error"]
    for route in doc.routes:
        for step in route.steps:
            if step.when is None:
                continue
            path = f"routes.{route.id}.v{route.version}.steps.{step.key}.when"
            for message in condition_problems(step.when, label=f"step {step.key}"):
                found.append(LintIssue("error", "R007", doc.key(), path, message))
        found.extend(_sign_issues(doc, route))
    found.extend(_form_field_issues(doc))
    found.extend(_kind_form_issues(doc))
    return found


def _sign_issues(doc: PackageDoc, route: RouteDef) -> list[LintIssue]:
    """R008: a step's ``sign`` is a controller word of the module of the route's record type
    (ADR-0051 d3), never on a scope item route and never beside ``inspection``; and the route of a
    nonconformance or a corrective action ends in a signed plain step ``close``."""
    found: list[LintIssue] = []
    record_type = route.applies_to.record_type
    module = record_type.split(".")[0]
    words = load_access_words()
    for step in route.steps:
        if step.sign is None:
            continue
        path = f"routes.{route.id}.v{route.version}.steps.{step.key}.sign"
        problems: list[str] = []
        if record_type == "awp.ScopeItem":
            problems.append(f"routes: step {step.key} of a scope item route cannot name sign")
        elif step.sign.split(".")[0] != module or words.get(step.sign) != "controller":
            problems.append(
                f"routes: step {step.key} names a sign word that is not a controller word of "
                "its module"
            )
        if step.inspection is not None:
            problems.append(
                f"routes: step {step.key} is signed by its inspection's verification and names "
                "no sign"
            )
        found.extend(LintIssue("error", "R008", doc.key(), path, m) for m in problems)
    applies = route.applies_to
    if applies.record_type == "quality.Issue" and applies.subtype in ("ncr", "car", None):
        if not _ends_in_signed_close(route):
            path = f"routes.{route.id}.v{route.version}.steps"
            message = (
                "routes: a route of a nonconformance or a corrective action ends in a signed "
                'plain step "close"'
            )
            found.append(LintIssue("error", "R008", doc.key(), path, message))
    return found


def _ends_in_signed_close(route: RouteDef) -> bool:
    """``close`` is in every traveler (no ``when``), signed, with no inspection, and it is the one
    step that no other step follows. A step follows those it names in ``after``; a gate follows
    every earlier step, and every later step follows a gate."""
    followed: set[str] = set()
    earlier: list[str] = []
    gates: list[str] = []
    for step in route.steps:
        followed.update(step.after, gates, earlier if step.gate else ())
        earlier.append(step.key)
        if step.gate:
            gates.append(step.key)
    close = next((s for s in route.steps if s.key == "close"), None)
    return (
        close is not None
        and close.sign is not None
        and close.inspection is None
        and close.when is None
        and [k for k in earlier if k not in followed] == ["close"]
    )


def _form_field_issues(doc: PackageDoc) -> list[LintIssue]:
    """F005: the rules of a form that need ``tl_core`` (the questions at format 3, the message check
    when the form lists ``message``, a numbering code that is another record type's key)."""
    found: list[LintIssue] = []
    taken = {pattern.type_code for pattern in get_numbering().all()}
    for form in doc.forms:
        base = f"forms.{form.form_code}.v{form.version}"
        problems = validate_questions(form.fields, fmt=FORMAT_3)
        if "message" in form.channels:
            problems += message_problems(form.fields, answer_class=form.answer_class)
        for problem in problems:
            head = problem.split(":", 1)[0]
            where = f"{base}.fields.{head}" if " " not in head else f"{base}.fields"
            found.append(LintIssue("error", "F005", doc.key(), where, f"forms: {problem}"))
        clash = numbering_code_problem(form.numbering_code, taken)
        if clash is not None and form.numbering_code in taken:  # the shape of a code is F004
            found.append(
                LintIssue("error", "F005", doc.key(), f"{base}.numbering_code", f"forms: {clash}")
            )
    return found


#: The ids the request form of a permit kind holds (ADR-0081 decision 2) and the kind of each.
_REQUEST_IDS: tuple[tuple[str, str], ...] = (
    ("for_record", "record"),
    ("area", "text"),
    ("work", "text"),
    ("window", "choice"),
)
_REQUEST_SUBJECTS = ("awp.IWP", "awp.ScopeItem")
_WINDOW_CHOICES = ["next_shift", "this_shift"]  # sorted
#: ``IssuePermit.precautions`` takes at most this many ticks (``commands.MAX_TICKS``).
_MAX_PRECAUTIONS = 20
_ANSWER_CLASSES_OPEN = (None, "internal")


def _kind_form_issues(doc: PackageDoc) -> list[LintIssue]:
    """K004 to K007: the rules of the stage forms of a permit kind that need the form rules of
    ``tl_core`` (``K001`` to ``K003``, the flags and the names, are lint). A stage form that is not
    in the package is K003 and is not looked at here."""
    found: list[LintIssue] = []
    by_code = {form.form_code: form for form in doc.forms}
    for kind in doc.permit_kinds:

        def bad(rule: str, stage: str, message: str, code: str = kind.code) -> None:
            path = f"permits.kinds.{code}.forms.{stage}"
            found.append(
                LintIssue("error", rule, doc.key(), path, f"permit kind {code}: {message}")
            )

        request = by_code.get(kind.forms.request)
        if request is not None:
            by_id = {str(f.get("id")): f for f in request.fields}
            for fid, want in _REQUEST_IDS:
                field = by_id.get(fid)
                if field is None:
                    bad("K004", "request", f"the request form has no question {fid}")
                elif field.get("kind") != want:
                    bad("K004", "request", f"{fid} must be a {want} question")
                elif fid == "for_record" and _lookup_of(field) not in _REQUEST_SUBJECTS:
                    bad("K004", "request", "for_record must look up awp.IWP or awp.ScopeItem")
                elif fid == "window" and sorted(field.get("choices") or []) != _WINDOW_CHOICES:
                    bad("K004", "request", "window must offer this_shift and next_shift only")
        issue = by_code.get(kind.forms.issue)
        if issue is not None:
            for field in issue.fields:
                fid = field.get("id")
                if field.get("kind") != "yes_no_na":
                    bad("K005", "issue", f"{fid}: an issue form holds yes_no_na questions only")
                elif field.get("required") is not True or field.get("fails_when") != "no":
                    bad("K005", "issue", f"{fid}: a precaution is required and fails on no")
            if len(issue.fields) > _MAX_PRECAUTIONS:
                bad("K005", "issue", f"an issue form has at most {_MAX_PRECAUTIONS} questions")
        stages = (
            ("request", kind.forms.request),
            ("issue", kind.forms.issue),
            ("sign_on", kind.forms.sign_on),
            ("hand_back", kind.forms.hand_back),
        )
        for stage, code in stages:
            form = by_code.get(code) if code is not None else None
            if form is not None and form.answer_class not in _ANSWER_CLASSES_OPEN:
                bad("K006", stage, f"the {stage} form has answer class {form.answer_class}")
            # an issue form is yes_no_na only (K005); the other stages check no lookup and no file
            if form is None or stage == "issue":
                continue
            for field in form.fields:
                fid, want = field.get("id"), field.get("kind")
                if want in UNCHECKED_STEP_KINDS and not (
                    stage == "request" and fid == "for_record"
                ):
                    bad("K007", stage, f"{fid}: the {stage} form cannot hold a {want} question")
    return found


def _lookup_of(field: dict[str, Any]) -> object:
    """The record type a ``record`` question looks up, or ``None``."""
    lookup = field.get("lookup")
    return lookup.get("record_type") if isinstance(lookup, dict) else None


def trial_schemas(doc: PackageDoc) -> tuple[EffectiveSchema | None, EffectiveSchema, str]:
    """``(schema before, schema with the package published, scope)``.

    Raises ``InvalidSchemaPackageError`` when the package does not fit (a name taken, a dependency
    missing, a rule of the schema compiler broken).
    """
    held = provider()
    scope = scope_of(doc)
    registry = held.registry()
    if registry.origin(doc.package, doc.version) is not None:
        raise InvalidSchemaPackageError(f"{doc.key()} is already in force in this registry")
    try:
        before: EffectiveSchema | None = held.effective(scope)
    except (PackageError, SchemaCompileError):
        before = None
    try:
        after = held.trial(scope, [doc])
    except (PackageError, SchemaCompileError) as exc:
        raise InvalidSchemaPackageError(f"{doc.key()} does not compose: {exc}") from exc
    return before, after, scope


def _property_paths(schema: EffectiveSchema | None) -> set[str]:
    if schema is None:
        return set()
    return {
        f"psets.{name}.{prop.relative_key()}"
        for name, pset in schema.psets.items()
        for prop in pset.all_properties()
    }


def gather_facts(conn: Connection, scope: str, *schemas: EffectiveSchema | None) -> ImpactFacts:
    """Value counts and references for the property paths of the given schemas.

    Counts are of the records the lowest reader may read (ADR-0016): the report is stored in the
    ledger for every reader, so it must not count what they cannot see.
    """
    wanted: set[str] = set()
    for schema in schemas:
        wanted |= _property_paths(schema)
    clause, params = confidentiality.not_hidden("record_id", confidentiality.LOWEST)
    scoped = "" if scope == "company" else " AND scope = :scope"
    if scope != "company":
        params = {**params, "scope": scope}
    rows = conn.execute(
        text(
            f"SELECT path, COUNT(DISTINCT record_id) AS n FROM cur_pset_values "
            f"WHERE {clause}{scoped} GROUP BY path"
        ),
        params,
    )
    counts = {str(r.path): int(r.n) for r in rows if str(r.path) in wanted}
    return ImpactFacts(value_counts=counts, references=find_references(conn, wanted))


#: ``(kind, name column, text columns, table)`` of the stored things that can name a path.
_SCANNED: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
    ("rule", "key", ("when_json", "condition", "then_json"), "cur_rule"),
    ("enricher", "name", ("when_json", "properties_json"), "cur_enricher"),
    (
        "action",
        "name",
        ("applies_to_json", "parameters_json", "executor_config_json"),
        "cur_action_definition",
    ),
    ("mapping", "code", ("mapping_json",), "cur_documents_document_schema"),
    ("endpoint", "endpoint_id", ("definition_json",), "cur_inbound_endpoint_version"),
)
#: Reports of the platform and the property sets they read (a static list: reports are code).
REPORTS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("tag conformance report (tl tag report)", ("psets.",)),
)


def find_references(conn: Connection, wanted: set[str]) -> list[Reference]:
    """Things that name one of the ``wanted`` paths, found by reading what is stored."""
    found: list[Reference] = []
    for kind, name_column, columns, table in _SCANNED:
        select = ", ".join(f"CAST({c} AS TEXT) AS c{i}" for i, c in enumerate(columns))
        try:
            rows = conn.execute(
                text(f"SELECT {name_column} AS name, {select} FROM {table} LIMIT 5000")
            )
        except Exception:  # noqa: BLE001 - a ledger made before the table existed has no references
            continue
        for row in rows:
            body = " ".join(str(v) for v in row[1:] if v is not None)
            for path in sorted(set(_PATH.findall(body)) & wanted):
                found.append(Reference(kind=kind, name=str(row[0]), path=path))  # type: ignore[arg-type]
    for name, prefixes in REPORTS:
        for path in sorted(p for p in wanted if p.startswith(prefixes)):
            found.append(Reference(kind="report", name=name, path=path))
    return found


def route_reaches(
    conn: Connection, scope: str, old: PackageDoc, new: PackageDoc
) -> list[RouteReach]:
    """The route versions that moving ``scope`` from ``old`` to ``new`` (two editions of one
    package, in either order) changes, removes or adds where work follows, each with the open
    travelers it reaches. Empty without the route module.

    A new version reaches the travelers below it; a changed or removed one those on it. A
    traveler already on ``new`` is not reached. As in ``gather_facts``, only travelers the lowest
    reader may read are counted (ADR-0016)."""
    if old.version == new.version or all(spec.name != "route" for spec in load_modules()):
        return []
    # classify takes the higher version second; for a move down, only the number is made higher
    compared = new
    if version_tuple(new.version) < version_tuple(old.version):
        major = version_tuple(old.version)[0] + 1
        compared = new.model_copy(update={"version": f"{major}.0.0"})
    changed = {
        c.path: c.code for c in classify_packages(old, compared).changes if c.code in _ROUTE_CODES
    }
    if not changed:
        return []
    clause, params = confidentiality.not_hidden("t.id", confidentiality.LOWEST)
    rows = conn.execute(
        text(_TRAVELERS.format(visible=clause)), {**params, "scope": scope, "no": False}
    )
    travelers = [
        (str(r.route_id), int(r.route_version), int(r.n))
        for r in rows
        if str(r.route_package).partition("@")[0] == new.package
        and str(r.route_package) != new.key()
    ]
    found: list[RouteReach] = []
    for route in {(r.id, r.version) for r in (*old.routes, *new.routes)}:
        route_id, version = route
        target = f"routes.{route_id}.v{version}"
        code = changed.get(target)
        if code is None:
            continue
        added = code == "route_version_added"
        count = sum(
            n
            for name, on, n in travelers
            if name == route_id and (on < version if added else on == version)
        )
        found.append(RouteReach(target, code, count))
    return sorted(found, key=lambda reach: reach.target)


def analyse(conn: Connection, doc: PackageDoc) -> Analysis:
    """Classification against the version below, and the impact on the scope's records."""
    before, after, scope = trial_schemas(doc)
    registry = provider().registry()
    in_force = registry.versions(doc.package)
    if in_force and version_tuple(doc.version) <= version_tuple(in_force[-1]):
        raise ValueError(
            f"{doc.key()} must be a higher version than {in_force[-1]}, the highest in force"
        )
    base = base_of(registry, doc)
    classification = classify_packages(base, doc)
    facts = gather_facts(conn, scope, before, after)
    return Analysis(
        base_ref=base.key() if base is not None else None,
        classification=classification,
        impact=impact_report(before, after, facts),
    )


def project_impact(
    conn: Connection, project: str, package: str, version: str
) -> tuple[ImpactReport, EffectiveSchema, EffectiveSchema]:
    """What pinning ``package@version`` does to ``project``'s schema and records.

    Returns the report and the two schemas (before, after). Raises ``InvalidSchemaPackageError``
    when the pin does not compose.
    """
    held = provider()
    scope = f"project:{project}"
    before = held.effective(scope)
    current = dict(_pins(held, scope))
    current[package] = version
    try:
        after = held.trial(scope, pins=current)
    except (PackageError, SchemaCompileError) as exc:
        raise InvalidSchemaPackageError(f"{package}@{version} does not compose: {exc}") from exc
    facts = gather_facts(conn, scope, before, after)
    in_force = {ref.name: ref.version for ref in before.packages}.get(package)
    if in_force is not None:
        registry = held.registry()
        old, new = registry.get(package, in_force), registry.get(package, version)
        facts = replace(facts, route_reaches=route_reaches(conn, scope, old, new))
    return impact_report(before, after, facts), before, after


def _pins(held: DirectorySchemaProvider, scope: str) -> Mapping[str, str]:
    """The pins the registry holds for ``scope``."""
    return held.pins_of(scope)
