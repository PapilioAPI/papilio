<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/PapilioAPI/papilio/main/assets/banner-dark.svg">
    <img src="https://raw.githubusercontent.com/PapilioAPI/papilio/main/assets/banner-light.svg" width="1120" alt="Papilio">
  </picture>
  <h1>Papilio</h1>
  <p dir="ltr">
    <a href="https://github.com/PapilioAPI/papilio/blob/main/CHANGELOG.md"><img alt="Repository version 0.0.1" src="https://img.shields.io/badge/version-0.0.1-2458B8"></a>
    <a href="https://pypi.org/project/papilio-eco/"><img alt="PyPI" src="https://img.shields.io/pypi/v/papilio-eco?color=2458B8"></a>
    <a href="https://t.me/papilio_framework"><img alt="Papilio Telegram channel" src="https://img.shields.io/badge/Telegram-Papilio-26A5E4?logo=telegram&amp;logoColor=white"></a>
    <a href="https://pypi.org/project/papilio-eco/"><img alt="Python 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&amp;logoColor=white"></a>
    <a href="https://github.com/PapilioAPI/papilio/blob/main/LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-7C3AED"></a>
  </p>
  <p>
    <a href="https://github.com/PapilioAPI/papilio/tree/main/docs">Documentation</a> ·
    <a href="https://github.com/PapilioAPI/papilio/releases">Releases</a> ·
    <a href="https://github.com/PapilioAPI/papilio/blob/main/CHANGELOG.md">Changelog</a> ·
    <a href="https://github.com/PapilioAPI/papilio/blob/main/CONTRIBUTING.md">Contributing</a> ·
    <a href="https://github.com/PapilioAPI/papilio/issues">Issues</a> ·
    <a href="https://github.com/PapilioAPI/papilio/blob/main/README.fa.md">فارسی</a>
  </p>
</div>

Build a Python project around independent apps. Put each feature in `apps/`, configure shared integrations in `platform/` and start the processes you choose from `boot/`.

## Quickstart

```bash
python -m pip install papilio-eco
papilio --version
papilio new orders --api fastapi
cd orders
papilio add app billing --with domain,contracts,services,postgres,api/schemas,cli
papilio add feature refunds --app billing --with api,services,postgres
papilio install --dry-run
papilio install
```

