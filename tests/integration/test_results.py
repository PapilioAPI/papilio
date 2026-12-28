import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main
from papilio.integrations._catalog import catalog
from papilio.integrations._project import plan
from papilio.integrations._select import select


@pytest.mark.parametrize(
    "key", [item.key for item in catalog().values() if "results" in item.options]
)
def test_redis_results_use_the_selected_component(project: Path, key: str) -> None:
    choice = select(key, "order-mail", "redis")
    files, _ = plan(project, [choice], [])
    provider = files[Path("shop/platform", choice.slot, "provider.py")]
    assert "ResultReader" in provider and 'component="order-mail"' in provider
    assert "result_ttl" in files[Path("config.yml")]
    for path, text in files.items():
        if path.suffix == ".py":
            compile(text, str(path), "exec")


def test_add_results_to_named_worker_preserves_settings(project: Path) -> None:
    runner = CliRunner()
    target = ["--path", str(project), "--json"]
    command = ["add", "tasks", "taskiq", "--broker", "nats-jetstream", "--name", "receipts"]
    assert runner.invoke(main, [*command, *target]).exit_code == 0
    config = project / "config.yml"
    config.write_text(config.read_text().replace("shop_tasks_receipts", "billing"))
    command.extend(["--results", "redis"])
    result = runner.invoke(main, [*command, *target])
    assert result.exit_code == 0, result.output
    assert json.loads(runner.invoke(main, [*command, *target]).stdout)["files"] == []
    assert "billing" in config.read_text() and "result_ttl" in config.read_text()
    for name in ("scheduler_receipts", "tasks_receipts"):
        assert (project / f"shop/boot/{name}.py").is_file()
    assert not (project / "shop/boot/tasks.py").exists()
    failed = runner.invoke(
        main, ["add", "tasks", "taskiq", "--broker", "redis-list", "--name", "receipts", *target]
    )
    assert failed.exit_code == 1


def test_results_keep_outbox_on_default_stream(project: Path) -> None:
    runner = CliRunner()
    for command in (
        "db sqlalchemy:postgres",
        "stream nats",
        "stream outbox",
        "stream nats --results redis",
        "stream kafka --name reports",
    ):
        result = runner.invoke(main, ["add", *command.split(), "--path", str(project)])
        assert result.exit_code == 0, result.output
    proc = (project / "shop/boot/Procfile").read_text()
    assert proc.count("relay:") == 1 and "shop.boot.stream:relay" in proc
    worker = (project / "shop/boot/stream.py").read_text()
    assert "ResultMiddleware" in worker and "def relay(" in worker
    assert "outbox" not in (project / "shop/boot/stream_reports.py").read_text()
    assert "alias(AsyncSession" in (project / "shop/platform/stream/provider.py").read_text()


def test_unsupported_results_and_relay_are_rejected(project: Path) -> None:
    with pytest.raises(ValueError, match="results"):
        select("tasks:celery:rabbit", results="redis")
    with pytest.raises(ValueError, match="Pub/Sub"):
        plan(
            project,
            [
                select("db:sqlalchemy:postgres"),
                select("stream:redis-pubsub"),
                select("outbox:postgres"),
            ],
            [],
        )


@pytest.mark.parametrize(
    "engine,broker,setting",
    [("taskiq", "nats-jetstream", "stream_name"), ("celery", "rabbit", "task_default_queue")],
)
def test_named_workers_have_independent_destinations(
    project: Path, engine: str, broker: str, setting: str
) -> None:
    runner = CliRunner()
    command = ["add", "tasks", engine, "--broker", broker, "--path", str(project)]
    for extra in ([], ["--name", "reports"]):
        result = runner.invoke(main, command + extra)
        assert result.exit_code == 0, result.output
    config = (project / "config.yml").read_text()
    assert f'{setting}: "shop_tasks"' in config
    assert f'{setting}: "shop_tasks_reports"' in config
