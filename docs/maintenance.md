# Check, diagnose and recover a project

Run these commands from the generated project or pass `--path DIRECTORY`.
Papilio reads the package name in `pyproject.toml`, so the directory name
can differ from the package name.

## Check code

```bash
papilio install --group dev
papilio check
papilio check --app billing --app inventory --layer services
papilio check --app billing --layer api/schemas --tool pyright
papilio check --app billing --layer providers --tool ruff --fix
```

The default runs Ruff lint, Ruff formatting checks and Pyright. By default
Papilio uses the project's `.venv` if present, then its own Python interpreter.
Pass `--python PATH` to choose another interpreter with the tools installed.

Repeat `--app` or `--layer` to select the intersection of those apps and
sections. A section can be a package, a nested directory or a module such
as `providers.py`. A missing selection stops the command before any edits.
Pyright can still follow imports. The command keeps the highest tool exit
status. Only `--fix` asks Ruff to apply safe fixes and format files.
Run the project's tests separately.

## Diagnose the project

```bash
papilio doctor
papilio doctor --json
```

Doctor reads the project manifest, checks expected runtime files, startup
definitions, template history and settings for the selected integrations.
It checks each named bot and storage location separately. For a library it
checks the package layout without requiring a runtime or YAML configuration.
The JSON response contains `ok` and `issues`. A failure exits with status 1.

The inspection reads local files without importing application modules,
connecting to services, or loading secrets from the environment. It cannot
verify credentials, environment overrides or a broker connection. An empty
bot token placeholder still needs a value before the bot can start.
Use [agent doctor](agents.md) to inspect client installations.

## Restore a runtime file

```bash
papilio reset platform --json
papilio reset platform --file boot/config.py
papilio reset platform --file boot/config.py --apply
```

Paths are relative to the Python package. Repeat `--file` for several paths.
Omitting it selects all managed runtime files, including the entry point,
boot files and built-in platform bindings. Inspect the preview before applying.

Restore uses the generation recorded in `.papilio/templates.json`. Keep that
file under version control. The CLI verifies its content hashes, checks file
ownership and rejects symbolic links. Only restore from a trusted checkout.
Application code, agent instructions, custom platforms and live YAML remain
outside the restore set.

Before writing, `--apply` saves originals in `.papilio/backups/platform-*/`.
The backup manifest lists replaced files and files recreated from absence.
Papilio rolls back an interrupted write on a handled error and retains the
backup for manual recovery. A process kill or power loss may require manual
recovery. Keep backups private.

Use [update](update.md) with `--templates` to compare with a newer generator.
If history is missing, review `papilio update --templates --adopt` before
recording an exact match.
