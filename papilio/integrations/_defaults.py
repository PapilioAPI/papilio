"""Starter settings for optional integrations. Existing YAML is user-owned."""

from collections.abc import Sequence

from papilio.catalog._types import Capability

from .tasks._brokers import REDIS, broker_for

DEFAULTS: dict[str, dict[str, object]] = {
    "storage": {},
    "security": {"password_workers": 2},
    "db": {"url": "sqlite+aiosqlite:///./local.db"},
    "ratelimit": {"backend": "memory", "quota": "60/minute"},
    "redis": {"url": REDIS},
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


EXTENSIONS = {"auth": "api/auth.py", "outbox": "stream/outbox.py"}


def integration_name(key: str) -> str:
    broker = broker_for(key)
    if broker:
        return broker.instance
    name = key.removeprefix("platform-")
    return {"aiogram": "bot", "elasticsearch": "es"}.get(key, name)


def config_defaults(package: str, entries: Sequence[Capability]) -> dict[str, dict[str, object]]:
    defaults: dict[str, dict[str, object]] = {}
    for entry in entries:
        key = entry.integration
        broker = broker_for(key)
        if broker:
            defaults[broker.instance] = broker.settings(package)
        elif entry.group == "platform":
            defaults[entry.name] = {}
        elif key and key not in EXTENSIONS:
            defaults[integration_name(key)] = dict(DEFAULTS[key])
            if key == "db" and entry.name == "postgres":
                defaults["db"]["url"] = "postgresql+asyncpg://localhost/" + package
    for entry in entries:
        if entry.group in {"cache", "ratelimit"} and entry.name in ("redis", "layered"):
            defaults[entry.group]["backend"] = entry.name
    return defaults
