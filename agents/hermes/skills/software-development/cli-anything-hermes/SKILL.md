---
name: cli-anything-hermes
description: "Use when building, refining, testing, or validating a CLI-Anything Python harness on NixOS using uv."
category: software-development
platforms: [linux]
metadata:
  hermes:
    tags: [cli-anything, harness, click, uv, nixos, python]
---

# CLI-Anything for Hermes Agent (NixOS / `uv`)

Use this skill when building, refining, testing, or validating a stateful `cli-anything-<software>` Click harness for a GUI application or source repository on NixOS.

## Methodology Source of Truth (Pinned Local Reference)

1. Read the vendored pinned methodology guide first:
   `/home/aesc/.hermes/skills/software-development/cli-anything-hermes/references/HARNESS.md`
   (pinned from `HKUDS/CLI-Anything` commit `34f519533bc175d2fe287ab8316b0dd99bb9cc43`).
2. If working inside an existing local checkout, check `~/CLI-Anything/cli-anything-plugin/HARNESS.md` or `../cli-anything-plugin/HARNESS.md` (POSIX paths only).
3. If you need upstream plugin templates/assets not already on disk, fetch the pinned commit archive instead of running an unpinned `git clone`:
   ```bash
   curl -fsSL https://github.com/HKUDS/CLI-Anything/archive/34f519533bc175d2fe287ab8316b0dd99bb9cc43.tar.gz -o cli-anything-pinned.tar.gz
   ```

## Inputs

Accept either:
- A local source path such as `./my-app` or `/path/to/software`
- A pinned repository reference / archive

## Hermes Tool Bindings

| Tool | Role in Harness Workflow |
|------|--------------------------|
| `terminal` | Run `uv venv`, `uv pip install -e .`, execute CLI tools, run pytest |
| `execute_code` | Generate and test Python modules in batch |
| `read_file` / `write_file` / `patch` | Author and refine harness files |

## Modes

### Build
Produce this structure:

```text
<software>/
└── agent-harness/
    ├── <SOFTWARE>.md
    ├── pyproject.toml   (or setup.py)
    └── cli_anything/
        └── <software>/
            ├── README.md
            ├── __init__.py
            ├── __main__.py
            ├── <software>_cli.py
            ├── core/
            ├── utils/
            └── tests/
```

Implement a stateful Click CLI with:
- One-shot subcommands
- REPL mode as the default when no subcommand is given
- `--json` machine-readable output
- Session state with undo/redo where the target software supports it

### Refine
Inventory current commands and tests first, do gap analysis against the target software, and add high-impact wrappers without breaking existing commands.

### Test & Validate
Keep both `test_core.py` (unit coverage) and `test_full_e2e.py` (workflow/backend coverage).
Verify the harness:
- Uses the `cli_anything.<software>` namespace package layout (`cli_anything/` has no top-level `__init__.py`)
- Exposes `cli-anything-<software>` through `[project.scripts]` / `console_scripts`
- Supports `--json` output and a REPL default path

## NixOS Packaging & Verification (`uv venv` — Never `pip install -e`)

NixOS uses PEP 668 externally-managed Python 3.13 without system `pip`. Always create an isolated `uv` virtual environment inside `agent-harness/`:

```bash
cd <software>/agent-harness
uv venv .venv
uv pip install --python .venv/bin/python -e .
uv pip install --python .venv/bin/python pytest
.venv/bin/cli-anything-<software> --help
.venv/bin/pytest -q
```

## Backend Rules

Prefer wrapping the real software executable, D-Bus service, or scripting interface in `utils/<software>_backend.py`. Use synthetic reimplementation only when explicitly requested or no viable native backend exists.

## Output Expectations

Report:
- Target software and source path
- Files added or changed
- Exact `uv venv` / `pytest` / CLI validation commands run
- Open risks or backend limitations
