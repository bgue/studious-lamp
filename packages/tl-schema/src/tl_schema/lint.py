"""Lint rules over package documents (brief 27.6).

The rule table (L001 to L009, R001 to R006 for routes, F001 to F004 for forms, K001 to K003 for
permit kinds, T001 to T009 for register item types) is the specification. Rules that look at one
document or one property are plain loops; the cross-package rules (L003 orphan code lists, L005
similar names) see the whole document set at once.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Literal

from tl_schema.packages import (
    GAS_TEST_FLAGS,
    ISOLATION_FLAGS,
    ITEM_NUMBERING_RULES,
    UNBUILT_KEYS,
    CodeList,
    PackageDoc,
    PropertyDef,
    RouteDef,
    validity_days,
)
from tl_schema.patterns import pattern_problem

#: Two normalised property names at or above this difflib ratio are similar (L005).
SIMILARITY_THRESHOLD = 0.85
#: Minimum length of a description after stripping whitespace (L001).
MIN_DESCRIPTION_LENGTH = 10
#: Minimum number of values in a code list (L006).
MIN_CODE_VALUES = 2
#: A record type in ``applies_to``: ``<module>.<Class>``, e.g. ``core.Record`` (L007).
APPLIES_TO_PATTERN = re.compile(r"[a-z][a-z0-9_]*\.[A-Z][A-Za-z0-9]*")

#: The weights of one rule of credit add up to this (L008).
RULE_WEIGHT_TOTAL = 100
#: The weights of the steps of one route add up to this when any step names a credit (R006).
ROUTE_CREDIT_TOTAL = 100
_SHORT_DESCRIPTION = f"description is shorter than {MIN_DESCRIPTION_LENGTH} characters"


@dataclass(frozen=True)
class LintIssue:
    severity: Literal["error", "warning"]
    rule: str  # "L001"-"L009", "R001"-"R008", "F001"-"F005", "K001"-"K006", "T001"-"T009"
    package: str  # "name@version"
    path: str  # "psets.valve_data.properties.size_in", "code_lists.MaterialCode"
    message: str


@dataclass(frozen=True)
class _Property:
    """One property of the set: a pset property, or a custom property of an extension."""

    package: str  # "name@version" of the document that declares it
    path: str
    name: str
    definition: PropertyDef


def lint_documents(docs: Sequence[PackageDoc]) -> list[LintIssue]:
    """Apply every lint rule to ``docs`` (the whole set at once, so cross-package rules work).

    Sorted by ``(package, path, rule)``. The rule table is in the ticket.
    """
    properties = _properties(docs)
    issues: list[LintIssue] = []
    for doc in docs:
        issues.extend(_pset_issues(doc))
        issues.extend(_rules_of_credit_issues(doc))
        issues.extend(_route_issues(doc))
        issues.extend(_form_issues(doc))
        issues.extend(_kind_issues(doc))
        issues.extend(item_type_issues(doc))
        for list_name, code_list in doc.code_lists.items():
            issues.extend(_code_list_issues(doc.key(), list_name, code_list))
        issues.extend(_pattern_issues(doc, properties))
    issues.extend(_property_issues(properties))
    issues.extend(_orphan_code_list_issues(docs, properties))
    issues.extend(_similar_name_issues(properties))
    return sorted(issues, key=lambda issue: (issue.package, issue.path, issue.rule))


def _issue(
    rule: str,
    package: str,
    path: str,
    message: str,
    severity: Literal["error", "warning"] = "warning",
) -> LintIssue:
    return LintIssue(severity=severity, rule=rule, package=package, path=path, message=message)


def _too_short(text: str) -> bool:
    return len(text.strip()) < MIN_DESCRIPTION_LENGTH


def _properties(docs: Sequence[PackageDoc]) -> list[_Property]:
    """Every property of the set: pset properties, then extension custom properties."""
    found: list[_Property] = []
    for doc in docs:
        for pset_name, pset in doc.psets.items():
            for prop_name, definition in pset.properties.items():
                path = f"psets.{pset_name}.properties.{prop_name}"
                found.append(_Property(doc.key(), path, prop_name, definition))
        for entry in doc.extends:
            pset_name = entry.target()[2]
            for prop_name, definition in entry.custom.items():
                path = f"extends.{pset_name}.custom.{prop_name}"
                found.append(_Property(doc.key(), path, prop_name, definition))
    return found


def _pset_issues(doc: PackageDoc) -> list[LintIssue]:
    issues: list[LintIssue] = []
    for pset_name, pset in doc.psets.items():
        path = f"psets.{pset_name}"
        if _too_short(pset.description):
            issues.append(_issue("L001", doc.key(), path, _SHORT_DESCRIPTION))
        for record_type in pset.applies_to:
            if APPLIES_TO_PATTERN.fullmatch(record_type) is None:
                message = f"applies_to {record_type!r} is not <module>.<Class>"
                issues.append(_issue("L007", doc.key(), path, message, severity="error"))
    return issues


def _rules_of_credit_issues(doc: PackageDoc) -> list[LintIssue]:
    """L008: the weights of one commodity sum to exactly 100 (the message is fixed)."""
    issues: list[LintIssue] = []
    for rule in doc.rules_of_credit:
        if sum(step.weight for step in rule.steps) != RULE_WEIGHT_TOTAL:
            message = f"rules_of_credit: weights of {rule.commodity} do not sum to 100"
            path = f"rules_of_credit.{rule.commodity}"
            issues.append(_issue("L008", doc.key(), path, message, severity="error"))
    return issues


def _pattern_issues(doc: PackageDoc, properties: Sequence[_Property]) -> list[LintIssue]:
    """L009: a pattern can be matched in bounded time (``tl_schema.patterns``)."""
    written = [
        (f"{p.path}.pattern", p.definition.pattern) for p in properties if p.package == doc.key()
    ]
    for entry in doc.extends:
        base = f"extends.{entry.target()[2]}.tighten"
        written += [(f"{base}.{name}.pattern", t.pattern) for name, t in entry.tighten.items()]
    issues: list[LintIssue] = []
    for path, pattern in written:
        problem = None if pattern is None else pattern_problem(pattern)
        if problem is not None:
            issues.append(_issue("L009", doc.key(), path, problem, severity="error"))
    return issues


def _route_issues(doc: PackageDoc) -> list[LintIssue]:
    """R001 to R006: what makes a route unpublishable (the messages are fixed)."""
    issues: list[LintIssue] = []
    for route in doc.routes:
        base = f"routes.{route.id}.v{route.version}"
        where = f"{route.id} version {route.version}"

        def error(rule: str, path: str, message: str, base_path: str = base) -> None:
            issues.append(_issue(rule, doc.key(), f"{base_path}{path}", message, severity="error"))

        if route.dial != "controlled":
            error("R005", ".dial", f"routes: dial {route.dial} is not published yet in {where}")
        keys = [step.key for step in route.steps]
        for step in route.steps:
            step_path = f".steps.{step.key}"
            if keys.count(step.key) > 1:
                error("R001", step_path, f"routes: step key {step.key} is repeated in {where}")
            for after in step.after:
                if after == step.key:
                    error("R002", step_path, f"routes: step {step.key} cannot come after itself")
                elif after not in keys:
                    error("R002", step_path, f"routes: step {step.key} comes after unknown {after}")
            for name in UNBUILT_KEYS:
                if getattr(step, name) is not None:
                    error("R004", step_path, _UNBUILT_TEXT[name].format(step=step.key))
        if _has_cycle(route):
            error("R003", ".steps", f"routes: the order of the steps of {where} has a cycle")
        issues.extend(_credit_issues(doc, route, base))
    return issues


#: Two to four capitals (F004); the same shape as ``tl_core.forms.types.NUMBERING_CODE_PATTERN``.
_NUMBERING_CODE = re.compile(r"[A-Z]{2,4}")


def _form_issues(doc: PackageDoc) -> list[LintIssue]:
    """F001, F003, F004: what makes a package form unpublishable (the messages are fixed). F002
    (a gap in the versions of a form) is not built: a repeat is F001. The rules that need the form
    rules of ``tl_core`` are F005, in ``tl_mod_schemareg.analysis``.

    Two rules are publish-time only, kept out of lint on purpose: "one version per code" (a package
    brings one version of a form, so two versions of one code lint clean) and "a version follows the
    one held" (it needs the templates the company holds). The loader refuses both at Publish."""
    issues: list[LintIssue] = []

    def error(rule: str, path: str, message: str) -> None:
        issues.append(_issue(rule, doc.key(), path, message, severity="error"))

    seen: set[tuple[str, int]] = set()
    code_of: dict[str, str] = {}  # numbering code -> the form code that holds it first
    for form in doc.forms:
        base = f"forms.{form.form_code}.v{form.version}"
        if (form.form_code, form.version) in seen:
            error("F001", base, f"forms: {form.form_code} version {form.version} is repeated")
        seen.add((form.form_code, form.version))
        code = form.numbering_code
        if code is None:
            continue
        if _NUMBERING_CODE.fullmatch(code) is None:
            error(
                "F004", f"{base}.numbering_code", "forms: a numbering code is two to four capitals"
            )
        holder = code_of.setdefault(code, form.form_code)
        if holder != form.form_code:
            error(
                "F003",
                f"{base}.numbering_code",
                f"forms: numbering code {code} is held by {holder} and {form.form_code}",
            )
    return issues


