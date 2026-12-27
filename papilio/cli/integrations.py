"""Render explicit application wiring for the selected integrations."""

from collections.abc import Mapping, Sequence
from importlib.resources import files
from pathlib import Path
from string import Template
from typing import cast

from . import task_recipes

DEFAULTS: dict[str, dict[str, object]] = {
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


def config_type(name: str) -> str:
    name = name.partition("_")[0]
    default = name.capitalize()
    return {
        "ratelimit": "RateLimit",
        "db": "DB",
        "taskiq": "Taskiq",
        "faststream": "FastStream",
    }.get(name, default) + "Config"


def _web_hooks(names: Sequence[str]) -> str:
    lines: list[str] = []
    if "cache" in names:
        lines.extend(
            [
                "        app.add_middleware(",
                "            cache_setup.CacheMiddleware, container=container, "
                "enabled=config.cache is not None",
                "        )",
            ]
        )
    if "ratelimit" in names:
        if "redis" in names:
            lines.extend(
                [
                    "        options = config.ratelimit",
                    '        if options and options.backend == "redis" '
                    "and config.redis is not None:",
                    "            ratelimit_redis_setup.setup(app, options, container)",
                    "        else:",
                    "            ratelimit_setup.setup(app, options)",
                ]
            )
        else:
            lines.append("        ratelimit_setup.setup(app, config.ratelimit)")
    return "\n".join(lines) or "        pass"


def directory_name(name: str) -> str:
    return "es" if name == "elasticsearch" else name


EXTENSIONS = {"auth": "api/auth.py", "outbox": "faststream/outbox.py"}


def _settings_source(names: Sequence[str]) -> str:
    models: list[str] = []
    fields: list[str] = []
    for name in names:
        folder = directory_name(name)
        model = f"{name}_config.{config_type(name)}"
        models.append(f"from ..platform.{folder} import config as {name}_config")
        default = f"Field(default_factory={model})" if name == "db" else "None"
        fields.append(f"    {name}: {model} | None = {default}")
    models.sort()
    body = "\n".join(fields) or "    pass"
    return template("settings").substitute(
        field_import="\nfrom pydantic import Field" if "db" in names else "",
        imports="\n" + "\n".join(models) + "\n" if models else "",
        fields=body,
    )


def _provider_imports(selected: Sequence[str], names: Sequence[str]) -> str:
    modules = list(names)
    if "redis" in names:
        modules.extend(f"{name}_redis" for name in names if name in {"cache", "ratelimit"})
        modules.sort()
    imports = ["from ..platform.api import providers as api_setup"]
    if "auth" in selected:
        imports.append("from ..platform.api.auth import auth_store as auth_store")
    if "outbox" in selected:
        imports.append("from ..platform.faststream.outbox import outbox")
    for name in modules:
        module = "redis" if name in {"ratelimit_redis", "cache_redis"} else "providers"
        folder = directory_name(name.removesuffix("_redis") if module == "redis" else name)
        imports.append(f"from ..platform.{folder} import {module} as {name}_setup")
    imports.sort(key=lambda line: line.split(" import ")[0])
    return "\n".join(imports)


def _provider_source(selected: Sequence[str], names: Sequence[str], workers: set[str]) -> str:
    result_workers = {
        broker.instance
        for key in selected
        if (broker := task_recipes.broker_for(key)) and broker.results
    }
    shared = "cache" in names and "redis" in names
    providers = ["        bindings = [api_setup.provider(config.fastapi)]"]
    if "outbox" in selected:
        providers.append("        settings.provide(lambda: outbox, provides=type(outbox))")
    if workers:
        sections = sorted("stream" if item == "faststream" else item for item in workers)
        arguments = ", ".join(f'"{item}"' for item in sections)
        providers.append(f"        modules = feature_modules(config.discovery.roots, {arguments})")
    for name in names:
        providers.append(f"        if config.{name} is not None:")
        providers.append(
            f"            settings.provide(lambda: config.{name}, provides=type(config.{name}))"
        )
        if name == "ratelimit":
            continue
        if name == "celery":
            providers.extend(
                [
                    "            from .celery_runtime import create_runtime",
                    "",
                    "            celery = celery_setup.provider("
                    "config.celery, tuple(modules['celery']))",
                    "            celery.provide(create_runtime)",
                    "            bindings.append(celery)",
                ]
            )
        elif name == "cache":
            providers.extend(
                [
                    '            if config.cache.backend == "memory":',
                    "                bindings.append(cache_setup.provider(config.cache))",
                    "            else:",
                    "                bindings.append(cache_redis_setup.provider("
                    "config.cache, config.redis, config.name))"
                    if shared
                    else '                raise ValueError("Run papilio add redis first.")',
                ]
            )
        else:
            args = f"config.{name}"
            engine = name.partition("_")[0]
            if engine in workers:
                section = "stream" if engine == "faststream" else engine
                args += f', tuple(modules["{section}"])'
            if name in result_workers:
                providers.append("            if config.redis is None:")
                providers.append(
                    f'                raise ValueError("Enable redis for {name} results.")'
                )
                if name.partition("_")[0] == "taskiq":
                    args += ", config.redis"
            providers.append(f"            binding = {name}_setup.provider({args})")
            providers.append("            bindings.append(binding)")
    providers.append("        return bindings")
    return "\n".join(line[4:] for line in providers)


def integration_sources(selected: Sequence[str]) -> dict[str, str]:
    names = sorted(task_recipes.integration_name(key) for key in selected if key not in EXTENSIONS)
    workers = {name.partition("_")[0] for name in names} & set(task_recipes.ENGINES)
    imports = _provider_imports(selected, names)
    providers = _provider_source(selected, names, workers)
    settings = _settings_source(names)
    caching = "cache" in names
    web = _web_hooks(names)
    hooks = "\n".join(line[4:] for line in web.splitlines())
    wiring = template("integrations").substitute(
        null_import="" if caching else ", nullcontext",
        imports=imports,
        discovery="from .discovery import feature_modules\n" if workers else "",
        auth="" if "auth" in selected else "\nauth_store = None\n",
        providers=providers,
        web=hooks,
        command=(
            "    return cache_setup.bind(container, config.cache is not None)"
            if caching
            else "    return nullcontext()"
        ),
    )
    return {"settings.py": settings, "integrations.py": wiring}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _new(changes: dict[Path, str], path: Path, text: str, *, installed: bool) -> None:
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError(f"Expected a regular integration file: {path}")
    if not path.exists():
        changes[path] = text
    elif not installed and _read(path) != text:
        raise ValueError(f"Existing file conflicts with this integration: {path}")


def _check_starter(base: Path, current: Sequence[str]) -> None:
    platform = base / "bootstrap"
    for filename, source in integration_sources(current).items():
        registry = platform / filename
        if not registry.is_file() or _read(registry) != source:
            raise ValueError(
                f"Missing or edited bootstrap/{filename}. Compare with a fresh starter."
            )
    for path, hook in (
        (platform / "config.py", "Integrations"),
        (platform / "providers.py", "integration_providers"),
        (platform / "api.py", "setup_web"),
        (platform / "scope.py", "command_context"),
    ):
        if not path.is_file() or hook not in _read(path):
            raise ValueError(f"Missing integration hook in {path.relative_to(base)}.")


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
    section = "stream" if engine == "faststream" else engine
    if name == "aiogram":
        source = template("aiogram").substitute()
        test = template("test_aiogram").substitute(package=package)
        bot = template("bot").substitute()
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
        if (
            target.is_symlink()
            or not target.is_file()
            or _read(target) != task_recipes.process_source(before)
        ):
            raise ValueError(f"Cannot enable results on a missing or edited worker: {target}")
        changes[target] = task_recipes.process_source(after)


def _integration_templates(name: str, package: str) -> tuple[str, str]:
    source = template(name).substitute()
    test = ""
    if name in {
        "ratelimit",
        "cache",
        "redis",
        "db",
        "aiohttp",
        "grpc",
        "httpx",
        "qdrant",
    }:
        test = template(f"test_{name}").substitute(package=package)
    return source, test


def _bootstrap_files(base: Path, selected: Sequence[str]) -> dict[Path, str]:
    changes: dict[Path, str] = {}
    for filename, source in integration_sources(selected).items():
        target = base / "bootstrap" / filename
        if _read(target) != source:
            changes[target] = source
    return changes


def _extension_files(
    changes: dict[Path, str], base: Path, key: str, selected: Sequence[str], *, installed: bool
) -> None:
    platform = base / "platform"
    package = base.name
    names = {task_recipes.integration_name(item) for item in selected}
    if key == "outbox":
        if not {"db", "faststream"}.issubset(names):
            raise ValueError("Add db and a default FastStream broker before outbox.")
        relay = template("relay").substitute()
        _new(changes, base / "bootstrap/relay.py", relay, installed=installed)
        command = f"papilio-faststream worker run {package}.bootstrap.relay:create_app --factory"
        _processes(changes, base, {"outbox": command}, installed=installed)
    content = template(key).substitute()
    _new(changes, platform / EXTENSIONS[key], content, installed=installed)


def integration_files(
    root: Path,
    package: str,
    current: Sequence[str],
    selected: Sequence[str],
    additions: Sequence[str],
) -> dict[Path, str]:
    base = root / "src" / package
    platform = base / "platform"
    _check_starter(base, current)
    changes = _bootstrap_files(base, selected)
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
        if key == "aiogram" or task_recipes.broker_for(key):
            source, test = _worker_files(changes, base, key, installed=installed)
        else:
            source, test = _integration_templates(name, package)
        directory = platform / directory_name(name)
        broker = task_recipes.broker_for(key)
        config = (
            task_recipes.config_source(broker)
            if broker
            else template(f"{name}_config").substitute()
        )
        _new(changes, directory / "__init__.py", "", installed=installed)
        _new(changes, directory / "config.py", config, installed=installed)
        _new(changes, directory / "providers.py", source, installed=installed)
        if test and tests.is_dir():
            _new(changes, tests / f"test_{name}.py", test, installed=installed)
        if name == "db" and (tests.parent / "unit").is_dir():
            unit = tests.parent / "unit" / "test_database_config.py"
            content = template("test_database_config").substitute(package=package)
            _new(changes, unit, content, installed=installed)
    for name in _redis_pairs(selected, additions):
        installed = name in current and "redis" in current
        shared = template(f"{name}_redis").substitute()
        _new(changes, platform / name / "redis.py", shared, installed=installed)
        if tests.is_dir():
            test = template(f"test_{name}_redis").substitute(package=package)
            _new(changes, tests / f"test_{name}_redis.py", test, installed=installed)
    return changes


def read_selection(settings: Mapping[str, object]) -> list[str]:
    value = settings.get("integrations")
    if not isinstance(value, list):
        raise ValueError(
            "This starter predates optional integrations. Compare platform, cli/scope.py "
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
