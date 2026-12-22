"""The commands the palette offers (brief 10.2): one entry per app action, with its key.

Pure data. ``action`` names a ``TlApp.action_<action>`` method; the palette dismisses with the
command id and the app runs it. Keep this list in step with the key map (`tl_tui/keymap.py`).
"""

from __future__ import annotations

from dataclasses import dataclass

from tl_core.kit.registry import registers


@dataclass(frozen=True)
class AppCommand:
    id: str
    label: str
    keys: str  # shown right-aligned in the palette, "" when the command has no key
    action: str  # TlApp.action_<action>


APP_COMMANDS: tuple[AppCommand, ...] = (
    AppCommand("new-record", "New record", "n", "new_record"),
    AppCommand("link", "Link the selection or open record to another record", "l", "link"),
    AppCommand(
        "tray-add", "Add the selection or open record to the reference tray", "R", "tray_add"
    ),
    AppCommand("tray-open", "Open the reference tray", "F4", "tray_open"),
    AppCommand("workflow", "Workflow actions for the open record", "w", "workflow"),
    AppCommand("trace", "Trace the open record through its links", "t", "trace"),
    AppCommand("feed", "Activity feed of the open record, or of the project", "F", "feed"),
    AppCommand("post", "Post to the feed", "p", "post"),
    AppCommand("tags", "Tag register: the project's tags and what they lack", "F8", "tags"),
    # P2-I3 materials logs (keys in the key map, `tl_tui/keymap.py`).
    AppCommand("stock", "Stock: lots on hand by location", "S", "stock"),
    AppCommand("movements", "Movements: receipts, issues, transfers, holds", "M", "movements"),
    AppCommand("mto-lines", "Take-off lines: required, reserved, issued, short", "D", "mto_lines"),
    AppCommand("receipts", "Receipts: deliveries, inspection, MTR", "E", "receipts"),
    AppCommand("items", "Items: the company item library", "I", "items"),
    AppCommand("locations", "Locations: storage places and what they hold", "W", "locations"),
    # P2-I4B toolcrib (T07a; the crib keys are in `tl_tui/widgets/toolcrib_screen.py`).
    AppCommand("toolcrib", "Toolcrib: issue and return a tool in one line", "", "toolcrib"),
    AppCommand("cwps", "Work packages: CWPs, state, budget, allocation", "", "cwps"),
    AppCommand("wbs", "WBS: the work breakdown tree and its cost codes", "", "wbs"),
    AppCommand("cwas", "Work areas: CWAs and their order on the path", "", "cwas"),
    # P2-I2 IWP screens (T07c; the IWP screen keys are in `tl_tui/widgets/iwp_register.py`).
    AppCommand("iwps", "IWP log: installation work packages, state and foremen", "", "iwps"),
    AppCommand(
        "constraints", "Constraint log: open constraints and their owners", "", "constraints"
    ),
    AppCommand("backlog", "Backlog: IWPs by view, with the sizing view", "", "backlog"),
    AppCommand("week", "Weekly cycle: look-ahead, constraint review, release", "", "week"),
    # P2-I4A requisition screens (T07d; `tl_tui/widgets/requisition_register.py`).
    AppCommand(
        "requisitions", "Requisitions: the requisition log, by kind and state", "", "requisitions"
    ),
    AppCommand("work-orders", "Work orders: the work order backlog, by state", "", "work_orders"),
    AppCommand("path", "Path of construction: the order of the areas, by version", "", "path"),
    AppCommand("packages", "External packages: EWP and PWP, forecast and actual", "", "packages"),
    AppCommand("punch", "Punch list: items by state, area and system", "", "punch"),
    # P2-I4B scaffold register (T07b; `tl_tui/widgets/scaffold_register.py`).
    AppCommand(
        "scaffolds",
        "Scaffold register: what stands, its state and next inspection",
        "",
        "scaffolds",
    ),
    AppCommand("inspections", "Inspections: by state and point", "", "inspections"),
    AppCommand("permits", "Permits to work: by state, type and area", "", "permits"),
    AppCommand("forms", "Forms: submissions and templates, and filling a form", "", "forms"),
    AppCommand("intake", "Intake: items the public intake received, and their fate", "", "intake"),
    AppCommand("settings", "about:config: settings and their history", "F9", "settings"),
    AppCommand("admin", "Accounts and agent tokens (admins)", "F10", "admin"),
    AppCommand(
        "project-people",
        "Project people: who holds which module role here (project admins)",
        "P",
        "project_people",
    ),
    AppCommand("review", "Review queue: accept or reject proposed values", "Ctrl+R", "review"),
    AppCommand(
        "integration",
        "Integration registry: endpoints, rules, actions (admins)",
        "Ctrl+E",
        "integration",
    ),
    AppCommand("schema", "Schema workbench: packages, review and publish", "Ctrl+O", "schema"),
    AppCommand("technical", "Technical details on or off (admins)", "Ctrl+D", "toggle_technical"),
    AppCommand("back", "Back to the previous record", "Alt+Left", "back"),
    AppCommand("forward", "Forward to the next record", "Alt+Right", "forward"),
    AppCommand("toggle-nav", "Show or hide the navigation panel", "F2", "toggle_nav"),
    AppCommand("toggle-context", "Show or hide the context panel", "F3", "toggle_context"),
    AppCommand("help", "Show the key map", "F1", "help"),
)


def register_commands() -> tuple[AppCommand, ...]:
    """One entry per installed register, by its label. An entry above with the register's slug
    is that register's already."""
    taken = {c.id for c in APP_COMMANDS}
    return tuple(
        AppCommand(slug, plural.capitalize(), "", f"open_register('{slug}')")
        for slug, plural in ((r.record.slug, r.record.plural) for r in registers())
        if slug not in taken
    )


def all_commands() -> tuple[AppCommand, ...]:
    return (*APP_COMMANDS, *register_commands())


def command_by_id(command_id: str) -> AppCommand | None:
    return next((c for c in all_commands() if c.id == command_id), None)
