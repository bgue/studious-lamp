"""models section of the demo project (P2-MOD2-T11a, scopes P2-MOD3-T7a): two stored models on two
documents, three punch items, two of them with an ``xref`` to those models, and two scopes on the
public model. One module-scoped run with the section (and awp, constraints for the IWP link), one
with the minimal sections (no awp), one without the section (counter-check). Each run builds a fresh
SQLite ledger in a child process.
"""

from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from sqlalchemy import text
from tl_adapters.db import open_uow

from dev.seed.demo_project.models import (
    DOC_HIDDEN,
    DOC_PUBLIC,
    LABEL_HIDDEN,
    LABEL_PUBLIC,
    MODEL_HIDDEN,
    MODEL_PUBLIC,
    SCOPE_LINKED,
    SCOPE_PLAIN,
    SUBJECT_HIDDEN,
    SUBJECT_NONE,
    SUBJECT_PUBLIC,
)
from dev.seed.demo_project.registry import ORDER, SECTIONS

ROOT = Path(__file__).resolve().parents[2]
Runner = Callable[..., subprocess.CompletedProcess[str]]
BASE = "core,engineering,documents"
WITH = f"{BASE},awp,constraints,models"
MINIMAL = f"{BASE},models"


@dataclass(frozen=True)
class Run:
    db: Path
    stdout: str
    returncode: int


