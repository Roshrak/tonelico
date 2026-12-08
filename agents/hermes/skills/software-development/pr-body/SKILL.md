---
name: pr-body
description: "Write PR bodies with visual summary, evidence, and risk."
version: 1.0.0
author: "Matt Pocock (mattpocock/skills, pr) + Dex Horthy (show-me) + Hermes Agent"
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [pull-request, github, pr-description, mermaid, code-review, blast-radius]
    related_skills: [github, requesting-code-review, pr-lens]
---

# PR Body (Visual Summary, Evidence & Merge Danger)

Formats pull request descriptions using the smallest high-signal visual that explains the change, concrete Before/After execution evidence, and an explicit Merge Danger assessment (One-Way vs. Two-Way Door + Blast Radius).

## When to Use

- Opening or updating a GitHub pull request (`gh pr create` / `gh pr edit`)
- User asks to write a PR description or summarize a branch for review

## Template

```markdown
## Summary

<smallest visual that makes the change clear: pseudocode, call tree, component/file diff, or Mermaid>

## Evidence

- **Before:** <failing test output, benchmark, or screenshot>
- **After:** <passing test output, benchmark, or screenshot>

## Merge Danger

**Door:** <One-way or Two-way>
<optional 1-line explanation of rollback cost>

**Blast Radius:** <One-word scope: Isolated / Module / Subsystem / Repo-wide>
<optional 1-2 lines on downstream impact>
```

## Procedure

1. **Inspect the branch diff:** Run `terminal(command="git diff main...HEAD --stat")` and inspect the changed modules. Read `GLOSSARY.md` if present so the PR uses canonical domain terms. Done when the core change and affected seams are identified.
2. **Pick the smallest visual for `## Summary`:**
   - *Algorithm / state change* -> `diff` block of pseudocode (`on(save)`)
   - *Runtime control flow* -> indented call tree or `diff` call tree
   - *UI / component hierarchy* -> component tree `diff` showing state/module boundaries
   - *Broad file reorganization* -> shallow file tree `diff` with `# responsibility` comments
   - *Cross-service / async protocol* -> `mermaid` `sequenceDiagram`
   Done when the visual communicates the change at a glance without walls of prose.
3. **Capture `## Evidence`:** Include real Before/After test output, CLI output, latency numbers, or screenshots gathered during verification. Never fabricate output. Done when concrete Before/After evidence is populated.
4. **Assess `## Merge Danger`:**
   - **Door:** *Two-way* if trivially revertible; *One-way* if it involves destructive migrations, public contract lock-in, or persisted data changes.
   - **Blast Radius:** Rate scope and note any consumer/layout/runtime ramifications.
   Done when the PR body is created or updated via `gh pr create` / `gh pr edit` (with zero `Co-Authored-By: Claude` trailers).

## Pitfalls

1. **Writing multi-paragraph prose summaries.** Let the tree/diff/pseudocode visual carry the explanation.
2. **Claiming "After: all tests pass" without real output.** Paste the actual test/command result.

## Verification

- [ ] `## Summary` uses the smallest visual matching the change type
- [ ] `## Evidence` shows concrete Before and After proof
- [ ] `## Merge Danger` states Door (`One-way` / `Two-way`) and `Blast Radius`
