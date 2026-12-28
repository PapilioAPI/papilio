from dataclasses import replace

from papilio.integrations.tasks._brokers import BROKERS, ENGINES, broker_for

from ._registry import INTEGRATIONS, SHORTCUTS, capabilities
from ._types import Capability

_DEFAULTS = {
    "ratelimit": "memory",
    "redis": "client",
    "cache": "app",
    "db": "sqlalchemy",
    "aiogram": "client",
    "aiohttp": "client",
    "httpx": "client",
    "grpc": "client",
}


def _options(group: str, names: list[str], broker: str | None) -> tuple[str, list[str]]:
    if group == "integration" and broker is not None:
        group = "tasks"
    if group == "tasks" and names == ["all"]:
        names = list(ENGINES)
    if group in INTEGRATIONS and group not in _DEFAULTS:
        if group in ENGINES:
            group, names = "tasks", [group] if not names else [f"{group}-{name}" for name in names]
        elif not names:
            group, names = "integration", [group]
    if not names and group in _DEFAULTS:
        names = [_DEFAULTS[group]]
    if group == "integration" and names == ["all"]:
        names = [
            name for name in INTEGRATIONS if "-" not in name and name not in {"auth", "outbox"}
        ]
    if not names:
        raise ValueError(f"Select an option from 'papilio list {group}'.")
    return group, names


def _broker_option(group: str, names: list[str], broker: str) -> str:
    if group != "tasks" or len(names) != 1 or names[0] not in ENGINES:
        raise ValueError("Select exactly one task engine when using --broker.")
    if broker == "redis" and names[0] == "celery":
        broker = "redis-list"
    return f"{names[0]}-{broker}"


def _select_worker(
    chosen: tuple[Capability, ...], instance: str | None, results: str | None
) -> tuple[Capability, ...]:
    if len(chosen) != 1 or chosen[0].group != "tasks":
        raise ValueError("Select one Taskiq or FastStream broker.")
    if results not in (None, "redis"):
        raise ValueError("Use --results redis with one Taskiq or FastStream broker.")
    entry = chosen[0]
    key = entry.integration
    if results is not None:
        key += "+redis"
    if instance is not None:
        key += f":{instance}"
    selected = broker_for(key)
    if selected is None:
        raise ValueError("Select one Taskiq or FastStream broker.")
    entry = replace(entry, integration=key)
    if results is not None:
        extras = ",".join(selected.extras)
        entry = replace(entry, requirement=f"papilio-tasks[{extras}]>=4.2.0,<5")
        return (INTEGRATIONS["redis"], entry)
    return (entry,)


def _custom_platform(name: str) -> tuple[Capability, ...]:
    from papilio.apps._files import app_names

    _, module = app_names(name)
    if module.startswith(("tasks_", "stream_", "celery_", "model_")):
        raise ValueError(f"Reserved platform name: {module}")
    if module in {
        *INTEGRATIONS,
        *ENGINES,
        "api",
        "es",
        "bot",
        "stream",
        "tasks",
        "storage",
        "discovery",
        "name",
        "model_config",
        "cache_redis",
        "run",
        "security",
        "http",
    }:
        raise ValueError(f"Reserved platform name: {module}")
    return (Capability("platform", module, "", "Custom platform", "recipe", f"platform-{module}"),)


def _aliases(group: str, names: list[str]) -> tuple[str, list[str]]:
    if group == "security" and names == ["passwords"]:
        names = ["passwords-dishka"]
    if group in SHORTCUTS:
        if not names:
            if group == "stream":
                return "tasks", ["faststream"]
            names = list(SHORTCUTS[group])
        choices = SHORTCUTS[group]
        for name in names:
            if name not in choices:
                raise ValueError(f"Unknown {group} option: {name}. Run 'papilio list {group}'.")
        targets = [choices[name] for name in names]
        return targets[0].group, [entry.name for entry in targets]
    if group == "tasks" and len(names) == 1 and f"taskiq-{names[0]}" in BROKERS:
        names = [f"taskiq-{names[0]}"]
    elif group == "api" and names[:1] == ["ratelimit"]:
        group, names = "ratelimit", names[1:]
    return group, names


def select(
    group: str,
    names: list[str],
    broker: str | None = None,
    *,
    instance: str | None = None,
    results: str | None = None,
) -> tuple[Capability, ...]:
    if group == "platform":
        if len(names) != 1 or broker or instance or results:
            raise ValueError("Usage: papilio add platform NAME")
        return _custom_platform(names[0])
    group, names = _aliases(group, names)
    group, names = _options(group, names, broker)
    if broker is not None:
        names = [_broker_option(group, names, broker)]
    entries = capabilities(group)
    by_name = {entry.name: entry for entry in entries}
    if names == ["all"] and group == "tools" and instance is None and results is None:
        return entries
    missing = [name for name in names if name not in by_name]
    if missing:
        detail = ", ".join(missing)
        raise ValueError(f"Unknown {group} option: {detail}. Run 'papilio list {group}'.")
    chosen = tuple(by_name[name] for name in dict.fromkeys(names))
    if instance is not None or results is not None:
        return _select_worker(chosen, instance, results)
    return _with_backend(group, names, by_name, chosen)


def _with_backend(
    group: str, names: list[str], by_name: dict[str, Capability], chosen: tuple[Capability, ...]
) -> tuple[Capability, ...]:
    backends = {"memory", "redis", "layered"}.intersection(names)
    if group == "ratelimit" and "redis" in names:
        if len(backends) > 1:
            raise ValueError("Choose one rate limit backend.")
        return (by_name["memory"], INTEGRATIONS["redis"], *chosen)
    if group == "cache" and backends:
        if len(backends) > 1:
            raise ValueError("Choose one cache backend.")
        shared = (INTEGRATIONS["redis"],) if "redis" in names or "layered" in names else ()
        return (by_name["app"], *shared, *chosen)
    return chosen