_VALIDITY_TEXT = "shift, days:2 .. days:7"


def _kind_issues(doc: PackageDoc) -> list[LintIssue]:
    """K001 to K003: what makes a permit kind unpublishable (the messages are fixed). The rules
    that need the form rules of ``tl_core`` are K004 to K006, in ``tl_mod_schemareg.analysis``."""
    issues: list[LintIssue] = []
    seen: set[str] = set()
    forms = {form.form_code for form in doc.forms}
    for kind in doc.permit_kinds:
        base = f"permits.kinds.{kind.code}"

        def error(rule: str, path: str, message: str, base_path: str = base) -> None:
            issues.append(_issue(rule, doc.key(), f"{base_path}{path}", message, severity="error"))

        if kind.code in seen:
            error("K001", "", f"permit kind {kind.code}: the code is repeated in the package")
        seen.add(kind.code)
        flags = (
            ("gas_test", kind.gas_test, kind.gas_test in GAS_TEST_FLAGS, ", ".join(GAS_TEST_FLAGS)),
            (
                "isolation",
                kind.isolation,
                kind.isolation in ISOLATION_FLAGS,
                ", ".join(ISOLATION_FLAGS),
            ),
            ("validity", kind.validity, validity_days(kind.validity) is not None, _VALIDITY_TEXT),
        )
        for flag, value, known, allowed in flags:
            if not known:
                message = f"permit kind {kind.code}: {flag} {value!r} is not one of {allowed}"
                error("K002", f".{flag}", message)
        stages = {
            "request": kind.forms.request,
            "issue": kind.forms.issue,
            "sign_on": kind.forms.sign_on,
            "hand_back": kind.forms.hand_back,
        }
        for stage, form_code in stages.items():
            if form_code is not None and form_code not in forms:
                message = (
                    f"permit kind {kind.code}: the {stage} form {form_code} is not a form of "
                    "this package"
                )
                error("K003", f".forms.{stage}", message)
    return issues


