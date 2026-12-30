"""Schema package documents: the constrained YAML subset that company and project packages use.

A package is a versioned YAML file (brief 27.1, 27.4). Three kinds exist:

* ``company``: standard psets and code lists, with enforcement (brief 6.3 layer 2).
* ``extension``: a project's extension of company psets (layer 3): tighten constraints, add
  code-list values, add custom-section properties, set defaults and labels. It cannot loosen or
  rename anything; the models forbid unknown keys, so an attempt fails at load time.
* ``project``: project custom psets (layer 4), addressed as ``prj.<name>``.

This module holds only the document models and the pure helpers that read them. Reading files is
``tl_schema.registry``; resolving a package set into an effective schema is ``tl_schema.compile``.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from tl_schema.patterns import pattern_problem

Enforcement = Literal["advisory", "required", "locked"]
ValueListPolicy = Literal["closed", "extensible", "project_defined"]
Adoption = Literal["mandatory", "default", "optional"]
PackageKind = Literal["company", "extension", "project"]
ConformanceMode = Literal["strict", "lenient", "strict_with_waivers"]
PropertyKind = Literal[
    "string",
    "text",
    "int",
    "decimal",
    "bool",
    "date",
    "datetime",
    "quantity",
    "ref",
    "json",
]

#: Names usable as ``range`` besides a code list name. ``enum`` is implied by naming a code list.
PROPERTY_KINDS: tuple[str, ...] = (
    "string",
    "text",
    "int",
    "decimal",
    "bool",
    "date",
    "datetime",
    "quantity",
    "ref",
    "json",
)

#: Pset, property and code-list names: lower snake case, no double underscore.
NAME_PATTERN = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")
#: Code list names: UpperCamelCase, e.g. ``MaterialCode``.
LIST_NAME_PATTERN = re.compile(r"[A-Z][A-Za-z0-9]*")
#: Package names: dotted segments, e.g. ``co.acme.engineering``, ``x.P123`` or ``prj.P123``.
PACKAGE_NAME_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*")
VERSION_PATTERN = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)")
#: ``co.acme.engineering@3.2.0#valve_data``
PSET_REF_PATTERN = re.compile(
    r"(?P<package>[A-Za-z][A-Za-z0-9_-]*(?:\.[A-Za-z0-9_-]+)*)@(?P<version>\d+\.\d+\.\d+)"
    r"#(?P<pset>[a-z][a-z0-9_]*)"
)


class StrictModel(BaseModel):
    """Base for package documents: unknown keys are errors, so loosening attempts fail loudly."""

    model_config = ConfigDict(extra="forbid")


class CodeValue(StrictModel):
    code: str = Field(min_length=1)
    label: str = Field(min_length=1)
    crosswalk: str | None = None  # company code this value maps to (project-added values)
    meaning: str | None = None  # IRI of the value's meaning


class CodeList(StrictModel):
    description: str = Field(min_length=1)
    value_list_policy: ValueListPolicy = "closed"
    values: list[CodeValue] = []


class UnitDef(StrictModel):
    ucum: str = Field(min_length=1)


class PropertyDef(StrictModel):
    """One property of a pset (brief 6.3 general rules)."""

    label: str | None = None  # default: the humanised property name
    description: str = Field(min_length=1)  # mandatory (brief 27.6)
    range: str = "string"  # a PropertyKind, or the name of a code list (an enum property)
    unit: UnitDef | None = None
    required: bool = False  # sugar for required_in_states: ["*"]
    required_in_states: list[str] = []
    enforcement: Enforcement | None = None  # default: the pset's enforcement
    value_list_policy: ValueListPolicy | None = None  # default: the code list's policy
    materialize: bool = False
    minimum: float | None = None
    maximum: float | None = None
    pattern: str | None = None
    default: Any = None
    exact_mappings: list[str] = []

    @field_validator("unit", mode="before")
    @classmethod
    def _unit_from_string(cls, value: Any) -> Any:
        return {"ucum": value} if isinstance(value, str) else value

    @field_validator("default")
    @classmethod
    def _default_is_one_value(cls, value: Any) -> Any:
        return _one_value(value, "default")

    @field_validator("pattern")
    @classmethod
    def _pattern_is_safe(cls, value: str | None) -> str | None:
        return _safe_pattern(value)


def _safe_pattern(value: str | None) -> str | None:
    """A pattern runs inside a write, so one that could match for minutes is refused here."""
    try:
        problem = None if value is None else pattern_problem(value)
    except re.error as exc:
        raise ValueError(f"the pattern is not a regular expression: {exc}") from None
    if problem is not None:
        raise ValueError(problem)
    return value


def _one_value(value: Any, where: str) -> Any:
    """A default is a single text, number, truth value or nothing: never a list or a mapping."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise ValueError(f"{where} must be a single value, not a {type(value).__name__}")


