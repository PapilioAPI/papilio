from pathlib import Path

import pytest

from papilio.update._impact import compare
from papilio.update._migrate import moves
from papilio.update._plan import Plan


@pytest.fixture
def helpers(tmp_path: Path) -> tuple[Path, Path, Plan]:
    old, new, root = tmp_path / "old", tmp_path / "new", tmp_path / "project"
    root.mkdir()
    for path in (old, new):
        package = path / "papilio_helpers"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text("raise RuntimeError('never import')\n")
        dist = path / "papilio_helpers-0.1.0.dist-info"
        dist.mkdir()
        (dist / "METADATA").write_text("Name: papilio-helpers\nVersion: 0.1.0\n")
        (dist / "RECORD").write_text("papilio_helpers/__init__.py,,\n")
    types = old / "papilio_helpers/types"
    types.mkdir()
    (types / "__init__.py").touch()
    (types / "sorting.py").write_text("SortDirection = str\n")
    (new / "papilio_helpers/types.py").write_text("SortDirection = str\n")
    plan = Plan(root, {})
    plan.versions.append(dict(name="papilio-helpers", current="0.1.0.dev0", selected="0.1.0"))
    return old, new, plan


@pytest.mark.parametrize("old,new", [("0.1.0", "0.1.0"), ("0.1.1", "0.1.0"), ("0.1.0", "0.2.0")])
def test_migration_only_matches_declared_upgrades(old: str, new: str) -> None:
    assert not moves([dict(name="papilio-helpers", current=old, selected=new)])
    assert not moves([dict(name="unrelated", current="0.1.0", selected="0.1.1")])


@pytest.mark.parametrize(
    "statement,expected",
    [
        (
            "from papilio_helpers.types.sorting import SortDirection as Direction  # comment",
            "from papilio_helpers.types import SortDirection as Direction  # comment",
        ),
        (
            "import papilio_helpers.types.sorting as kind\nkind.SortDirection",
            "import papilio_helpers.types as kind\nkind.SortDirection",
        ),
        (
            "import papilio_helpers.types.sorting\npapilio_helpers.types.sorting.SortDirection",
            "import papilio_helpers.types\npapilio_helpers.types.SortDirection",
        ),
    ],
)
def test_migration_is_repeatable_and_keeps_local_bindings(
    helpers: tuple[Path, Path, Plan],
    statement: str,
    expected: str,
) -> None:
    old, new, plan = helpers
    path = Path("example.py")
    tail = (
        "\nvalue = 'papilio_helpers.types.sorting'\n"
        "def local(papilio_helpers):\n"
        "    return papilio_helpers.types.sorting\n"
    )
    (plan.root / path).write_text(statement + tail)
    compare(plan, old, new, {"papilio-helpers"})
    assert not plan.blocked
    assert plan.files == {path: expected + tail}
    assert (plan.root / path).read_text() == statement + tail
    plan.apply()
    again = Plan(plan.root, {}, versions=plan.versions)
    compare(again, old, new, {"papilio-helpers"})
    assert not again.files and not again.blocked


def test_unverified_destination_is_never_rewritten(helpers: tuple[Path, Path, Plan]) -> None:
    old, new, plan = helpers
    (new / "papilio_helpers/types.py").write_text("Other = str\n")
    (plan.root / "use.py").write_text("from papilio_helpers.types.sorting import SortDirection\n")
    compare(plan, old, new, {"papilio-helpers"})
    assert not plan.files
    assert plan.blocked


def test_migration_does_not_guess_star_imports(helpers: tuple[Path, Path, Plan]) -> None:
    old, new, plan = helpers
    (plan.root / "use.py").write_text("from papilio_helpers.types.sorting import *\n")
    compare(plan, old, new, {"papilio-helpers"})
    assert not plan.files
    assert plan.blocked and plan.unknown
