# Contributing to Papilio

Use Python 3.11–3.14 and install the development dependencies with
`python -m pip install --group dev -e .`. Run Ruff and Pyright before
committing changes.

Run `python -m pytest tests/unit` and `python -m pytest tests/integration`.
Build a wheel with `python -m build` and verify the installed CLI outside the
checkout. Generate a project there and run the project's own tests with Python
3.13 or 3.14.

## Refresh the application guides

Maintain shared rules in the standards repository. Update the reviewed
snapshot in `papilio/agents/handbook/` explicitly when those rules change.
Use only the public application material and retain its license.

- Take the core, layouts and task guides from `profiles/papilio/`.
  Point the core to the local handbook index.
- Review `common/`, `python-common/` and `python-web/guides/` for application
  guidance. Copy the last directory to `python-web/` and resolve links
  within the handbook. Keep the project's decision rule and layout.
- Keep the index, Claude path rules and file list in `papilio/agents/_profiles.py`
  aligned. Keep private workspace instructions and personal skills out of
  the distribution.

Run `python -m pytest tests/integration/test_agents.py`. With the installed
wheel and `PAPILIO_STANDARDS_DIR` unset, generate a project with
`--agent codex --agent claude` and repeat `papilio add agents codex claude
--dry-run` inside it. All selected files should be identical.

## Distribution

The repository is [PapilioAPI/papilio](https://github.com/PapilioAPI/papilio).
The distribution, Python package and command all use `papilio`.
Keep release automation separate from local verification. This checkout
does not publish to PyPI or create GitHub Releases on push.
