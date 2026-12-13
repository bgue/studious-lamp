"""The Models module spec: four record types, seven commands with their words and marks, hooks."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import yaml
from tl_core.auth.access_words import load_access_words
from tl_core.modules import hook_failures, load_modules, resolve_hook
from tl_mod_models import MODULE
from tl_mod_models.commands import RegisterModel
from tl_mod_models.create_from_fragment import TARGETS, AttachView, CreateFromFragment
from tl_mod_models.handlers import handle_create_from_fragment
from tl_mod_models.module import COMMANDS, projectors, spec
from tl_mod_models.names import RECORD_TYPES
from tl_schema.generated.offline_classes import OFFLINE_CLASSES

ROOT = Path(__file__).resolve().parents[4]
WORDS = {
    "models.view": "read",
    "models.register": "user",
    "models.retire": "controller",
    "models.annotate": "user",
}


def test_the_spec_has_four_record_types_and_four_projectors() -> None:
    built = spec()
    assert built.name == MODULE == "models"
    assert (
        built.record_types
        == RECORD_TYPES
        == {
            "models.Model",
            "models.ModelRevision",
            "models.Scope",
            "models.Viewpoint",
        }
    )
    assert len(projectors()) == 4 == len(built.projectors())
    handled = set().union(*(p.handles for p in projectors()))
    assert handled == {
        "Model.Registered",
        "Model.Retired",
        "ModelRevision.Added",
        "Scope.Added",
        "Scope.Retired",
        "Viewpoint.Recorded",
    }


def test_seven_commands_with_their_words_the_wrapper_is_the_only_viewpoint_command() -> None:
    assert dict(spec().command_words) == {
        "RegisterModel": "models.register",
        "AddModelRevision": "models.register",
        "RetireModel": "models.retire",
        "AddScope": "models.register",
        "RetireScope": "models.retire",
        "CreateFromFragment": "models.annotate",
        "AttachView": "models.annotate",
    }
    assert {row.model.__name__ for row in COMMANDS} == set(spec().command_words)
    assert [row.model.__name__ for row in COMMANDS if "Viewpoint" in row.model.__name__] == []
    assert not spec().generic_commands


def test_the_proposable_row_is_one_wrapper_with_no_agent_tool_until_the_tool_exists() -> None:
    (row,) = spec().proposable
    assert (row.tool, row.model, row.access) == (
        "propose_create_from_fragment",
        CreateFromFragment,
        "user",
    )
    assert row.handler is handle_create_from_fragment and row.agent_tool is False  # T6 flips it
    assert AttachView not in {p.model for p in spec().proposable}


def test_the_correspondence_row_that_runs_an_rfi_nested_names_no_agent_tool() -> None:
    from tl_core.modules import module_proposables
    from tl_mod_correspondence.handlers.technical import RaiseTechnical

    row = module_proposables()["raise_technical"]
    assert (row.model, row.access, row.agent_tool) == (RaiseTechnical, "user", False)
    assert {p.model.__name__ for p in module_proposables().values()} >= set(TARGETS)


def test_the_words_are_in_the_table_and_only_the_read_word_is_an_agent_action() -> None:
    """P2-MOD2 S5 (owner principle 2026-12-11): an agent reads the Models like a person holding
    the same word; the three command words stay closed."""
    table = load_access_words()
    assert {w: table[w] for w in WORDS} == WORDS
    from tl_core.auth.provider import AGENT_ACTIONS
    from tl_mcp.identity import MCP_ACTIONS

    assert {"models.view", "locations.read"} <= set(AGENT_ACTIONS)
    assert not {"models.register", "models.retire", "models.annotate"} & set(AGENT_ACTIONS)
    assert not {"models.register", "models.retire", "models.annotate"} & set(MCP_ACTIONS)
    # no command of the module is an agent word, and no command is a tool
    for command in spec().command_words:
        assert f"command.{command}" not in {*AGENT_ACTIONS, *MCP_ACTIONS}
        assert f"control.command.{command}" not in {*AGENT_ACTIONS, *MCP_ACTIONS}
    assert sorted(a for a in (*AGENT_ACTIONS, *MCP_ACTIONS) if "model" in a) == [
        "mcp.get_model",
        "mcp.list_models",
        "models.view",
    ]
    assert "mcp.get_locations" in MCP_ACTIONS


def test_every_row_is_marked_excluded_from_delegation() -> None:
    marks = {row.model.__name__: row.meta["delegation"] for row in COMMANDS}
    assert set(marks.values()) == {"excluded:access", "excluded:reserved"}
    assert marks["RetireModel"] == marks["RetireScope"] == "excluded:reserved"


def test_the_viewpoint_is_draft_only_with_the_wrapper_as_its_one_drafting_command() -> None:
    assert OFFLINE_CLASSES["models.Viewpoint"] == "draft_only"
    for kind in ("Model", "ModelRevision", "Scope"):
        assert OFFLINE_CLASSES[f"models.{kind}"] == "none"
    assert spec().offline_drafts == {"models.Viewpoint": frozenset({"CreateFromFragment"})}


def test_the_hooks_name_the_modules_own_package_and_resolve() -> None:
    built = spec()
    assert str(built.commands).startswith("tl_mod_models")
    assert all(ref.startswith("tl_mod_models") for ref in built.cli_groups)
    assert built.read_routers == ("tl_mod_models.routes:router",)
    assert built.tools == ("tl_mod_models.tools:register_models_tools",)
    assert resolve_hook(built, "commands") and len(resolve_hook(built, "cli_groups")) == 1
    assert len(resolve_hook(built, "read_routers")) == 1 and len(resolve_hook(built, "tools")) == 1
    assert MODULE not in hook_failures()


def test_the_platform_discovers_the_module_through_its_entry_point() -> None:
    by_name = {m.name: m for m in load_modules()}
    assert by_name["models"].record_types == RECORD_TYPES


def test_the_schema_files_round_trip_through_just_gen() -> None:
    done = subprocess.run(
        [sys.executable, "-m", "tl_schema.generate", "--check"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_schema_names_no_converter_and_no_viewer_library() -> None:
    for path in (ROOT / "schema/modules/models").glob("*.yaml"):
        yaml.safe_load(path.read_text())
        text = path.read_text().lower()
        assert "xeokit" not in text and "web-ifc" not in text and "web_ifc" not in text
    for path in (ROOT / "packages/tl-modules/models/src").rglob("*.py"):
        text = path.read_text().lower()
        assert "xeokit" not in text and "web-ifc" not in text and "web_ifc" not in text


def test_no_command_carries_a_storage_change_after_registration() -> None:
    changed = [
        row.model.__name__
        for row in COMMANDS
        if "storage" in row.model.model_fields
        and row.model is not RegisterModel
        and row.model.__name__ != "AddScope"
    ]
    assert changed == []