def generate(db: Path, objects: Path, sections: str, run: Runner = subprocess.run) -> Run:
    env = {**os.environ, "TL_ENV": "dev", "PYTHONPATH": str(ROOT)}
    done = run(
        [
            sys.executable,
            "-m",
            "dev.seed.demo_project",
            "--db",
            str(db),
            "--objects",
            str(objects),
            "--sections",
            sections,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=900,
    )
    return Run(db, done.stdout, done.returncode)


def rows(db: Path, sql: str, **params: object) -> list[dict[str, object]]:
    with open_uow(db, readonly=True) as uow:
        return [dict(r) for r in uow.conn().execute(text(sql), params).mappings()]


@pytest.fixture(scope="module")
def runs(tmp_path_factory: pytest.TempPathFactory, demo_world: Runner) -> dict[str, Run]:
    base = tmp_path_factory.mktemp("demo-project-models")
    made = {
        "with": generate(base / "with.db", base / "o-with", WITH, run=demo_world),
        "minimal": generate(base / "minimal.db", base / "o-minimal", MINIMAL, run=demo_world),
        "without": generate(base / "without.db", base / "o-without", BASE, run=demo_world),
    }
    for name, run in made.items():
        assert run.returncode == 0, f"{name} failed: {run.stdout[-500:]}"
    return made


def test_the_two_documents_have_one_issued_revision_and_a_rendition(runs: dict[str, Run]) -> None:
    db = runs["with"].db
    for number in (DOC_PUBLIC, DOC_HIDDEN):
        doc = rows(db, "SELECT id FROM cur_documents_document WHERE number = :n", n=number)
        assert len(doc) == 1, number
        revisions = rows(
            db,
            "SELECT code, issue_status FROM cur_documents_revision WHERE document_id = :d",
            d=doc[0]["id"],
        )
        assert [(r["code"], r["issue_status"]) for r in revisions] == [("A", "IFC")]
        sheets = rows(
            db,
            "SELECT page_count FROM cur_documents_rendition WHERE document_id = :d "
            "AND is_current = 1",
            d=doc[0]["id"],
        )
        assert [r["page_count"] for r in sheets] == [1]


def test_the_hidden_document_is_restricted_and_the_public_one_is_not(runs: dict[str, Run]) -> None:
    db = runs["with"].db
    found = {
        str(r["number"]): r["confidentiality"]
        for r in rows(
            db,
            "SELECT number, confidentiality FROM cur_documents_document WHERE number IN (:a, :b)",
            a=DOC_PUBLIC,
            b=DOC_HIDDEN,
        )
    }
    assert found[DOC_HIDDEN] == "restricted"
    assert found[DOC_PUBLIC] is None


def test_two_stored_models_name_their_documents_with_the_pinned_titles(
    runs: dict[str, Run],
) -> None:
    db = runs["with"].db
    docs = {
        str(r["number"]): str(r["id"])
        for r in rows(
            db,
            "SELECT number, id FROM cur_documents_document WHERE number IN (:a, :b)",
            a=DOC_PUBLIC,
            b=DOC_HIDDEN,
        )
    }
    models = rows(
        db,
        "SELECT r.title AS title, m.storage AS storage, m.document_id AS document_id "
        "FROM cur_models_model m JOIN cur_core_record r ON r.id = m.id ORDER BY r.title",
    )
    assert sorted(str(m["title"]) for m in models) == sorted([MODEL_PUBLIC, MODEL_HIDDEN])
    by_title = {str(m["title"]): m for m in models}
    assert all(m["storage"] == "stored" for m in models)
    assert by_title[MODEL_PUBLIC]["document_id"] == docs[DOC_PUBLIC]
    assert by_title[MODEL_HIDDEN]["document_id"] == docs[DOC_HIDDEN]


def test_three_punch_items_and_the_first_two_point_at_their_models(runs: dict[str, Run]) -> None:
    db = runs["with"].db
    punch = {
        str(r["subject"]): r
        for r in rows(
            db,
            "SELECT r.id AS id, r.title AS subject, r.psets_json AS psets, "
            "r.pset__xref__kind AS kind, r.pset__xref__document_id AS document_id "
            "FROM cur_core_record r JOIN cur_quality_punch_item p ON p.id = r.id "
            "WHERE r.title IN (:a, :b, :c)",
            a=SUBJECT_PUBLIC,
            b=SUBJECT_HIDDEN,
            c=SUBJECT_NONE,
        )
    }
    assert set(punch) == {SUBJECT_PUBLIC, SUBJECT_HIDDEN, SUBJECT_NONE}
    models = {
        str(r["title"]): str(r["id"])
        for r in rows(
            db,
            "SELECT r.id AS id, r.title AS title FROM cur_models_model m "
            "JOIN cur_core_record r ON r.id = m.id",
        )
    }
    assert punch[SUBJECT_PUBLIC]["kind"] == "model"
    assert punch[SUBJECT_PUBLIC]["document_id"] == models[MODEL_PUBLIC]
    assert punch[SUBJECT_HIDDEN]["kind"] == "model"
    assert punch[SUBJECT_HIDDEN]["document_id"] == models[MODEL_HIDDEN]
    assert punch[SUBJECT_NONE]["kind"] is None
    assert punch[SUBJECT_NONE]["document_id"] is None
    assert LABEL_PUBLIC in str(punch[SUBJECT_PUBLIC]["psets"])
    assert LABEL_HIDDEN in str(punch[SUBJECT_HIDDEN]["psets"])


def test_two_scopes_on_the_public_model_and_the_linked_one_names_the_first_iwp(
    runs: dict[str, Run],
) -> None:
    db = runs["with"].db
    public = rows(
        db,
        "SELECT r.id AS id FROM cur_models_model m JOIN cur_core_record r ON r.id = m.id "
        "WHERE r.title = :t",
        t=MODEL_PUBLIC,
    )
    first_iwp = rows(
        db,
        "SELECT r.id AS id FROM cur_core_record r WHERE r.type = 'awp.IWP' ORDER BY r.key LIMIT 1",
    )
    scopes = {
        str(r["title"]): r
        for r in rows(
            db,
            "SELECT r.title AS title, s.model_id AS model_id, s.link_id AS link_id "
            "FROM cur_models_scope s JOIN cur_core_record r ON r.id = s.id",
        )
    }
    assert set(scopes) == {SCOPE_LINKED, SCOPE_PLAIN}
    assert all(s["model_id"] == public[0]["id"] for s in scopes.values())
    assert scopes[SCOPE_LINKED]["link_id"] == first_iwp[0]["id"]
    assert scopes[SCOPE_PLAIN]["link_id"] is None


def test_the_hidden_model_has_no_scope(runs: dict[str, Run]) -> None:
    db = runs["with"].db
    hidden = rows(
        db,
        "SELECT r.id AS id FROM cur_models_model m JOIN cur_core_record r ON r.id = m.id "
        "WHERE r.title = :t",
        t=MODEL_HIDDEN,
    )
    found = rows(
        db,
        "SELECT COUNT(*) AS n FROM cur_models_scope WHERE model_id = :m",
        m=hidden[0]["id"],
    )
    assert int(str(found[0]["n"])) == 0


def test_without_awp_only_the_plain_scope_exists_and_it_has_no_link(
    runs: dict[str, Run],
) -> None:
    found = rows(
        runs["minimal"].db,
        "SELECT r.title AS title, s.link_id AS link_id "
        "FROM cur_models_scope s JOIN cur_core_record r ON r.id = s.id",
    )
    assert [(str(r["title"]), r["link_id"]) for r in found] == [(SCOPE_PLAIN, None)]


def test_the_constants_are_pinned_by_value() -> None:
    assert DOC_PUBLIC == "P200-300-GA-0901"
    assert DOC_HIDDEN == "P200-300-GA-0902"
    assert MODEL_PUBLIC == "MDL-0001 Tank farm unit model"
    assert MODEL_HIDDEN == "MDL-0002 Crude transfer model"
    assert SUBJECT_PUBLIC == "MDL demo: valve on the unit model"
    assert SUBJECT_HIDDEN == "MDL demo: line on the crude transfer model"
    assert SUBJECT_NONE == "MDL demo: no place recorded"
    assert LABEL_PUBLIC == "Valve V-1027 on the unit model"
    assert LABEL_HIDDEN == "Line L-301 on the crude transfer model"
    assert SCOPE_LINKED == "Pump house, level 1"
    assert SCOPE_PLAIN == "Pump house, level 2"


def test_the_section_is_last_and_needs_its_record_types() -> None:
    assert ORDER[-4:] == ("models", "channel", "siteforms", "techreg")  # the roster tail
    assert SECTIONS["models"].needs == (
        "models.Model",
        "quality.PunchItem",
        "documents.Document",
    )


def test_without_the_section_no_model_document_exists(runs: dict[str, Run]) -> None:
    found = rows(
        runs["without"].db,
        "SELECT COUNT(*) AS n FROM cur_documents_document WHERE number LIKE 'P200-300-GA-09%'",
    )
    assert int(str(found[0]["n"])) == 0
