import json
from pathlib import Path
from tomllib import loads

import pytest
from typer.testing import CliRunner

from papilio.cli import main


def invoke(root: Path, *args: str, ok: bool = True) -> str:
    command = [*args, "--path", str(root)]
    result = CliRunner().invoke(main, command)
    if ok:
        assert result.exit_code == 0, result.output
        return result.stdout
    assert result.exit_code != 0
    assert not result.stdout
    return result.stderr


def test_preview_matches_files_and_repeated_creation(tmp_path: Path) -> None:
    root = tmp_path / "demo"
    command = ("new", "my-shop", "--minimal", "--manager", "uv", "--json")
    preview = json.loads(invoke(root, *command, "--dry-run"))
    assert not root.exists()
    created = json.loads(invoke(root, *command))
    assert created["files"] == preview["files"]
    assert created["dry_run"] is False
    assert (
        sorted(str(file.relative_to(root)) for file in root.rglob("*") if file.is_file())
        == (created["files"])
    )
    assert json.loads(invoke(root, *command))["files"] == []
    project = loads((root / "pyproject.toml").read_text())
    assert project["tool"]["papilio"]["manager"] == "uv"
    assert project["project"]["scripts"] == {"my-shop": "my_shop.app:main"}
    assert not (root / "src").exists()
    assert not (root / "my_shop/boot/api.py").exists()
    assert not (root / "my_shop/boot/tasks.py").exists()
    for file in root.rglob("*.py"):
        compile(file.read_bytes(), str(file), "exec")


def test_library_has_no_runtime_or_providers(tmp_path: Path) -> None:
    invoke(tmp_path, "new", "reports", "--library")
    invoke(tmp_path, "add", "app", "charts")
    project = loads((tmp_path / "pyproject.toml").read_text())
    assert project["project"]["dependencies"] == []
    assert "scripts" not in project["project"]
    package = tmp_path / "reports"
    assert not (package / "boot").exists()
    assert not (package / "platform").exists()
    assert not (package / "apps/charts/providers.py").exists()
    assert (package / "apps/charts/services/__init__.py").exists()


def test_templates_and_selected_feature_do_not_replace_code(tmp_path: Path) -> None:
    invoke(tmp_path, "new", "shop")
    with (tmp_path / "pyproject.toml").open("a") as stream:
        stream.write('\n[tool.papilio.apps.templates]\nworker = ["jobs", "redis"]\n')
    invoke(tmp_path, "add", "app", "billing", "--template", "worker")
    base = tmp_path / "shop/apps/billing"
    assert (base / "jobs/__init__.py").is_file()
    assert not (base / "api").exists()
    (base / "providers.py").write_text("# mine")
    (base / "redis/__init__.py").write_text("# exports")
    command = ("add", "feature", "refunds", "--app", "billing", "--with", "redis,api/schemas")
    invoke(tmp_path, *command)
    assert (base / "api/schemas/refunds.py").exists()
    assert (base / "providers.py").read_text() == "# mine"
    assert (base / "redis/__init__.py").read_text() == "# exports"
    (base / "redis/refunds.py").write_text("value = 1")
    (base / "api/schemas/refunds.py").unlink()
    assert "differs" in invoke(tmp_path, *command, ok=False)
    assert (base / "redis/refunds.py").read_text() == "value = 1"
    assert not (base / "api/schemas/refunds.py").exists()


@pytest.mark.parametrize("section", ["../private", "/tmp", "api//schemas", "providers", "class"])
def test_invalid_sections_do_not_create_an_app(tmp_path: Path, section: str) -> None:
    invoke(tmp_path, "new", "shop")
    invoke(tmp_path, "add", "app", "billing", "--with", section, ok=False)
    assert not (tmp_path / "shop/apps/billing").exists()


def test_symlink_cannot_redirect_a_feature_write(tmp_path: Path) -> None:
    invoke(tmp_path, "new", "shop")
    invoke(tmp_path, "add", "app", "billing")
    outside = tmp_path / "outside"
    outside.mkdir()
    (tmp_path / "shop/apps/billing/api").symlink_to(outside, target_is_directory=True)
    invoke(tmp_path, "add", "feature", "items", "--app", "billing", "--with", "api", ok=False)
    assert not list(outside.iterdir())


def test_late_collision_rolls_back_created_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    original = Path.mkdir

    def mkdir(path: Path, mode: int = 0o777, parents: bool = False, exist_ok: bool = False) -> None:
        original(path, mode, parents, exist_ok)
        if path.name == "boot":
            (path / "cli.py").write_text("# concurrent edit")

    monkeypatch.setattr(Path, "mkdir", mkdir)
    invoke(tmp_path, "new", "shop", ok=False)
    assert (tmp_path / "shop/boot/cli.py").read_text() == "# concurrent edit"
    assert not (tmp_path / "shop/app.py").exists()
    assert not (tmp_path / "README.md").exists()
