"""Render explicit application wiring for the selected integrations."""

import ast
import re
from collections.abc import Mapping, Sequence
from importlib.resources import files
from pathlib import Path
from string import Template
from tomllib import loads
from typing import cast

from papilio.integrations._bootstrap import (
    EXTENSIONS,
    config_type,
    directory_name,
    integration_sources,
)
from papilio.integrations.tasks import _brokers as task_recipes

DEFAULTS: dict[str, dict[str, object]] = {
    "storage": {},
    "security": {"password_workers": 2},
    "db": {"url": "sqlite+aiosqlite:///./local.db"},
    "ratelimit": {"backend": "memory", "quota": "60/minute"},
    "redis": {"url": "redis://127.0.0.1:6379/0"},
    "cache": {"backend": "memory", "ttl": 300},
    "aiogram": {"platform": "telegram"},
    "aiohttp": {"timeout": 10, "limit": 100, "limit_per_host": 0},
    "httpx": {"timeout": 10, "max_connections": 100, "max_keepalive_connections": 20},
    "grpc": {"target": "localhost:50051", "tls": True},
    "elasticsearch": {"url": "http://127.0.0.1:9200"},
    "typesense": {"url": "http://127.0.0.1:8108", "api_key": ""},
    "neo4j": {"url": "bolt://localhost:7687"},
    "qdrant": {},
    "chroma": {"url": "http://127.0.0.1:8000"},
}


def template(name: str) -> Template:
    path = files("papilio").joinpath("_templates", "integrations", f"{name}.py.tmpl")
    source = path.read_text(encoding="utf-8")
    return Template(source)


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _new(changes: dict[Path, str], path: Path, text: str, *, installed: bool) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular integration file: {path}")
    if not path.exists():
        changes[path] = text
    elif not installed and _read(path) != text:
        raise ValueError(f"Existing file conflicts with this integration: {path}")


def _processes(
    changes: dict[Path, str], base: Path, commands: Mapping[str, str], *, installed: bool
) -> None:
    procfile = base / "cli" / "Procfile"
    before = changes.get(procfile) or _read(procfile)
    text = before
    existing = {line.partition(":")[0].strip(): line for line in text.splitlines()}
    for name, command in commands.items():
        line = f"{name}: {command}"
        if name not in existing:
            text = text.rstrip("\n") + "\n" + line + "\n"
        elif not installed and existing[name] != line:
            raise ValueError(f"Existing Procfile entry for {name}.")
    if text != before:
        changes[procfile] = text


def _worker_files(
    changes: dict[Path, str], base: Path, key: str, *, installed: bool
) -> tuple[str, str]:
    name = task_recipes.integration_name(key)
    package = base.name
    engine = name.partition("_")[0]
    section = engine
    if name == "bot":
        source = template("bot/providers").substitute()
        test = template("bot/test").substitute(package=package)
        bot = template("bot/bootstrap").substitute()
        _new(changes, base / "bootstrap" / "bot.py", bot, installed=installed)
        commands = {"bot": f"python -m {package}.bootstrap.bot"}
    else:
        broker = task_recipes.broker_for(key)
        assert broker is not None
        if name == "celery":
            runtime = base / "bootstrap" / "celery_runtime.py"
            adapter = base / "platform" / "celery" / "runtime.py"
            source = template("tasks/runtime").substitute()
            _new(changes, adapter, source, installed=installed)
            content = task_recipes.runtime_source()
            _new(changes, runtime, content, installed=installed)
        source = task_recipes.adapter(broker, section)
        test = task_recipes.test_source(package, broker)
        commands = {}
        legacy = installed and task_recipes.has_legacy_worker(base, name)
        if broker.worker and not legacy:
            target = base / "bootstrap" / f"{name}.py"
            content = task_recipes.process_source(broker)
            _new(changes, target, content, installed=installed)
            commands = task_recipes.processes(package, broker)
    if commands:
        _processes(changes, base, commands, installed=installed)
    return source, test


def _redis_pairs(selected: Sequence[str], additions: Sequence[str]) -> list[str]:
    pairs: list[str] = []
    for name in ("cache", "ratelimit"):
        pair = {name, "redis"}
        if pair.issubset(selected) and pair.intersection(additions):
            pairs.append(name)
    return pairs


