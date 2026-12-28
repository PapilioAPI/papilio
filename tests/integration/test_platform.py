from pathlib import Path
from tomllib import loads

import pytest
from typer.testing import CliRunner

from papilio.cli import main
from papilio.project._create import create_project
from papilio.project._doctor import doctor


@pytest.fixture
def project(tmp_path: Path) -> Path:
    return create_project("orders", tmp_path / "orders")


def test_custom_platform_is_typed_and_preserves_owned_files(project: Path) -> None:
    runner = CliRunner()
    command = ["add", "platform", "sms", "--path", str(project)]
    package = project / "src/orders"
    directory = package / "platform/sms"
    assert runner.invoke(main, [*command, "--dry-run"]).exit_code == 0
    assert not directory.exists()
    assert runner.invoke(main, command).exit_code == 0
    assert "sms: SmsConfig" in (package / "bootstrap/config.py").read_text()
    assert "sms_setup.provider(config.sms)" in (package / "bootstrap/container.py").read_text()
    provider = directory / "providers.py"
    custom = provider.read_text() + "\n# Custom implementation\n"
    provider.write_text(custom)
    settings = project / "config.yml"
    configured = settings.read_text().replace("sms: {}", "sms:\n  retries: 3")
    settings.write_text(configured)
    assert runner.invoke(main, command).exit_code == 0
    assert provider.read_text() == custom
    assert settings.read_text() == configured
    assert not doctor(project)


@pytest.mark.parametrize("name", ["../api", "api", "run", "tasks_events", "model_dump", "db"])
def test_conflicting_platform_is_rejected(project: Path, name: str) -> None:
    manifest = project / "pyproject.toml"
    before = manifest.read_bytes()
    result = CliRunner().invoke(main, ["add", "platform", name, "--path", str(project)])
    assert result.exit_code == 1
    assert manifest.read_bytes() == before


@pytest.mark.parametrize("drivers", [("local", "s3"), ("s3", "local")])
def test_storage_backends_share_one_config(project: Path, drivers: tuple[str, str]) -> None:
    runner = CliRunner()
    config = project / "config.yml"
    for index, driver in enumerate((*drivers, drivers[0])):
        result = runner.invoke(main, ["add", "storage", driver, "--path", str(project)])
        assert result.exit_code == 0, result.output
        if index == 0:
            config.write_text(
                config.read_text().replace(
                    "storage: {}", "storage:\n  public: {driver: local, root: /data}"
                )
            )
        assert "public: {driver: local, root: /data}" in config.read_text()
    manifest = loads((project / "pyproject.toml").read_text())
    assert manifest["tool"]["papilio"]["integrations"] == ["storage"]
    packages = manifest["project"]["dependencies"]
    files = [requirement for requirement in packages if requirement.startswith("papilio-files")]
    assert len(files) == 1
    assert "s3-aio" in files[0] and "local-aio" in files[0]


@pytest.mark.parametrize("api", ["fastapi", "litestar"])
def test_http_backend_survives_add_and_reset(tmp_path: Path, api: str) -> None:
    root = create_project("orders", tmp_path / "orders", api=api)
    runner = CliRunner()
    for command in (
        ["add", "api", "auth"],
        ["add", "api", "ratelimit", "redis"],
        ["add", "cache", "redis"],
        ["reset", "platform", "--apply"],
    ):
        result = runner.invoke(main, [*command, "--path", str(root)])
        assert result.exit_code == 0, result.output
    assert not doctor(root)
    package = root / "src/orders"
    assert f"papilio_api.{api}" in (package / "bootstrap/api.py").read_text()
    assert f"papilio_api.{api}" in (package / "platform/api/ratelimit.py").read_text()
    for module in package.rglob("*.py"):
        compile(module.read_text(), str(module), "exec")
