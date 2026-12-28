# Agents and development tools

Instructions, skill installation and planning work offline. A client starts only
when you request a run or resume. Use the same Papilio CLI environment you used
to generate the project.

## Set up a project

```bash
papilio new shop --agent codex --agent claude
cd shop
papilio add app billing
papilio agent list
papilio add agents codex claude --skills --dry-run
papilio add agents codex claude --skills
papilio agent doctor codex
papilio agent skills
```

Repeated names and shared instruction files are deduplicated. Identical files
keep their modification time. A differing file, symlink or Codex override
blocks installation and lists conflicts. Merge your own instructions manually.
The command leaves global settings alone.

| Profile | Instruction file | Skill directory | Execution |
| --- | --- | --- | --- |
| codex | AGENTS.md | .agents/skills | Native CLI |
| claude | CLAUDE.md and .claude/rules | .claude/skills | Native CLI |
| gemini | GEMINI.md | .gemini/skills | Native CLI |
| copilot | .github/copilot-instructions.md | .github/skills | Native CLI |
| cursor | AGENTS.md | .cursor/skills | Prompt handoff |
| windsurf | AGENTS.md | .windsurf/skills | Prompt handoff |
| opencode | AGENTS.md | .opencode/skills | Prompt handoff |
| cline | AGENTS.md | .cline/skills | Prompt handoff |
| kiro | AGENTS.md | .kiro/skills | Prompt handoff |
| aider, generic | AGENTS.md | .agents/skills | Manual handoff |

Handoff means you can open the exported text in your editor or client. Select
the files manually if the client doesn't discover them. A binary on PATH
does not establish access to a model. Doctor reports the available executable,
version and instructions separately and leaves authentication unchecked.
Use the client's own sign-in and permission settings.

For new projects, repeated `--agent` options take precedence over a
comma-separated `PAPILIO_AGENTS` value. Use `--no-agents` to skip it entirely.
With no selection Papilio writes no guidance. An optional project setting
selects the first client for prompts and plans when you omit `--agent`.

```toml
[tool.papilio.agents]
enabled = ["codex", "claude"]
```

To supply your own handbook, set `PAPILIO_STANDARDS_DIR` to an absolute
directory. Inside it, provide `profiles/papilio/core.md`, `apps.md` and
`guides/{data,execution,review}.md`. The previous `layouts/modular.md`
placement file works when `apps.md` is absent. Use nonempty UTF-8 files.
The assembled entry must be smaller than 4096 bytes. No checkout is required
after installation. The bundled handbook includes scoped Claude rules.

## Prepare a request

```bash
papilio agent prompt app checkout
papilio agent prompt feature refunds --app billing --request "Allow a partial refund"
papilio agent prompt integrate storage:s3 --instance receipts
papilio agent prompt review --app billing
papilio agent prompt diagnose --app billing --file failure.md
papilio agent prompt verify --app billing --file -
papilio update --json > update.json
papilio agent prompt migrate --app billing --report update.json
```

Use `--file -` to read standard input. Prompt output is portable Markdown.
Use `--json` for structured output. Review, diagnose and verify accept no edits.
App and feature requests use the same scaffold selection as the generator.
Integrate uses a generator preview. Apply managed integration changes through
`papilio add`. The agent can work on the selected app or integration tests.
Migrate reads the chosen update report without resolving versions or passing
through the raw diff. Review the report and request for private information.

## Run and inspect one proposal

```bash
papilio agent plan feature refunds --app billing --agent codex --request "Allow a partial refund"
papilio agent run PLAN_ID
papilio agent status PLAN_ID
papilio agent diff PLAN_ID
papilio agent apply PLAN_ID
```

Replace PLAN_ID with the identifier printed by plan. The same ID follows the
work through every operation. Use `papilio agent cancel PLAN_ID` in another
terminal to stop an active child. Use `papilio agent resume PLAN_ID` only
when the exact native session and client version are available. Resume clears
the previous review. There is no automatic retry or fallback to another client.
Use `--jsonl` for start and finish records or `--json` for one final record.

Inspect the input list with `plan --json`. A run may send those files and
your request to the selected provider and incur charges. Use only a trusted
project, client, plugins and environment. The workspace separates edits from
the project. It is not an OS sandbox. The client can use inherited credentials,
its own tools and its configured network access. Use prompt export when the
client cannot enforce the permissions you need.

Papilio stores the brief, input fingerprints, progress and working copy in
`$XDG_CACHE_HOME/papilio/agents/PLAN_ID` (default `~/.cache/papilio/agents/PLAN_ID`).
Keep this directory private. You can remove a finished plan's directory once
you no longer need to review or resume it. The client manages its own history.
Each plan uses a fresh directory without the project's virtual environment,
Git history, live config or environment files. Prepare a new plan if inputs
change. The workspace accepts scoped UTF-8 text additions and edits. Deleted
files, links, hidden changes and out-of-scope writes require manual resolution.

Papilio checks the client's final event, scope and Python compilation.
A completed proposal still needs human review and the project's behavioral
tests. Inspect any test changes. Apply requires a diff of the exact proposal
and rechecks the original inputs. It does not install dependencies or commit.

The native runners use [Claude print mode](https://code.claude.com/docs/en/cli-reference),
[Gemini headless events](https://geminicli.com/docs/cli/headless/),
[Copilot CLI](https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference)
and Codex exec JSONL. The local verification used real Codex and Claude CLIs
against isolated test endpoints. Gemini and Copilot have protocol fixture tests.

## Development tools

```bash
papilio add tool graphify ast-grep --dry-run
papilio add tool graphify ast-grep
papilio tool graphify --help
papilio tool ast-grep --version
```

The installer uses pip in `.papilio/tools` and saves the corresponding
dependency groups only after installation succeeds. Tool commands run in
the current project directory with native arguments and exit status.
These tools are optional and independent of profiles and skills.
