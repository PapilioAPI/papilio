from collections.abc import Mapping
from math import isfinite
from pathlib import Path
from typing import cast

import tomlkit

from papilio.integrations._defaults import EXTENSIONS, integration_name
from papilio.integrations._patch import bootstrap_files
from papilio.integrations._selection import read_selection
from papilio.integrations.tasks._brokers import RESULT_TTL, broker_for
from papilio.integrations.tasks._runtime import has_legacy_worker

from ._config import read_yaml
from ._manifest import project_settings


def _check_cache(value: object, redis: object, integrations: Path) -> list[str]:
    if value is None:
        return []
    if not (integrations / "cache/providers.py").is_file():
        return ["config.yml: cache requires papilio add cache."]
    if not isinstance(value, dict):
        return ["config.yml: cache must be a mapping or null."]
    options = cast(dict[object, object], value)
    backend = options.get("backend", "memory")
    if backend not in ("memory", "redis", "layered"):
        return ["config.yml: cache.backend must be memory, redis or layered."]
    for name in ("ttl", "local_ttl", "max_entries"):
        number = options.get(name, 1)
        if type(number) is not int or number < 1:
            return [f"config.yml: cache.{name} must be a positive integer."]
    namespace = options.get("namespace")
    if namespace is not None and (not isinstance(namespace, str) or not namespace):
        return ["config.yml: cache.namespace must be a non-empty string or null."]
    if backend == "memory":
        return []
    return _check_cache_redis(redis, integrations, backend)


def _check_cache_redis(redis: object, integrations: Path, backend: object) -> list[str]:
    if not isinstance(redis, dict) or not (integrations / "redis/providers.py").is_file():
        return ["config.yml: shared cache requires papilio add redis and enabled redis settings."]
    if not (integrations / "cache/redis.py").is_file():
        return ["Missing shared cache provider. Run papilio add cache."]
    details = cast(dict[object, object], redis)
    if backend == "layered" and details.get("max_connections") == 1:
        return ["config.yml: layered cache requires redis.max_connections greater than one."]
    return []


def _check_settings(name: str, fields: Mapping[str, object]) -> list[str]:
    issues: list[str] = []
    if name in {"aiohttp", "httpx", "celery"}:
        return _check_pool(name, fields)
    if name == "grpc":
        target = fields.get("target")
        if not isinstance(target, str) or not target.strip():
            issues.append("config.yml: grpc.target must be a non-empty string.")
        tls = fields.get("tls", True)
        if not isinstance(tls, bool):
            issues.append("config.yml: grpc.tls must be a boolean.")
    if name == "ratelimit" and fields.get("backend", "memory") not in ("memory", "redis"):
        issues.append("config.yml: ratelimit.backend must be memory or redis.")
    if name == "bot":
        platform = fields.get("platform", "telegram")
        if platform not in ("telegram", "bale", "custom"):
            issues.append("config.yml: bot.platform must be telegram, bale or custom.")
    if name == "redis":
        return _check_redis(fields)
    return issues


def _check_pool(name: str, fields: Mapping[str, object]) -> list[str]:
    issues: list[str] = []
    if name == "aiohttp":
        counts = {"limit": 0, "limit_per_host": 0}
        durations = ("timeout", "connect_timeout", "keepalive_timeout")
    elif name == "celery":
        counts = {"broker_pool_limit": 0}
        durations = ("broker_pool_acquire_timeout",)
    else:
        counts = {"max_connections": 1, "max_keepalive_connections": 0}
        durations = ("timeout", "connect_timeout", "pool_timeout", "keepalive_expiry")
    for key, minimum in counts.items():
        value = fields.get(key, minimum)
        if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
            issues.append(f"config.yml: {name}.{key} must be an integer >= {minimum}.")
    for key in durations:
        value = fields.get(key, 1)
        if value is None and key in {
            "connect_timeout",
            "pool_timeout",
            "broker_pool_acquire_timeout",
        }:
            continue
        keepalive = key.startswith("keepalive")
        if not _valid_duration(value, allow_zero=keepalive):
            description = "non-negative" if keepalive else "positive"
            issues.append(f"config.yml: {name}.{key} must be {description}.")
    return issues


def _valid_duration(value: object, *, allow_zero: bool) -> bool:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    return isfinite(value) and (value >= 0 if allow_zero else value > 0)


def _check_redis(fields: Mapping[str, object]) -> list[str]:
    issues: list[str] = []
    for field, minimum in (("max_connections", 1), ("health_check_interval", 0)):
        number = fields.get(field, minimum)
        if field == "max_connections" and number is None:
            continue
        if type(number) is not int or number < minimum:
            issues.append(f"config.yml: redis.{field} must be an integer >= {minimum}.")
    url = fields.get("url")
    if "url" in fields and (not isinstance(url, str) or not url.strip()):
        issues.append("config.yml: redis.url must be a non-empty Redis URL.")
    return issues


