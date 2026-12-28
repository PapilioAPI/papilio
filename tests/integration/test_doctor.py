import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main
from papilio.quality._doctor import doctor


def add(project: Path, *choices: str) -> None:
    for choice in choices:
        args = ["add", *choice.split(), "--path", str(project)]
        result = CliRunner().invoke(main, args)
        assert result.exit_code == 0, result.output


def test_project_doctor_does_not_import_project_or_require_clients(project: Path) -> None:
    add(project, "api fastapi", "auth", "ratelimit redis", "platform sms --config")
    (project / "shop/__init__.py").write_text("raise RuntimeError('do not import me')")
    (project / "shop/platform/sms/provider.py").write_text("import not_installed")
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    result = CliRunner().invoke(main, ["doctor", "--path", str(project), "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.stdout) == {"ok": True, "issues": []}
    assert before == {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}


def test_library_has_no_runtime_requirement(tmp_path: Path) -> None:
    root = tmp_path / "lib"
    result = CliRunner().invoke(main, ["new", "util", "--library", "--path", str(root)])
    assert result.exit_code == 0, result.output
    assert doctor(root) == []


def test_doctor_finds_missing_workers_and_relay(project: Path) -> None:
    add(
        project,
        "stream nats",
        "db sqlalchemy:postgres",
        "stream outbox",
        "tasks taskiq --broker nats-jetstream --name mail --results redis",
    )
    assert doctor(project) == []
    boot = project / "shop/boot"
    (boot / "stream.py").write_text("def worker(): pass")
    (boot / "scheduler_mail.py").unlink()
    (boot / "tasks_mail.py").write_text("def broken(")
    (project / "shop/platform/stream/outbox.py").unlink()
    messages = " ".join(doctor(project))
    for value in ("relay", "scheduler_mail.py", "tasks_mail.py", "outbox.py"):
        assert value in messages


@pytest.mark.parametrize(
    ("recipe", "config", "field"),
    [
        ("cache memory", "cache: {ttl: false}", "ttl"),
        ("cache layered", "cache: {}\nredis: {options: {max_connections: 1}}", "max_connections"),
        ("httpx", "httpx: {options: {timeout: .nan}}", "timeout"),
        ("aiohttp", "aiohttp: {options: {limit: -2}}", "limit"),
        ("grpc", "grpc: {secure: 1}", "secure"),
        ("redis", "redis: {url: ' '}", "url"),
        ("redis", "redis: {options: {health_check_interval: -1}}", "health_check_interval"),
        (
            "tasks taskiq --broker rabbit --results redis",
            "redis: {}\ntasks: {result_ttl: -1}",
            "result_ttl",
        ),
        (
            "tasks celery --broker redis-list",
            "tasks: {options: {broker_pool_limit: -1}}",
            "broker_pool_limit",
        ),
    ],
)
def test_doctor_uses_selected_config(project: Path, recipe: str, config: str, field: str) -> None:
    add(project, recipe)
    assert doctor(project) == []
    (project / "config.yml").write_text(config)
    assert field in " ".join(doctor(project))


def test_doctor_checks_each_named_storage_and_bot(project: Path) -> None:
    add(project, "storage local", "storage s3 --name receipts", "bot", "bot --name sales")
    assert doctor(project) == []
    (project / "config.yml").write_text(
        "storage: {default: {root: files}, receipts: {bucket: ''}}\n"
        "bot: {default: {token: private-value}, sales: {token: null}}\n"
    )
    issues = " ".join(doctor(project))
    assert "storage.receipts.bucket" in issues
    assert "bot.sales.token" in issues
    assert "private-value" not in issues


@pytest.mark.parametrize("filename", ["config.yml", "pyproject.toml", ".papilio/templates.json"])
def test_doctor_reports_bad_input_without_leaking_data(project: Path, filename: str) -> None:
    (project / filename).write_text("[invalid: private-value")
    result = CliRunner().invoke(main, ["doctor", "--json", "--path", str(project)])
    assert result.exit_code == 1
    assert json.loads(result.stdout)["issues"]
    assert "private-value" not in result.output
