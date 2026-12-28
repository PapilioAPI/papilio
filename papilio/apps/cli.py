from pathlib import Path
from typing import Annotated

import typer

from .._internal._files import apply
from .._internal._terminal import report, show
from ..project._manifest import read_apps
from ._app import app_files
from ._feature import feature_files

Selection = Annotated[str | None, typer.Option("--with", help="Comma-separated app paths.")]
DryRun = Annotated[bool, typer.Option("--dry-run")]
Json = Annotated[bool, typer.Option("--json")]


def app(
    name: str,
    path: Path = Path("."),
    selected: Selection = None,
    template: str | None = None,
    dry_run: DryRun = False,
    json: Json = False,
) -> None:
    """Add an app with default, named or explicitly selected sections."""
    try:
        root = path.absolute()
        layout = read_apps(root, selected, template)
        files = app_files(root, name, layout)
        planned = apply(root, files, dry_run=dry_run)
        show(root, planned, dry_run=dry_run, json=json)
    except (ValueError, OSError) as exc:
        raise report(exc) from exc


def feature(
    name: str,
    app: Annotated[str, typer.Option("--app")],
    path: Path = Path("."),
    selected: Selection = None,
    template: str | None = None,
    dry_run: DryRun = False,
    json: Json = False,
) -> None:
    """Create the feature module inside each selected section of one app."""
    try:
        root = path.absolute()
        layout = read_apps(root, selected, template)
        files = feature_files(root, app, name, layout)
        planned = apply(root, files, dry_run=dry_run)
        show(root, planned, dry_run=dry_run, json=json)
    except (ValueError, OSError) as exc:
        raise report(exc) from exc
