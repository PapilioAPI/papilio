"""Only packaged integration rules can propose changes to project imports."""

from pathlib import Path
from tomllib import loads

import griffe
import libcst as cst
from libcst.helpers import get_full_name_for_node
from libcst.metadata import QualifiedNameProvider, QualifiedNameSource
from packaging.specifiers import SpecifierSet
from packaging.version import Version

from ..integrations._catalog import ROOT


def moves(versions: list[dict[str, str]], root: Path = ROOT) -> dict[str, str]:
    updates = {row["name"]: row for row in versions if row["current"] and row["selected"]}
    selected: dict[str, str] = {}
    manifests = root.rglob("migrations.toml")
    for path in sorted(manifests):
        text = path.read_text(encoding="utf-8")
        for rule in loads(text)["migration"]:
            row = updates.get(rule["package"])
            if not row:
                continue
            old, new = Version(row["current"]), Version(row["selected"])
            if old >= new or not SpecifierSet(rule["source"]).contains(old, prereleases=True):
                continue
            if new in SpecifierSet(rule["target"]):
                selected.update(rule["modules"])
    return selected


def available(
    before: griffe.Object | griffe.Alias,
    after: griffe.Object | griffe.Alias,
    rules: dict[str, str],
) -> dict[str, str]:
    """Accept a move only when the old module vanished and its exports survived."""
    verified: dict[str, str] = {}
    prefix = before.path + "."
    for source, target in rules.items():
        if not source.startswith(prefix) or not target.startswith(prefix):
            continue
        old_key = source.removeprefix(prefix)
        try:
            original = before[old_key]
            replacement = after[target.removeprefix(prefix)]
        except KeyError:
            continue
        try:
            after[old_key]
        except KeyError:
            exports = original.exports or {k for k, v in original.members.items() if v.is_public}
            if exports and all(k in replacement.members for k in exports):
                verified[source] = target
    return verified


def imported_root(visitor: cst.CSTVisitor | cst.CSTTransformer, node: cst.Attribute) -> bool:
    # Dotted names can resolve to a global import even if a parameter shadows its root.
    root = node.value
    while isinstance(root, cst.Attribute):
        root = root.value
    refs = visitor.get_metadata(QualifiedNameProvider, root, None)
    return bool(refs) and all(ref.source == QualifiedNameSource.IMPORT for ref in refs or ())


class Imports(cst.CSTTransformer):
    """Preserve aliases, whitespace and comments, including parenthesized imports."""

    METADATA_DEPENDENCIES = (QualifiedNameProvider,)

    def __init__(self, modules: dict[str, str]) -> None:
        self.modules = modules
        self.manual: set[str] = set()

    def leave_ImportFrom(
        self, original_node: cst.ImportFrom, updated_node: cst.ImportFrom
    ) -> cst.ImportFrom:
        if original_node.relative or original_node.module is None:
            return updated_node
        name = get_full_name_for_node(original_node.module)
        if not name or name not in self.modules:
            return updated_node
        if isinstance(original_node.names, cst.ImportStar):
            self.manual.add(name)
            return updated_node
        target = cst.parse_expression(self.modules[name])
        return updated_node.with_changes(module=target)

    def leave_ImportAlias(
        self, original_node: cst.ImportAlias, updated_node: cst.ImportAlias
    ) -> cst.ImportAlias:
        name = get_full_name_for_node(original_node.name)
        if not name or name not in self.modules:
            return updated_node
        target = cst.parse_expression(self.modules[name])
        return updated_node.with_changes(name=target)

    def leave_Attribute(
        self, original_node: cst.Attribute, updated_node: cst.Attribute
    ) -> cst.BaseExpression:
        name = get_full_name_for_node(original_node)
        if not name or name not in self.modules:
            return updated_node
        if not imported_root(self, original_node):
            return updated_node
        refs = self.get_metadata(QualifiedNameProvider, original_node, None)
        if not refs:
            return updated_node
        if all(ref.source == QualifiedNameSource.IMPORT and ref.name == name for ref in refs):
            return cst.parse_expression(self.modules[name])
        if any(ref.source == QualifiedNameSource.IMPORT for ref in refs):
            self.manual.add(name)
        return updated_node
