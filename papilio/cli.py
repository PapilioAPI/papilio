"""Compose the command tree without importing any project runtime."""

from importlib.metadata import version
from typing import Annotated

import typer

from .agents.cli import agent, agents
from .apps.cli import app, feature
from .install.cli import install
from .integrations.cli import listing, register
from .project.cli import new, reset
from .quality.cli import check, doctor
from .tools.cli import add_tool, tool
from .update.cli import update

main = typer.Typer(no_args_is_help=True, help="Build and maintain a Papilio project.")
add = typer.Typer(no_args_is_help=True, help="Extend an existing project.")
main.command()(new)
main.command()(install)
main.command()(update)
main.command()(check)
main.command()(doctor)
main.command()(reset)
main.command("list")(listing)
main.add_typer(agent, name="agent")
main.command(
    context_settings={
        "allow_extra_args": True,
        "ignore_unknown_options": True,
        "allow_interspersed_args": False,
    }
)(tool)
add.command("tool")(add_tool)
add.command()(agents)
register(add)
add.command()(app)
add.command()(feature)
main.add_typer(add, name="add")


@main.callback(invoke_without_command=True)
def root(
    ctx: typer.Context,
    show_version: Annotated[bool, typer.Option("--version", "-V", is_eager=True)] = False,
) -> None:
    if show_version:
        installed = version("papilio-eco")
        typer.echo(installed)
        raise typer.Exit()
    if ctx.invoked_subcommand is None:
        help_text = ctx.get_help()
        typer.echo(help_text)
