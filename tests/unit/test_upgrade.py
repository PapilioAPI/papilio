import sys
import sysconfig
from pathlib import Path

import pytest
from packaging.requirements import Requirement

from papilio.install.managers import Manager
from papilio.update._environment import PYTHON, Environment, inspect
from papilio.update._impact import changes, compare
from papilio.update._plan import Plan
from papilio.update._templates import merge
from papilio.update._versions import lock_command, lock_versions, targets


@pytest.mark.parametrize("key", ["version", "version_info"])
def test_inspect_reads_metadata_without_running_python(tmp_path: Path, key: str) -> None:
    venv = tmp_path / ".venv"
    exe = tmp_path / PYTHON
    exe.parent.mkdir(parents=True)
    exe.write_text("not an interpreter")
    (venv / "pyvenv.cfg").write_text(f"{key} = 3.11.7\n")
    paths = dict(base=str(venv), platbase=str(venv), py_version_short="3.11")
    site = Path(sysconfig.get_path("purelib", "venv", vars=paths))
    dist = site / "example-1.dist-info"
    dist.mkdir(parents=True)
    (dist / "METADATA").write_text("Name: example\nVersion: 1\n")
    (dist / "direct_url.json").write_text('{"dir_info":{"editable":true}}')
    env = inspect(tmp_path)
    assert env.markers["python_version"] == "3.11"
    assert env.versions == {"example": "1"}
    assert env.local == {"example"}


def test_resolution_skips_pins_markers_and_local_sources(tmp_path: Path) -> None:
    env = Environment(
        tmp_path,
        tmp_path,
        {"python_version": "3.11"},
        {"pinned": "1", "demo": "2", "local": "1"},
        {"local"},
    )
    plan = Plan(tmp_path, {})
    requirements = [
        Requirement(r)
        for r in ("pinned==1", "demo>=1,<3", "local", "new; python_version >= '3.12'")
    ]
    assert list(targets(plan, requirements, env, [])) == ["demo"]
    assert {row["reason"] for row in plan.versions} == {
        "pinned",
        "inactive marker",
        "direct, editable or VCS source",
    }
    assert not plan.blocked
    assert not targets(plan, requirements, env, ["pinned"])
    assert plan.blocked


@pytest.mark.parametrize("manager", [Manager.uv, Manager.poetry, Manager.pdm])
def test_one_targeted_resolution(manager: Manager) -> None:
    command = lock_command(manager, ["one", "two"])
    assert command[-2].endswith("one") and command[-1].endswith("two")
    assert "--upgrade" not in command


def test_ambiguous_lock_is_reported() -> None:
    with pytest.raises(ValueError, match="multiple locked"):
        lock_versions('package = [{name="demo", version="1"}, {name="demo", version="2"}]')


def test_conflicting_edits_are_not_written() -> None:
    assert merge("base\n", "my change\n", "new\n") is None
    assert merge("a\nb\nc\n", "mine\nb\nc\n", "a\nb\nnew\n") == "mine\nb\nnew\n"


def test_failed_sync_restores_original_lock(tmp_path: Path) -> None:
    path = Path("uv.lock")
    (tmp_path / path).write_text("old")
    plan = Plan(
        tmp_path,
        {path: "old"},
        {path: "new"},
        install=(sys.executable, "-m", "missing_papilio_command"),
    )
    with pytest.raises(RuntimeError, match="Sync failed"):
        plan.apply()
    assert (tmp_path / path).read_text() == "old"
    (tmp_path / path).write_text("concurrent")
    with pytest.raises(ValueError, match="changed during review"):
        plan.apply()
    assert (tmp_path / path).read_text() == "concurrent"


def test_static_diff_tracks_an_aliased_reexport_and_local_shadow(tmp_path: Path) -> None:
    old, new, root = tmp_path / "old", tmp_path / "new", tmp_path / "app"
    root.mkdir()
    for path, args in ((old, ""), (new, "important")):
        (path / "sample").mkdir(parents=True)
        (path / "sample/__init__.py").write_text("from .api import hello as hello\n")
        (path / "sample/api.py").write_text(f"raise RuntimeError\ndef hello({args}): ...\n")
        dist = path / "sample-1.dist-info"
        dist.mkdir()
        (dist / "METADATA").write_text("Name: sample\nVersion: 1\n")
        (dist / "RECORD").write_text("sample/__init__.py,,\nsample/api.py,,\n")
    assert "sample.hello" in changes(old, new, "sample")
    (root / "use.py").write_text("from sample import hello as say\nsay()\ndef f(say):\n    say()\n")
    plan = Plan(root, {})
    compare(plan, old, new, {"sample"})
    assert len(plan.blocked) == 1
    assert "use.py:2 sample.hello" in plan.blocked[0]