Activate the generated project's environment and run `orders run api`.
Open [the API docs](http://127.0.0.1:8000/docs).

`papilio new orders` starts with a CLI. Choose `--api litestar` for Litestar,
or `--library` for a library without a CLI or runtime. The generated project
can run independently of the generator.

## How the project starts

[View the startup diagram](https://github.com/PapilioAPI/papilio/blob/main/docs/architecture.md#startup). The Procfile includes only the selected processes.

Each process owns its resources. Platform providers connect integrations.
App providers bind services to contracts. The project keeps generator selections
in `pyproject.toml` and runtime settings in `config.yml` and the environment.

## Where a feature lives

Each app owns a directory under `orders/apps/`. Select its sections when
creating it. [See how the billing app connects services and adapters](https://github.com/PapilioAPI/papilio/blob/main/docs/architecture.md#app-boundaries).

## Choose integrations

Select only the parts your app uses. Use `--dry-run` to preview an addition.
A package declaration adds a dependency. A runtime integration can also generate
configuration, a provider and process entry points.

```bash
papilio list
papilio list tasks
papilio add platform sms --config
papilio add db sqlalchemy:postgres
papilio add storage local
papilio add storage s3 --name receipts
papilio add tasks taskiq --broker nats-jetstream --results redis
papilio add stream nats
papilio add stream outbox
papilio add bot --name support
papilio add package papilio-http --extra search
papilio install --dry-run
```

## Explore the ecosystem

Use `papilio list` to distinguish supported runtime choices from package extras.

<!-- family:start -->

| Area | Packages |
| --- | --- |
| HTTP and auth | [`papilio-http`](https://github.com/PapilioAPI/papilio-http) · [`papilio-fastapi`](https://github.com/PapilioAPI/papilio-fastapi) · [`papilio-litestar`](https://github.com/PapilioAPI/papilio-litestar) |
| Database | [`papilio-sql`](https://github.com/PapilioAPI/papilio-sql) · [`papilio-sqlalchemy`](https://github.com/PapilioAPI/papilio-sqlalchemy) · [`papilio-tortoise`](https://github.com/PapilioAPI/papilio-tortoise) · [`papilio-oxyde`](https://github.com/PapilioAPI/papilio-oxyde) |
| Tasks and events | [`papilio-taskiq`](https://github.com/PapilioAPI/papilio-taskiq) · [`papilio-celery`](https://github.com/PapilioAPI/papilio-celery) · [`papilio-faststream`](https://github.com/PapilioAPI/papilio-faststream) |
| State and caching | [`papilio-redis`](https://github.com/PapilioAPI/papilio-redis) · [`papilio-cache`](https://github.com/PapilioAPI/papilio-cache) |
| Search and graphs | [`papilio-es`](https://github.com/PapilioAPI/papilio-es) · [`papilio-ts`](https://github.com/PapilioAPI/papilio-ts) · [`papilio-qdrant`](https://github.com/PapilioAPI/papilio-qdrant) · [`papilio-chroma`](https://github.com/PapilioAPI/papilio-chroma) · [`papilio-neo4j`](https://github.com/PapilioAPI/papilio-neo4j) |
| File processing | [`papilio-files`](https://github.com/PapilioAPI/papilio-files) · [`papilio-storage`](https://github.com/PapilioAPI/papilio-storage) · [`papilio-docs`](https://github.com/PapilioAPI/papilio-docs) · [`papilio-pdf`](https://github.com/PapilioAPI/papilio-pdf) · [`papilio-image`](https://github.com/PapilioAPI/papilio-image) · [`papilio-av`](https://github.com/PapilioAPI/papilio-av) |
| Application tools | [`papilio-helpers`](https://github.com/PapilioAPI/papilio-helpers) · [`papilio-cli`](https://github.com/PapilioAPI/papilio-cli) · [`papilio-security`](https://github.com/PapilioAPI/papilio-security) · [`papilio-locale`](https://github.com/PapilioAPI/papilio-locale) · [`papilio-tabular`](https://github.com/PapilioAPI/papilio-tabular) |
| Computation | [`numpilio`](https://github.com/PapilioAPI/numpilio) · [`wingpilio`](https://github.com/PapilioAPI/wingpilio) |

<!-- family:end -->

[Papilio Flow](https://github.com/PapilioAPI/papilio-flow) runs the shared test and release workflows.

For object mapping, import `to` from [`papilio_helpers.mapper`](https://github.com/PapilioAPI/papilio-helpers/blob/main/docs/mapper.md).

For route permissions, use [`papilio_http.auth`](https://github.com/PapilioAPI/papilio-http/blob/main/docs/auth.md). Run `papilio add auth` to connect your own identity and authorization services.

For ZIP or TAR, import [`papilio_files.archive`](https://github.com/PapilioAPI/papilio-files/blob/main/docs/archive.md). Run `papilio add package papilio-files --extra archive` to add 7z and Zstandard.

## Maintain a project

Run `papilio doctor` to inspect the project offline. Install the optional
development group with `papilio install --group dev` and run `papilio check`.
Preview recovery with `papilio reset platform --file boot/config.py`.
See [Checks and recovery](https://github.com/PapilioAPI/papilio/blob/main/docs/maintenance.md) for scopes and backups.

Use `papilio update --diff` to review dependency changes. Use `papilio update --templates --diff` separately to inspect generated runtime changes.
See [Update](https://github.com/PapilioAPI/papilio/blob/main/docs/update.md) for verification and application.

## Agents and tools

Install project guidance, then preview a task without starting a client.

```bash
papilio add agents codex claude --skills
papilio agent doctor codex
papilio agent prompt review --app billing
papilio agent plan feature invoices --app billing --agent codex
papilio add tool graphify ast-grep --dry-run
```

See [Agents and tools](https://github.com/PapilioAPI/papilio/blob/main/docs/agents.md) for client support, running a plan,
reviewing its diff and applying scoped edits.

## License

This project is distributed under the [MIT License](https://github.com/PapilioAPI/papilio/blob/main/LICENSE).
