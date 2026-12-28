"""Edit only the selected development groups, preserving user pins and comments."""

from collections.abc import MutableSequence
from enum import StrEnum
from typing import cast

import tomlkit
from packaging.requirements import Requirement
from packaging.utils import canonicalize_name
from tomlkit.items import Array, Table


class DevelopmentTool(StrEnum):
    GRAPHIFY = "graphify"
    AST_GREP = "ast-grep"


REQUIREMENTS = {
    DevelopmentTool.GRAPHIFY: "graphifyy>=0.9.118,<0.10",
    DevelopmentTool.AST_GREP: "ast-grep-cli>=0.51.3,<0.52",
}


def groups(manifest: str, tools: list[DevelopmentTool]) -> str:
    document = tomlkit.parse(manifest)
    if "dependency-groups" not in document:
        document["dependency-groups"] = tomlkit.table()
    table = document["dependency-groups"]
    if not isinstance(table, Table):
        raise ValueError("Expected a [dependency-groups] table.")
    for tool in tools:
        if tool not in table:
            table[tool] = tomlkit.array()
        dependencies = table[tool]
        if not isinstance(dependencies, Array):
            raise ValueError(f"Expected dependency-groups.{tool} to be an array.")
        requirement = REQUIREMENTS[tool]
        target = Requirement(requirement)
        package = canonicalize_name(target.name)
        entries = cast(MutableSequence[object], dependencies)
        for item in entries:
            if isinstance(item, str):
                existing = Requirement(item)
                if canonicalize_name(existing.name) == package:
                    break
        else:
            entries.append(requirement)
    return tomlkit.dumps(document)
