<div align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <img src="assets/banner-light.svg" width="1120" alt="Papilio">
  </picture>
  <h1>Papilio</h1>
</div>

[فارسی](README.fa.md) · [Guides](docs/README.md) · [Architecture](#how-the-project-starts) · [Changelog](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [MIT](LICENSE)

Build a Python project around independent apps. Put each feature in `apps/`, configure shared integrations in `platform/` and start the processes you choose from `boot/`.

## Run a project from this checkout

The distribution, Python package and command share the name `papilio`.
Use Python 3.11 or newer and an environment with access to the matching Papilio wheels.
Run these commands from the framework checkout.

```bash
python -m pip install -e .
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

Solid arrows follow dependencies. The dotted arrow marks startup discovery.
Only selected processes appear in the Procfile.

```mermaid
flowchart TD
    entry["app.py"] --> cli["boot/cli.py"]
    cli --> proc["boot/Procfile"]
    cli --> discovery["boot/discovery.py"]
    factories["boot/api.py · stream.py · tasks.py"] --> discovery
    factories --> config["boot/config.py"]
    factories --> container["boot/container.py"]
    container --> discovery
    container --> provider["platform/*/provider.py"]
    config --> settings["platform/*/config.py"]
    discovery -.-> apps["apps/*"]
    provider --> settings
    apps --> platform["platform/*"]
    apps --> libs["Papilio packages"]
    provider --> libs
```

Each process owns its resources. Platform providers connect integrations.
App providers bind services to contracts. The project keeps generator selections
in `pyproject.toml` and runtime settings in `config.yml` and the environment.

## Where a feature lives

Each app owns a directory under `orders/apps/`. Select its sections when
creating it. The diagram shows one way to implement a billing feature.

```mermaid
flowchart LR
    api["billing/api"] --> contracts["billing/contracts"]
    cli["billing/cli"] --> contracts
    services["billing/services"] --> contracts
    services --> domain["billing/domain"]
    db["billing/postgres"] --> domain
    contracts --> domain
    bindings["billing/providers.py"] --> services
    bindings --> db
```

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

| Area | Packages |
| --- | --- |
| HTTP and auth | [`papilio-http`](https://github.com/PapilioAPI/papilio-http), [`papilio-fastapi`](https://github.com/PapilioAPI/papilio-fastapi), [`papilio-litestar`](https://github.com/PapilioAPI/papilio-litestar) |
| Database | [`papilio-sql`](https://github.com/PapilioAPI/papilio-sql), [`papilio-sqlalchemy`](https://github.com/PapilioAPI/papilio-sqlalchemy), [`papilio-tortoise`](https://github.com/PapilioAPI/papilio-tortoise), [`papilio-oxyde`](https://github.com/PapilioAPI/papilio-oxyde) |
| Tasks and messages | [`papilio-taskiq`](https://github.com/PapilioAPI/papilio-taskiq), [`papilio-celery`](https://github.com/PapilioAPI/papilio-celery), [`papilio-faststream`](https://github.com/PapilioAPI/papilio-faststream) |
| State and caching | [`papilio-redis`](https://github.com/PapilioAPI/papilio-redis), [`papilio-cache`](https://github.com/PapilioAPI/papilio-cache) |
| Search, vectors and graphs | [`papilio-es`](https://github.com/PapilioAPI/papilio-es), [`papilio-ts`](https://github.com/PapilioAPI/papilio-ts), [`papilio-qdrant`](https://github.com/PapilioAPI/papilio-qdrant), [`papilio-chroma`](https://github.com/PapilioAPI/papilio-chroma), [`papilio-neo4j`](https://github.com/PapilioAPI/papilio-neo4j) |
| Files and storage | [`papilio-files`](https://github.com/PapilioAPI/papilio-files), [`papilio-storage`](https://github.com/PapilioAPI/papilio-storage), [`papilio-docs`](https://github.com/PapilioAPI/papilio-docs), [`papilio-pdf`](https://github.com/PapilioAPI/papilio-pdf), [`papilio-image`](https://github.com/PapilioAPI/papilio-image), [`papilio-av`](https://github.com/PapilioAPI/papilio-av) |
| Application utilities | [`papilio-helpers`](https://github.com/PapilioAPI/papilio-helpers), [`papilio-cli`](https://github.com/PapilioAPI/papilio-cli), [`papilio-security`](https://github.com/PapilioAPI/papilio-security), [`papilio-locale`](https://github.com/PapilioAPI/papilio-locale), [`papilio-tabular`](https://github.com/PapilioAPI/papilio-tabular) |
| Computation and queries | [`numpilio`](https://github.com/PapilioAPI/numpilio), [`wings`](https://github.com/PapilioAPI/wingpilio) |

For object mapping, import `to` from [`papilio_helpers.mapper`](https://github.com/PapilioAPI/papilio-helpers/blob/main/docs/mapper.md).

For route permissions, use [`papilio_http.auth`](https://github.com/PapilioAPI/papilio-http/blob/main/docs/auth.md). Run `papilio add auth` to connect your own identity and authorization services.

For ZIP or TAR, import [`papilio_files.archive`](https://github.com/PapilioAPI/papilio-files/blob/main/docs/archive.md). Run `papilio add package papilio-files --extra archive` to add 7z and Zstandard.

## Maintain a project

Run `papilio doctor` to inspect the project offline. Install the optional
development group with `papilio install --group dev` and run `papilio check`.
Preview recovery with `papilio reset platform --file boot/config.py`.
See [Checks and recovery](docs/maintenance.md) for scopes and backups.

Use `papilio update --diff` to review dependency changes. Use `papilio update
--templates --diff` separately to inspect generated runtime changes.
See [Update](docs/update.md) for verification and application.

## Agents and tools

Install project guidance, then preview a task without starting a client.

```bash
papilio add agents codex claude --skills
papilio agent doctor codex
papilio agent prompt review --app billing
papilio agent plan feature invoices --app billing --agent codex
papilio add tool graphify ast-grep --dry-run
```

See [Agents and tools](docs/agents.md) for client support, running a plan,
reviewing its diff and applying scoped edits.