def _check_results(key: str, data: Mapping[str, object]) -> list[str]:
    broker = broker_for(key)
    if not broker or not broker.results:
        return []
    name = broker.instance
    section = data.get(name)
    if not isinstance(section, dict):
        return []
    issues: list[str] = []
    redis = data.get("redis")
    if not isinstance(redis, dict):
        issues.append(f"{name} results require enabled Redis.")
    options = cast(Mapping[str, object], section).get("results")
    if not isinstance(options, dict):
        issues.append(f"config.yml: {name}.results must be a mapping.")
        return issues
    settings = cast(Mapping[str, object], options)
    ttl = settings.get("ttl", RESULT_TTL)
    if settings.get("backend", "redis") != "redis" or type(ttl) is not int or ttl < 1:
        issues.append(f"config.yml: {name}.results requires Redis and a positive TTL.")
    return issues


def _check_limits(quota: object, redis: object, integrations: Path) -> list[str]:
    issues: list[str] = []
    quota_fields: Mapping[str, object] = (
        cast(Mapping[str, object], quota) if isinstance(quota, dict) else {}
    )
    if quota_fields.get("backend") == "redis":
        limiter = integrations / "api/ratelimit.py"
        if (
            not isinstance(redis, dict)
            or not limiter.is_file()
            or "def redis_middleware(" not in limiter.read_text()
        ):
            issues.append("Shared quotas require papilio add ratelimit redis and enabled Redis.")
    return issues


def doctor(root: Path) -> list[str]:
    manifest = (root / "pyproject.toml").read_text(encoding="utf-8")
    document = tomlkit.parse(manifest)
    package, settings = project_settings(document)
    selected = read_selection(settings)
    base = root / "src" / package
    integrations = base / "platform"
    active = root / "config.yml"
    if not active.is_file():
        return ["config.yml is missing. Copy config.example.yml to restore local settings."]
    source = active.read_text(encoding="utf-8")
    _, data = read_yaml(source)
    redis = data.get("redis")
    cache = data.get("cache")
    quota = data.get("ratelimit")
    issues = _check_cache(cache, redis, integrations)
    issues += _check_limits(quota, redis, integrations)
    try:
        bootstrap_files(base, selected, selected)
    except ValueError as exc:
        detail = str(exc)
        issues.append(detail)
    for key in selected:
        issues += _check_integration(base, key, data)
    return issues


def _check_integration(base: Path, key: str, data: Mapping[str, object]) -> list[str]:
    platform = base / "platform"
    issues: list[str] = []
    if key in EXTENSIONS:
        if not (platform / EXTENSIONS[key]).is_file():
            issues.append(f"Missing platform/{EXTENSIONS[key]}.")
        worker = base / "bootstrap/stream.py"
        if key == "outbox" and (
            not worker.is_file() or "def create_relay(" not in worker.read_text()
        ):
            issues.append("Missing create_relay in bootstrap/stream.py.")
        return issues

    name = integration_name(key)
    if name == "ratelimit":
        if not (platform / "api/ratelimit.py").is_file():
            issues.append("Missing platform/api/ratelimit.py.")
    else:
        folder = platform / name
        if not (folder / "providers.py").is_file() or not (folder / "config.py").is_file():
            issues.append(
                f"Missing integration file for {name}. Run papilio add integration {key}."
            )
        issues += _check_results(key, data)
        issues += _check_worker_files(base, key)
    issues += _check_section(name, data)
    return issues


def _check_worker_files(base: Path, key: str) -> list[str]:
    broker = broker_for(key)
    if broker is None:
        return []
    paths: list[Path] = []
    legacy = has_legacy_worker(base, broker.instance)
    if broker.worker and not legacy:
        paths.append(Path("bootstrap") / f"{broker.instance}.py")
    if legacy and broker.engine == "taskiq":
        scheduler = Path("bootstrap/cli/taskiq_scheduler.py")
        paths.append(scheduler)
    if broker.engine == "celery":
        adapter = Path("platform/celery/runtime.py")
        paths.append(adapter)
        runtime = Path("bootstrap/celery_runtime.py")
        paths.append(runtime)
    return [
        f"Missing {path}. Run papilio add integration {key}."
        for path in paths
        if not (base / path).is_file()
    ]


def _check_section(name: str, data: Mapping[str, object]) -> list[str]:
    if name not in data:
        return [f"config.yml: {name} is missing."]
    fields = data[name]
    if fields is None:
        return []
    if not isinstance(fields, dict):
        return [f"config.yml: {name} must be a mapping or null."]
    options = cast(Mapping[str, object], fields)
    return _check_settings(name, options)