def _enable_results(changes: dict[Path, str], base: Path, old: str, new: str) -> None:
    """Upgrade only untouched generated modules, leaving custom code intact."""
    before = task_recipes.broker_for(old)
    after = task_recipes.broker_for(new)
    assert before and after
    section = "stream" if before.engine == "faststream" else before.engine
    platform = base / "platform"
    adapter = platform / before.instance / "providers.py"
    if (
        adapter.is_symlink()
        or not adapter.is_file()
        or _read(adapter) != task_recipes.adapter(before, section)
    ):
        raise ValueError(f"Cannot enable results on a missing or edited integration: {adapter}")
    config = adapter.with_name("config.py")
    if (
        config.is_symlink()
        or not config.is_file()
        or _read(config) != task_recipes.config_source(before)
    ):
        raise ValueError(f"Cannot enable results on a missing or edited config: {config}")
    changes[config] = task_recipes.config_source(after)
    changes[adapter] = task_recipes.adapter(after, section)
    if before.worker:
        target = base / "bootstrap" / f"{before.instance}.py"
        expected = task_recipes.process_source(before)
        updated = task_recipes.process_source(after)
        if before.instance == "stream" and (platform / "stream/outbox.py").exists():
            relay = template("stream/relay").substitute()
            expected = expected.rstrip() + "\n" + relay
            updated = updated.rstrip() + "\n" + relay
        if target.is_symlink() or not target.is_file() or _read(target) != expected:
            raise ValueError(f"Cannot enable results on a missing or edited worker: {target}")
        changes[target] = updated


def _integration_templates(name: str, package: str, api: str = "fastapi") -> tuple[str, str]:
    if name == "ratelimit":
        source = template("litestar/ratelimit" if api == "litestar" else name).substitute(
            imports="Middleware" if api == "litestar" else "",
            redis='        raise ValueError("Enable Redis before using shared quotas.")\n',
        )
    else:
        source = template(f"{directory_name(name)}/providers").substitute()
    if api == "litestar" and name == "cache":
        source = source.replace("from starlette.types import ASGIApp, Receive, Scope, Send\n", "")
        source = source.replace(
            "from papilio_cache import",
            "from litestar.types import ASGIApp, Receive, Scope, Send\nfrom papilio_cache import",
        )
    test = ""
    if name in {
        "storage",
        "security",
        "ratelimit",
        "cache",
        "redis",
        "db",
        "aiohttp",
        "grpc",
        "httpx",
        "qdrant",
    }:
        prefix = "litestar/" if api == "litestar" and name in {"ratelimit", "cache"} else ""
        test = template(
            f"{prefix}test_{name}" if prefix or name == "ratelimit" else f"{name}/test"
        ).substitute(package=package)
    return source, test


def _imports(source: str) -> set[tuple[int, str | None, str, str | None]]:
    return {
        (node.level, node.module, item.name, item.asname)
        for node in ast.parse(source).body
        if isinstance(node, ast.ImportFrom)
        for item in node.names
    }


def _update_block(filename: str, source: str, before: str, after: str, key: str) -> str:
    if source.count(before) == 1:
        return source.replace(before, after, 1)
    if before.startswith("from "):
        # Ruff may merge imports or sort application-owned imports among ours.
        present = _imports(source)
        if _imports(before) <= present:
            added = [line for line in after.splitlines() if not _imports(line) <= present]
            if not added:
                return source
            anchor = before.partition(" import ")[0] + " import "
            if anchor in source:
                return source.replace(anchor, "\n".join(added) + "\n" + anchor, 1)
    raise ValueError(f"Missing or edited {key} in bootstrap/{filename}.")


def api_backend(base: Path) -> str:
    source = (base.parent.parent / "pyproject.toml").read_text()
    manifest = loads(source)
    return manifest["tool"]["papilio"].get("api", "fastapi")


def bootstrap_files(base: Path, current: Sequence[str], selected: Sequence[str]) -> dict[Path, str]:
    changes: dict[Path, str] = {}
    api = api_backend(base)
    updated = integration_sources(selected, api)
    for filename, parts in integration_sources(current, api).items():
        target = base / "bootstrap" / filename
        if not target.is_file() or target.is_symlink():
            raise ValueError(f"Missing bootstrap/{filename}.")
        original = _read(target)
        source = original
        for key, block in parts.items():
            source = _update_block(filename, source, block, updated[filename][key], key)
        if source != original:
            changes[target] = source
    return changes


def _extension_files(
    changes: dict[Path, str], base: Path, key: str, selected: Sequence[str], *, installed: bool
) -> None:
    platform = base / "platform"
    package = base.name
    names = {task_recipes.integration_name(item) for item in selected}
    if key == "outbox":
        if not {"db", "stream"}.issubset(names):
            raise ValueError("Add db and a default FastStream broker before outbox.")
        relay = template("stream/relay").substitute()
        target = base / "bootstrap/stream.py"
        source = changes[target] if target in changes else _read(target)
        if "def create_relay(" not in source:
            changes[target] = source.rstrip() + "\n" + relay
        command = f"papilio-faststream outbox run {package}.bootstrap.stream:create_relay --factory"
        _processes(changes, base, {"relay": command}, installed=installed)
    variant = "litestar/" if key == "auth" and api_backend(base) == "litestar" else ""
    content = template("stream/outbox" if key == "outbox" else variant + key).substitute()
    _new(changes, platform / EXTENSIONS[key], content, installed=installed)


