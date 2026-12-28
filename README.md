<div align="center">
  <picture>
    <source media="(prefers-reduced-motion: reduce)" srcset="assets/ecosystem.png">
    <img src="assets/ecosystem.gif" width="1080" alt="The colored butterflies of the Papilio ecosystem converge into the white Papilio butterfly.">
  </picture>
  <h1>Papilio</h1>
  <p>A Python framework that composes web apps, databases, workers, and the rest of the Papilio ecosystem.</p>
  <p><a href="README.fa.md">فارسی</a> · <a href="docs/README.md">Documentation</a> · <a href="CHANGELOG.md">Changelog</a></p>
</div>

## Run your first app

The starter uses Python 3.13 or 3.14, FastAPI and Dishka.
Add SQLAlchemy with SQLite using `papilio add db`. Use
`papilio-framework>=1.0.0` for the integration commands below.

```bash
python -m pip install papilio-framework
papilio new orders
cd orders
python -m pip install -e .
orders run api
```

Open [the API docs](http://127.0.0.1:8000/docs) and run
`papilio add app billing` to create your first app. The starter discovers
routers, providers and CLI commands. Select processes and configure the
server in `config.yml`. [Configure and run a generated app](docs/README.md#configure-and-run)

## How the project starts

Solid arrows point from a module to what it imports. The dotted arrow marks
startup discovery. Only the entry points assemble the application. The
Procfile names the factories to launch in separate processes.

```mermaid
flowchart TD
    entry["app.py"] --> boot["bootstrap/cli.py"]
    boot --> run["cli/run.py · Procfile"]
    boot --> discover["bootstrap/discovery.py"]
    factories["bootstrap/api.py · stream.py · tasks.py"] --> discover
    factories --> config["bootstrap/config.py"]
    boot --> config
    config --> settings["platform/*/config.py"]
    factories --> di["bootstrap/container.py"]
    boot --> di
    di --> discover
    di --> providers["platform/*/providers.py"]
    discover -.-> apps["apps"]
    providers --> settings
    apps --> libs["Papilio packages"]
    providers --> libs
```

`bootstrap/config.py` combines the selected settings. `discovery.py` finds modules and `container.py` collects providers. Each factory owns the lifetime of its container. A provider in
an app binds its implementation to the interface the caller requests.
For example, the access app can supply the verifier used by a storage
controller without the platform importing either app.

Register an app's own settings in its `providers.py` with `SettingsProvider`.
Adding a controller or service requires no edits to bootstrap or platform.
HTTP limits live in `platform/api/ratelimit.py`. With Outbox enabled,
`create_app` and `create_relay` in `bootstrap/stream.py` start separate processes.

## Where a feature lives

These examples follow a billing feature. The starter creates empty sections.
Add implementation files as the feature grows.

```mermaid
flowchart LR
    subgraph Modular
        direction TB
        M["apps/billing/api"] --> C["billing/contracts"]
        S["billing/services"] --> C
        I["billing/postgres"] --> D["billing/domain"]
        C --> D
        P["billing/providers.py"] --> S
        P --> I
    end
    subgraph Layered
        direction TB
        A["apps/api/billing.py"] --> B["contracts/billing.py"]
        L["services/billing.py"] --> B
        F["providers/billing.py"] --> L
        F --> G["postgres/billing.py"]
        G --> H["domain/billing.py"]
        B --> H
    end
    subgraph MVC
        direction TB
        X["apps/controllers/billing.py"] --> Y["contracts/billing.py"]
        X --> V["views/billing.py"]
        T["providers/billing.py"] --> U["services/billing.py"]
        U --> Y
        Y --> Z["models/billing.py"]
    end
```

In the modular layout, group related files under one app. The layered layout
groups files by responsibility. MVC separates rendering from the controller.
At runtime a controller calls a service through its contract. Dishka resolves
that contract using the provider, so the controller never constructs the
repository. A CLI command or worker can reuse the same contract.

## Build your way

| Layout | Where you work |
| --- | --- |
| `modular` | Each app owns a coherent area under `apps/<app>/`, with feature files inside domain, services, API and other sections. |
| `layered` | Features live in shared layers such as `apps/api/` and `apps/services/`. |
| `mvc` | Controllers, models and views have separate homes under `apps/`. |

Each layout keeps adapters in `platform/` and process startup in `bootstrap/`. Its `cli/Procfile` declares processes. Unit, integration and runtime
tests have their own directories. [Project layouts](docs/README.md#select-a-layout-and-add-capabilities)

```bash
papilio add app billing
papilio list integration
papilio list stream
papilio add api search
papilio add integration aiohttp grpc aiogram --dry-run
papilio add cache redis
papilio check --app billing
```

Use `papilio list stream`, `papilio list bot` and `papilio list es` to see the
short names accepted by `add`. A `dependency` updates the package requirements.
For example, `papilio add api search` installs the HTTP search models.
A `recipe` also generates project files. Use `papilio list platform` for the
custom provider command.

Use `papilio list integration` to find adapters. The shared cache recipe
adds the Redis client and configuration in the same step. Reinstall with
`python -m pip install -e .` after dependency changes.
[Add packages and integrations](docs/README.md#select-a-layout-and-add-capabilities)

## Explore the ecosystem

| Area | Package | What it provides |
| --- | --- | --- |
| HTTP | [papilio-api](https://github.com/amupouya/papilio-api) | FastAPI and Litestar integrations, typed responses and errors, pagination and rate limits. |
| Persistence | [papilio-db](https://github.com/amupouya/papilio-db) | Async SQLAlchemy, Tortoise and Oxyde tooling, with native providers and migration paths. |
| Background work | [papilio-tasks](https://github.com/amupouya/papilio-tasks) | Workers, brokers and schedules with Taskiq, FastStream and Celery. [Redis results](docs/README.md#track-results-in-redis) for Taskiq and FastStream. |
| Shared state | [papilio-redis](https://github.com/amupouya/papilio-redis) | Redis and Valkey, typed stores, scripts and atomic algorithms. |
| Caching | [papilio-cache](https://github.com/amupouya/papilio-cache) | Memory, Redis and layered caches. |
| Text search | [papilio-search](https://github.com/amupouya/papilio-search) | Elasticsearch and Typesense for text queries, autocomplete, facets and indexing. |
| Vector retrieval | [papilio-vector](https://github.com/amupouya/papilio-vector) | Qdrant and Chroma collections, vector queries and ingestion. |
| Graphs | [papilio-graph](https://github.com/amupouya/papilio-graph) | Neo4j access and in-memory graph and tree algorithms. |
| Security | [papilio-security](https://github.com/amupouya/papilio-security) | Passwords, JWT, MFA, signatures and encryption. |
| Application utilities | [papilio-tools](https://github.com/amupouya/papilio-tools) | Typed settings, startup discovery, validation, mapping and thread or process work. |
| Data exchange | [papilio-tabular](https://github.com/amupouya/papilio-tabular) | Typed Excel, CSV, TSV and JSONL tools. |
| Localization | [papilio-locale](https://github.com/amupouya/papilio-locale) | Language helpers, formatting and calendars. |
| Command-line UI | [papilio-cli](https://github.com/amupouya/papilio-cli) | Shared Rich presentation for project-owned commands. |
| Release operations | [papilio-relay](https://github.com/amupouya/papilio-relay) | GitHub Actions notifications for releases and pull requests. |

## Project agent instructions

Papilio 0.3 bundles [project guides](docs/README.md#project-agent-instructions)
for Codex, Claude Code and other supported clients. Choose your clients when
creating a project. Generation works offline.

```bash
papilio new orders --agent codex --agent claude
```

Open `orders/` in a fresh session. Instructions are optional and tool
installation is separate.

## Development tools

Install Graphify for cross-module navigation or ast-grep for structural
search.

```bash
papilio add tool graphify ast-grep
papilio tool graphify --help
```

The tools install in a local project environment. Graphify can index
a specific app or layer with a code-only scan.
[Native tool commands](docs/README.md#install-optional-development-tools)

## Maintain a project

[Run tests](docs/README.md#verify-the-generated-app) · [Check a scope](docs/README.md#check-part-of-a-project) · [Recover platform files](docs/README.md#recover-starter-platform-files) · [Contributing](CONTRIBUTING.md) · [MIT License](LICENSE)

## Choose a backend and extend the project

Use `papilio new orders --api litestar` to select Litestar at creation time.
FastAPI is the default. In a project, preview changes with `--dry-run`.

```bash
papilio add platform sms
papilio add db postgres
papilio add security passwords
papilio add storage local
papilio add storage s3
papilio add stream nats
papilio add stream outbox
papilio add tasks nats-jetstream --results redis
papilio add bot
python -m pip install -e .
orders config validate
orders inspect providers
orders doctor
```

A custom platform owns its typed options and provider. The generator connects
both to the same container as the apps. Read the [configuration examples](docs/README.md#platform-recipes).
