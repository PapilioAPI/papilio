"""Private per-plan state. The original project is writable only during apply."""

import asyncio
import json
import os
import re
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field
from hashlib import sha256
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any
from uuid import uuid4

from ._clients import RUNNERS, Reply, command, executable, version
from ._plan import Brief
from ._process import execute
from ._workspace import changes, review, snapshot


def location(identifier: str) -> Path:
    if not re.fullmatch("[0-9a-f]{32}", identifier):
        raise ValueError("Invalid plan identifier.")
    cache = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    if not cache.is_absolute():
        raise ValueError("Expected an absolute cache directory.")
    return cache / "papilio/agents" / identifier


@dataclass
class Run:
    id: str
    root: str
    client: str
    action: str
    scope: list[str]
    context: list[str]
    baseline: dict[str, str]
    fingerprint: str
    status: str = "planned"
    session: str = ""
    version: str = ""
    binary: str = ""
    reviewed: str = ""
    checks: list[str] = field(default_factory=list[str])
    files: list[str] = field(default_factory=list[str])

    @property
    def folder(self) -> Path:
        return location(self.id)

    def summary(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "client": self.client,
            "action": self.action,
            "status": self.status,
            "scope": self.scope,
            "files": self.files,
            "checks": self.checks,
            "session": self.session,
            "version": self.version,
            "binary": self.binary,
            "workspace": str(self.folder / "work"),
        }

    def save(self) -> None:
        with NamedTemporaryFile(dir=self.folder, mode="w", encoding="utf-8", delete=False) as out:
            data = asdict(self)
            json.dump(data, out)
        temporary = Path(out.name)
        temporary.replace(self.folder / "state.json")

    def current(self) -> None:
        root = Path(self.root)
        if root.is_symlink() or snapshot(root, self.context) != self.baseline:
            raise ValueError("Project inputs changed. Prepare a new plan.")

    def cancel(self) -> None:
        if self.status != "running":
            raise ValueError("Only a running agent can be cancelled.")
        (self.folder / "cancel").touch()
        self.status = "cancelling"

    def inspect(self, write: bool) -> str:
        if self.status != "needs-review":
            raise ValueError("This run has no completed proposal.")
        self.current()
        root = Path(self.root)
        edits = changes(self.folder / "work", self.baseline, self.scope)
        payload = json.dumps({str(k): v for k, v in edits.items()}, sort_keys=True)
        encoded = payload.encode()
        fingerprint = sha256(encoded).hexdigest()
        if write and (not edits or self.reviewed != fingerprint):
            raise ValueError("Review the current changes with papilio agent diff before applying.")
        diff = review(root, edits, self.baseline, write)
        self.reviewed = fingerprint
        if write:
            self.status = "applied"
        self.save()
        return diff


def create(root: Path, brief: Brief) -> Run:
    identifier = uuid4().hex
    baseline = snapshot(root, brief.context)
    content = brief.prompt.encode()
    fingerprint = sha256(content).hexdigest()
    project = str(root)
    run = Run(
        identifier,
        project,
        brief.client,
        brief.action,
        brief.scope,
        brief.context,
        baseline,
        fingerprint,
    )
    run.folder.mkdir(mode=0o700, parents=True)
    (run.folder / "brief.md").write_bytes(content)
    run.save()
    return run


@contextmanager
def opened(root: Path, identifier: str, operation: str) -> Generator[Run, None, None]:
    folder = location(identifier)
    lock = folder / "lock"
    exclusive = operation not in {"status", "cancel"}
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("Unknown agent plan.")
    if exclusive:
        try:
            lock.touch(exist_ok=False)
        except FileExistsError as exc:
            raise ValueError("Another operation is in progress.") from exc
    try:
        data = (folder / "state.json").read_bytes()
        record = json.loads(data)
        run = Run(**record)
        if run.root != str(root) or run.id != identifier:
            raise ValueError("This plan belongs to a different project.")
        yield run
    finally:
        if exclusive:
            lock.unlink(missing_ok=True)


def client_command(run: Run, resume: bool) -> list[str]:
    if run.client not in RUNNERS:
        raise ValueError("This profile is for handoff. Export with papilio agent prompt.")
    if resume:
        if run.status not in {"cancelled", "failed", "needs-review"} or not run.session:
            raise ValueError("No matching resumable session. Use papilio agent prompt.")
    elif run.status != "planned":
        raise ValueError("Plan already started. Use resume with its exact ID.")
    binary = executable(run.client)
    if not binary:
        raise ValueError(f"{run.client} is unavailable. Use papilio agent prompt.")
    installed = version(binary)
    if resume and (binary != run.binary or installed != run.version):
        raise ValueError("Client or version changed since the previous run.")
    args = command(run.client, binary, run.scope, run.session)
    run.version, run.binary = installed, binary
    return args


def workspace(run: Run, resume: bool) -> tuple[Path, str]:
    content = (run.folder / "brief.md").read_bytes()
    if sha256(content).hexdigest() != run.fingerprint:
        raise ValueError("Task changed after planning.")
    work = run.folder / "work"
    if resume:
        run.current()
        changes(work, run.baseline, run.scope)
    else:
        if work.is_symlink():
            raise ValueError("Refusing a linked workspace.")
        work.mkdir(exist_ok=True)
        entries = work.iterdir()
        if any(entries):
            raise ValueError("Workspace already contains changes. Prepare a new plan.")
        root = Path(run.root)
        if snapshot(root, run.context, work) != run.baseline:
            raise ValueError("Project inputs changed. Prepare a new plan.")
    return work, content.decode()


def start(run: Run, resume: bool, notify: Callable[[Run], None] | None) -> str:
    args = client_command(run, resume)
    work, prompt = workspace(run, resume)
    (run.folder / "cancel").unlink(missing_ok=True)
    run.status = "running"
    run.reviewed = ""
    run.checks = []
    run.files = []
    run.save()
    reply = Reply()
    if resume:
        prompt = "Continue this exact task, preserving existing progress.\n" + prompt
    try:
        if notify:
            notify(run)
        process = execute(args, work, run.client, prompt, reply)
        code = asyncio.run(process)
        if resume and reply.session != run.session:
            raise ValueError("The client resumed a different session.")
        if code or reply.failed or not reply.complete:
            raise ValueError(
                f"No successful final client event (exit {code}). Check client access."
            )
        edits = changes(work, run.baseline, run.scope)
        paths = map(str, edits)
        run.files = sorted(paths)
        run.checks = ["Scope checked"]
        if any(path.suffix in {".py", ".pyi"} for path in edits):
            run.checks.append("Changed Python files compiled")
        run.status = "needs-review"
        return reply.message
    except (InterruptedError, KeyboardInterrupt) as exc:
        run.status = "cancelled"
        raise ValueError("Agent cancelled.") from exc
    except BaseException:
        run.status = "failed"
        raise
    finally:
        if not resume:
            run.session = reply.session
        run.save()