class CustomSectionDef(StrictModel):
    allowed: bool = True
    max_properties: int | None = Field(default=None, ge=0)


class PsetDef(StrictModel):
    """A company standard pset, or a project custom pset."""

    label: str | None = None
    description: str = Field(min_length=1)
    applies_to: list[str] = ["core.Record"]
    class_filter: str | None = None  # parsed and kept; evaluated once the query language exists
    enforcement: Enforcement = "advisory"
    adoption: Adoption = "optional"
    custom_section: CustomSectionDef = CustomSectionDef()
    properties: dict[str, PropertyDef]


class TightenDef(StrictModel):
    """What an extension may change on an existing company property: only make it stricter."""

    required_in_states: list[str] | None = None  # must include every company state
    enforcement: Enforcement | None = None  # advisory to required is allowed; never downwards
    minimum: float | None = None  # may only rise
    maximum: float | None = None  # may only fall
    pattern: str | None = None  # allowed only when the company property has none

    @field_validator("pattern")
    @classmethod
    def _pattern_is_safe(cls, value: str | None) -> str | None:
        return _safe_pattern(value)


class ExtendsDef(StrictModel):
    """A project's extension of one company pset (brief 6.3 example)."""

    ref: str  # "co.acme.engineering@3.2.0#valve_data"
    tighten: dict[str, TightenDef] = {}
    add_values: dict[str, list[CodeValue]] = {}  # code list name -> values to add
    custom: dict[str, PropertyDef] = {}  # custom-section properties, addressed under "x."
    defaults: dict[str, Any] = {}
    labels: dict[str, str] = {}

    @field_validator("defaults")
    @classmethod
    def _defaults_are_single_values(cls, value: dict[str, Any]) -> dict[str, Any]:
        for name, item in value.items():
            _one_value(item, f"defaults.{name}")
        return value

    @field_validator("ref")
    @classmethod
    def _ref_shape(cls, value: str) -> str:
        if PSET_REF_PATTERN.fullmatch(value) is None:
            raise ValueError(f"ref must look like 'package@1.2.3#pset', got {value!r}")
        return value

    def target(self) -> tuple[str, str, str]:
        """``(package, version, pset)`` parsed from ``ref``."""
        match = PSET_REF_PATTERN.fullmatch(self.ref)
        assert match is not None  # checked by the validator
        return match["package"], match["version"], match["pset"]


class WaiverDef(StrictModel):
    """Relaxes one property on one project (brief 6.3); a ledgered record in a later increment."""

    path: str  # "psets.valve_data.size_in"
    reason: str = Field(min_length=1)
    approver: str = Field(min_length=1)
    expires: date | None = None


class ConformanceDef(StrictModel):
    mode: ConformanceMode = "strict"
    lenient_until: date | None = None  # a lenient period is time-limited
    waivers: list[WaiverDef] = []


