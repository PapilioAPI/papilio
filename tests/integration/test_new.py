from importlib.metadata import version
from pathlib import Path
from tomllib import loads

import pytest
from typer.testing import CliRunner

from papilio.cli import main


@pytest.mark.parametrize("flag", ["--version", "-V"])
def test_version_prints_the_installed_version_without_a_command(flag: str) -> None:
    result = CliRunner().invoke(main, [flag])

    assert result.exit_code == 0
    assert result.stdout == f"{version('papilio-eco')}\n"
    assert not result.stderr


def test_new_writes_the_modular_project(tmp_path: Path) -> None:
    target = tmp_path / "orders-api"
    created = CliRunner().invoke(main, ["new", "orders-api", "--path", str(target)])

    assert created.exit_code == 0, created.output
    assert (target / "config.yml").read_bytes() == (target / "config.example.yml").read_bytes()
    assert (target / ".gitignore").is_file()
    assert not (target / "Dockerfile").exists()
    project = loads((target / "pyproject.toml").read_text())
    assert project["project"]["scripts"] == {"orders-api": "orders_api.app:main"}

    package = target / "orders_api"
    assert (package / "boot/cli.py").is_file()
    assert not (package / "boot/api.py").exists()
    assert (package / "platform/__init__.py").is_file()
    assert list((package / "apps").iterdir()) == [package / "apps/__init__.py"]
    for group in ("unit", "integration", "runtime"):
        assert (target / "tests" / group).is_dir()
    for path in target.rglob("*.py"):
        compile(path.read_text(encoding="utf-8"), str(path), "exec")


def test_new_will_not_overwrite_existing_files(tmp_path: Path) -> None:
    existing = tmp_path / "config.yml"
    existing.write_text("custom configuration")
    refused = CliRunner().invoke(main, ["new", "orders", "--path", str(tmp_path)])

    assert refused.exit_code != 0
    assert existing.read_text() == "custom configuration"


@pytest.mark.parametrize("layout", ["modular", "layered", "mvc"])
def test_removed_layout_selector_creates_nothing(tmp_path: Path, layout: str) -> None:
    target = tmp_path / "demo"
    command = ["new", "demo", "--layout", layout, "--path", str(target)]
    result = CliRunner().invoke(main, command)
    assert result.exit_code != 0
    assert not target.exists()


def test_new_rolls_back_its_own_files_after_a_late_collision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = tmp_path / "nested" / "orders"
    original = Path.mkdir

    def add_competing_file(
        self: Path, mode: int = 0o777, parents: bool = False, exist_ok: bool = False
    ) -> None:
        original(self, mode, parents, exist_ok)
        if self == target:
            (target / "config.yml").write_bytes(b"written by another process")

    monkeypatch.setattr(Path, "mkdir", add_competing_file)
    result = CliRunner().invoke(main, ["new", "orders", "--path", str(target)])

    assert result.exit_code == 1
    assert list(target.iterdir()) == [target / "config.yml"]
    assert (target / "config.yml").read_bytes() == b"written by another process"
