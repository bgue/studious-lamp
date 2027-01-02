"""Comparing a read file with the project's register: the import plan (brief 9 M1; P1-I2-T12c).

``plan_import`` checks every row the way ``RegisterDocument`` will (the number against the registry
pattern, the type and discipline against their code lists) and against the register, and says what
would happen: register it, skip it because the project already has the number, or refuse it with
the reasons. It reads and writes nothing.
"""

from __future__ import annotations

from dataclasses import replace

from sqlalchemy import Connection
from tl_core.text import MSG_RECORD_ID, record_ids_in

from tl_mod_documents import registry
from tl_mod_documents.handlers.documents import register_problems
from tl_mod_documents.imports.model import ImportPlan, ImportRow


def _id_problems(row: ImportRow) -> list[str]:
    """The columns of a new row whose text holds a record id: registering it would be refused.
    The column is the file's header when the cell is found, else the field."""
    written = {
        "number": row.number,
        "title": row.title,
        "doc_type": row.doc_type,
        "discipline": row.discipline,
        "originator": row.originator,
        "revision": row.legacy_revision,
        "status": row.legacy_status,
        "date": row.legacy_date,
    }
    return [
        f"{next((h for h, cell in row.raw.items() if cell == value), name)}: {MSG_RECORD_ID}"
        for name, value in written.items()
        if value is not None and record_ids_in(value)
    ]


def plan_import(conn: Connection, scope: str, rows: list[ImportRow]) -> ImportPlan:
    """What importing ``rows`` into ``scope`` would do, row by row, in file order.

    A row is **invalid** when it carries problems from the mapping, has no title, repeats a number
    an earlier row of the file has, would register a record id in a text, or breaks a rule of
    ``RegisterDocument`` (``register_problems``); its reasons are added to its ``problems``. A valid
    row whose number the scope already holds is **exists** (listed by number, once); the others are
    **new**.
    """
    plan = ImportPlan()
    first_line: dict[str, int] = {}  # number to the line it first appeared on
    for row in rows:
        problems = list(row.problems)
        if row.number and row.number in first_line:
            problems.append(f"the number appears again; first on line {first_line[row.number]}")
        elif row.number:
            first_line[row.number] = row.line
        if not row.number and not problems:
            problems.append("the document number is blank")  # a hand-built row; read_rows says it
        if row.title is None:
            problems.append("the title is blank")
        if not problems:
            held = registry.find_document(conn, scope, row.number) is not None
            problems.extend(
                (not held and _id_problems(row))
                or register_problems(
                    conn,
                    scope,
                    row.number,
                    row.doc_type,
                    row.discipline,
                    title=row.title,
                    description=row.note,
                    originator=row.originator,
                )
            )
        if problems:
            plan.invalid.append(replace(row, problems=problems))
        elif registry.find_document(conn, scope, row.number) is not None:
            plan.exists.append(row.number)
        else:
            plan.new.append(row)
    return plan
