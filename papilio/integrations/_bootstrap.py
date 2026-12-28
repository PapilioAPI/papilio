from collections.abc import Sequence

from ._api import api_source
from ._bindings import provider_imports, provider_source
from ._defaults import EXTENSIONS, integration_name


def config_type(name: str) -> str:
    if name.partition("_")[0] in {"tasks", "stream", "celery"}:
        name = name.partition("_")[0]
    default = "".join(word.capitalize() for word in name.split("_"))
    return {
        "ratelimit": "RateLimit",
        "db": "DB",
        "tasks": "Taskiq",
        "bot": "Aiogram",
        "es": "Elasticsearch",
        "stream": "FastStream",
    }.get(name, default) + "Config"


def _settings_source(names: Sequence[str]) -> tuple[str, str]:
    models = ["from ..platform.api.config import APIConfig"]
    fields = ["    api: APIConfig = Field(default_factory=APIConfig)"]
    for name in names:
        model = config_type(name)
        alias = (
            f"{name}_config"
            if "_" in name and name.partition("_")[0] in {"tasks", "stream", "celery"}
            else model
        )
        suffix = f" as {alias}" if alias != model else ""
        module = "api.ratelimit" if name == "ratelimit" else f"{name}.config"
        models.append(f"from ..platform.{module} import {model}{suffix}")
        default = f"Field(default_factory={alias})" if name == "db" else "None"
        fields.append(f"    {name}: {alias} | None = {default}")
    models.sort()
    return "\n".join(models), "\n".join(fields)


def integration_sources(selected: Sequence[str], api: str = "fastapi") -> dict[str, dict[str, str]]:
    names = sorted(integration_name(key) for key in selected if key not in EXTENSIONS)
    workers = {name.partition("_")[0] for name in names} & {"tasks", "stream", "celery"}
    models, fields = _settings_source(names)
    imports = provider_imports(selected, names)
    providers = provider_source(selected, names, workers)
    return {
        "config.py": {"config_imports": models, "fields": fields},
        "container.py": {
            "provider_imports": imports,
            "bindings": providers,
            "section_import": "from .config import Config"
            + ("\nfrom .discovery import feature_modules" if workers - {"stream"} else ""),
        },
        "api.py": api_source(selected, names, api),
        "cli.py": _cli_source(names),
    }


def _cli_source(names: Sequence[str]) -> dict[str, str]:
    cache = "cache" in names
    checks = ["    checks: dict[str, doctor.Check] = {}"]
    cli_imports = [
        "from ..cli import config as config_commands",
        "from ..cli import doctor, inspect, run",
    ]
    if cache:
        cli_imports.append("from ..platform.cache import providers as cache_setup")
    for service in ("db", "redis", "storage"):
        if service in names:
            cli_imports.append(
                f"from ..platform.{service}.providers import check as check_{service}"
            )
            checks.append(f'    checks["{service}"] = check_{service}')
    return {
        "nullcontext": "from contextlib import AbstractAsyncContextManager, asynccontextmanager"
        + ("" if cache else ", nullcontext"),
        "cache_import": "\n".join(cli_imports),
        "checks": "\n".join(checks),
        "command": "    return cache_setup.bind(container, config.cache is not None)"
        if cache
        else "    return nullcontext()",
    }
