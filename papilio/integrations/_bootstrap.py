from collections.abc import Sequence

from papilio.integrations.tasks import _brokers as task_recipes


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
        lines.append("        setup_ratelimit(app, config.ratelimit, container)")
    return "\n".join(lines) or "        pass"


def directory_name(name: str) -> str:
    return "es" if name == "elasticsearch" else name


EXTENSIONS = {"auth": "api/auth.py", "outbox": "stream/outbox.py"}


def _settings_source(names: Sequence[str]) -> tuple[str, str]:
    models = ["from ..platform.api.config import APIConfig"]
    fields = ["    api: APIConfig = Field(default_factory=APIConfig)"]
    for name in names:
        folder = directory_name(name)
        model = config_type(name)
        alias = (
            f"{name}_config"
            if "_" in name and name.partition("_")[0] in {"tasks", "stream", "celery"}
            else model
        )
        suffix = f" as {alias}" if alias != model else ""
        module = "api.ratelimit" if name == "ratelimit" else f"{folder}.config"
        models.append(f"from ..platform.{module} import {model}{suffix}")
        default = f"Field(default_factory={alias})" if name == "db" else "None"
        fields.append(f"    {name}: {alias} | None = {default}")
    models.sort()
    return "\n".join(models), "\n".join(fields)


def _provider_imports(selected: Sequence[str], names: Sequence[str]) -> str:
    modules = [name for name in names if name != "ratelimit"]
    if "cache" in names and "redis" in names:
        modules.append("cache_redis")
    imports = ["from ..platform.api import providers as api_setup"]
    if "outbox" in selected:
        imports.append("from ..platform.stream.outbox import outbox, writer_provider")
    for name in modules:
        module = "redis" if name == "cache_redis" else "providers"
        folder = directory_name(name.removesuffix("_redis") if module == "redis" else name)
        imports.append(f"from ..platform.{folder} import {module} as {name}_setup")
    imports.sort(key=lambda line: line.split(" import ")[0])
    return "\n".join(f"    {line}" for line in imports)


def _adapter_binding(name: str, sections: Sequence[str], results: bool) -> list[str]:
    lines: list[str] = []
    option = f"config.{name}"
    args = option
    engine = name.partition("_")[0]
    if engine in sections:
        args += f', tuple(sections["{engine}"])'
    if results:
        lines += [
            "        if config.redis is None:",
            f'            raise ValueError("Enable redis for {name} results.")',
        ]
        if engine == "tasks":
            args += ", config.redis"
    call = f"{name}_setup.provider({args})"
    line = f"        bind({option}, {call})"
    if len(line) > 100:
        lines.extend([f"        binding = {call}", f"        bind({option}, binding)"])
    else:
        lines.append(line)
    return lines


def _binding_helpers(sections: Sequence[str], names: Sequence[str]) -> list[str]:
    lines: list[str] = []
    if sections:
        arguments = ", ".join(f'"{item}"' for item in sections)
        lines.append(f"    sections = feature_modules(config.discovery.roots, {arguments})")
    if names:
        lines.extend(
            [
                "",
                "    def bind(options: object, provider: Provider | None = None) -> None:",
                "        settings.provide(lambda: options, provides=type(options))",
                "        if provider is not None:",
                "            bindings.append(provider)",
                "",
            ]
        )
    return lines


