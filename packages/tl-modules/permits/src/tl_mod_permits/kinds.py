"""Permit kinds: what each kind demands, read from the schema package the permit is pinned to.

A kind is a row of the ``permits.kinds`` section of a company schema package (ADR-0081): flags from
a closed list (``gas_test``, ``isolation``, ``validity``) and the ``form_code`` of its stage forms,
each a ``forms`` entry of the same package. The way a route is read (``tl_mod_route.route_source``):
``registry().get(name, version)`` of the process-wide schema provider, then the kind of that
package. A permit pins ``(kind_package, kind_version, permit_kind)`` when it is requested and keeps
that rule for life; a package that is no longer registered is one fixed refusal, never a guess.

Nothing is cached: tests swap the provider, and the provider already caches the parsed packages.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from tl_core.forms import rules as form_rules
from tl_core.schema_provider import get_provider
from tl_schema.packages import FormDef, PackageDoc, PermitKindDef, validity_days
from tl_schema.registry import PackageError, PackageRegistry

from tl_mod_permits.errors import PermitRuleError

MSG_KIND_UNAVAILABLE = "the kind of this permit is not available in the schema registry"
MSG_UNKNOWN_KIND = "that permit kind is not in force for this project"
GAS_BEFORE_ISSUE = "before_issue"
ISOLATION_VERIFIED = "verified_before_issue"
#: The stages a kind may name a form for, in the order of ``forms``.
STAGES = ("request", "issue", "sign_on", "hand_back")


@dataclass(frozen=True)
class Precaution:
    """One question of the issue form: the id a tick names and its text."""

    id: str
    text: str


@dataclass(frozen=True)
class KindRule:
    """What one permit kind demands, as the package that carries it says."""

    code: str
    label: str
    needs_gas_test: bool
    needs_isolation: bool
    gas_test: str  # the flags as the package spells them
    isolation: str
    validity: str
    max_days: int
    precautions: tuple[Precaution, ...]
    forms: Mapping[str, str]
    package: str
    version: str
    issue_form: str
    issue_version: int
    issue_format: Literal[1, 2, 3]


def _registry() -> PackageRegistry | None:
    found = getattr(get_provider(), "registry", None)
    return found() if found is not None else None


def _issue_form(doc: PackageDoc, kind: PermitKindDef) -> FormDef | None:
    return next((f for f in doc.forms if f.form_code == kind.forms.issue), None)


def issue_questions(doc: PackageDoc, kind: PermitKindDef) -> list[dict[str, Any]]:
    """The questions of the kind's issue form, as stored (a copy)."""
    form = _issue_form(doc, kind)
    return [dict(f) for f in form.fields] if form is not None else []


def _rule(doc: PackageDoc, kind: PermitKindDef) -> KindRule | None:
    form = _issue_form(doc, kind)
    days = validity_days(kind.validity)
    if form is None or days is None:
        return None  # lint refuses both at publish; a registry that holds one anyway is unusable
    forms = {
        stage: code
        for stage, code in (
            ("request", kind.forms.request),
            ("issue", kind.forms.issue),
            ("sign_on", kind.forms.sign_on),
            ("hand_back", kind.forms.hand_back),
        )
        if code is not None
    }
    return KindRule(
        code=kind.code,
        label=kind.label,
        needs_gas_test=kind.gas_test == GAS_BEFORE_ISSUE,
        needs_isolation=kind.isolation == ISOLATION_VERIFIED,
        gas_test=kind.gas_test,
        isolation=kind.isolation,
        validity=kind.validity,
        max_days=days,
        precautions=tuple(Precaution(str(f["id"]), str(f["text"])) for f in form.fields),
        forms=forms,
        package=doc.package,
        version=doc.version,
        issue_form=form.form_code,
        issue_version=form.version,
        issue_format=form.format_version,
    )


def kind_rule(package: str, version: str, code: str) -> KindRule:
    """The rule of kind ``code`` of ``package@version``; ``PermitRuleError`` with the one text
    ``MSG_KIND_UNAVAILABLE`` when the package is not registered or has no such kind."""
    registry = _registry()
    if registry is None:
        raise PermitRuleError(MSG_KIND_UNAVAILABLE)
    try:
        doc = registry.get(package, version)
    except PackageError:
        raise PermitRuleError(MSG_KIND_UNAVAILABLE) from None
    for kind in doc.permit_kinds:
        if kind.code == code:
            rule = _rule(doc, kind)
            if rule is not None:
                return rule
    raise PermitRuleError(MSG_KIND_UNAVAILABLE)