#: What a rules-of-credit step may name (the ``evidence`` of a step).
RULE_KINDS = ("scope_item", "weld", "bolted_joint")
RuleKind = Literal["scope_item", "weld", "bolted_joint"]
#: Rules of credit: entries per package, steps per entry, the length of a step name.
MAX_RULE_ENTRIES = 40
MAX_RULE_STEPS = 20
MAX_STEP_NAME = 40
#: A commodity: lower case code of the code list ``Commodity`` (or ``weld`` / ``bolted_joint``).
RULE_COMMODITY_PATTERN = re.compile(r"[a-z][a-z0-9_-]{0,39}")
#: ``scope_state:<State>``, ``record_state:<module>.<Type>:<State>`` or ``manual``.
RULE_EVIDENCE_PATTERN = re.compile(
    r"manual"
    r"|scope_state:[A-Za-z][A-Za-z0-9 _-]{0,39}"
    r"|record_state:[a-z][a-z0-9_]*\.[A-Z][A-Za-z0-9]*:[A-Za-z][A-Za-z0-9 _-]{0,39}"
)
#: The same characters ``tl_core.text.FORBIDDEN_TEXT`` refuses (this package cannot import
#: ``tl_core``; ``test_rules_of_credit`` keeps the two patterns equal): C0, DEL, C1 and the
#: text-direction and line-break marks, NUL included.
FORBIDDEN_TEXT = re.compile(
    r"[\x00-\x1f\x7f-\x9f\u061c\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069\ufeff]"
)


def _clean(value: str, where: str) -> str:
    if FORBIDDEN_TEXT.search(value) is not None:
        raise ValueError(f"{where} must not hold control, line-break or text-direction characters")
    return value


class CreditStep(StrictModel):
    """One step of a rule of credit: a name, its weight in percent and what proves it."""

    name: str = Field(min_length=1, max_length=MAX_STEP_NAME)
    weight: int = Field(ge=1, le=100)
    evidence: str

    @field_validator("name")
    @classmethod
    def _name_is_clean(cls, value: str) -> str:
        return _clean(value, "step name")

    @field_validator("evidence")
    @classmethod
    def _evidence_shape(cls, value: str) -> str:
        if RULE_EVIDENCE_PATTERN.fullmatch(value) is None or FORBIDDEN_TEXT.search(value):
            raise ValueError(
                "evidence must be 'manual', 'scope_state:<State>' or 'record_state:<type>:<State>'"
            )
        return value


class CreditRule(StrictModel):
    """The steps that earn credit for one commodity. The weights should sum to 100 (lint L008)."""

    commodity: str
    kind: RuleKind
    steps: list[CreditStep] = Field(min_length=1, max_length=MAX_RULE_STEPS)

    @field_validator("commodity")
    @classmethod
    def _commodity_shape(cls, value: str) -> str:
        if RULE_COMMODITY_PATTERN.fullmatch(value) is None:
            raise ValueError(f"commodity {value!r} must be a lower case code")
        return value


# ---- routes (P2-RT1, ADR-0040 decisions 4 to 8) -----------------------------------------------
#: Routes per package, steps per route, entries of one ``after`` list.
MAX_ROUTES = 20
MAX_ROUTE_STEPS = 40
MAX_ROUTE_TEXT = 300
MAX_ROUTE_INSTRUCTION = 1000
#: A route id, a step key, a form template id or a checklist id: a lower case code.
ROUTE_CODE_PATTERN = re.compile(r"[a-z][a-z0-9_-]{0,39}")
#: ``<module>.<Class>``, the record type a route applies to.
ROUTE_RECORD_TYPE_PATTERN = re.compile(r"[a-z][a-z0-9_]*\.[A-Z][A-Za-z0-9]*")
ROUTE_SUBTYPE_PATTERN = re.compile(r"[a-z][a-z0-9_-]{0,31}(\.[a-z][a-z0-9_-]{0,31})?")
#: The subtype of a tag is its class code (``ControlValve``, ADR-0090 d2), compared exactly.
ROUTE_TAG_CLASS_PATTERN = re.compile(r"[A-Za-z][A-Za-z0-9_]{0,127}")
#: An access word, ``<module>.<word>...``; which words a route may name is rule R008.
ROUTE_SIGN_PATTERN = r"^[a-z][a-z_]*(\.[a-z][a-z_]*)+$"
ROUTE_UNIT_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9/._%-]{0,19}")
RouteDial = Literal["guide", "controlled", "strict"]
InspectionPoint = Literal["hold", "witness", "review", "surveillance"]
InspectionParty = Literal["client", "contractor", "engineer", "owner", "supplier"]
#: The step keys of ADR-0040 decision 6 that are built (RT-1; ``sign``, ADR-0051 d3), besides
#: ``key``, ``name`` and ``instruction``. ``after`` and ``gate`` are the order of decision 5.
BUILT_KEYS: tuple[str, ...] = (
    "after",
    "gate",
    "when",
    "evidence",
    "inspection",
    "credit",
    "quantity",
    "sign",
)
#: In the grammar and refused by publish until their increment is built (lint R004).
UNBUILT_KEYS: tuple[str, ...] = (
    "material",
    "labour",
    "tools",
    "documents",
    "on_reject",
    "dial",
)


