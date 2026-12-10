"""The certification record (P2-SCH2 S1): table, event, offline class, setting and access words."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml
from linkml_runtime.utils.schemaview import SchemaView
from tl_core.auth.access_words import load_access_words, table_word
from tl_core.services.errors import InvalidSettingValueError
from tl_core.settings.reader import SettingsReader
from tl_core.settings.registry import load_definitions
from tl_core.settings.values import normalise
from tl_schema.ddl_loader import statements
from tl_schema.generated.offline_classes import OFFLINE_CLASSES

ROOT = Path(__file__).resolve().parents[3]
SCHEMA = ROOT / "schema"
SCHEDULE = SCHEMA / "modules" / "schedule"
TYPE = "schedule.Certification"
TABLE = "cur_schedule_certification"
KEY = "schedule.certification_kinds"

COLUMNS = [
    "id",
    "scope",
    "schedule_id",
    "schedule_code",
    "number",
    "snapshot_id",
    "snapshot_number",
    "kind",
    "note",
    "certified_by",
    "certified_at",
    "data_date",
    "source_sha256",
    "typed_sha256",
    "last_seq",
]
FORBIDDEN = ("superseded", "withdrawn", "status", "state")


def _view() -> Any:
    return SchemaView(str(SCHEDULE / "certification.yaml"))


def _slot(name: str) -> Any:
    return _view().induced_slot(name, "Certification")


def _annotation(obj: Any, tag: str) -> str | None:
    annotations: Any = getattr(obj, "annotations", None)
    if annotations is None or tag not in annotations:
        return None
    return str(annotations[tag].value)


def test_the_class_is_the_record_type_with_no_workflow_and_online_only() -> None:
    cls = _view().get_class("Certification")
    assert _annotation(cls, "tl:record_types") == TYPE
    assert _annotation(cls, "tl:offline") == "none"
    assert OFFLINE_CLASSES[TYPE] == "none"
    assert "tl:workflow" not in (cls.annotations or {})
    assert "certification" in (SCHEDULE / "module.yaml").read_text(encoding="utf-8")
    assert not (ROOT / "schema" / "fixtures" / "workflows" / "schedule-certification.yaml").exists()


def test_table_columns_in_order() -> None:
    sql = "\n".join(statements(TABLE, "sqlite"))
    body = sql.split(");", 1)[0]
    assert [line.split()[0] for line in body.splitlines()[1:] if line.strip()] == COLUMNS
    for dialect in ("sqlite", "postgres"):
        assert statements("v_schedule_certification", dialect)


def test_the_number_is_unique_per_schedule_and_the_reads_are_indexed() -> None:
    for dialect in ("sqlite", "postgres"):
        sql = "\n".join(statements(TABLE, dialect))
        assert re.search(r"CREATE UNIQUE INDEX [^;]* ON \S+ \(schedule_id, number\);", sql)
        assert f"ix_{TABLE}_schedule_id ON {TABLE} (schedule_id)" in sql
        assert f"ix_{TABLE}_snapshot_id ON {TABLE} (snapshot_id)" in sql
        assert f"ON {TABLE} (schedule_id, kind, number)" in sql
        assert sql.count("CREATE UNIQUE INDEX") == 1


def test_no_field_says_a_certification_is_superseded_withdrawn_or_in_a_state() -> None:
    names = [str(n) for n in _view().get_class("Certification").attributes]
    assert names == COLUMNS
    assert not [n for n in names if n.startswith(FORBIDDEN)]
    events = (SCHEDULE / "events.yaml").read_text(encoding="utf-8")
    types = re.findall(r"tl:event_type: (Certification\.\S+)", events)
    assert types == ["Certification.Made"]


@pytest.mark.parametrize(("column", "limit"), [("kind", 32), ("note", 500), ("certified_by", 64)])
def test_text_columns_have_their_length_limit(column: str, limit: int) -> None:
    pattern = _slot(column).pattern
    ok = "a" * limit
    assert re.fullmatch(pattern, ok), column
    assert not re.fullmatch(pattern, ok + "a"), column


def test_the_made_event_is_silent_and_carries_the_frozen_fields() -> None:
    doc: dict[str, Any] = yaml.safe_load((SCHEDULE / "events.yaml").read_text(encoding="utf-8"))
    cls: dict[str, Any] = doc["classes"]["CertificationMadePayload"]
    assert cls["annotations"]["tl:event_type"] == "Certification.Made"
    slots: dict[str, Any] = cls["attributes"]
    assert set(slots) == {
        "record_id",
        "schedule_id",
        "snapshot_id",
        "snapshot_number",
        "number",
        "kind",
        "note",
        "data_date",
        "source_sha256",
        "typed_sha256",
        "at",
        "feed_policy",
    }
    assert slots["feed_policy"]["equals_string"] == "none"
    assert slots["at"]["annotations"]["tl:valid_time"] == "at"
    assert not slots["at"].get("required")


def test_the_kinds_setting_has_its_default_scopes_and_pattern() -> None:
    found = {d.key: d for d in load_definitions(SCHEMA / "settings" / "platform.yaml")}[KEY]
    assert (found.type, found.default, found.lockable) == (
        "list",
        ["baseline", "update", "recovery"],
        True,
    )
    assert list(found.scopes) == ["platform", "company", "project"]
    assert found.validation is not None
    assert found.validation.pattern == "^[a-z][a-z0-9_-]{0,31}$"


def test_the_reader_answers_the_default() -> None:
    assert SettingsReader().get(KEY) == ["baseline", "update", "recovery"]


def test_a_project_override_is_read_back(new_db: Any) -> None:
    from tl_adapters.db import make_uow_factory
    from tl_core import settings as S
    from tl_core.settings.reader import conn_factory_from
    from tl_testkit.settings.settings_world import ALICE, P1, SRC, World

    db = new_db()
    World(db)
    factory = make_uow_factory(db)
    try:
        with factory() as uow:
            S.set_setting(
                uow, key=KEY, layer=P1, value=["baseline", "as-built"], actor=ALICE, source=SRC
            )
        reader = SettingsReader(conn_factory_from(factory))
        assert reader.get(KEY, project="P1") == ["baseline", "as-built"]
        assert reader.get(KEY) == ["baseline", "update", "recovery"]
    finally:
        factory.dispose()


@pytest.mark.parametrize("bad", ["Baseline", "x" * 33, "1st", "a b", ""])
def test_a_word_with_upper_case_or_over_long_is_refused(bad: str) -> None:
    found = {d.key: d for d in load_definitions(SCHEMA / "settings" / "platform.yaml")}[KEY]
    with pytest.raises(InvalidSettingValueError, match="pattern"):
        normalise(found, ["baseline", bad])


def test_a_word_of_32_characters_is_accepted() -> None:
    found = {d.key: d for d in load_definitions(SCHEMA / "settings" / "platform.yaml")}[KEY]
    assert normalise(found, ["a" * 32, "x-y_z9"]) == ["a" * 32, "x-y_z9"]


def test_the_two_words_load_with_their_table_words() -> None:
    words = load_access_words()
    assert words["schedule.view"] == "read" and words["schedule.certify"] == "controller"
    assert table_word("schedule.view") == "read"
    assert table_word("schedule.certify") == "controller"
