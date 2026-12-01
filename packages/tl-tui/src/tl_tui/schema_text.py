"""Plain text for the schema workbench: table cells and the three detail tabs (P1-I8-T04a).

Pure functions of the views the client returns (`PackageSummary`, `PackageDetail`,
`LintIssueView`) and of the package YAML, so they are tested without a terminal. State is never
colour alone. Nothing here changes anything.
"""

from __future__ import annotations

from collections.abc import Sequence

from tl_mod_schemareg.views import LintIssueView, PackageDetail, PackageSummary
from tl_schema.generated.type_labels import TYPE_LABELS
from tl_schema.packages import PropertyDef
from tl_schema.registry import PackageError, parse_package

from tl_tui.display import Labels, actor_label, humanize, plain_keys, type_label
from tl_tui.layout import (
    EMPTY,
    Cell,
    Page,
    Section,
    TableRow,
    collapsed,
    identity_line,
    join_facts,
    shown,
    state_style,
    stated,
)
from tl_tui.layout import (
    prop as prop_line,
)

# Type titles for the keys a package or a service writes into a line (`core.Record`); no client.
TYPES = Labels(type_titles=dict(TYPE_LABELS))

COLUMNS = ("Package", "Version", "State", "Class", "Scope", "Drafted by")


def plain_ref(ref: str) -> str:
    """A `name@version` reference in words: `Engineering, version 3.2.0`.

    Split on the last `@`; a reference without one is just its humanized name.
    """
    name, sep, version = ref.rpartition("@")
    if not sep:
        return humanize(ref)
    return f"{humanize(name)}, version {version}"


def tree_cells(
    rows: Sequence[PackageSummary], *, technical: bool = False, labels: Labels | None = None
) -> list[tuple[str, ...]]:
    """One tuple of cells per row, in the order given.

    The package name is shown on the first row of a run of rows with that name and is empty on the
    others, so the versions of a package read as a tree. In plain mode the name is the row's title,
    else its humanized package name; technical mode shows the package name. The drafter is a
    name (`demo`) in plain mode and the actor reference (`user:demo`) in technical mode. `Class` is
    the worst class of change, `—` when none, with ` (stale)` after it when the content changed
    since `analysed`.
    """
    cells: list[tuple[str, ...]] = []
    previous: str | None = None
    for row in rows:
        shown = row.package if technical else (row.title or humanize(row.package))
        name = "" if row.package == previous else shown
        previous = row.package
        worst = row.worst_class or EMPTY
        if row.worst_class and not row.analysed:
            worst += " (stale)"
        drafted = row.drafted_by if technical else actor_label(labels or Labels(), row.drafted_by)
        cells.append((name, row.version, row.state, worst, row.scope, drafted))
    return cells


def _plain_extends(ref: str) -> str:
    """`co.acme.engineering@3.2.0#valve_data` as `Engineering, version 3.2.0, Valve data`."""
    package, _, part = ref.partition("#")
    return plain_ref(package) + (f", {humanize(part)}" if part else "")


def header_lines(
    detail: PackageDetail, *, technical: bool = False, labels: Labels | None = None
) -> list[str]:
    """Five lines above the tabs: who and where the version is.

    Plain mode names the version in words and the people by their short labels; technical mode
    shows the `name@version` key and the raw actor references.
    """
    if technical:
        drafted = detail.drafted_by
        submitted = detail.submitted_by or "-"
        approved = detail.approved_by or "-"
        key = detail.key
    else:
        labels = labels or Labels()
        drafted = actor_label(labels, detail.drafted_by)
        submitted = actor_label(labels, detail.submitted_by) if detail.submitted_by else "-"
        approved = actor_label(labels, detail.approved_by) if detail.approved_by else "-"
        key = plain_ref(detail.key)
    return [
        f"{key}  {detail.state}",
        f"Kind {detail.kind}  Scope {detail.scope}  Project {detail.project or '-'}",
        f"Drafted by {drafted}  Submitted by {submitted}  Approved by {approved}",
        f"Class {detail.worst_class or '-'}  Analysed {'yes' if detail.analysed else 'no'}  "
        f"Published {detail.published_at or '-'}",
        f"Changelog {detail.changelog or '-'}",
    ]


LINT_COLUMNS = ("Severity", "Rule", "Path", "Message")