def _text(value: str, where: str, cap: int = MAX_ROUTE_TEXT, *, multiline: bool = False) -> str:
    if not value.strip():
        raise ValueError(f"{where} must not be empty")
    if len(value) > cap:
        raise ValueError(f"{where} is over {cap} characters")
    _clean(value.replace("\n", " ").replace("\t", " ") if multiline else value, where)
    return value


def _code(value: str, where: str) -> str:
    if ROUTE_CODE_PATTERN.fullmatch(value) is None:
        raise ValueError(f"{where} {value!r} must be a lower case code")
    return value


class RouteAppliesTo(StrictModel):
    record_type: str
    commodity: str | None = None
    subtype: str | None = None  # the subject's declared subtype (ADR-0051 d2); may hold one dot

    @field_validator("record_type")
    @classmethod
    def _record_type_shape(cls, value: str) -> str:
        if ROUTE_RECORD_TYPE_PATTERN.fullmatch(value) is None:
            raise ValueError(f"record_type {value!r} is not <module>.<Class>")
        return value

    @field_validator("commodity")
    @classmethod
    def _commodity_shape(cls, value: str | None) -> str | None:
        if value is not None and RULE_COMMODITY_PATTERN.fullmatch(value) is None:
            raise ValueError(f"commodity {value!r} must be a lower case code")
        return value

    @model_validator(mode="after")
    def _subtype_shape(self) -> RouteAppliesTo:
        if self.subtype is None:
            return self
        if self.record_type == "engineering.Tag":
            if ROUTE_TAG_CLASS_PATTERN.fullmatch(self.subtype) is None:
                raise ValueError(f"subtype {self.subtype!r} must be a tag class code")
        elif ROUTE_SUBTYPE_PATTERN.fullmatch(self.subtype) is None:
            raise ValueError(
                f"subtype {self.subtype!r} must be a lower case code, with at most one dot"
            )
        return self

    @model_validator(mode="after")
    def _one_narrowing(self) -> RouteAppliesTo:
        if self.commodity is not None and self.subtype is not None:
            raise ValueError("applies_to names a commodity or a subtype, not both")
        return self


class StepReading(StrictModel):
    name: str
    unit: str

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return _text(value, "reading name", 40)

    @field_validator("unit")
    @classmethod
    def _unit(cls, value: str) -> str:
        if ROUTE_UNIT_PATTERN.fullmatch(value) is None:
            raise ValueError(f"unit {value!r} is not a unit code")
        return value


class StepEvidence(StrictModel):
    form: str  # a form template id
    version: int = Field(ge=1)
    min_photos: int = Field(default=0, ge=0, le=10)
    reading: StepReading | None = None

    @field_validator("form")
    @classmethod
    def _form(cls, value: str) -> str:
        return _code(value, "form")


class StepInspection(StrictModel):
    point: InspectionPoint
    checklist: str  # a checklist id
    party: InspectionParty

    @field_validator("checklist")
    @classmethod
    def _checklist(cls, value: str) -> str:
        return _code(value, "checklist")


class StepQuantity(StrictModel):
    unit: str

    @field_validator("unit")
    @classmethod
    def _unit(cls, value: str) -> str:
        if ROUTE_UNIT_PATTERN.fullmatch(value) is None:
            raise ValueError(f"unit {value!r} is not a unit code")
        return value