def kind_questions(package: str, version: str, code: str) -> list[dict[str, Any]]:
    """The issue-form questions of a pinned kind (``PermitRuleError`` when it is unavailable)."""
    kind_rule(package, version, code)  # the one refusal for a missing package or kind
    registry = _registry()
    assert registry is not None
    doc = registry.get(package, version)
    kind = next(k for k in doc.permit_kinds if k.code == code)
    return issue_questions(doc, kind)


@dataclass(frozen=True)
class StageForm:
    """The form a kind names for one stage, as the package it is pinned to carries it."""

    stage: str
    form_code: str
    version: int
    format_version: Literal[1, 2, 3]
    fields: tuple[dict[str, Any], ...]
    template_hash: str


def stage_form(package: str, version: str, code: str, stage: str) -> StageForm | None:
    """The form kind ``code`` of ``package@version`` names for ``stage`` (one of ``STAGES``);
    ``None`` when the kind names none (or the package carries no such form). A package that is not
    registered, or a kind it does not have, is ``PermitRuleError(MSG_KIND_UNAVAILABLE)``."""
    rule = kind_rule(package, version, code)  # the one refusal for a missing package or kind
    form_code = rule.forms.get(stage)
    registry = _registry()
    if form_code is None or registry is None:
        return None
    form = next((f for f in registry.get(package, version).forms if f.form_code == form_code), None)
    if form is None:
        return None
    fields = tuple(dict(f) for f in form.fields)
    return StageForm(
        stage=stage,
        form_code=form.form_code,
        version=form.version,
        format_version=form.format_version,
        fields=fields,
        template_hash=form_rules.content_hash(list(fields), fmt=form.format_version),
    )


def _in_force(scope: str) -> list[PackageDoc]:
    """The documents in force for ``scope``.

    In force is what the provider reads for the scope: ``registry().adopted(scope, pins)`` with the
    pins the registry holds, and the directory's versions when the pins do not fit. A scope the
    registry cannot read, or a process with no registry, has none."""
    provider = get_provider()
    registry = _registry()
    if registry is None:
        return []
    pins_of = getattr(provider, "pins_of", None)
    pins = dict(pins_of(scope)) if pins_of is not None else {}
    try:
        try:
            docs = registry.adopted(scope, pins)
        except PackageError:
            if not pins:
                raise
            docs = registry.adopted(scope)
    except (PackageError, ValueError):
        return []
    return docs


def adopted_kinds(scope: str) -> list[KindRule]:
    """The kinds of the packages in force for ``scope``, sorted by code (then package name)."""
    found: list[KindRule] = []
    for doc in _in_force(scope):
        for kind in doc.permit_kinds:
            rule = _rule(doc, kind)
            if rule is not None:
                found.append(rule)
    return sorted(found, key=lambda r: (r.code, r.package))


def stage_form_codes(scope: str, pinned: Iterable[tuple[str, str]] = ()) -> frozenset[str]:
    """The form codes a kind names for any stage, in each package in force for ``scope`` and in
    each ``(package, version)`` of ``pinned`` (what the scope's unfinished permits were requested
    against). A pinned package that is no longer registered names none."""
    registry = _registry()
    if registry is None:
        return frozenset()
    docs = _in_force(scope)
    for package, version in pinned:
        try:
            docs.append(registry.get(package, version))
        except PackageError:
            continue
    found: set[str] = set()
    for doc in docs:
        for kind in doc.permit_kinds:
            forms = kind.forms
            named = (forms.request, forms.issue, forms.sign_on, forms.hand_back)
            found.update(code for code in named if code is not None)
    return frozenset(found)


def carried_by_another(code: str, package: str) -> bool:
    """A package of another name that is registered carries kind ``code`` (any version)."""
    registry = _registry()
    if registry is None:
        return False
    for name in registry.names():
        if name == package:
            continue
        for version in registry.versions(name):
            if any(k.code == code for k in registry.get(name, version).permit_kinds):
                return True
    return False