#: The record type the property sets of an item type must apply to.
_REGISTER_ITEM = "techreg.Item"


def item_type_issues(doc: PackageDoc) -> list[LintIssue]:
    """T001 to T009: what makes ``techreg.item_types`` unpublishable. The messages are fixed and a
    path names an item type by its place in the list: nothing typed is repeated."""
    issues: list[LintIssue] = []
    keys = {item.key for item in doc.item_types}
    routes = {route.id for route in doc.routes}
    seen: set[str] = set()
    for place, item in enumerate(doc.item_types):

        def error(rule: str, path: str, message: str, at: int = place) -> None:
            where = f"techreg.item_types.{at}.{path}"
            text = f"item types: {message}"
            issues.append(_issue(rule, doc.key(), where, text, severity="error"))

        if item.key in seen:
            error("T001", "key", "a key is used twice")
        seen.add(item.key)
        if any(parent not in keys for parent in item.parents):
            error("T002", "parents", "a parent is not an item type of this package")
        rules = (item.numbering.rule, item.numbering.field)
        if any(rule is not None and rule not in ITEM_NUMBERING_RULES for rule in rules):
            allowed = ", ".join(ITEM_NUMBERING_RULES)
            error("T003", "numbering", f"a numbering rule is not one of {allowed}")
        if any(name not in doc.psets for name in item.required_psets):
            error("T004", "required_psets", "a required property set is not in this package")
        sets = [doc.psets[name] for name in item.required_psets if name in doc.psets]
        if any(_REGISTER_ITEM not in pset.applies_to for pset in sets):
            error("T007", "required_psets", "a required property set does not apply to the item")
        if item.credit.source is not None:
            if not _is_property(doc, item.credit.source):
                error("T005", "credit", "the credit source is not a property of this package")
            elif _REGISTER_ITEM not in doc.psets[item.credit.source.split(".")[1]].applies_to:
                error("T007", "credit", "the credit property set does not apply to the item")
        if item.route is not None and item.route not in routes:
            error("T006", "route", "the route is not a route of this package")
        if not all(_is_item_value(doc, name) for name in item.required_values):
            message = (
                "a required value is not a property of a set of this package "
                "that applies to the item"
            )
            error("T009", "required_values", message)
    # a pack of item types binds property sets to the register item and to nothing else
    for place, pset in enumerate(doc.psets.values() if doc.item_types else ()):
        if any(record_type != _REGISTER_ITEM for record_type in pset.applies_to):
            message = "item types: a property set applies to another record type"
            path = f"psets.{place}.applies_to"
            issues.append(_issue("T008", doc.key(), path, message, severity="error"))
    return issues