def _redis_files(
    changes: dict[Path, str],
    base: Path,
    tests: Path,
    current: Sequence[str],
    selected: Sequence[str],
    additions: Sequence[str],
) -> None:
    platform = base / "platform"
    package = base.name
    for name in _redis_pairs(selected, additions):
        installed = name in current and "redis" in current
        api = api_backend(base)
        prefix = "litestar/" if name == "ratelimit" and api == "litestar" else ""
        shared = template(
            "cache/redis" if name == "cache" else f"{prefix}{name}_redis"
        ).substitute()
        if name == "ratelimit":
            target = platform / "api/ratelimit.py"
            source = changes[target] if target in changes else _read(target)
            if "def redis_middleware(" not in source:
                if source != _integration_templates(name, package, api)[0]:
                    raise ValueError(f"Cannot update an edited rate limiter: {target}")
                changes[target] = template(prefix + "ratelimit").substitute(
                    imports=(
                        "ASGIApp, Middleware, Receive, Scope, Send"
                        if prefix
                        else "from starlette.types import ASGIApp, Receive, Scope, Send\n"
                    ),
                    redis=shared,
                )
        else:
            _new(changes, platform / "cache/redis.py", shared, installed=installed)
        if tests.is_dir():
            test = template(
                "cache/test_redis" if name == "cache" else f"{prefix}test_{name}_redis"
            ).substitute(package=package)
            _new(changes, tests / f"test_{name}_redis.py", test, installed=installed)


def _custom_files(changes: dict[Path, str], platform: Path, name: str, installed: bool) -> None:
    directory = platform / name
    if directory.exists() and not installed:
        raise ValueError(f"Platform already exists: {name}")
    model = config_type(name)
    for filename in ("config", "providers"):
        text = template("custom/" + filename).substitute(model=model)
        _new(changes, directory / f"{filename}.py", text, installed=installed)
    _new(changes, directory / "__init__.py", "", installed=installed)


def integration_files(
    root: Path,
    package: str,
    current: Sequence[str],
    selected: Sequence[str],
    additions: Sequence[str],
) -> dict[Path, str]:
    base = root / "src" / package
    platform = base / "platform"
    changes = bootstrap_files(base, current, selected)
    tests = root / "tests" / "integration"
    previous = {task_recipes.integration_name(key): key for key in current}
    requested = {task_recipes.integration_name(key) for key in additions}
    for key in selected:
        name = task_recipes.integration_name(key)
        if name not in requested:
            continue
        installed = name in previous
        if key in EXTENSIONS:
            _extension_files(changes, base, key, selected, installed=installed)
            continue
        if installed and key != previous[name]:
            _enable_results(changes, base, previous[name], key)
            continue
        if key.startswith("platform-"):
            _custom_files(changes, platform, name, installed)
            continue
        if key == "aiogram" or task_recipes.broker_for(key):
            source, test = _worker_files(changes, base, key, installed=installed)
        else:
            api = api_backend(base)
            source, test = _integration_templates(key, package, api)
        if test and tests.is_dir():
            _new(changes, tests / f"test_{name}.py", test, installed=installed)
        if name == "ratelimit":
            _new(changes, platform / "api/ratelimit.py", source, installed=installed)
            continue
        directory = platform / directory_name(name)
        broker = task_recipes.broker_for(key)
        config = (
            task_recipes.config_source(broker)
            if broker
            else template(f"{name}/config").substitute()
        )
        _new(changes, directory / "__init__.py", "", installed=installed)
        _new(changes, directory / "config.py", config, installed=installed)
        _new(changes, directory / "providers.py", source, installed=installed)
        if name == "db" and (tests.parent / "unit").is_dir():
            unit = tests.parent / "unit" / "test_database_config.py"
            content = template("db/test_config").substitute(package=package)
            _new(changes, unit, content, installed=installed)
    _redis_files(changes, base, tests, current, selected, additions)
    return changes


def read_selection(settings: Mapping[str, object]) -> list[str]:
    value = settings.get("integrations")
    if not isinstance(value, list):
        raise ValueError(
            "This starter predates optional integrations. Compare platform, bootstrap "
            "and [tool.papilio] with a fresh project before adding integrations."
        )
    keys = cast(list[object], value)
    return merge_selection([], keys)


def merge_selection(current: Sequence[str], additions: Sequence[object]) -> list[str]:
    selected: dict[str, str] = {}
    for key in (*current, *additions):
        if (
            not isinstance(key, str)
            or key not in DEFAULTS
            and key not in EXTENSIONS
            and not re.fullmatch(r"platform-[a-z][a-z0-9_]*", key)
            and not task_recipes.broker_for(key)
        ):
            raise ValueError(f"Unknown integration: {key!r}.")
        name = task_recipes.integration_name(key)
        existing = selected.setdefault(name, key)
        if existing == key:
            continue
        if existing.replace("+redis", "") == key.replace("+redis", ""):
            if "+redis" in key:
                selected[name] = key
        else:
            raise ValueError(
                f"Choose one {name} broker per name. Use --name for a separate worker."
            )
    keys = selected.values()
    return sorted(keys)