class StepCredit(StrictModel):
    weight: int = Field(ge=1, le=100)
    by_quantity: bool = False


class StepDef(StrictModel):
    """One step of a route. The keys after ``gate`` are the closed list of decision 6."""

    key: str
    name: str
    instruction: str
    after: list[str] = Field(default=[], max_length=MAX_ROUTE_STEPS)
    gate: bool = False
    when: dict[str, Any] | None = None  # a condition; its grammar is checked by ``tl_core.routes``
    quantity: StepQuantity | None = None
    evidence: StepEvidence | None = None
    inspection: StepInspection | None = None
    credit: StepCredit | None = None
    #: The controller word of the subject's module needed to confirm, refuse, waive or add it.
    sign: str | None = Field(default=None, pattern=ROUTE_SIGN_PATTERN)
    # In the grammar, refused by lint R004 until their increment is built: the model keeps the
    # frozen name and takes any object.
    material: dict[str, Any] | None = None
    labour: dict[str, Any] | None = None
    tools: dict[str, Any] | None = None
    documents: dict[str, Any] | None = None
    on_reject: dict[str, Any] | None = None
    dial: dict[str, Any] | None = None

    @field_validator("key")
    @classmethod
    def _key(cls, value: str) -> str:
        return _code(value, "step key")

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        return _text(value, "step name")

    @field_validator("instruction")
    @classmethod
    def _instruction(cls, value: str) -> str:
        return _text(value, "instruction", MAX_ROUTE_INSTRUCTION, multiline=True)

    @model_validator(mode="after")
    def _one_order(self) -> StepDef:
        if self.gate and self.after:
            raise ValueError(f"step {self.key!r} names after entries and is a gate")
        return self


class RouteDef(StrictModel):
    """One version of a route: a partial order of steps (ADR-0040 decisions 4 and 5)."""

    id: str
    version: int = Field(ge=1)
    title: str
    applies_to: RouteAppliesTo
    dial: RouteDial
    steps: list[StepDef] = Field(min_length=1, max_length=MAX_ROUTE_STEPS)

    @field_validator("id")
    @classmethod
    def _id(cls, value: str) -> str:
        return _code(value, "route id")

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _text(value, "title")


# ---- forms (P2-SITEFORMS S1, ADR-0080 decision 4) ----------------------------------------------
#: Forms per package and fields per form.
MAX_FORMS = 20
MAX_FORM_FIELDS = 60
MAX_FORM_TITLE = 200
#: The code a form is named by: copied from ``tl_mod_forms.commands.FORM_CODE_PATTERN`` because this
#: package imports no module.
FORM_CODE_PATTERN = re.compile(r"[a-z][a-z0-9_-]{0,39}")
FORM_CHANNELS: tuple[str, ...] = ("web", "message")
FormAnswerClass = Literal["internal", "restricted", "privileged"]


def _web_only() -> list[str]:
    return ["web"]


class FormDef(StrictModel):
    """One version of a form a package carries: written as a Published ``forms.Template`` when the
    package is published (the field rules are checked by ``tl_mod_schemareg``, which may import
    ``tl_core``; the shape of the document is checked here). A package form has no ``intake``."""

    form_code: str
    version: int = Field(ge=1)
    title: str
    format_version: Literal[3]
    fields: list[dict[str, Any]] = Field(min_length=1, max_length=MAX_FORM_FIELDS)
    numbering_code: str | None = None  # two to four capitals; F004 reports any other text
    channels: list[str] = Field(default_factory=_web_only, min_length=1, max_length=2)
    answer_class: FormAnswerClass | None = None
    bound_record_type: str | None = None

    @field_validator("form_code")
    @classmethod
    def _form_code(cls, value: str) -> str:
        if FORM_CODE_PATTERN.fullmatch(value) is None:
            raise ValueError(f"form code {value!r} must be a lower case code")
        return value

    @field_validator("title")
    @classmethod
    def _title(cls, value: str) -> str:
        return _text(value, "title", MAX_FORM_TITLE)

    @field_validator("channels")
    @classmethod
    def _channels(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value) or not set(value) <= set(FORM_CHANNELS):
            raise ValueError("channels are web, message or both, each once")
        return value


