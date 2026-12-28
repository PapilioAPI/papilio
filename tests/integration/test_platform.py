from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main


@pytest.mark.parametrize("config", [True, False])
def test_custom_platform_is_optional_and_preserves_owned_code(project: Path, config: bool) -> None:
    runner = CliRunner()
    command = ["add", "platform", "sms", "--path", str(project)]
    if config:
        command.append("--config")
    assert runner.invoke(main, command).exit_code == 0
    base = project / "shop/platform/sms"
    assert (base / "config.py").exists() is config
    assert ("sms:" in (project / "config.yml").read_text()) is config
    provider = base / "provider.py"
    provider.write_text("# custom adapter\n" + provider.read_text())
    assert runner.invoke(main, command).exit_code == 0
    assert runner.invoke(main, ["add", "redis", "--path", str(project)]).exit_code == 0
    assert provider.read_text().startswith("# custom adapter")
    assert "sms_providers(" in (project / "shop/boot/container.py").read_text()


@pytest.mark.parametrize(
    "name", ["api", "tasks_email", "class", "../escape", "_private", "model_dump", "run"]
)
def test_conflicting_platform_is_rejected(project: Path, name: str) -> None:
    result = CliRunner().invoke(main, ["add", "platform", name, "--path", str(project)])
    assert result.exit_code == 1 and result.stderr
    assert (project / "config.yml").read_text() == "{}\n"


@pytest.mark.parametrize("drivers", [("local", "s3"), ("s3", "local")])
def test_storage_and_bots_support_independent_instances(
    project: Path, drivers: tuple[str, str]
) -> None:
    runner = CliRunner()
    for arg in (
        f"storage {drivers[0]}",
        f"storage {drivers[1]} --name invoices",
        "bot --name sales",
        "bot --name support",
    ):
        result = runner.invoke(main, ["add", *arg.split(), "--path", str(project)])
        assert result.exit_code == 0, result.output
    config = (project / "config.yml").read_text()
    assert config.count("storage:") == 1 and config.count("bot:") == 1
    assert "invoices:" in config and "default:" in config
    assert config.count("token:") == 2
    proc = (project / "shop/boot/Procfile").read_text()
    for name in ("sales", "support"):
        assert f"bot_{name}: python -m shop.boot.bot {name}" in proc
    provider = (project / "shop/platform/storage/provider.py").read_text()
    assert f'{drivers[1]}(config.invoices, "invoices")' in provider
    assert not (project / "shop/platform/storage_invoices").exists()