def _provider_source(selected: Sequence[str], names: Sequence[str], workers: set[str]) -> str:
    result_workers = {
        broker.instance
        for key in selected
        if (broker := task_recipes.broker_for(key)) and broker.results
    }
    shared = "cache" in names and "redis" in names
    lines = ["    bindings = [settings, api_setup.provider(config.api)]"]
    if "outbox" in selected:
        lines.append("    settings.provide(lambda: outbox, provides=type(outbox))")
    sections = sorted(workers - {"stream"})
    helpers = _binding_helpers(sections, names)
    lines.extend(helpers)
    for name in names:
        option = f"config.{name}"
        lines.append(f"    if {option} is not None:")
        if name == "db" and "outbox" in selected:
            lines.append("        bindings.append(writer_provider())")
        if name == "bot":
            lines.extend(
                [
                    "        bind(config.bot, bot_setup.provider(config.bot))",
                    "        for name, bot in config.bot.bots.items():",
                    "            bindings.append(bot_setup.provider(bot, name))",
                ]
            )
            continue
        if name == "storage":
            lines.append("        bind(config.storage)")
            lines.append("        bindings.extend(storage_setup.providers(config.storage))")
        elif name == "ratelimit":
            lines.append("        bind(config.ratelimit)")
        elif name == "celery":
            lines.extend(
                [
                    "        from .celery_runtime import create_runtime",
                    "",
                    "        celery = celery_setup.provider("
                    'config.celery, tuple(sections["celery"]))',
                    "        celery.provide(create_runtime)",
                    "        bind(config.celery, celery)",
                ]
            )
        elif name == "cache":
            lines.extend(
                [
                    '        if config.cache.backend == "memory":',
                    "            bind(config.cache, cache_setup.provider(config.cache))",
                    "        else:",
                    "            binding = cache_redis_setup.provider("
                    "config.cache, config.redis, config.name)\n"
                    "            bind(config.cache, binding)"
                    if shared
                    else '            raise ValueError("Run papilio add redis first.")',
                ]
            )
        else:
            binding = _adapter_binding(name, sections, name in result_workers)
            lines.extend(binding)
    return "\n".join(lines)


def _api_source(selected: Sequence[str], names: Sequence[str], api: str) -> dict[str, str]:
    web_imports: list[str] = []
    title = "        title=options.title or settings.name,"
    if "auth" in selected:
        web_imports.append("from ..platform.api.auth import auth_store")
        title = "        auth_store=auth_store,\n" + title
    if "cache" in names:
        web_imports.append("from ..platform.cache import providers as cache_setup")
    if "ratelimit" in names:
        web_imports.append("from ..platform.api.ratelimit import setup_ratelimit")
    web_imports.sort()
    web_imports.append("from .config import Config, load_config")
    hooks = _web_hooks(names).replace("config.", "settings.")
    web = [line[4:] for line in hooks.splitlines() if line.strip() != "pass"]
    web.append("    return app")
    if api == "litestar":
        title = "        # Register controllers from this module."
        if "auth" in selected:
            title = (
                "        for controller in controllers:\n"
                "            if controller.auth_store is None:\n"
                "                controller.auth_store = auth_store"
            )
        web = ["    # Configure the selected HTTP middleware."]
        if "cache" in names:
            web.extend(
                [
                    "    from litestar.middleware import DefineMiddleware",
                    "",
                    "    middleware.append(",
                    "        DefineMiddleware(",
                    "            cache_setup.CacheMiddleware,",
                    "            container=container,",
                    "            enabled=settings.cache is not None,",
                    "        )",
                    "    )",
                ]
            )
        if "ratelimit" in names:
            web.append(
                "    setup_ratelimit(middleware, settings.ratelimit, container, "
                "options.title or settings.name)"
            )
    return {"web_imports": "\n".join(web_imports), "title": title, "web": "\n".join(web)}


def integration_sources(selected: Sequence[str], api: str = "fastapi") -> dict[str, dict[str, str]]:
    names = sorted(task_recipes.integration_name(key) for key in selected if key not in EXTENSIONS)
    workers = {name.partition("_")[0] for name in names} & {"tasks", "stream", "celery"}
    models, fields = _settings_source(names)
    imports = _provider_imports(selected, names)
    providers = _provider_source(selected, names, workers)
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
        "config.py": {"config_imports": models, "fields": fields},
        "container.py": {
            "provider_imports": imports,
            "bindings": providers,
            "section_import": "from .config import Config"
            + ("\nfrom .discovery import feature_modules" if workers - {"stream"} else ""),
        },
        "api.py": _api_source(selected, names, api),
        "cli.py": {
            "nullcontext": "from contextlib import AbstractAsyncContextManager, asynccontextmanager"
            + ("" if cache else ", nullcontext"),
            "cache_import": "\n".join(cli_imports),
            "checks": "\n".join(checks),
            "command": "    return cache_setup.bind(container, config.cache is not None)"
            if cache
            else "    return nullcontext()",
        },
    }
