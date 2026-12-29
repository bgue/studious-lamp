"""Publishing a package that carries forms (P2-SITEFORMS S1): the fixture publishes four Published
templates; a bad one, or a clash of codes, writes nothing; a later version supersedes."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from tl_adapters.db import open_uow
from tl_core.forms.rules import content_hash
from tl_core.modules import ModuleLoadError, ModuleSpec, resolve_package_loaders, use_modules
from tl_core.services.commands import Command
from tl_mod_forms.commands import DraftFormTemplate, PublishFormTemplate
from tl_mod_forms.errors import FormTemplateError
from tl_mod_forms.handlers.template import (
    handle_draft_form_template,
    handle_publish_form_template,
    load_package_forms,
)
from tl_mod_schemareg.analysis import lint_errors, parse_content
from tl_mod_schemareg.errors import InvalidSchemaPackageError
from tl_mod_schemareg.handlers.packages import (
    AnalyseSchemaPackage,
    ApproveSchemaPackage,
    DraftSchemaPackage,
    PublishSchemaPackage,
    SubmitSchemaPackage,
)
from tl_mod_schemareg.testing import ADMIN, RegistryWorld

REPO = Path(__file__).resolve().parents[4]
PACKAGE = REPO / "schema" / "fixtures" / "packages" / "co.throughline.site-forms@1.0.0.yaml"
CODES = ["concrete-pour-record", "job-hazard-assessment", "pre-use-check", "toolbox-talk"]
EVENTS = "SELECT COUNT(*) FROM events"
TEMPLATES = "SELECT COUNT(*) FROM cur_forms_template"


def _data() -> dict[str, Any]:
    return copy.deepcopy(yaml.safe_load(PACKAGE.read_text(encoding="utf-8")))


def _text(data: dict[str, Any]) -> str:
    return yaml.safe_dump(data, sort_keys=False)


def _publish(world: RegistryWorld, content: str) -> str:
    package_id = world.do(DraftSchemaPackage, content=content).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    return package_id


def _templates(world: RegistryWorld) -> list[dict[str, Any]]:
    return world.rows(
        "SELECT t.*, r.status FROM cur_forms_template t JOIN cur_core_record r ON r.id = t.id "
        "ORDER BY t.form_code, t.template_version"
    )


def test_the_fixture_package_lints_clean() -> None:
    assert lint_errors(parse_content(PACKAGE.read_text(encoding="utf-8"))) == []


def test_the_fixture_publishes_four_published_templates(world: RegistryWorld) -> None:
    _publish(world, PACKAGE.read_text(encoding="utf-8"))
    rows = _templates(world)
    assert [r["form_code"] for r in rows] == CODES
    assert {r["status"] for r in rows} == {"Published"}
    for row in rows:
        assert row["package_id"] == "co.throughline.site-forms"
        assert row["package_version"] == "1.0.0"
        assert row["format_version"] == 3 and row["template_version"] == 1
        fields = json.loads(row["form_fields_json"])
        assert row["content_hash"] == content_hash(fields, fmt=3)
        assert row["published_on"] and row["supersedes_id"] is None
    by_code = {r["form_code"]: r for r in rows}
    assert by_code["pre-use-check"]["numbering_code"] == "PUC"
    assert by_code["concrete-pour-record"]["numbering_code"] is None
    assert json.loads(by_code["toolbox-talk"]["channels_json"]) == ["web", "message"]
    assert json.loads(by_code["pre-use-check"]["channels_json"]) == ["web"]
    assert by_code["job-hazard-assessment"]["answer_class"] == "restricted"
    keys = world.rows("SELECT key FROM cur_core_record WHERE type = 'forms.Template'")
    assert all(k["key"].startswith("TPL-") for k in keys)
    actors = world.rows(
        "SELECT DISTINCT actor FROM events WHERE event_type IN "
        "('Template.Created', 'Template.Published')"
    )
    assert [a["actor"] for a in actors] == [ADMIN]


def test_the_package_forms_match_the_fixture_templates() -> None:
    data = _data()
    for form in data["forms"]:
        old = yaml.safe_load(
            (REPO / "schema/fixtures/forms/templates" / f"{form['form_code']}.yaml").read_text()
        )
        assert form["fields"] == old["fields"], form["form_code"]
        assert form["title"] == old["title"]


def test_a_package_with_one_bad_field_writes_nothing(world: RegistryWorld) -> None:
    data = _data()
    data["forms"][3]["fields"][0]["kind"] = "record"  # a record question with no lookup
    package_id = world.do(DraftSchemaPackage, content=_text(data)).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(InvalidSchemaPackageError) as caught:
        world.do(SubmitSchemaPackage, package_id=package_id)
    assert "F005 forms.concrete-pour-record.v1.fields." in str(caught.value)
    assert int(world.scalar(EVENTS)) == before and int(world.scalar(TEMPLATES)) == 0


def test_the_loader_alone_refuses_a_bad_package_and_rolls_back(world: RegistryWorld) -> None:
    """Defence in depth: the loader checks every form before it writes the first, and a refusal
    leaves nothing stored (the unit of work rolls back)."""
    data = _data()
    data["forms"][3]["fields"][0]["kind"] = "bogus"
    doc = parse_content(_text(data))
    before = int(world.scalar(EVENTS))
    with pytest.raises(FormTemplateError) as caught, open_uow(world.db) as uow:
        cmd = Command(actor=ADMIN, source="test", scope="company")
        load_package_forms(uow, cmd, doc)
    assert "form concrete-pour-record:" in str(caught.value)
    assert int(world.scalar(EVENTS)) == before and int(world.scalar(TEMPLATES)) == 0


def test_a_failure_after_the_first_template_rolls_the_first_back(world: RegistryWorld) -> None:
    doc = parse_content(PACKAGE.read_text(encoding="utf-8"))
    before = int(world.scalar(EVENTS))
    with pytest.raises(RuntimeError), open_uow(world.db) as uow:
        cmd = Command(actor=ADMIN, source="test", scope="company")
        load_package_forms(uow, cmd, doc)
        assert int(uow.conn().execute(__import__("sqlalchemy").text(TEMPLATES)).scalar_one()) == 4
        raise RuntimeError("the publish fails after the loader")
    assert int(world.scalar(EVENTS)) == before and int(world.scalar(TEMPLATES)) == 0


def test_a_code_a_company_template_holds_is_refused_naming_it(world: RegistryWorld) -> None:
    with open_uow(world.db) as uow:
        handle_draft_form_template(
            uow,
            DraftFormTemplate(
                actor="user:ada",
                source="test",
                scope="company",
                title="Mine",
                form_code="toolbox-talk",
                fields=[_field("a")],
            ),
        )
    package_id = world.do(DraftSchemaPackage, content=PACKAGE.read_text(encoding="utf-8")).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(FormTemplateError) as caught:
        world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert "form toolbox-talk: that form code belongs to another template" in str(caught.value)
    assert int(world.scalar(EVENTS)) == before and int(world.scalar(TEMPLATES)) == 1
    assert world.package(package_id).state == "Approved"


def test_a_package_with_two_versions_of_one_code_is_refused_at_publish(
    world: RegistryWorld,
) -> None:
    """It lints clean (F002 is not built), so the loader refuses it at Publish, writing nothing."""
    data = _data()
    again = copy.deepcopy(data["forms"][3])
    again["version"] = 2
    data["forms"].append(again)
    assert lint_errors(parse_content(_text(data))) == []
    package_id = world.do(DraftSchemaPackage, content=_text(data)).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(FormTemplateError) as caught:
        world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert f"form {data['forms'][3]['form_code']}: a package brings one version of a form" in str(
        caught.value
    )
    assert int(world.scalar(EVENTS)) == before and int(world.scalar(TEMPLATES)) == 0
    assert world.package(package_id).state == "Approved"


def test_a_numbering_code_another_form_holds_is_refused_naming_it(world: RegistryWorld) -> None:
    with open_uow(world.db) as uow:
        handle_draft_form_template(
            uow,
            DraftFormTemplate(
                actor="user:ada",
                source="test",
                scope="company",
                title="Mine",
                form_code="my-talk",
                numbering_code="TBT",
                fields=[_field("a")],
            ),
        )
    package_id = world.do(DraftSchemaPackage, content=PACKAGE.read_text(encoding="utf-8")).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(FormTemplateError) as caught:
        world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert "numbering code TBT: that numbering code belongs to another form" in str(caught.value)
    assert int(world.scalar(EVENTS)) == before and int(world.scalar(TEMPLATES)) == 1


def test_a_later_version_supersedes_the_earlier_templates(world: RegistryWorld) -> None:
    _publish(world, PACKAGE.read_text(encoding="utf-8"))
    data = _data()
    data["version"] = "1.0.1"
    for form in data["forms"]:
        form["version"] = 2
    data["forms"][0]["fields"][0]["text"] = "Equipment and its tag number"
    _publish(world, _text(data))
    rows = _templates(world)
    assert len(rows) == 8
    live = [r for r in rows if r["status"] == "Published"]
    assert sorted(r["form_code"] for r in live) == CODES
    assert {r["package_version"] for r in live} == {"1.0.1"}
    retired = [r for r in rows if r["status"] == "Retired"]
    assert sorted(r["form_code"] for r in retired) == CODES
    newer = {r["form_code"]: r for r in live}
    older = {r["form_code"]: r for r in retired}
    for code in CODES:
        assert newer[code]["supersedes_id"] == older[code]["id"]
        assert newer[code]["template_version"] == 2
        assert newer[code]["numbering_code"] == older[code]["numbering_code"]


def test_a_later_version_must_follow_the_version_held(world: RegistryWorld) -> None:
    _publish(world, PACKAGE.read_text(encoding="utf-8"))
    data = _data()
    data["version"] = "1.0.1"  # every form is still version 1
    for form in data["forms"]:
        form["title"] = f"{form['title']} changed"
    package_id = world.do(DraftSchemaPackage, content=_text(data)).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(FormTemplateError) as caught:
        world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert "does not follow the version held" in str(caught.value)
    assert int(world.scalar(EVENTS)) == before


def _refused(world: RegistryWorld, data: dict[str, Any]) -> str:
    """Publish ``data``, which is refused with no event of the publication; the refusal text."""
    package_id = world.do(DraftSchemaPackage, content=_text(data)).stream_id
    world.do(AnalyseSchemaPackage, package_id=package_id)
    world.do(SubmitSchemaPackage, package_id=package_id)
    world.do(ApproveSchemaPackage, ADMIN, package_id=package_id)
    before = int(world.scalar(EVENTS))
    with pytest.raises(FormTemplateError) as caught:
        world.do(PublishSchemaPackage, ADMIN, package_id=package_id)
    assert int(world.scalar(EVENTS)) == before
    return str(caught.value)


def test_an_edition_that_repeats_the_forms_writes_no_template_event(world: RegistryWorld) -> None:
    _publish(world, PACKAGE.read_text(encoding="utf-8"))
    before = _templates(world)
    count = "SELECT COUNT(*) FROM events e JOIN cur_forms_template t ON t.id = e.stream_id"
    written = int(world.scalar(count))
    data = _data()
    data["version"] = "1.0.1"
    _publish(world, _text(data))
    assert _templates(world) == before
    assert int(world.scalar(count)) == written


@pytest.mark.parametrize(
    "part", ["title", "fields", "channels", "numbering_code", "answer_class", "bound_record_type"]
)
def test_the_same_version_with_other_content_is_refused(world: RegistryWorld, part: str) -> None:
    _publish(world, PACKAGE.read_text(encoding="utf-8"))
    data = _data()
    data["version"] = "1.0.1"
    web_only = [f for f in data["forms"] if f.get("channels", ["web"]) == ["web"]]
    form = web_only[0] if part == "answer_class" else None
    if form is None:
        (form,) = [f for f in data["forms"] if f["form_code"] == "toolbox-talk"]
    if part == "title":
        form["title"] = "Another title"
    elif part == "fields":
        form["fields"][0]["text"] = "Another question"
    elif part == "channels":
        form["channels"] = ["web"] if form["channels"] != ["web"] else ["web", "message"]
    elif part == "numbering_code":
        form["numbering_code"] = None
    elif part == "bound_record_type":
        form["bound_record_type"] = "awp.IWP"
    else:
        form["answer_class"] = None if form.get("answer_class") else "internal"
    refusal = _refused(world, data)
    assert f"form {form['form_code']}: version 1 does not follow the version held" in refusal


def test_a_retired_template_is_not_revived(world: RegistryWorld) -> None:
    _publish(world, PACKAGE.read_text(encoding="utf-8"))
    later = _data()
    later["version"] = "1.0.1"
    for form in later["forms"]:
        form["version"] = 2
    _publish(world, _text(later))
    again = _data()
    again["version"] = "1.0.2"  # the forms of the first edition, whose templates are retired
    text = _refused(world, again)
    assert "form toolbox-talk: version 1 is retired; a package does not revive it" in text


def test_a_company_template_publish_is_not_changed_by_the_package(world: RegistryWorld) -> None:
    with open_uow(world.db) as uow:
        made = handle_draft_form_template(
            uow,
            DraftFormTemplate(
                actor="user:ada",
                source="test",
                scope="company",
                title="Mine",
                fields=[_field("a")],
            ),
        )
    with open_uow(world.db) as uow:
        handle_publish_form_template(
            uow,
            PublishFormTemplate(
                actor="user:ada", source="test", scope="company", template_id=made.stream_id
            ),
        )
    row = _templates(world)[0]
    assert row["package_id"] is None and row["package_version"] is None


def _field(fid: str) -> dict[str, Any]:
    return {
        "id": fid, "text": f"Question {fid}", "kind": "text", "required": True, "unit": None,
        "min": None, "max": None, "choices": None, "fails_when": None, "section": None,
        "help": None, "visible_when": None,
    }  # fmt: skip


def test_the_forms_module_registers_the_one_loader() -> None:
    assert load_package_forms in resolve_package_loaders()


def test_a_package_loader_may_name_only_its_own_package() -> None:
    def spec(ref: str) -> ModuleSpec:
        return ModuleSpec(
            name="demo", record_types=frozenset(), projectors=list, package_loaders=(ref,)
        )

    assert spec("tl_mod_demo.loader:load").package_loaders == ("tl_mod_demo.loader:load",)
    for foreign in ("tl_mod_forms.handlers.template:load_package_forms", "os:getcwd", "bad ref"):
        with pytest.raises(ModuleLoadError):
            spec(foreign)
    with pytest.raises(ModuleLoadError):
        ModuleSpec(
            name="demo",
            record_types=frozenset(),
            projectors=list,
            package_loaders="tl_mod_demo.loader:load",  # type: ignore[arg-type]
        )


def test_a_loader_that_does_not_resolve_refuses_the_publish_text() -> None:
    from tl_core.modules import ModuleHookError

    broken = ModuleSpec(
        name="demo",
        record_types=frozenset(),
        projectors=list,
        package_loaders=("tl_mod_demo.nothing:load",),
    )
    with use_modules([broken]), pytest.raises(ModuleHookError) as caught:
        resolve_package_loaders()
    assert "tl_mod_demo" not in str(caught.value).replace("module 'demo'", "")
