"""What a kit module still needs in the lists a person reviews: ``review_lines``."""

from __future__ import annotations

import tomllib
from pathlib import Path

from tl_cli.scaffold import kit_lines
from tl_core.auth.access_words import AccessWordError, table_word
from tl_core.confidentiality import SUBJECT_LINKS
from tl_core.feed.cards import POLICY_EVENT_TYPES
from tl_core.numbering.config import get_numbering
from tl_schema.kit.ir import KitModule
from tl_schema.resources import schema_root


def review_root() -> Path:
    """The repository whose ``tests/tools`` lists are read."""
    return schema_root().parent


def review_lines(kit: KitModule) -> list[str]:
    """The exact lines the review lists still need, one per entry, led by the file.

    Access words, proposal exclusions, a numbering pattern for every record a create command makes
    the ``SUBJECT_LINKS`` row of a record hidden with another and ``POLICY_EVENT_TYPES`` for an
    event that declares the feed policy ``full`` or ``minimal``, which is ignored unless listed
    (``none`` is not asked for). Delegation marks travel in the command rows."""
    found: list[str] = []
    words = [r.view_word for r in kit.records if r.slug]
    words += [r.export_word for r in kit.records if r.export_word]
    words += [c.word for c in kit.commands]
    for word in dict.fromkeys(words):
        try:
            table_word(word)
        except AccessWordError:
            found.append(kit_lines.word_line(word))
    listed = tomllib.loads((review_root() / kit_lines.EXCLUSIONS).read_text(encoding="utf-8"))
    excluded = listed.get("commands", {})
    found += [
        kit_lines.exclusion_line(c.name)
        for c in kit.commands
        if not c.propose_tool and c.name not in excluded
    ]
    numbering = get_numbering()
    taken = {p.type_code for p in numbering.all()}
    for name in dict.fromkeys(c.record for c in kit.commands if c.kind == "create"):
        record_type = kit.record(name).record_type
        if numbering.find("project:P", record_type) is None:
            code = kit_lines.type_code(kit.name, taken)
            taken.add(code)
            found.append(kit_lines.numbering_line(record_type, code))
    found += [
        kit_lines.feed_line(e.event_type)
        for e in kit.events
        if e.feed_policy in ("full", "minimal") and e.event_type not in POLICY_EVENT_TYPES
    ]
    for record in kit.records:
        hidden = record.hidden
        if hidden.kind == "with_record" and not hidden.root:
            row = (record.record_type, record.table, "id", hidden.column)
            if row not in SUBJECT_LINKS:
                found.append(
                    kit_lines.subject_line(record.record_type, record.table, hidden.column)
                )
    return found