def _is_item_value(doc: PackageDoc, name: str) -> bool:
    """``name`` is ``<pset>.<property>`` of a set of the package that applies to the item."""
    pset_name, _, prop = name.rpartition(".")
    pset = doc.psets.get(pset_name)
    return pset is not None and prop in pset.properties and _REGISTER_ITEM in pset.applies_to


def _is_property(doc: PackageDoc, source: str) -> bool:
    """``source`` is ``psets.<pset>.<property>`` of a property set of the package."""
    parts = source.split(".")
    if len(parts) != 3 or parts[0] != "psets":
        return False
    pset = doc.psets.get(parts[1])
    return pset is not None and parts[2] in pset.properties


_UNBUILT_TEXT = {
    "material": "routes: step {step} names material, which is not published yet",
    "labour": "routes: step {step} names labour, which is not published yet",
    "tools": "routes: step {step} names tools, which is not published yet",
    "documents": "routes: step {step} names documents, which is not published yet",
    "on_reject": "routes: step {step} names on_reject, which is not published yet",
    "dial": "routes: step {step} names a dial, which is not published yet",
}


def _credit_issues(doc: PackageDoc, route: RouteDef, base: str) -> list[LintIssue]:
    issues: list[LintIssue] = []
    where = f"{route.id} version {route.version}"
    weights = [step.credit.weight for step in route.steps if step.credit is not None]
    if weights and sum(weights) != ROUTE_CREDIT_TOTAL:
        message = f"routes: credit weights of {where} do not sum to 100"
        issues.append(_issue("R006", doc.key(), f"{base}.steps", message, severity="error"))
    for step in route.steps:
        if step.credit is not None and step.credit.by_quantity and step.quantity is None:
            message = f"routes: step {step.key} credits by quantity but has no quantity"
            path = f"{base}.steps.{step.key}"
            issues.append(_issue("R006", doc.key(), path, message, severity="error"))
    return issues


