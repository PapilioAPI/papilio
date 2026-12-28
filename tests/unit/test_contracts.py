from pathlib import Path

import typer
from typer.main import get_command

from papilio.update._contracts import Contract, api_contract, commands, fields
from papilio.update._plan import Plan
from papilio.update._verify import Report, compare_contracts, workspace


def test_cli_command_options_are_read_without_executing_them() -> None:
    cli = typer.Typer()

    @cli.command()
    def send(limit: int = 1) -> None:
        raise AssertionError("must not execute the command")

    items: Contract = {}
    commands(get_command(cli), "shop", items)
    assert items["shop --limit"].startswith("optional ")


def test_contract_report_blocks_losses_and_new_required_inputs(tmp_path: Path) -> None:
    old = Report(
        contracts={
            "api": {"GET /orders": "route"},
            "cli": {"send --id": "required int"},
            "config": {"Config.name": "optional string"},
        }
    )
    new = Report(
        contracts={
            "api": {"POST /orders": "route"},
            "cli": {"send --new": "optional int"},
            "config": {"Config.name": "required string", "Config.extra": "required integer"},
        }
    )
    plan = Plan(tmp_path, {})
    compare_contracts(plan, old, new)
    assert len(plan.contracts) == 6
    assert len(plan.blocked) == 4
    assert all("POST" not in msg and "--new" not in msg for msg in plan.blocked)


def test_configuration_ignores_values_and_descriptions() -> None:
    result: Contract = {}
    fields(
        {"required": ["key"], "properties": {"key": {"type": "string", "default": "secret"}}},
        "Config",
        result,
    )
    assert result == {"Config.key": "required string"}


def test_openapi_parameters_responses_and_components() -> None:
    result = api_contract(
        {
            "paths": {
                "/team": {
                    "get": {
                        "parameters": [{"in": "query", "name": "q", "schema": {"type": "string"}}],
                        "responses": {
                            "200": {
                                "content": {
                                    "application/json": {
                                        "schema": {
                                            "type": "array",
                                            "items": {"$ref": "#/components/schemas/User"},
                                        }
                                    }
                                }
                            }
                        },
                    }
                }
            },
            "components": {
                "schemas": {"User": {"required": ["id"], "properties": {"id": {"type": "integer"}}}}
            },
        }
    )
    assert result["GET /team query q"] == "optional string"
    assert result["GET /team 200 application/json"] == "array[#/components/schemas/User]"
    assert result["User.id"] == "required integer"


def test_workspace_keeps_fixtures_without_copying_live_settings(tmp_path: Path) -> None:
    root = tmp_path / "source"
    root.mkdir()
    for name in ("config.yml", ".env", "config.example.yml", "demo.json"):
        (root / name).write_text(name)
    (root / "linked").symlink_to(root / "config.yml")
    (root / ".venv").mkdir()
    dest = tmp_path / "copy"
    workspace(Plan(root, {}), dest)
    assert {p.name for p in dest.iterdir()} == {"config.example.yml", "demo.json"}
