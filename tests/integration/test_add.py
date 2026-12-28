import json
from pathlib import Path
from tomllib import loads

import pytest
from typer.testing import CliRunner

from papilio._internal import _files
from papilio.cli import main


def test_offline_listing() -> None:
    result = CliRunner().invoke(main, ["list", "--json"])
    assert result.exit_code == 0
    data = json.loads(result.stdout)
    assert "sqlalchemy:postgres" in data["db"]
    assert "search" in data["papilio-fastapi"]
    assert "outbox" in data["stream"]
    assert "taskiq --broker nats-jetstream" in data["tasks"]


def test_library_adds_packages_only(tmp_path: Path) -> None:
    runner = CliRunner()
    target = ["--path", str(tmp_path)]
    assert runner.invoke(main, ["new", "shop", "--library", *target]).exit_code == 0
    command = ["add", "package", "papilio-fastapi", "--extra", "search", "--json", *target]
    assert json.loads(runner.invoke(main, command).stdout)["files"] == ["pyproject.toml"]
    assert json.loads(runner.invoke(main, command).stdout)["files"] == []
    assert runner.invoke(main, ["add", "api", "fastapi", *target]).exit_code != 0
    assert not (tmp_path / "shop/boot").exists()


def test_preview_preserves_local_config_and_permissions(project: Path) -> None:
    local = project / "config.yml"
    text = '# my application\nredis:\n  url: "redis://example:1234"\n'
    local.write_text(text)
    local.chmod(0o600)
    runner = CliRunner()
    command = ["add", "redis", "--json", "--path", str(project)]
    preview = json.loads(runner.invoke(main, [*command, "--dry-run"]).stdout)
    assert local.read_text() == text
    assert not (project / "shop/platform/redis").exists()
    assert preview["files"] == json.loads(runner.invoke(main, command).stdout)["files"]
    assert json.loads(runner.invoke(main, command).stdout)["files"] == []
    assert local.stat().st_mode & 0o777 == 0o600
    assert text in local.read_text()
    assert "redis://example" not in (project / "config.example.yml").read_text()


@pytest.mark.parametrize("contents", ["[broken", "- value", "redis: invalid"])
def test_bad_yaml_does_not_change_project(project: Path, contents: str) -> None:
    (project / "config.yml").write_text(contents)
    manifest = project / "pyproject.toml"
    before = manifest.read_bytes()
    failed = CliRunner().invoke(main, ["add", "redis", "--path", str(project)])
    assert failed.exit_code == 1 and failed.stderr
    assert manifest.read_bytes() == before
    assert not (project / "shop/platform/redis").exists()


def test_symlinked_config_is_never_replaced(project: Path) -> None:
    local = project / "config.yml"
    local.unlink()
    local.symlink_to(project / "config.example.yml")
    failed = CliRunner().invoke(main, ["add", "redis", "--path", str(project)])
    assert failed.exit_code == 1
    assert local.is_symlink() and local.read_text() == "{}\n"
    assert not (project / "shop/platform/redis").exists()


def test_late_write_failure_restores_files(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    replace = _files.rewrite

    def fail_manifest(path: Path, expected: str, content: str) -> None:
        if path.name == "pyproject.toml":
            raise OSError("disk full")
        replace(path, expected, content)

    monkeypatch.setattr(_files, "rewrite", fail_manifest)
    result = CliRunner().invoke(main, ["add", "api", "litestar", "--path", str(project)])
    assert "disk full" in result.stderr
    assert before == {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    assert not (project / "shop/platform/api").exists()


def test_discovery_uses_the_project_setting(project: Path) -> None:
    manifest = project / "pyproject.toml"
    with manifest.open("a") as f:
        f.write('\n[tool.papilio.discovery]\ntasks="jobs"\n')
    result = CliRunner().invoke(
        main, ["add", "tasks", "taskiq", "--broker", "nats", "--path", str(project)]
    )
    assert result.exit_code == 0, result.output
    assert loads(manifest.read_text())["tool"]["papilio"]["discovery"] == {"tasks": "jobs"}
    for module in ("tasks", "scheduler", "container"):
        assert 'sections("jobs")' in (project / f"shop/boot/{module}.py").read_text()


def test_listing_filters_by_positional_group() -> None:
    result = CliRunner().invoke(main, ["list", "storage", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"storage": ["local", "s3"]}


@pytest.mark.parametrize(
    "section",
    [
        'discovery = {api = "bad.path()"}',
        'integrations = ["redis"]',
        'integrations = {db = {key = "redis:client"}}',
    ],
)
def test_invalid_generator_metadata_fails_before_writes(project: Path, section: str) -> None:
    path = project / "pyproject.toml"
    path.write_text(path.read_text().replace("[tool.papilio]", "[tool.papilio]\n" + section))
    result = CliRunner().invoke(main, ["add", "api", "fastapi", "--path", str(project)])
    assert result.exit_code == 1 and result.stderr
    assert not (project / "shop/platform/api").exists()
