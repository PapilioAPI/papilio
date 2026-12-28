# Review and tooling

Use `papilio list` for current choices. Inspect the project's installed
distributions and extras separately from the generator environment.
Use text search for named occurrences, ast-grep for syntax and Graphify for
relationships if installed. Report stale graphs and verify against source.

Preview scaffolding with `--dry-run`. Review `papilio update --json` evidence
before proposing migrations. Never select new versions in a migration prompt.
Run the relevant checks from the project's own environment and compare with
the baseline. Record commands, failures, skipped checks and remaining risk.

Run `papilio doctor --json` for offline diagnostics. Use `papilio check --app
billing --layer services` for a selected app section, substituting the actual
names. Run the relevant tests separately. If a generated file is missing,
preview its recorded version with `papilio reset platform --file boot/config.py`
using the affected path. Ask before applying a restore or changing dependencies.
