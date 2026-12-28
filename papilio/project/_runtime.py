"""Reconstruct the runtime declared by the project without importing user code."""

from typing import Any

from ..install.managers import Manager
from ..integrations._render import Output, render
from ..integrations._select import Choice, combine
from ._new import project_files


def runtime(options: Any, choices: list[Choice]) -> Output:
    if options["library"]:
        raise ValueError("A library has no runtime templates.")
    package = options["package"]
    manager = Manager(options["manager"])
    slots = combine(choices, [])
    discovery = options.get("discovery", {})
    selected = render(package, slots, discovery)
    files = project_files(package, manager, library=False)
    files.update(selected.files)
    return Output(files, selected.defaults)
