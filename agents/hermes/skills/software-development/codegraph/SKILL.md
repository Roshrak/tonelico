---
name: codegraph
description: "Use when analyzing Python codebase architecture, generating PlantUML dependency diagrams, selecting affected tests, or building static handoff context."
category: software-development
platforms: [linux]
metadata:
  hermes:
    tags: [codegraph, ast, uml, static-analysis, ast-grep, ruff]
    related_skills: [ast-grep, codebase-inspection]
---

# Codegraph — Static Codebase Intelligence CLI

Fast, dependency-free Python AST codebase analyzer packaged under `/home/aesc/.local/share/codegraph/` (from pinned `rlaope/oh-my-hermes` commit `4418195dedb8a528ce7eee35d7e7191f281359c7`, MIT license) and installed at `/home/aesc/.local/bin/codegraph`.

## Core Commands

### 1. Codebase Summary
Quick statistics on Python files, symbols (classes/functions), internal/external import edges, and entrypoints:
```bash
codegraph summary --repo <path> [--json]
```

### 2. PlantUML Architecture & Dependency Diagram
Emit interface-level PlantUML diagrams representing package/module relations and import edges:
```bash
# Package-level diagram written to file
codegraph uml --repo <path> --output codebase.puml

# Focus on a subsystem
codegraph uml --repo <path> --focus lib --output lib.puml

# Module-level (finer granularity)
codegraph uml --repo <path> --level module --max-nodes 30
```
*Note*: `plantuml` and Graphviz `dot` are not installed on this NixOS host, so `codegraph uml` emits `.puml` PlantUML source directly (`!pragma layout smetana` included).

### 3. Affected Test Selection (Static Impact Analysis)
Traverse static Python imports to find test modules importing changed files directly or transitively:
```bash
codegraph tests --repo <path> --changed lib/engine.py [--json]
```

### 4. Prepared Handoff Context
Rank relevant Python files and symbols by task relevance without executing code:
```bash
codegraph handoff --repo <path> --task "Refactor connection handling" --changed src/db.py [--json]
```

### 5. Build Cached Artifact
Build and write `.omh/codegraph/codegraph.json` (creates `.omh/.gitignore` inside git repos):
```bash
codegraph build --repo <path> --write [--json]
```

## Multi-Language & Lint Companion (`ast-grep` + `ruff`)

`codegraph` parses **Python AST only**. For non-Python languages, structural pattern search/rewrites, or fast Python linting on this NixOS host, pair it with:

```bash
# Structural AST search across 25+ languages (invoke by full name `ast-grep`)
ast-grep run --pattern 'def $FN($$$)' --lang python <path>

# Fast Python lint check
ruff check <path>
```

## Evidence & Verification Boundary
- Static local analysis is **prepared context only**.
- It is NOT execution, review, CI, test pass, or merge evidence.