def package_page(
    detail: PackageDetail,
    tab: Section,
    *,
    technical: bool = False,
    labels: Labels | None = None,
) -> Page:
    """The panel under the package versions (skill ``tui-layout``): the version as the heading, its
    state, a summary (kind, scope, class of change), who and when, the changelog, then the shown
    ``tab`` (what it defines, its lint findings or its diff) as a section."""
    labels = labels or Labels()
    who = (lambda actor: actor) if technical else (lambda actor: actor_label(labels, actor))
    key = detail.key if technical else plain_ref(detail.key)
    people = Section(
        "People",
        (
            prop_line("Drafted by", who(detail.drafted_by)),
            prop_line("Submitted by", who(detail.submitted_by) if detail.submitted_by else None),
            prop_line("Approved by", who(detail.approved_by) if detail.approved_by else None),
        ),
    )
    status = Section(
        "Status",
        (
            prop_line("Published", detail.published_at),
            prop_line("Project", detail.project),
        ),
    )
    sections = [collapsed(people), collapsed(status)]
    if detail.changelog:
        sections.append(Section("Changelog", (detail.changelog,)))
    sections.append(tab)
    return Page(
        shown(identity_line(key, detail.title or "")),
        stated(detail.state),
        tuple(sections),
        join_facts(
            f"{humanize(detail.kind)} package",
            f"{detail.worst_class} change" if detail.worst_class else "",
            "analysed" if detail.analysed else "not analysed",
        ),
    )


def lint_section(issues: Sequence[LintIssueView], *, technical: bool = False) -> Section:
    """The lint findings as a table (severity, rule, path, message); an error in red."""
    errors = sum(1 for issue in issues if issue.severity == "error")
    warnings = sum(1 for issue in issues if issue.severity == "warning")
    rows = tuple(
        TableRow(
            LINT_COLUMNS,
            (
                Cell(i.severity, state_style("failed" if i.severity == "error" else "waiting")),
                i.rule,
                i.path if technical else plain_keys(i.path, TYPES),
                i.message if technical else plain_keys(i.message, TYPES),
            ),
        )
        for i in issues
    )
    return Section(f"Lint: {errors} errors, {warnings} warnings", rows, note="No findings")


def _required(prop: PropertyDef) -> str:
    if prop.required:
        return "*"
    return ",".join(prop.required_in_states) or "-"


def property_lines(content: str, *, technical: bool = False) -> list[str]:
    """The package YAML as a list of what it defines; `! ...` when it does not parse.

    Code lists first (`list <Name>  <policy>  <n> values`), then each pset
    (`pset <name>  <enforcement>  <adoption>  applies to <types>`) with one indented line per
    property (`  <name>  <range>  <enforcement>  req <states>  <policy>`; `*` for every state),
    then each extension (`extends <ref>`) with `  tighten <property>  <field>=<value> ...`,
    `  add <list>  <code>  -> <crosswalk>` and `  custom x.<name>  <range>` lines. A dash for
    none; `Nothing defined.` for a package with none of these.
    """
    try:
        doc = parse_package(content, source="package")
    except PackageError as exc:
        return [f"! The package does not parse: {exc}"]
    lines: list[str] = []
    for name, code_list in doc.code_lists.items():
        lines.append(f"list {name}  {code_list.value_list_policy}  {len(code_list.values)} values")
    for pset_name, pset in doc.psets.items():
        shown = pset.applies_to if technical else [type_label(TYPES, t) for t in pset.applies_to]
        types = ", ".join(shown) or "-"
        lines.append(f"pset {pset_name}  {pset.enforcement}  {pset.adoption}  applies to {types}")
        for prop_name, prop in pset.properties.items():
            lines.append(
                f"  {prop_name}  {prop.range}  {prop.enforcement or pset.enforcement}"
                f"  req {_required(prop)}  {prop.value_list_policy or '-'}"
            )
    for ext in doc.extends:
        lines.append(f"extends {ext.ref if technical else _plain_extends(ext.ref)}")
        for prop_name, tight in ext.tighten.items():
            fields = " ".join(
                f"{key}={','.join(value) if isinstance(value, list) else value}"
                for key, value in tight.model_dump(exclude_none=True).items()
            )
            lines.append(f"  tighten {prop_name}  {fields}")
        for list_name, values in ext.add_values.items():
            for value in values:
                lines.append(f"  add {list_name}  {value.code}  -> {value.crosswalk or '-'}")
        for prop_name, prop in ext.custom.items():
            lines.append(f"  custom x.{prop_name}  {prop.range}")
    return lines or ["Nothing defined."]


def lint_lines(issues: Sequence[LintIssueView], *, technical: bool = False) -> list[str]:
    """`Lint: <e> errors, <w> warnings`, then one line per finding.

    A finding is `<severity>  <rule>  <path>  <message>`.
    """
    errors = sum(1 for issue in issues if issue.severity == "error")
    warnings = sum(1 for issue in issues if issue.severity == "warning")
    lines = [f"Lint: {errors} errors, {warnings} warnings"]
    for i in issues:
        path = i.path if technical else plain_keys(i.path, TYPES)
        message = i.message if technical else plain_keys(i.message, TYPES)
        lines.append(f"{i.severity}  {i.rule}  {path}  {message}")
    return lines


def diff_lines(detail: PackageDetail) -> list[str]:
    """The diff against the base, or the reason there is none; `(diff cut)` ends a cut one."""
    if not detail.diff:
        if detail.classification is None:
            return ["Not analysed yet: the diff against the version below is made by analyse."]
        return ["No base to compare with (first version)."]
    lines = detail.diff.splitlines()
    if detail.diff_truncated:
        lines.append("(diff cut)")
    return lines
