from collections.abc import Sequence
from textwrap import indent

from ._templates import template
from .tasks._brokers import broker_for


def provider_imports(selected: Sequence[str], names: Sequence[str]) -> str:
    modules = [name for name in names if name != "ratelimit"]
    if "cache" in names and "redis" in names:
        modules.append("cache_redis")
    imports = ["from ..platform.api import providers as api_setup"]
    if "outbox" in selected:
        imports.append("from ..platform.stream.outbox import outbox, writer_provider")
    for name in modules:
        module = "redis" if name == "cache_redis" else "providers"
        folder = "cache" if module == "redis" else name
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


def provider_source(selected: Sequence[str], names: Sequence[str], workers: set[str]) -> str:
    result_workers = {
        broker.instance for key in selected if (broker := broker_for(key)) and broker.results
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
        if name == "ratelimit":
            lines.append("        bind(config.ratelimit)")
        elif name == "cache":
            fallback = '    raise ValueError("Run papilio add redis first.")'
            if shared:
                fallback = template("cache/bind_redis").substitute().rstrip()
            source = template("cache/bind").substitute(shared=fallback).rstrip()
            block = indent(source, "        ")
            lines.append(block)
        elif name in {"bot", "storage", "celery"}:
            path = "tasks/celery-bind" if name == "celery" else f"{name}/bind"
            source = template(path).substitute().rstrip()
            block = indent(source, "        ")
            lines.append(block)
        else:
            binding = _adapter_binding(name, sections, name in result_workers)
            lines.extend(binding)
    return "\n".join(lines)
