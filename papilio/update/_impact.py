"""Match static package changes to qualified references in application source."""

from importlib.metadata import distributions
from pathlib import Path

import griffe
import libcst as cst
from libcst.helpers import get_full_name_for_node
from libcst.metadata import (
    MetadataWrapper,
    PositionProvider,
    QualifiedNameProvider,
    QualifiedNameSource,
)

from ._migrate import Imports, available, imported_root, moves
from ._plan import Plan
from ._verify import sources


def modules(site: Path, changed: set[str]) -> set[str]:
    from packaging.utils import canonicalize_name

    names: set[str] = set()
    for dist in distributions(path=[str(site)]):
        if canonicalize_name(dist.name) not in changed:
            continue
        for path in dist.files or ():
            top = path.parts[0].split(".")[0]
            if top.isidentifier() and path.suffix in {".py", ".pyi", ".so", ".pyd"}:
                names.add(top)
    return names


def load(name: str, site: Path) -> griffe.Object | griffe.Alias:
    return griffe.load(
        name,
        search_paths=[site],
        try_relative_path=False,
        allow_inspection=False,
        resolve_aliases=True,
        resolve_external=False,
    )


def changes(
    old: Path,
    new: Path,
    name: str,
    *,
    rules: dict[str, str] | None = None,
    verified: dict[str, str] | None = None,
) -> dict[str, str]:
    before = load(name, old)
    try:
        after = load(name, new)
    except ModuleNotFoundError:
        return {name: "module removed"}
    if rules and verified is not None:
        confirmed = available(before, after, rules)
        verified.update(confirmed)

    result: dict[str, str] = {}
    for change in griffe.find_breaking_changes(before, after):
        symbol = change.obj.path
        reason = change.kind.value
        if isinstance(change, griffe.ParameterAddedRequiredBreakage):
            reason += f" ({change.new_value.name})"
        result[symbol] = f"{result[symbol]}, {reason}" if symbol in result else reason
    for key, member in before.members.items():
        if isinstance(member, griffe.Alias) and member.target_path in result:
            result[f"{name}.{key}"] = result[member.target_path]
    return result


class References(cst.CSTVisitor):
    METADATA_DEPENDENCIES = (QualifiedNameProvider, PositionProvider)

    def __init__(self, path: Path, changes: dict[str, str], plan: Plan):
        self.path = path
        self.changes = changes
        self.plan = plan

    def visit_ImportFrom(self, node: cst.ImportFrom) -> None:
        if node.relative or not node.module or isinstance(node.names, cst.ImportStar):
            return
        module = get_full_name_for_node(node.module)
        for item in node.names:
            symbol = f"{module}.{get_full_name_for_node(item.name)}"
            reason = self.changes.get(symbol) or self.changes.get(module or "")
            if reason and "removed" in reason.lower():
                self.issue(node, symbol, reason)

    def visit_ImportStar(self, node: cst.ImportStar) -> None:
        self.plan.unknown.append(f"{self.path} uses a star import.")

    def visit_Call(self, node: cst.Call) -> None:
        if get_full_name_for_node(node.func) in {"__import__", "importlib.import_module"}:
            self.plan.unknown.append(f"{self.path} uses a dynamic import.")

    def visit_Name(self, node: cst.Name) -> None:
        self.reference(node)

    def visit_Attribute(self, node: cst.Attribute) -> None:
        self.reference(node)

    def reference(self, node: cst.CSTNode) -> None:
        for ref in self.get_metadata(QualifiedNameProvider, node, None) or ():
            if ref.source != QualifiedNameSource.IMPORT or ref.name not in self.changes:
                continue
            if isinstance(node, cst.Attribute) and not imported_root(self, node):
                continue
            self.issue(node, ref.name, self.changes[ref.name])

    def issue(self, node: cst.CSTNode, symbol: str, reason: str) -> None:
        position = self.get_metadata(PositionProvider, node, None)
        if position is None:
            return
        issue = f"{self.path}:{position.start.line} {symbol} — {reason}"
        if issue not in self.plan.blocked:
            self.plan.blocked.append(issue)


def compare(plan: Plan, old: Path, new: Path, changed: set[str]) -> None:
    rules = moves(plan.versions)
    verified: dict[str, str] = {}
    issues: dict[str, str] = {}
    affected = modules(old, changed)
    for name in sorted(affected):
        try:
            findings = changes(old, new, name, rules=rules, verified=verified)
            issues.update(findings)
        except (griffe.GriffeError, ImportError, SyntaxError, UnicodeError):
            plan.unknown.append(f"Cannot inspect {name} statically.")
    sources(plan)
    for path in sorted(plan.inputs):
        if path.suffix not in {".py", ".pyi"}:
            continue
        text = plan.inputs[path]
        if (
            not issues
            and not verified
            and not any(key in text for key in ("import *", "__import__", "import_module"))
        ):
            continue
        try:
            source = cst.parse_module(text)
            wrapper = MetadataWrapper(source, unsafe_skip_copy=True)
            if verified:
                edits = Imports(verified)
                updated = wrapper.visit(edits)
                for module in sorted(edits.manual):
                    plan.blocked.append(f"{path} requires manual migration of {module}.")
                if updated.code != source.code:
                    plan.files[path] = updated.code
                    wrapper = MetadataWrapper(updated, unsafe_skip_copy=True)
            references = References(path, issues, plan)
            wrapper.visit(references)
        except cst.ParserSyntaxError:
            plan.unknown.append(f"Cannot parse {path}.")
