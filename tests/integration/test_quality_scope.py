import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from papilio.cli import main
from papilio.quality._checks import run_checks
from papilio.quality._paths import check_paths


def test_scopes_apply_the_apps_and_layer_intersection(project: Path) -> None:
    for app in ("billing", "inventory"):
        args = ["add", "app", app, "--with", "api/schemas,services", "--path", str(project)]
        result = CliRunner().invoke(main, args)
        assert result.exit_code == 0, result.output
    scope = check_paths(project, ["billing", "inventory", "billing"], ["api", "api"])
    base = Path("shop/apps")
    assert scope == [base / "billing/api", base / "inventory/api"]
    assert check_paths(project, [], []) == []
    assert check_paths(project, [], ["api"]) == scope
    assert check_paths(project, ["billing"], ["api/schemas", "providers"]) == [
        base / "billing/api/schemas",
        base / "billing/providers.py",
    ]


@pytest.mark.parametrize(
    "args", [["--app", "missing"], ["--layer", "missing"], ["--layer", "../other"]]
)
def test_unknown_scope_never_runs_whole_project(project: Path, args: list[str]) -> None:
    result = CliRunner().invoke(main, ["check", "--path", str(project), *args, "--fix"])
    assert result.exit_code == 1
    assert args[-1] in result.output


def test_refuse_linked_layer(project: Path, tmp_path: Path) -> None:
    app = project / "shop/apps/billing"
    app.mkdir()
    (app / "__init__.py").touch()
    (app / "services").symlink_to(tmp_path, target_is_directory=True)
    with pytest.raises(ValueError, match="symbolic link"):
        check_paths(project, ["billing"], ["services"])


def test_native_failures_are_kept_when_later_checks_pass(project: Path) -> None:
    script = project / "status.py"
    script.write_text(
        "import sys\nfrom pathlib import Path\nPath(sys.argv[1]).touch()\n"
        "sys.exit(int(sys.argv[1]))"
    )
    steps = [[sys.executable, "status.py", code] for code in ("3", "0")]
    assert run_checks(project, steps) == 3
    assert (project / "0").is_file()
