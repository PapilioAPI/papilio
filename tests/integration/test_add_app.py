from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main


@pytest.fixture
def project(tmp_path: Path) -> Path:
    target = tmp_path / "orders"
    result = CliRunner().invoke(main, ["new", "orders-demo", "--path", str(target)])
    assert result.exit_code == 0, result.output
    return target


def test_add_app_creates_files_in_the_projects_layout(project: Path) -> None:
    command = ["add", "app", "billing", "--with", "api,contracts", "--path", str(project)]
    apps = project / "orders_demo/apps"
    route = "billing/api/__init__.py"
    provider = "billing/providers.py"
    contract = "billing/contracts/__init__.py"
    original_config = (project / "config.yml").read_bytes()
    original_manifest = (project / "pyproject.toml").read_bytes()
    runner = CliRunner()

    preview = runner.invoke(main, [*command, "--dry-run"], terminal_width=160)
    assert preview.exit_code == 0, preview.output
    assert route in preview.output
    assert not (apps / route).exists()

    result = runner.invoke(main, command, terminal_width=160)
    assert result.exit_code == 0, result.output
    assert (apps / route).read_text() == ""
    assert (apps / provider).is_file()
    assert (apps / contract).is_file()
    assert not (project / "tests" / "integration" / "test_billing_app.py").exists()
    assert all(not file.read_text() for file in apps.rglob("*.py") if file.name != "__init__.py")
    assert (project / "config.yml").read_bytes() == original_config
    assert (project / "pyproject.toml").read_bytes() == original_manifest

    (apps / route).write_text("# personalized route\n", encoding="utf-8")
    rejected = runner.invoke(main, command, terminal_width=160)
    assert rejected.exit_code == 1
    assert "differs" in rejected.output
    assert (apps / route).read_text(encoding="utf-8") == "# personalized route\n"


def test_app_package_cannot_shadow_an_existing_module(project: Path) -> None:
    apps = project / "orders_demo/apps"
    (apps / "billing.py").write_text("# existing API")
    result = CliRunner().invoke(main, ["add", "app", "billing", "--path", str(project)])
    assert result.exit_code == 1
    assert "billing.py" in result.output
    assert not (apps / "billing").exists()


def test_add_app_rejects_the_name_of_an_existing_cli_command(project: Path) -> None:
    command = ["add", "app", "run", "--path", str(project)]
    result = CliRunner().invoke(main, command)
    assert result.exit_code == 1
    assert "not available" in result.output


def test_adding_a_feature_leaves_the_provider_untouched(project: Path) -> None:
    runner = CliRunner()
    suffix = ["--path", str(project)]
    assert runner.invoke(main, ["add", "app", "shop", *suffix]).exit_code == 0
    base = project / "orders_demo/apps/shop"
    provider = base / "providers.py"
    provider.write_text("# custom")
    result = runner.invoke(main, ["add", "feature", "items", "--app", "shop", *suffix])
    assert result.exit_code == 0
    assert provider.read_text() == "# custom"
    assert (base / "domain/items.py").exists()


def test_add_app_rejects_symlinked_layer(project: Path, tmp_path: Path) -> None:
    apps = project / "orders_demo/apps"
    (apps / "shop").symlink_to(tmp_path, target_is_directory=True)
    result = CliRunner().invoke(main, ["add", "app", "shop", "--path", str(project)])
    assert result.exit_code != 0
    assert not (tmp_path / "providers.py").exists()
