from pathlib import Path
from tomllib import loads

import pytest
from packaging.requirements import Requirement
from typer.testing import CliRunner

from papilio._internal._files import apply
from papilio.cli import main
from papilio.integrations._catalog import catalog
from papilio.integrations._project import plan
from papilio.integrations._select import select
from papilio.project._reset import plan_reset
from papilio.quality._doctor import doctor


@pytest.mark.parametrize("key", sorted(catalog()))
def test_every_recipe_generates_compilable_files(project: Path, key: str) -> None:
    group = catalog()[key].group
    choices = [select(key, "custom" if group == "platform" else "")]
    if group in {"auth", "ratelimit"}:
        choices.append(select("api:fastapi"))
    if group == "outbox":
        choices.extend([select("db:sqlalchemy:postgres"), select("stream:nats")])
    files, previous = plan(project, choices, [])
    apply(project, files, originals=previous, dry_run=False)
    assert doctor(project) == []
    assert not plan_reset(project, []).files
    for path, text in files.items():
        if path.suffix == ".py":
            compile(text, str(path), "exec")
    if group == "stream":
        dependencies = loads((project / "pyproject.toml").read_text())["project"]["dependencies"]
        stream = next(Requirement(d) for d in dependencies if d.startswith("papilio-faststream"))
        assert {"cli", "dishka"} <= stream.extras
    if group in {"tasks", "stream"}:
        assert not any("apps" in path.parts for path in files)
        processes = files.get(Path("shop/boot/Procfile"), "")
        if key.endswith(":memory"):
            assert not processes
        elif group == "tasks":
            assert "tasks:" in processes and "scheduler:" in processes
        else:
            assert "stream:" in processes


@pytest.mark.parametrize("engine", ["fastapi", "litestar"])
@pytest.mark.parametrize("backend", ["memory", "redis"])
def test_api_extensions_are_opt_in(tmp_path: Path, engine: str, backend: str) -> None:
    cli = CliRunner()
    target = ["--path", str(tmp_path)]
    result = cli.invoke(
        main, ["new", "shop", "--api", engine, "--db", "sqlalchemy:postgres", *target]
    )
    assert result.exit_code == 0, result.output
    api = tmp_path / "shop/boot/api.py"
    assert "auth" not in api.read_text() and "limit(" not in api.read_text()
    assert cli.invoke(main, ["add", "auth", *target]).exit_code == 0
    assert cli.invoke(main, ["add", "ratelimit", backend, *target]).exit_code == 0
    assert cli.invoke(main, ["add", "cache", backend, *target]).exit_code == 0
    auth = tmp_path / "shop/platform/api/auth.py"
    assert "from papilio_http.auth import" in auth.read_text()
    assert "store" in api.read_text() and "bind_cache" in api.read_text()
    assert "quota:" in (tmp_path / "config.yml").read_text()
    project = loads((tmp_path / "pyproject.toml").read_text())["project"]
    assert project["requires-python"] == ">=3.13"
    reqs = [Requirement(value) for value in project["dependencies"]]
    assert len({req.name for req in reqs}) == len(reqs)
    assert "papilio-http" in {r.name for r in reqs}
    assert ("papilio-redis" in {r.name for r in reqs}) == (backend == "redis")
    extra = "rate-limit-redis" if backend == "redis" else "rate-limit"
    assert next(r for r in reqs if r.name == f"papilio-{engine}").extras == {"dishka", extra}


@pytest.mark.parametrize(
    "selection",
    [
        "api unknown",
        "auth",
        "ratelimit redis",
        "stream outbox",
        "tasks taskiq",
        "storage s3 --name default",
        "db sqlalchemy",
    ],
)
def test_invalid_selection_makes_no_edits(project: Path, selection: str) -> None:
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    result = CliRunner().invoke(main, ["add", *selection.split(), "--path", str(project)])
    assert result.exit_code != 0 and result.stderr
    assert before == {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}


def test_preflight_protects_manual_boot_changes(project: Path) -> None:
    boot = project / "shop/boot/container.py"
    boot.write_text("# customized\n" + boot.read_text())
    failed = CliRunner().invoke(main, ["add", "redis", "--path", str(project)])
    assert failed.exit_code == 1 and "container.py" in failed.stderr
    assert not (project / "shop/platform/redis").exists()
    assert (project / "config.yml").read_text() == "{}\n"
