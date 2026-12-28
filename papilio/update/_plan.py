"""One review describes both the preview and the files eligible for apply."""

from dataclasses import dataclass, field
from difflib import unified_diff
from pathlib import Path
from typing import Any

from .._internal._files import Files, new_files, writing
from ..install._run import URL, execute
from ..install.managers import Command
from ..project._history import HISTORY
from ._environment import PYTHON, isolated


@dataclass
class Plan:
    root: Path
    inputs: Files
    files: Files = field(default_factory=Files)
    versions: list[dict[str, str]] = field(default_factory=list[dict[str, str]])
    blocked: list[str] = field(default_factory=list[str])
    unknown: list[str] = field(default_factory=list[str])
    checks: list[str] = field(default_factory=list[str])
    contracts: list[str] = field(default_factory=list[str])
    install: Command = ()

    def preview(self, diff: bool) -> dict[str, Any]:
        paths = sorted(str(path) for path in self.files)
        result: dict[str, Any] = dict(
            versions=self.versions,
            files=paths,
            blocked=self.blocked,
            unknown=self.unknown,
            checks=self.checks,
            contracts=self.contracts,
        )
        if diff:
            lines: list[str] = []
            for path, content in self.files.items():
                if path == HISTORY:
                    continue
                old = self.inputs.get(path, "").splitlines(True)
                new = content.splitlines(True)
                changes = unified_diff(old, new, f"a/{path}", f"b/{path}")
                lines.extend(changes)
            text = "".join(lines)
            result["diff"] = URL.sub("<url>", text)
        return result

    def apply(self) -> None:
        if self.blocked:
            raise ValueError("Resolve the reported conflicts before applying.")
        for path, expected in self.inputs.items():
            source = self.root / path
            if source.is_symlink() or source.read_bytes() != expected.encode():
                raise ValueError(f"{path} changed during review. Run update again.")
        planned = new_files(self.root, self.files, self.inputs)
        with writing(self.root, planned, self.inputs):
            if self.install:
                try:
                    env = isolated(self.root, self.root / PYTHON)
                    execute(self.install, self.root, lambda _: None, env=env)
                except (OSError, RuntimeError) as exc:
                    raise RuntimeError(
                        "Sync failed. Recheck the environment with papilio install after rollback."
                    ) from exc