# ---- permit kinds (P2-SITEFORMS S2, ADR-0081 decisions 1 and 2) --------------------------------
#: Kinds per package.
MAX_PERMIT_KINDS = 20
MAX_KIND_LABEL = 60
#: A kind code: lower case, two to 32 characters (the same shape as ``RequestPermit.permit_kind``).
KIND_CODE_PATTERN = re.compile(r"[a-z][a-z0-9_]{1,31}")
#: The closed lists of the flags; a value outside them is lint ``K002`` (names kind and flag).
GAS_TEST_FLAGS: tuple[str, ...] = ("none", "before_issue")
ISOLATION_FLAGS: tuple[str, ...] = ("none", "verified_before_issue")
VALIDITY_SHIFT = "shift"
VALIDITY_DAYS_PATTERN = re.compile(r"days:([2-7])")


def validity_days(value: str) -> int | None:
    """The longest validity in days a ``validity`` flag allows (``shift`` is 1, ``days:N`` is N for
    N from 2 to 7); ``None`` for any other text."""
    if value == VALIDITY_SHIFT:
        return 1
    found = VALIDITY_DAYS_PATTERN.fullmatch(value)
    return int(found.group(1)) if found is not None else None


class PermitKindForms(StrictModel):
    """The stage forms of a kind, each the ``form_code`` of a ``forms`` entry of the same package
    (lint ``K003``). ``request`` and ``issue`` are required; the other two stages are optional."""

    request: str
    issue: str
    sign_on: str | None = None
    hand_back: str | None = None

    @field_validator("request", "issue", "sign_on", "hand_back")
    @classmethod
    def _form_code(cls, value: str | None) -> str | None:
        if value is not None and FORM_CODE_PATTERN.fullmatch(value) is None:
            raise ValueError(f"form code {value!r} must be a lower case code")
        return value


class PermitKindDef(StrictModel):
    """One permit kind a package carries. The flags are plain strings here so that lint ``K002``
    can name the kind and the flag; the closed lists are ``GAS_TEST_FLAGS``, ``ISOLATION_FLAGS``
    and ``validity_days``. A new flag, stage or state is code and an ADR, never package data."""

    code: str
    label: str
    gas_test: str
    isolation: str
    validity: str
    forms: PermitKindForms

    @field_validator("code")
    @classmethod
    def _code(cls, value: str) -> str:
        if KIND_CODE_PATTERN.fullmatch(value) is None:
            raise ValueError(f"kind code {value!r} must be lower case, 2 to 32 characters")
        return value

    @field_validator("label")
    @classmethod
    def _label(cls, value: str) -> str:
        return _text(value, "label", MAX_KIND_LABEL)


# ---- register item types (P2-REGISTER S2b, design technical-register 1.2 and 3.4) --------------
#: Item types per package, parents and required property sets per item type.
MAX_ITEM_TYPES = 50
MAX_ITEM_TYPE_PARENTS = 10
MAX_ITEM_TYPE_PSETS = 20
MAX_ITEM_LABEL = 60
MAX_CREDIT_UNIT = 16  # ``CreateItem.credit_unit``
MAX_ITEM_REF = 120
#: ``<discipline>.<type>``, at most 65 characters: the shape ``CreateItem.item_type`` takes (this
#: package imports no module; ``test_publish_section`` keeps the two equal).
ITEM_TYPE_KEY_PATTERN = re.compile(r"[a-z][a-z0-9_-]{0,31}\.[a-z][a-z0-9_-]{0,31}")
#: The name of a key pattern, a file column or a tag family: a lower case code.
ITEM_CODE_PATTERN = re.compile(r"[a-z][a-z0-9_-]{0,39}")
#: The closed list of numbering rules; a value outside it is lint ``T003``.
ITEM_NUMBERING_RULES: tuple[str, ...] = ("external", "composed", "allocated")


