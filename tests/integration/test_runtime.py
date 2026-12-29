"""Run installed integrations against a generated consumer, including its config."""

import asyncio
import os
import sys
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from uuid import uuid4

import pytest
from typer.testing import CliRunner

from papilio.cli import main

needs_sql = pytest.mark.skipif(sys.version_info < (3, 13), reason="SQLAlchemy requires 3.13")


def generate(root: Path, name: str, *commands: str) -> None:
    cli = CliRunner()
    for command in (f"new {name} --no-agents", *commands):
        result = cli.invoke(main, [*command.split(), "--path", str(root)])
        assert result.exit_code == 0, result.output


@pytest.fixture
def root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "consumer"
    path.mkdir()
    monkeypatch.setattr(sys, "path", [str(path), *sys.path])
    return path


@needs_sql
def test_request_session_and_pool(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sql = pytest.importorskip("papilio_sqlalchemy")
    generate(root, "ledger", "add db sqlalchemy:sqlite")
    (root / "config.yml").write_text(
        "db:\n  pool_size: 3\n  pool_timeout: 7\n"
        "  session:\n    autoflush: false\n    autocommit: true\n"
    )
    monkeypatch.chdir(root)
    boot = import_module("ledger.boot.container")
    tx = import_module("papilio_sqlalchemy.transactions")

    # The relay creates a native engine from these options, without a session.
    previous = {"session_options": {"autoflush": False}, "echo": True}
    config = boot.Config(db={"options": previous})
    assert config.db.engine_options() == {"echo": True, "pool_size": 3, "pool_timeout": 7}
    assert config.db.options == previous

    async def exercise() -> None:
        async with boot.container(boot.Config()) as app:
            engine = await app.get(sql.AsyncEngine)
            assert engine.pool.size() == 3
            assert engine.pool.timeout() == 7
            async with app() as request:
                db = await request.get(sql.AsyncSession)
                assert engine.pool.checkedout() == 0
                assert not db.autoflush
                async with tx.atomic() as active:
                    assert active is db
                    connection = await db.connection()
                    await connection.exec_driver_sql("CREATE TABLE entries (id INTEGER)")
                connection = await db.connection()
                await connection.exec_driver_sql("INSERT INTO entries VALUES (1)")
            with pytest.raises(RuntimeError, match="use_session"):
                tx.current_session()
            async with engine.connect() as connection:
                result = await connection.exec_driver_sql("SELECT id FROM entries")
                assert result.scalar_one() == 1

    asyncio.run(exercise())


@dataclass
class Record:
    number: int


@pytest.mark.parametrize("backend", ["memory", "redis", "layered"])
def test_cache_values_and_invalidation(
    root: Path, monkeypatch: pytest.MonkeyPatch, backend: str
) -> None:
    cache = pytest.importorskip("papilio_cache").cache
    url = os.environ.get("PAPILIO_TEST_REDIS_URL")
    if backend != "memory" and not url:
        pytest.skip("Use a disposable Redis server")
    name = f"cached_{backend}"
    generate(root, name, f"add cache {backend}")
    monkeypatch.chdir(root)
    if backend != "memory":
        monkeypatch.setenv("REDIS__URL", str(url))
        monkeypatch.setenv("CACHE__NAMESPACE", uuid4().hex)
    if backend == "redis":
        monkeypatch.setenv("CACHE__OBJECTS", "true")
    boot = import_module(f"{name}.boot.container")
    calls: list[int] = []

    def key(number: int) -> tuple[str, int]:
        return ("record", number)

    @cache.cached(key=key)
    async def read(number: int) -> Record | None:
        calls.append(number)
        return Record(number) if number else None

    @cache.invalidate(key=key)
    async def clear(number: int) -> None:
        pass

    async def exercise() -> None:
        async with boot.scope():
            assert await read(1) == await read(1) == Record(1)
            assert await read(0) is await read(0) is None
            assert calls == [1, 0]
            await clear(1)
            assert await read(1) == Record(1)
            assert calls == [1, 0, 1]

    asyncio.run(exercise())


@needs_sql
def test_named_memory_runner_injects_a_session_and_binds_cache(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    memory = pytest.importorskip("papilio_taskiq.brokers.memory")
    generate(
        root,
        "orders",
        "add db sqlalchemy:sqlite",
        "add tasks taskiq --broker memory --name local",
        "add cache memory",
    )
    monkeypatch.chdir(root)
    app = root / "orders/apps/billing"
    app.mkdir()
    (app / "__init__.py").touch()
    (app / "tasks_local.py").write_text(
        """from papilio_cache import cache
from papilio_sqlalchemy import AsyncSession, transactions as tx
from papilio_taskiq.brokers.memory import InMemoryRouter
from papilio_taskiq.dependencies.dishka import FromDishka, inject
from taskiq import TaskiqMessage

router = InMemoryRouter()
calls = []

@cache.cached
async def read(number: int) -> int:
    calls.append(number)
    return number

@router.task()
@inject
async def process(db: FromDishka[AsyncSession], number: int) -> int:
    assert tx.current_session() is db
    return await read(number)

@router.task()
@inject
async def identity(message: FromDishka[TaskiqMessage]) -> str:
    return message.task_id
"""
    )
    boot = import_module("orders.boot.container")
    tasks = import_module("orders.apps.billing.tasks_local")

    async def exercise() -> None:
        async with boot.container(boot.Config()) as resources:
            runner = await resources.get(memory.InMemoryRunner, component="local")
            for _ in range(2):
                job = await runner.task(tasks.process).kiq(42)
                result = await job.wait_result(timeout=5)
                assert result.raise_for_error().return_value == 42
            assert tasks.calls == [42]
            identity = await runner.task(tasks.identity).kiq()
            result = await identity.wait_result(timeout=5)
            assert result.raise_for_error().return_value == identity.task_id

    asyncio.run(exercise())


def test_stream_subscriber_binds_cache(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    nats = pytest.importorskip("faststream.nats")
    generate(root, "events", "add stream nats", "add cache memory")
    monkeypatch.chdir(root)
    app = root / "events/apps/billing"
    app.mkdir()
    (app / "__init__.py").touch()
    (app / "stream.py").write_text(
        """from papilio_cache import cache
from papilio_faststream.brokers.nats import NatsEvent, NatsRouter

router = NatsRouter()
check = NatsEvent(str, name="check", subject="check")
calls = []
received = []

@cache.cached
async def read(value: str) -> str:
    calls.append(value)
    return value

@router.subscriber(check)
async def receive(value: str) -> None:
    received.append(await read(value))
"""
    )
    stream = import_module("events.boot.stream")
    subscriber = import_module("events.apps.billing.stream")

    async def exercise() -> None:
        worker = stream.worker()
        broker = next(iter(worker.brokers))
        async with nats.TestNatsBroker(broker) as client:
            for _ in range(2):
                await client.publish("value", "check")
        assert subscriber.received == ["value", "value"]
        assert subscriber.calls == ["value"]

    asyncio.run(exercise())


def test_redis_keeps_binary_values_by_default(root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cache = pytest.importorskip("papilio_cache")
    redis = pytest.importorskip("papilio_cache.redis")
    url = os.environ.get("PAPILIO_TEST_REDIS_URL")
    if not url:
        pytest.skip("Use a disposable Redis server")
    generate(root, "binary_store", "add cache redis")
    monkeypatch.chdir(root)
    monkeypatch.setenv("REDIS__URL", url)
    monkeypatch.setenv("CACHE__NAMESPACE", uuid4().hex)
    boot = import_module("binary_store.boot.container")

    async def exercise() -> None:
        async with boot.scope() as request:
            backend = await request.get(cache.CacheBackend)
            assert isinstance(backend, redis.RedisCache)
            await backend.set("data", b"\x00\xff")
            assert await backend.get("data") == b"\x00\xff"

    asyncio.run(exercise())