def _has_cycle(route: RouteDef) -> bool:
    """The order has a cycle. A gate counts as after every step listed before it; a name that is
    unknown, or the step itself, is R002 and takes no part here."""
    keys = [step.key for step in route.steps]
    before: dict[str, set[str]] = {}
    for index, step in enumerate(route.steps):
        names = set(keys[:index]) if step.gate else {a for a in step.after if a in keys}
        before.setdefault(step.key, set()).update(names - {step.key})
    state: dict[str, int] = {}  # 1 on the way, 2 done

    def visit(key: str) -> bool:
        if state.get(key) == 1:
            return True
        if state.get(key) == 2:
            return False
        state[key] = 1
        if any(visit(prior) for prior in sorted(before.get(key, ()))):
            return True
        state[key] = 2
        return False

    return any(visit(key) for key in keys)


def _code_list_issues(package: str, list_name: str, code_list: CodeList) -> list[LintIssue]:
    path = f"code_lists.{list_name}"
    issues: list[LintIssue] = []
    if _too_short(code_list.description):
        issues.append(_issue("L001", package, path, _SHORT_DESCRIPTION))
    if len(code_list.values) < MIN_CODE_VALUES:
        message = f"code list {list_name} has fewer than {MIN_CODE_VALUES} values"
        issues.append(_issue("L006", package, path, message))
    return issues


def _property_issues(properties: Sequence[_Property]) -> list[LintIssue]:
    issues: list[LintIssue] = []
    for prop in properties:
        definition = prop.definition
        if _too_short(definition.description):
            issues.append(_issue("L001", prop.package, prop.path, _SHORT_DESCRIPTION))
        if definition.range == "decimal" and definition.unit is None:
            issues.append(_issue("L002", prop.package, prop.path, "decimal property has no unit"))
        if definition.materialize and not definition.exact_mappings:
            message = "promoted property has no exact_mappings"
            issues.append(_issue("L004", prop.package, prop.path, message))
    return issues


def _orphan_code_list_issues(
    docs: Sequence[PackageDoc], properties: Sequence[_Property]
) -> list[LintIssue]:
    used_ranges = {prop.definition.range for prop in properties}
    issues: list[LintIssue] = []
    for doc in docs:
        for list_name in doc.code_lists:
            if list_name not in used_ranges:
                message = f"code list {list_name} is not used by any property"
                issues.append(_issue("L003", doc.key(), f"code_lists.{list_name}", message))
    return issues


def _normal(name: str) -> str:
    return name.replace("_", "").lower()


def _resembles(first: str, second: str) -> bool:
    """Equal once normalised, or similar enough by difflib ratio (L005)."""
    normal_first, normal_second = _normal(first), _normal(second)
    if normal_first == normal_second:
        return True
    ratio = SequenceMatcher(None, normal_first, normal_second).ratio()
    return ratio >= SIMILARITY_THRESHOLD


def _similar_name_issues(properties: Sequence[_Property]) -> list[LintIssue]:
    """Report each property against every earlier one in (package, path) order (L005).

    The issue sits on the later property and names the earlier one. Equal names never pair:
    the same name in two psets is a deliberate consistency choice.
    """
    ordered = sorted(properties, key=lambda prop: (prop.package, prop.path))
    issues: list[LintIssue] = []
    for index, later in enumerate(ordered):
        for earlier in ordered[:index]:
            if earlier.name == later.name or not _resembles(earlier.name, later.name):
                continue
            message = f"{later.name} resembles {earlier.name} ({earlier.package} {earlier.path})"
            issues.append(_issue("L005", later.package, later.path, message))
    return issues
