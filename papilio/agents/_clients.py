"""Client-specific commands and native completion evidence."""

import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ._profiles import PROFILES

RUNNERS = {"codex", "claude", "gemini", "copilot"}


def executable(name: str) -> str:
    binary = PROFILES[name].binary
    if not binary:
        return ""
    found = shutil.which(binary)
    if not found or not Path(found).is_absolute():
        return ""
    return found


def version(binary: str) -> str:
    result = subprocess.run(
        [binary, "--version"],
        capture_output=True,
        stdin=subprocess.DEVNULL,
        text=True,
        timeout=10,
        errors="replace",
    )
    if result.returncode or not result.stdout.strip():
        raise ValueError(f"Could not identify {binary}.")
    return result.stdout.splitlines()[0][:120]


def validate_session(session: str) -> None:
    if not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", session):
        raise ValueError("An exact native session UUID is required to resume.")


def command(name: str, binary: str, scope: list[str], session: str) -> list[str]:
    """The prompt travels on stdin. Never pick a recent conversation by default."""
    if session:
        validate_session(session)
    if name == "codex":
        mode = "workspace-write" if scope else "read-only"
        args = [binary, "exec", "--sandbox", mode, "--skip-git-repo-check", "--json"]
        if session:
            args.extend(["resume", session])
        return [*args, "-"]
    if name == "claude":
        tools = "Read,Glob,Grep,Edit,Write" if scope else "Read,Glob,Grep"
        mode = "acceptEdits" if scope else "plan"
        args = [
            binary,
            "-p",
            "--output-format",
            "stream-json",
            "--verbose",
            "--permission-mode",
            mode,
            "--tools",
            tools,
            "--strict-mcp-config",
            "--setting-sources",
            "user",
        ]
        if session:
            args.extend(["--resume", session])
        return args
    if name == "gemini":
        mode = "auto_edit" if scope else "plan"
        args = [
            binary,
            "-p",
            "Follow the task on stdin.",
            "--output-format",
            "stream-json",
            "--approval-mode",
            mode,
        ]
        return [*args, "--resume", session] if session else args
    if name != "copilot":
        raise ValueError(f"No native runner for {name}.")
    args = [binary, "--output-format=json", "--no-ask-user"]
    args.extend(f"--allow-tool=write({folder}/**)" for folder in scope)
    if session:
        args.extend(["--session-id", session])
    return args


@dataclass
class Reply:
    session: str = ""
    message: str = ""
    complete: bool = False
    failed: bool = False

    def handler(self, client: str) -> Callable[[dict[str, Any]], None]:
        handlers = {
            "codex": self.codex,
            "claude": self.claude,
            "gemini": self.gemini,
            "copilot": self.copilot,
        }
        return handlers[client]

    def codex(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "thread.started":
            self.session = event["thread_id"]
        elif kind == "item.completed":
            item = event["item"]
            if item["type"] == "agent_message":
                self.message = item["text"]
        elif kind == "turn.failed":
            self.failed = True
        elif kind == "turn.completed":
            self.complete = True

    def claude(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            self.session = event["session_id"]
        if kind == "result":
            self.session = event["session_id"]
            self.failed = event.get("is_error", False) or event["subtype"] != "success"
            self.complete = True
            self.message = event.get("result", "")

    def gemini(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "init":
            self.session = event["session_id"]
        elif kind == "message" and event.get("role") == "assistant":
            self.message += event["content"]
        elif kind == "result":
            self.complete = True
            self.failed = event["status"] != "success"

    def copilot(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        data = event.get("data", {})
        if kind == "session.start":
            self.session = data.get("sessionId", "")
        elif kind == "assistant.message":
            self.message = data["content"]
        elif kind == "result":
            self.complete = True
            self.session = event.get("sessionId") or data.get("sessionId") or self.session
            fallback = data.get("exitCode")
            code = event.get("exitCode", fallback)
            self.failed = code != 0
