"""Render platform files and compose the project's startup modules."""

from collections import defaultdict
from dataclasses import dataclass, field
from functools import cache
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from .._internal._files import Files
from ._catalog import ROOT
from ._select import Choice


@dataclass
class Output:
    files: Files = field(default_factory=Files)
    defaults: dict[str, str] = field(default_factory=dict[str, str])


@cache
def templates() -> Environment:
    loader = FileSystemLoader(ROOT.parent)
    return Environment(
        loader=loader,
        undefined=StrictUndefined,
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
    )


def render(package: str, slots: dict[str, Choice], discovery: dict[str, str]) -> Output:
    groups: dict[str, list[Choice]] = defaultdict(list)
    for choice in slots.values():
        groups[choice.folder].append(choice)

    env = templates()
    output = Output()
    processes: list[str] = []
    distribution = package.replace("_", "-")
    context = dict(
        package=package,
        distribution=distribution,
        slots=slots,
        groups=groups,
        discovery=discovery,
    )
    boot = Path(package, "boot")
    platform = Path(package, "platform")
    for folder, entries in groups.items():
        choice = entries[0]
        recipe = choice.recipe
        base = platform / recipe.options.get("owner", folder)
        sources = (ROOT / recipe.folder).glob("*.jinja")
        for path in sorted(sources):
            source = path.relative_to(ROOT.parent).as_posix()
            template = env.get_template(source)
            content = template.render(
                **context,
                choice=choice,
                entries=entries,
                slot=folder,
                variant=recipe.variant,
                options=recipe.options,
            )
            if not content.strip():
                continue
            name = path.stem
            if name == "defaults.yml":
                output.defaults[folder] = content
            elif name == "processes":
                processes.append(content)
            elif name.startswith("boot."):
                module = name.removeprefix("boot.").removesuffix(".py")
                suffix = choice.suffix if folder == choice.slot else ""
                output.files[boot / f"{module}{suffix}.py"] = content
            else:
                output.files[base / "__init__.py"] = ""
                output.files[base / name] = content

    if processes:
        output.files[boot / "Procfile"] = "".join(processes)
    configs = [key for key in groups if platform / key / "config.py" in output.files]
    bindings = [key for key in groups if platform / key / "provider.py" in output.files]
    sections = {
        key: discovery.get(key, groups[key][0].recipe.options["section"] + groups[key][0].suffix)
        for key in bindings
        if groups[key][0].recipe.options.get("section")
    }
    for name in ("config", "container", "cli"):
        template = env.get_template(f"project/templates/boot/{name}.py.jinja")
        output.files[boot / f"{name}.py"] = template.render(
            **context, processes=processes, configs=configs, bindings=bindings, sections=sections
        )
    return output
