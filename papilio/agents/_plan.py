"""Resolve one task against the local project without importing user code."""

import json
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..apps._app import app_files, app_names
from ..apps._feature import feature_files
from ..project._manifest import AppLayout, app_layout, is_array
from ._profiles import PROFILES, selection
from ._skills import READ_ONLY, workflow


@dataclass(frozen=True)
class Brief:
    action: str
    client: str
    prompt: str
    scope: list[str]
    context: list[str]


def update_facts(report: Path) -> str:
    """Use only the review fields from update. The diff may include private source."""
    raw = report.read_bytes()
    data: dict[str, Any] | None = json.loads(raw)
    fields = ("versions", "files", "contracts", "blocked", "unknown", "checks")
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object from papilio update --json.")
    values = (data.get(key) for key in fields)
    if not all(isinstance(value, list) for value in values):
        raise ValueError("Expected a report from papilio update --json.")
    return json.dumps({key: data[key] for key in fields}, ensure_ascii=False)


def selected_client(config: dict[str, Any], client: str) -> str:
    if not client:
        settings: dict[str, Any] | None = config.get("agents", {})
        if not isinstance(settings, dict):
            raise ValueError("Expected a [tool.papilio.agents] table.")
        enabled = settings.get("enabled", [])
        if not is_array(enabled) or not all(isinstance(v, str) for v in enabled):
            raise ValueError("Expected tool.papilio.agents.enabled to be an array of names.")
        client = str(enabled[0]) if enabled else "generic"
    selection([client])
    return client


def task_app(action: str, app: str, target: str) -> str:
    if action == "app":
        if app and target and app != target:
            raise ValueError("Select one app name.")
        app = target or app
    if not app and action in {"app", "feature", "migrate"}:
        raise ValueError("Select an app with --app.")
    return app


@dataclass
class Scope:
    context: list[str]
    edits: list[str]


def boundaries(root: Path, layout: AppLayout, action: str, app: str, client: str) -> Scope:
    package = layout.directory.parent
    profile = PROFILES[client]
    context = ["pyproject.toml", profile.entry, "docs/engineering/papilio"]
    if client == "codex":
        context.append("AGENTS.override.md")
    if client == "claude":
        context.append(".claude/rules")
    context.append(f"{profile.skills}/papilio-{action}/SKILL.md")
    scope: list[str] = []
    if app:
        _, module = app_names(app)
        directory = layout.directory / module
        if action != "app" and not (root / directory / "__init__.py").is_file():
            raise ValueError(f"Unknown app: {app}")
        tests = [f"tests/{group}/{module}" for group in ("unit", "integration", "runtime")]
        context.extend([str(package / "__init__.py"), str(layout.directory / "__init__.py")])
        scope = [str(directory), f"tests/{module}", *tests]
        context.extend(scope)
    elif action in READ_ONLY:
        context.extend([str(package), "tests"])
    return Scope(context, [] if action in READ_ONLY else scope)


def evidence(
    root: Path,
    layout: AppLayout,
    action: str,
    target: str,
    app: str,
    report: Path | None,
    instance: str,
    scope: Scope,
) -> list[str]:
    facts: list[str] = []
    if report and action != "migrate":
        raise ValueError("--report is only used for migrate.")
    if instance and action != "integrate":
        raise ValueError("--instance is only used for integrate.")
    if action == "app":
        files = app_files(root, app, layout)
        paths = map(str, files)
        facts.append("App scaffold — " + ", ".join(paths))
    elif action == "feature":
        files = feature_files(root, app, target, layout)
        paths = map(str, files)
        facts.append("Feature scaffold — " + ", ".join(paths))
    elif action == "integrate":
        from ..integrations._project import plan
        from ..integrations._select import select

        choice = select(target, instance)
        changes, _ = plan(root, [choice], [])
        paths = map(str, changes)
        facts.append("Generator preview — " + ", ".join(paths))
        facts.append("Leave managed templates and dependency changes to papilio add.")
        package = layout.directory.parent
        scope.context.extend([str(package / "platform"), str(package / "boot")])
        if not app:
            scope.edits = [f"tests/integration/{choice.slot}"]
            scope.context.extend(scope.edits)
    elif action == "migrate":
        if not report:
            raise ValueError("Pass --report with the output of papilio update --json.")
        facts.append("Update evidence — " + update_facts(report))
    return facts


def prepare(
    root: Path,
    action: str,
    target: str,
    app: str,
    client: str,
    request: str,
    report: Path | None,
    instance: str = "",
) -> Brief:
    instructions = workflow(action)
    if root.is_symlink() or (root / "pyproject.toml").is_symlink():
        raise ValueError("Refusing a linked project or manifest.")
    with (root / "pyproject.toml").open("rb") as stream:
        manifest = tomllib.load(stream)
    layout = app_layout(root, manifest, None, None)
    config = manifest["tool"]["papilio"]
    client = selected_client(config, client)
    app = task_app(action, app, target)
    scope = boundaries(root, layout, action, app, client)
    facts = evidence(root, layout, action, target, app, report, instance, scope)
    slots: dict[str, Any] | None = config.get("integrations", {})
    if not isinstance(slots, dict):
        raise ValueError("Expected an integrations table.")
    integrations = ", ".join(slots) or "none"
    allowed = ", ".join(scope.edits) or "read only"
    body = [
        f"# {action} {target}".rstrip(),
        instructions.strip(),
        f"App — {app or 'project'}",
        f"Platforms — {integrations}",
        *facts,
        f"Allowed edits — {allowed}",
        "Use only the supplied workspace. Do not install dependencies, access secrets, "
        "publish, commit or edit unrelated files. Stop and report missing context.",
        "Report the checks performed, concrete evidence and any unresolved criteria.",
    ]
    if request:
        body.extend(["## Request", request])
    return Brief(action, client, "\n\n".join(body) + "\n", scope.edits, scope.context)