class ItemNumbering(StrictModel):
    """How the key of an item is made. ``field`` is the rule of a field-added item when it differs
    from ``rule``; ``pattern`` and ``local`` are read by the import. The rules are plain strings so
    that lint ``T003`` refuses an unknown one with its own fixed text."""

    rule: str
    field: str | None = None
    pattern: str | None = None
    local: str | None = None

    @field_validator("pattern", "local")
    @classmethod
    def _code(cls, value: str | None) -> str | None:
        if value is not None and ITEM_CODE_PATTERN.fullmatch(value) is None:
            raise ValueError("a numbering pattern or column is a lower case code")
        return value


class ItemCredit(StrictModel):
    """The unit of the credit quantity and, optionally, ``psets.<pset>.<property>`` it is read
    from (YAML key ``from``)."""

    unit: str
    source: str | None = Field(default=None, alias="from", max_length=MAX_ITEM_REF)

    @model_serializer(mode="wrap")
    def _dump_with_the_yaml_key(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data: dict[str, Any] = handler(self)
        if "source" in data:
            data["from"] = data.pop("source")
        return data

    @field_validator("unit")
    @classmethod
    def _unit(cls, value: str) -> str:
        return _text(value, "unit", MAX_CREDIT_UNIT)


class ItemModelMap(StrictModel):
    """The model property that names the item (design 1.6)."""

    property: str

    @field_validator("property")
    @classmethod
    def _property(cls, value: str) -> str:
        return _text(value, "model map property", MAX_ITEM_REF)


class ItemTypeDef(StrictModel):
    """One item type of a discipline pack. ``route`` is the id of a route of the same package."""

    key: str
    label: str
    parents: list[str] = Field(default=[], max_length=MAX_ITEM_TYPE_PARENTS)
    numbering: ItemNumbering
    required_psets: list[str] = Field(default=[], max_length=MAX_ITEM_TYPE_PSETS)
    #: ``<set>.<property>`` names an item must have before a traveler is made for it (T009).
    required_values: list[str] = Field(default=[], max_length=MAX_ITEM_TYPE_PSETS)
    credit: ItemCredit
    route: str | None = None
    model_map: ItemModelMap | None = None
    tag_family: str | None = None

    @field_validator("key")
    @classmethod
    def _key(cls, value: str) -> str:
        if ITEM_TYPE_KEY_PATTERN.fullmatch(value) is None:
            raise ValueError("an item type key is <discipline>.<type> in lower case")
        return value

    @field_validator("label")
    @classmethod
    def _label(cls, value: str) -> str:
        return _text(value, "label", MAX_ITEM_LABEL)

    @field_validator("tag_family")
    @classmethod
    def _tag_family(cls, value: str | None) -> str | None:
        if value is not None and ITEM_CODE_PATTERN.fullmatch(value) is None:
            raise ValueError("a tag family is a lower case code")
        return value


class PackageDoc(StrictModel):
    """One package version."""

    package: str
    version: str
    kind: PackageKind
    title: str | None = None
    description: str = Field(min_length=1)
    project: str | None = None  # required for extension and project packages
    depends: dict[str, str] = {}  # package name -> exact version
    code_lists: dict[str, CodeList] = {}
    psets: dict[str, PsetDef] = {}
    extends: list[ExtendsDef] = []
    conformance: ConformanceDef | None = None
    rules_of_credit: list[CreditRule] = Field(default=[], max_length=MAX_RULE_ENTRIES)
    routes: list[RouteDef] = Field(default=[], max_length=MAX_ROUTES)
    forms: list[FormDef] = Field(default=[], max_length=MAX_FORMS)
    # The YAML key is ``permits.kinds`` (ADR-0081, D1: a pydantic alias with a dot, read as a flat
    # key); only the alias reads it, so the document has one spelling.
    permit_kinds: list[PermitKindDef] = Field(
        default=[], alias="permits.kinds", max_length=MAX_PERMIT_KINDS
    )
    # The YAML key is ``techreg.item_types``, a flat key with a dot, as ``permits.kinds`` is.
    item_types: list[ItemTypeDef] = Field(
        default=[], alias="techreg.item_types", max_length=MAX_ITEM_TYPES
    )

    @model_serializer(mode="wrap")
    def _dump_with_the_yaml_keys(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        """A dump reads back: each dotted section is written under its one YAML key."""
        data: dict[str, Any] = handler(self)
        if "permit_kinds" in data:
            data["permits.kinds"] = data.pop("permit_kinds")
        if "item_types" in data:
            data["techreg.item_types"] = data.pop("item_types")
        return data

    @field_validator("routes")
    @classmethod
    def _one_version_per_route(cls, value: list[RouteDef]) -> list[RouteDef]:
        names = [(route.id, route.version) for route in value]
        if len(set(names)) != len(names):
            raise ValueError("routes names a route version twice")
        return value

    @field_validator("rules_of_credit")
    @classmethod
    def _one_rule_per_commodity(cls, value: list[CreditRule]) -> list[CreditRule]:
        names = [rule.commodity for rule in value]
        if len(set(names)) != len(names):
            raise ValueError("rules_of_credit names a commodity twice")
        return value

    @field_validator("package")
    @classmethod
    def _package_name(cls, value: str) -> str:
        if PACKAGE_NAME_PATTERN.fullmatch(value) is None:
            raise ValueError(f"invalid package name {value!r}")
        return value

    @field_validator("version")
    @classmethod
    def _version_shape(cls, value: str) -> str:
        if VERSION_PATTERN.fullmatch(value) is None:
            raise ValueError(f"version must be MAJOR.MINOR.PATCH, got {value!r}")
        return value

    @model_validator(mode="after")
    def _kind_rules(self) -> PackageDoc:
        if self.kind == "company":
            if self.project is not None:
                raise ValueError("a company package must not name a project")
            if self.extends:
                raise ValueError("a company package cannot extend psets")
            if self.conformance is not None:
                raise ValueError("a company package cannot set project conformance")
        else:
            if self.project is None:
                raise ValueError(f"a {self.kind} package must name its project")
            if self.forms:
                raise ValueError("only a company package can carry forms")
            if self.permit_kinds:
                raise ValueError("only a company package can carry permit kinds")
            if self.item_types:
                raise ValueError("only a company package can carry item types")
        if self.kind == "extension" and self.psets:
            raise ValueError("an extension package declares 'extends', not 'psets'")
        if self.kind == "project" and self.extends:
            raise ValueError("a project package declares 'psets', not 'extends'")
        for name in self.psets:
            _check_name(name, RESERVED_PSET_NAMES)
        for list_name in self.code_lists:
            if LIST_NAME_PATTERN.fullmatch(list_name) is None:
                raise ValueError(f"code list name {list_name!r} must be UpperCamelCase")
        for pset in self.psets.values():
            for prop in pset.properties:
                _check_name(prop, RESERVED_PROPERTY_NAMES)
        return self

    def key(self) -> str:
        """``name@version``."""
        return f"{self.package}@{self.version}"


#: Pset names that collide with value-layer path markers (``psets.x``, ``psets.prj.*`` ...).
RESERVED_PSET_NAMES = frozenset({"x", "prj", "enrich", "src"})
#: Property names that collide with the custom-section key.
RESERVED_PROPERTY_NAMES = frozenset({"x"})


def _check_name(name: str, reserved: frozenset[str] = frozenset()) -> None:
    if NAME_PATTERN.fullmatch(name) is None or "__" in name:
        raise ValueError(f"name {name!r} must be lower snake case without a double underscore")
    if name in reserved:
        raise ValueError(f"name {name!r} is reserved")


def version_tuple(version: str) -> tuple[int, int, int]:
    """``"3.2.0"`` becomes ``(3, 2, 0)``; raises ``ValueError`` for anything else."""
    match = VERSION_PATTERN.fullmatch(version)
    if match is None:
        raise ValueError(f"version must be MAJOR.MINOR.PATCH, got {version!r}")
    return int(match[1]), int(match[2]), int(match[3])
