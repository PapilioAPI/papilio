from collections.abc import Sequence


def api_source(selected: Sequence[str], names: Sequence[str], api: str) -> dict[str, str]:
    web_imports: list[str] = []
    if "auth" in selected:
        web_imports.append("from ..platform.api.auth import auth_store")
    if "cache" in names:
        web_imports.append("from ..platform.cache import providers as cache_setup")
    if "ratelimit" in names:
        web_imports.append("from ..platform.api.ratelimit import setup_ratelimit")
    web_imports.sort()
    web_imports.append("from .config import Config, load_config")
    render = _litestar if api == "litestar" else _fastapi
    title, web = render(names, auth="auth" in selected)
    return {"web_imports": "\n".join(web_imports), "title": title, "web": web}


def _litestar(names: Sequence[str], *, auth: bool) -> tuple[str, str]:
    title = "        # Register controllers from this module."
    if auth:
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
    return title, "\n".join(web)


def _fastapi(names: Sequence[str], *, auth: bool) -> tuple[str, str]:
    title = "        title=options.title or settings.name,"
    if auth:
        title = "        auth_store=auth_store,\n" + title
    web: list[str] = []
    if "cache" in names:
        web.extend(
            [
                "    app.add_middleware(",
                "        cache_setup.CacheMiddleware, container=container, "
                "enabled=settings.cache is not None",
                "    )",
            ]
        )
    if "ratelimit" in names:
        web.append("    setup_ratelimit(app, settings.ratelimit, container)")
    web.append("    return app")
    return title, "\n".join(web)
