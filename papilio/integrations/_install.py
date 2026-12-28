from collections.abc import Sequence
from pathlib import Path

from ._bootstrap import config_type
from ._defaults import EXTENSIONS, integration_name
from ._patch import api_backend, bootstrap_files
from ._processes import add_processes
from ._templates import add_file, integration_templates, read_file, template
from .tasks._adapter import config_source
from .tasks._brokers import broker_for
from .tasks._install import enable_results, worker_files


def _redis_pairs(selected: Sequence[str], additions: Sequence[str]) -> list[str]:
    pairs: list[str] = []
    for name in ("cache", "ratelimit"):
        pair = {name, "redis"}
        if pair.issubset(selected) and pair.intersection(additions):
            pairs.append(name)
    return pairs


def _extension_files(
    changes: dict[Path, str], base: Path, key: str, selected: Sequence[str], *, installed: bool
) -> None:
    platform = base / "platform"
    package = base.name
    names = {integration_name(item) for item in selected}
    if key == "outbox":
        if not {"db", "stream"}.issubset(names):
            raise ValueError("Add db and a default FastStream broker before outbox.")
        relay = template("stream/relay").substitute()
        target = base / "bootstrap/stream.py"
        source = changes[target] if target in changes else read_file(target)
        if "def create_relay(" not in source:
            changes[target] = source.rstrip() + "\n" + relay
        command = f"papilio-faststream outbox run {package}.bootstrap.stream:create_relay --factory"
        add_processes(changes, base, {"relay": command}, installed=installed)
    variant = api_backend(base)
    content = template("stream/outbox" if key == "outbox" else f"{variant}/{key}").substitute()
    add_file(changes, platform / EXTENSIONS[key], content, installed=installed)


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
        prefix = f"{api}/"
        shared = template(
            "cache/redis" if name == "cache" else f"{prefix}{name}_redis"
        ).substitute()
        if name == "ratelimit":
            target = platform / "api/ratelimit.py"
            source = changes[target] if target in changes else read_file(target)
            if "def redis_middleware(" not in source:
                if source != integration_templates(name, package, api)[0]:
                    raise ValueError(f"Cannot update an edited rate limiter: {target}")
                changes[target] = template(prefix + "ratelimit").substitute(
                    imports=(
                        "ASGIApp, Middleware, Receive, Scope, Send"
                        if api == "litestar"
                        else "from starlette.types import ASGIApp, Receive, Scope, Send\n"
                    ),
                    redis=shared,
                )
        else:
            add_file(changes, platform / "cache/redis.py", shared, installed=installed)
        if tests.is_dir():
            test = template(
                "cache/test_redis" if name == "cache" else f"{prefix}test_{name}_redis"
            ).substitute(package=package)
            add_file(changes, tests / f"test_{name}_redis.py", test, installed=installed)


def _custom_files(changes: dict[Path, str], platform: Path, name: str, installed: bool) -> None:
    directory = platform / name
    if directory.exists() and not installed:
        raise ValueError(f"Platform already exists: {name}")
    model = config_type(name)
    for filename in ("config", "providers"):
        text = template("custom/" + filename).substitute(model=model)
        add_file(changes, directory / f"{filename}.py", text, installed=installed)
    add_file(changes, directory / "__init__.py", "", installed=installed)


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
    previous = {integration_name(key): key for key in current}
    requested = {integration_name(key) for key in additions}
    for key in selected:
        name = integration_name(key)
        if name not in requested:
            continue
        installed = name in previous
        if key in EXTENSIONS:
            _extension_files(changes, base, key, selected, installed=installed)
            continue
        if installed and key != previous[name]:
            enable_results(changes, base, previous[name], key)
            continue
        if key.startswith("platform-"):
            _custom_files(changes, platform, name, installed)
            continue
        _platform_files(changes, base, tests, key, installed=installed)
    _redis_files(changes, base, tests, current, selected, additions)
    return changes


def _platform_files(
    changes: dict[Path, str], base: Path, tests: Path, key: str, *, installed: bool
) -> None:
    name = integration_name(key)
    package = base.name
    platform = base / "platform"
    if name == "bot":
        bot = template("bot/bootstrap").substitute()
        add_file(changes, base / "bootstrap/bot.py", bot, installed=installed)
        commands = {"bot": f"python -m {package}.bootstrap.bot"}
        add_processes(changes, base, commands, installed=installed)

    broker = broker_for(key)
    if broker:
        source, test = worker_files(changes, base, broker, installed=installed)
    else:
        api = api_backend(base)
        source, test = integration_templates(name, package, api)
    if test and tests.is_dir():
        add_file(changes, tests / f"test_{name}.py", test, installed=installed)
    if name == "ratelimit":
        add_file(changes, platform / "api/ratelimit.py", source, installed=installed)
        return
    directory = platform / name
    config = config_source(broker) if broker else template(f"{name}/config").substitute()
    add_file(changes, directory / "__init__.py", "", installed=installed)
    add_file(changes, directory / "config.py", config, installed=installed)
    add_file(changes, directory / "providers.py", source, installed=installed)
    if name == "db" and (tests.parent / "unit").is_dir():
        unit = tests.parent / "unit" / "test_database_config.py"
        content = template("db/test_config").substitute(package=package)
        add_file(changes, unit, content, installed=installed)
