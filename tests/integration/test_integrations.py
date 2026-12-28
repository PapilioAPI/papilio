from pathlib import Path
from tomllib import loads

import pytest
from packaging.requirements import Requirement
from typer.testing import CliRunner

from papilio._internal._changes import apply_changes
from papilio.catalog._select import select
from papilio.cli import main
from papilio.integrations.tasks._brokers import BROKERS
from papilio.project._add import plan_add
from papilio.project._create import create_project
from papilio.project._doctor import doctor
from papilio.project._layout import Layout


def snapshot(root: Path) -> dict[Path, bytes]:
    return {path: path.read_bytes() for path in root.rglob("*") if path.is_file()}


def test_basic_starter_has_no_optional_providers(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    project = loads((root / "pyproject.toml").read_text())
    assert project["tool"]["papilio"]["integrations"] == []
    packages = {Requirement(dep).name for dep in project["project"]["dependencies"]}
    assert packages.isdisjoint(
        {
            "papilio-db",
            "aiosqlite",
            "papilio-redis",
            "papilio-cache",
            "papilio-tasks",
            "aiogram",
            "aiohttp",
            "httpx",
            "grpcio",
        }
    )
    for name in ("db", "cache", "redis", "taskiq", "aiogram", "ratelimit"):
        assert f"{name}:" not in (root / "config.yml").read_text()
    assert not list(root.rglob("test_database*.py"))
    assert not doctor(root)


@pytest.mark.parametrize("layout", Layout)
def test_all_integrations_coexist_and_repeat(tmp_path: Path, layout: Layout) -> None:
    root = create_project("orders", tmp_path / "demo", layout)
    runner = CliRunner()
    command = ["add", "integration", "all", "--path", str(root)]
    before = snapshot(root)
    result = runner.invoke(main, [*command, "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "container.py" in result.output and snapshot(root) == before
    result = runner.invoke(main, command)
    assert result.exit_code == 0, result.output
    sources = root / "src/orders"
    bindings = (sources / "bootstrap/container.py").read_text()
    for name in (
        "bot",
        "aiohttp",
        "httpx",
        "grpc",
        "db",
        "redis",
        "cache",
        "tasks",
        "stream",
        "celery",
        "neo4j",
        "chroma",
        "qdrant",
        "es",
        "typesense",
    ):
        folder = sources / "platform" / name
        assert (folder / "config.py").is_file()
        assert (folder / "providers.py").is_file()
        assert f"{name}_setup.provider(" in bindings
        assert f"{name}:" in (root / "config.yml").read_text()
    assert (root / "config.yml").read_bytes() == (root / "config.example.yml").read_bytes()
    assert not doctor(root)
    assert (sources / "bootstrap/bot.py").is_file()
    assert "bot: python -m orders.bootstrap.bot" in (sources / "cli/Procfile").read_text()
    assert "token" not in (root / "config.example.yml").read_text().lower()
    assert "setup_ratelimit(" in (sources / "bootstrap/api.py").read_text()
    assert (sources / "bootstrap/stream.py").is_file()
    assert not (sources / "bootstrap/tasks.py").exists()
    assert list((sources / "apps").iterdir()) == [sources / "apps/__init__.py"]
    after = snapshot(root)
    assert runner.invoke(main, command).exit_code == 0
    assert snapshot(root) == after


@pytest.mark.parametrize("key", BROKERS)
def test_each_task_broker_builds_native_modules(tmp_path: Path, key: str) -> None:
    root = create_project("orders", tmp_path / "demo")
    broker = BROKERS[key]
    options = select("tasks", [broker.engine], broker.transport)
    assert options[0].integration == key
    assert set(broker.extras) == Requirement(options[0].requirement).extras
    changes = plan_add(root, options)
    for path, text in changes.items():
        if path.suffix == ".py":
            compile(text, str(path), "exec")
    apply_changes(root, changes)
    base = root / "src/orders"
    adapter = base / "platform" / broker.instance / "providers.py"
    source = adapter.read_text()
    assert broker.module in source
    if key == "celery-sqs":
        assert "SQSBroker" not in source
        assert "SQSQueue" not in source
    if key in {"taskiq-sqs", "taskiq-aio-sqs"}:
        assert "import SQSBroker, SQSQueue" in source
    section = broker.instance
    assert list((base / "apps").iterdir()) == [base / "apps/__init__.py"]
    wiring = (base / "bootstrap/container.py").read_text()
    if broker.engine != "faststream":
        assert f'feature_modules(config.discovery.roots, "{section}")' in wiring
    else:
        assert "stream_setup.provider(config.stream)" in wiring
    assert "feature_modules" not in source
    assert "load_modules(*modules)" in source
    assert (root / "tests/integration" / f"test_{broker.instance}.py").is_file()
    worker = base / "bootstrap" / f"{broker.instance}.py"
    assert worker.is_file() == broker.worker
    assert not (base / "cli" / f"{broker.instance}_worker.py").exists()
    procfile = (base / "cli/Procfile").read_text()
    process = "worker" if broker.engine == "taskiq" else broker.instance
    assert (f"{process}:" in procfile) == broker.worker
    if broker.worker:
        assert f"orders.bootstrap.{broker.instance}:" in procfile
    assert not plan_add(root, options)
    assert not doctor(root)


def test_integrations_preserve_edits_and_reject_broker_switches(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    runner = CliRunner()
    path = ["--path", str(root)]
    assert runner.invoke(main, ["add", "taskiq", "--broker", "redis", *path]).exit_code == 0
    base = root / "src/orders"
    custom = base / "platform/tasks/providers.py"
    custom.write_text(custom.read_text() + "\n# Local behavior\n")
    procfile = base / "cli/Procfile"
    procfile.write_text(procfile.read_text() + "custom: python -V\n")
    assert runner.invoke(main, ["add", "grpc", *path]).exit_code == 0
    assert "# Local behavior" in custom.read_text()
    assert "custom: python -V" in procfile.read_text()
    before = snapshot(root)
    error = runner.invoke(main, ["add", "tasks", "taskiq", "--broker", "rabbit", *path])
    assert error.exit_code == 1 and "one tasks broker" in error.output
    assert snapshot(root) == before


@pytest.mark.parametrize("backend", ["redis", "layered"])
def test_cache_backend_is_one_command(tmp_path: Path, backend: str) -> None:
    root = create_project("orders", tmp_path / "demo")
    entries = select("cache", [backend])
    apply_changes(root, plan_add(root, entries))
    assert f"backend: {backend}" in (root / "config.yml").read_text()
    assert not doctor(root)
    assert not plan_add(root, entries)


@pytest.mark.parametrize(
    "collision",
    [
        "bootstrap/container.py",
        "platform/grpc/providers.py",
        "bootstrap/tasks.py",
        "platform/tasks/providers.py",
        "cli/Procfile",
    ],
)
def test_conflicting_files_abort_entire_batch(tmp_path: Path, collision: str) -> None:
    root = create_project("orders", tmp_path / "demo")
    (root / "src/orders" / collision).parent.mkdir(parents=True, exist_ok=True)
    (root / "src/orders" / collision).write_text("worker: custom\n")
    before = snapshot(root)
    result = CliRunner().invoke(
        main, ["add", "integration", "grpc", "taskiq-rabbit", "--path", str(root)]
    )
    assert result.exit_code == 1
    assert snapshot(root) == before


def test_pre_integration_starter_refuses_partial_changes(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    manifest = root / "pyproject.toml"
    manifest.write_text(manifest.read_text().replace("integrations = []", ""))
    before = snapshot(root)
    with pytest.raises(ValueError, match="fresh project"):
        plan_add(root, select("grpc", []))
    assert snapshot(root) == before


def test_rate_limit_backends_share_the_app_redis_provider(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    memory = select("ratelimit", [])
    apply_changes(root, plan_add(root, memory))
    modules = root / "src/orders/platform"
    assert (modules / "api/ratelimit.py").exists()
    assert not (modules / "redis/providers.py").exists()
    config = root / "config.yml"
    assert "backend: memory" in config.read_text()
    config.write_text(config.read_text().replace("backend: memory", "backend: redis"))
    assert any("Shared quotas" in issue for issue in doctor(root))
    shared = select("ratelimit", ["redis"])
    apply_changes(root, plan_add(root, shared))
    assert "def redis_middleware(" in (modules / "api/ratelimit.py").read_text()
    assert (modules / "redis/providers.py").exists()
    assert not plan_add(root, shared)
    assert not doctor(root)
    with pytest.raises(ValueError, match="one rate limit backend"):
        select("ratelimit", ["redis", "memory"])


@pytest.mark.parametrize(
    ("name", "field", "bad"),
    [
        ("aiohttp", "limit", "-1"),
        ("aiohttp", "limit_per_host", "1.5"),
        ("aiohttp", "connect_timeout", "0"),
        ("aiohttp", "keepalive_timeout", "-1"),
        ("httpx", "max_connections", "0"),
        ("httpx", "max_keepalive_connections", "false"),
        ("httpx", "keepalive_expiry", "-1"),
        ("httpx", "pool_timeout", "0"),
        ("httpx", "connect_timeout", ".inf"),
    ],
)
def test_doctor_checks_http_pool_options(tmp_path: Path, name: str, field: str, bad: str) -> None:
    root = create_project("orders", tmp_path / "demo")
    recipe = select(name, [])
    apply_changes(root, plan_add(root, recipe))
    config = root / "config.yml"
    assert not doctor(root)
    config.write_text(f"{name}:\n  {field}: {bad}\n")
    assert any(f"{name}.{field}" in issue for issue in doctor(root))
    assert not plan_add(root, recipe)


@pytest.mark.parametrize("layout", Layout)
@pytest.mark.parametrize("broker", ["memory", "redis-list"])
def test_celery_installs_runtime_without_an_app(
    tmp_path: Path, layout: Layout, broker: str
) -> None:
    root = create_project("orders", tmp_path / "demo", layout)
    base = root / "src/orders"
    runtime = base / "bootstrap/celery_runtime.py"
    assert not runtime.exists()
    recipe = select("tasks", ["celery"], broker)
    apply_changes(root, plan_add(root, recipe))
    assert not (base / "apps/health").exists()
    assert runtime.is_file()
    assert not doctor(root)
    assert not plan_add(root, recipe)
    runtime.unlink()
    assert any("celery_runtime.py" in issue for issue in doctor(root))
    apply_changes(root, plan_add(root, recipe))
    assert runtime.exists()
    assert not doctor(root)


def test_celery_broker_pool_is_configured_only_for_external_workers(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    apply_changes(root, plan_add(root, select("tasks", ["celery-redis-list"])))
    config = root / "config.yml"
    assert "broker_pool_limit: 10" in config.read_text()
    assert not doctor(root)
    config.write_text("celery:\n  broker_pool_limit: -1\n  broker_pool_acquire_timeout: 0\n")
    errors = doctor(root)
    for field in ("broker_pool_limit", "broker_pool_acquire_timeout"):
        assert any(f"celery.{field}" in item for item in errors)
    eager = create_project("local", tmp_path / "local")
    apply_changes(eager, plan_add(eager, select("tasks", ["celery"])))
    assert "broker_pool" not in (eager / "config.yml").read_text()


@pytest.mark.parametrize(
    ("key", "command"),
    [
        (
            "faststream-nats",
            "papilio-faststream worker run orders.bootstrap.stream:create_app --factory",
        ),
        ("taskiq-nats", "papilio-tasks broker run orders.bootstrap.tasks:create_broker"),
        ("taskiq-nats", "papilio-tasks scheduler beat orders.bootstrap.tasks:create_scheduler"),
        ("celery-rabbit", "papilio-celery worker run orders.bootstrap.celery:app"),
        ("celery-rabbit", "papilio-celery scheduler beat orders.bootstrap.celery:app"),
    ],
)
def test_procfile_runs_platform_entrypoints(tmp_path: Path, key: str, command: str) -> None:
    root = create_project("orders", tmp_path / "demo")
    options = select("integration", [key])
    apply_changes(root, plan_add(root, options))
    procfile = root / "src/orders/cli/Procfile"
    assert command in procfile.read_text()


def test_existing_worker_is_not_moved_on_repeat(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    options = select("integration", ["faststream-nats"])
    apply_changes(root, plan_add(root, options))
    base = root / "src/orders"
    (base / "bootstrap/cli").mkdir()
    (base / "bootstrap/stream.py").rename(base / "bootstrap/cli/stream_worker.py")
    procfile = base / "cli/Procfile"
    procfile.write_text(
        procfile.read_text().replace(
            "orders.bootstrap.stream:create_app --factory",
            "orders.bootstrap.cli.stream_worker:app",
        )
    )
    assert not plan_add(root, options)
    assert not doctor(root)


@pytest.mark.parametrize(
    ("engine", "transport"), [("taskiq", "nats-jetstream"), ("faststream", "nats")]
)
def test_named_worker_is_independent(tmp_path: Path, engine: str, transport: str) -> None:
    root = create_project("orders", tmp_path / "demo")
    runner = CliRunner()
    command = ["add", "tasks", engine, "--path", str(root), "--broker"]
    first = runner.invoke(main, [*command, transport])
    assert first.exit_code == 0, first.output
    platform = root / "src/orders/platform"
    role = "tasks" if engine == "taskiq" else "stream"
    default = platform / role / "providers.py"
    original = default.read_bytes()
    second = [*command, "redis", "--name", "reports"]
    result = runner.invoke(main, second)
    assert result.exit_code == 0, result.output
    assert default.read_bytes() == original
    assert (platform.parent / "bootstrap" / f"{role}_reports.py").is_file()
    assert f"{role}_reports:" in (root / "config.yml").read_text()
    assert f"orders.bootstrap.{role}_reports:" in (platform.parent / "cli/Procfile").read_text()
    assert not doctor(root)
    before = snapshot(root)
    assert runner.invoke(main, second).exit_code == 0
    assert snapshot(root) == before


@pytest.mark.parametrize("name", ["../reports", "a.b", "", "beat"])
def test_invalid_worker_name_leaves_project_unchanged(tmp_path: Path, name: str) -> None:
    root = create_project("orders", tmp_path / "demo")
    before = snapshot(root)
    result = CliRunner().invoke(
        main, ["add", "taskiq", "--broker", "nats", "--name", name, "--path", str(root)]
    )
    assert result.exit_code == 1
    assert snapshot(root) == before


def test_named_jobs_queue_is_independent_of_default_worker(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    for instance in (None, "jobs"):
        options = select("tasks", ["taskiq"], "nats-jetstream", instance=instance)
        apply_changes(root, plan_add(root, options))
    config = (root / "config.yml").read_text()
    assert "queue: jobs\n" in config
    assert "queue: tasks_jobs\n" in config
    assert "stream_name: tasks_jobs\n" in config


def test_auth_is_an_optional_api_extension(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    base = root / "src/orders"
    auth = base / "platform/api/auth.py"
    assert not auth.exists()
    assert not (base / "platform/discovery.py").exists()
    assert (base / "bootstrap/container.py").is_file()
    assert (base / "platform/api/providers.py").is_file()
    entries = select("auth", [])
    apply_changes(root, plan_add(root, entries))
    assert "DishkaAuthStore()" in auth.read_text()
    auth.write_text(auth.read_text() + "\n# Custom verification\n")
    assert not plan_add(root, entries)
    assert not doctor(root)


def test_outbox_uses_the_selected_faststream_transport(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    base = root / "src/orders"
    entries = select("outbox", [])
    with pytest.raises(ValueError, match="db and a default FastStream"):
        plan_add(root, entries)
    brokers = select("integration", ["db", "faststream-nats"])
    apply_changes(root, plan_add(root, brokers))
    apply_changes(root, plan_add(root, entries))
    assert (base / "platform/stream/outbox.py").is_file()
    assert "bindings.append(writer_provider())" in (base / "bootstrap/container.py").read_text()
    relay = base / "bootstrap/stream.py"
    assert "create_transport(stream)" in relay.read_text()
    processes = (base / "cli/Procfile").read_text()
    assert "orders.bootstrap.stream:create_relay --factory" in processes
    assert not plan_add(root, entries)
    assert not doctor(root)
    relay.unlink()
    assert "Missing create_relay in bootstrap/stream.py." in doctor(root)


def test_enabling_results_preserves_the_faststream_relay(tmp_path: Path) -> None:
    root = create_project("orders", tmp_path / "demo")
    runner = CliRunner()
    for args in (
        ["integration", "db", "faststream-nats"],
        ["outbox"],
        ["tasks", "faststream", "--broker", "nats", "--results", "redis"],
    ):
        result = runner.invoke(main, ["add", *args, "--path", str(root)])
        assert result.exit_code == 0, result.output
    worker = (root / "src/orders/bootstrap/stream.py").read_text()
    assert worker.count("def create_relay(") == 1
    assert "ResultMiddleware" in worker
    assert not doctor(root)
