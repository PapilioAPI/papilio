# Reviewing updates

Run from the generated project root or pass `--path`. Use a trusted project and package index.
Preview can download distributions, populate manager caches and install a candidate in a temporary
directory. It leaves project files and installed versions alone.

```sh
papilio update
papilio update papilio-taskiq --diff
papilio update --check --json
papilio update papilio-taskiq --verify
papilio update papilio-taskiq --apply
```

The manager comes from `[tool.papilio]`. The project needs its own `.venv`. The reader uses
`pyvenv.cfg` and installed metadata directly. uv, Poetry and PDM also require their lockfile.
pip needs wheels with SHA-256 digests in its installation report. Private index URLs are
redacted in the diff. Keep credentials outside the manifest.

The default selection covers active direct requirements in `project.dependencies`. A named
update resolves all requested packages together. Pins, editable sources and inactive markers
are reported. Change an exact pin explicitly. An ambiguous multi-version lock needs manual
review. There is no independent selection of extras or dependency groups yet.

## Compatibility and migration

The report distinguishes direct and transitive changes. A detected breaking reference or a
conflict blocks application. Static analysis can miss runtime behavior, dynamic imports,
generated code, native extensions and calls through instances. Review unknowns before applying.

Only rules shipped under the owning integration's `migrations.toml` can propose source edits.
The Helpers rule covers five documented module moves in the 0.1 series. It checks both versions,
the disappearance of the old module and the presence of its exports at the destination.
For example, the following import keeps its alias and comment after migration.

```diff
-from papilio_helpers.types.sorting import SortDirection as Direction  # ordering
+from papilio_helpers.types import SortDirection as Direction  # ordering
```

Use `--diff` to review edits. An ambiguous reference requires manual review. There is no agent
execution. `--check` returns 1 for pending changes. Errors and blocked changes also return 1.

## Verification and apply

`--verify` and an apply with pending changes run checks on copies of the baseline and candidate.
These commands execute project code. Use trusted projects and test credentials. Verification
does not sandbox network or service access. Test resources and untracked sources are copied.
The project virtual environment, live `config.yml`, environment files and symlinks are excluded.
The generated runtime uses `config.example.yml`. pip candidates use a temporary wheel overlay
on the project's interpreter. Lock-based candidates use the manager's temporary environment.

Checks cover syntax, discovered pytest tests and runtime startup. Ruff, Pyright and a wheel build
run when their tooling is installed locally. Missing checks are reported. Runtime comparisons
cover configuration field names, types and required fields, Typer commands and flags, and
FastAPI or Litestar OpenAPI paths, parameters, responses and schema fields. Older starters
without `create_cli()` need a template update before CLI comparison. The report lists contract
differences under `contracts`. Removed or changed entries and newly required entries block apply.
A template-only project without a local environment gets syntax checks only.

Each invocation resolves again. An apply rechecks recorded inputs before writing and rolls back
managed file changes on sync failure. Check the environment separately after an interrupted sync.

## Generated runtime

```sh
papilio update --templates --diff
papilio update --templates --apply
```

Keep `.papilio/templates.json` in version control. It records pristine runtime templates and
their inputs. The merge preserves independent edits and reports conflicting changes, moves and
deletions. It excludes application code, live settings and custom platform implementations.
A project without a baseline can use `--templates --adopt` to preview adoption and add
`--apply` only if all managed files match the current generator exactly.

## Updating a 0.0.1 project

Updating the CLI alone leaves generated Python files untouched. Review the
template diff and update the project's dependencies before starting a worker.
For SQLAlchemy use `papilio-sqlalchemy[dishka]>=0.0.2,<0.2`. For Litestar
use `papilio-litestar[dishka]>=0.0.2,<0.2`. For FastStream
keep the chosen broker extras and include `dishka` on `papilio-faststream`.
Run `papilio install` after changing the manifest. See
[session and cache configuration](architecture.md#sqlalchemy-sessions)
for the optional settings.
