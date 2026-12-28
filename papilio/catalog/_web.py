from ._types import Capability, extras

WEB = (
    Capability(
        "ratelimit",
        "memory",
        "papilio-api[fastapi-rate-limit]>=0.5.0,<0.6",
        "Limit HTTP requests by client address in one process.",
        "recipe",
        "ratelimit",
    ),
    Capability(
        "ratelimit",
        "redis",
        "papilio-api[rate-limit-redis]>=0.5.0,<0.6",
        "Share HTTP quotas through the application Redis client.",
        "recipe",
    ),
    Capability("api", "files", "papilio-api[files]>=0.5.0,<0.6", "Checked uploads and downloads."),
    Capability("api", "fastapi", "papilio-api[fastapi-dishka]>=0.5.0,<0.6", "FastAPI with Dishka."),
    Capability(
        "api", "litestar", "papilio-api[litestar-dishka]>=0.5.0,<0.6", "Litestar with Dishka."
    ),
    *extras(
        "api",
        "papilio-api",
        ">=0.5.0,<0.6",
        (
            "search",
            "rate-limit",
            "rate-limit-redis",
            "msgspec",
            "pydantic",
            "fastapi-cli",
            "fastapi-cursor",
            "fastapi-rate-limit",
            "litestar-cli",
            "litestar-cursor",
            "litestar-rate-limit",
            "litestar-telemetry",
        ),
    ),
    Capability(
        "aiogram",
        "client",
        "aiogram>=3.20,<4",
        "Create Telegram, Bale or custom Bot API clients with runtime credentials.",
        "recipe",
        "aiogram",
    ),
    Capability(
        "aiohttp",
        "client",
        "aiohttp>=3.12,<4",
        "Share a ClientSession across requests.",
        "recipe",
        "aiohttp",
    ),
    Capability(
        "httpx", "client", "httpx>=0.29,<1", "Share an HTTPX AsyncClient.", "recipe", "httpx"
    ),
    Capability(
        "grpc",
        "client",
        "grpcio>=1.70,<2",
        "Inject a TLS grpc.aio.Channel into stubs.",
        "recipe",
        "grpc",
    ),
    Capability(
        "api",
        "auth",
        "papilio-api[fastapi-dishka]>=0.5.1,<0.6",
        "Register an optional AuthStore.",
        "recipe",
        "auth",
    ),
)
