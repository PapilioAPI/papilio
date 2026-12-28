"""Static checks for generated YAML. Never echo connection strings or credentials."""

from math import isfinite
from pathlib import Path
from typing import Any, TypeGuard

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from ..integrations._select import Choice

# Keep these bounds specific to the client that consumes the option.
COUNTS = {
    "redis": {"max_connections": 1, "health_check_interval": 0},
    "aiohttp": {"limit": 0, "limit_per_host": 0},
    "httpx": {"max_connections": 1, "max_keepalive_connections": 0},
    "celery": {"broker_pool_limit": 0},
}
DURATIONS = {
    "aiohttp": ("timeout", "connect_timeout", "keepalive_timeout"),
    "httpx": ("timeout", "connect_timeout", "pool_timeout", "keepalive_expiry"),
    "celery": ("broker_pool_acquire_timeout",),
}


def mapping(value: object) -> TypeGuard[dict[str, Any]]:
    return isinstance(value, dict)


def pool(client: str, options: dict[str, Any]) -> list[str]:
    issues: list[str] = []
    for key, minimum in COUNTS.get(client, {}).items():
        value = options.get(key, minimum)
        if value is None and key in {"max_connections", "broker_pool_limit"}:
            continue
        if type(value) is not int or value < minimum:
            issues.append(f"options.{key} must be an integer >= {minimum}.")
    for key in DURATIONS.get(client, ()):
        value = options.get(key, 1)
        if value is None:
            continue
        if type(value) not in (int, float) or not isfinite(value):
            issues.append(f"options.{key} must be a finite duration.")
        elif value < 0 or (value == 0 and not key.startswith("keepalive")):
            issues.append(f"options.{key} is outside the allowed range.")
    return issues


def fields(choice: Choice, data: dict[str, Any]) -> list[str]:
    group = choice.recipe.group
    options = data.get("options", {})
    if not mapping(options):
        return ["options must be a mapping."]
    client = choice.recipe.variant.partition(":")[0] if group == "tasks" else group
    issues = pool(client, options)
    if "url" in data and choice.recipe.options.get("url") != "":
        if not isinstance(data["url"], str) or not data["url"].strip():
            issues.append("url must be a non-empty string.")
    secure = data.get("secure", True)
    if group == "grpc" and type(secure) is not bool:
        issues.append("secure must be a boolean.")
    if group == "api" and data.get("quota") is not None and not isinstance(data["quota"], str):
        issues.append("quota must be a string or null.")
    if group == "cache" and "namespace" in data:
        if not isinstance(data["namespace"], str) or not data["namespace"].strip():
            issues.append("namespace must be a non-empty string.")
    for key in ("ttl", "max_entries", "local_ttl", "workers", "result_ttl"):
        value = data.get(key, 1)
        if type(value) is not int or value < 1:
            issues.append(f"{key} must be a positive integer.")
    return issues


def instance(choice: Choice, data: dict[str, Any]) -> list[str]:
    name = choice.name or "default"
    entry = data.get(name)
    if not mapping(entry):
        return [f"{name} must be a mapping."]
    key = {"aiogram": "token", "local": "root", "s3": "bucket"}[choice.recipe.variant]
    value = entry.get(key)
    if not isinstance(value, str) or (key != "token" and not value.strip()):
        return [f"{name}.{key} is missing or invalid."]
    options = entry.get("options", {})
    if not mapping(options):
        return [f"{name}.options must be a mapping."]
    return []


def settings(root: Path, choices: list[Choice], defaults: dict[str, str]) -> list[str]:
    path = root / "config.yml"
    if path.is_symlink() or not path.is_file():
        return ["Expected a regular config.yml. Check config.example.yml."]
    yaml: Any = YAML(typ="safe")
    try:
        data = yaml.load(path)
    except YAMLError:
        return ["Invalid config.yml."]
    if not mapping(data):
        return ["config.yml must be a mapping."]
    issues: list[str] = []
    for choice in choices:
        name = choice.folder
        if name not in defaults or choice.recipe.group == "platform":
            continue
        section = data.get(name)
        if not mapping(section):
            issues.append(f"config.yml: {name} must be a mapping.")
            continue
        check = instance if name in {"bot", "storage"} else fields
        errors = check(choice, section)
        issues.extend(f"config.yml: {name}.{message}" for message in errors)
        if choice.recipe.key == "cache:layered" and layered_limit(data):
            issues.append("Layered cache requires redis.options.max_connections > 1.")
    return issues


def layered_limit(data: dict[str, Any]) -> bool:
    redis = data.get("redis")
    if not mapping(redis):
        return False
    options = redis.get("options")
    return mapping(options) and options.get("max_connections") == 1
