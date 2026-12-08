# Out-of-Scope Knowledge Base (`.out-of-scope/`)

Stores persistent records of **rejected enhancement requests** (one file per concept: `.out-of-scope/<kebab-concept>.md`) for institutional memory and deduplication during triage.

## Template

```markdown
# {Concept Name}

{One-sentence statement of what this project does not support.}

## Why this is out of scope

{Durable architectural, scope, or strategic reasoning — never temporary excuses like "too busy right now". Include a brief interface/type sketch if helpful.}

## Prior requests

- #42: "Original issue title"
- #87: "Follow-up duplicate request"
```

## Rules
- Check `.out-of-scope/*.md` by concept similarity at the start of every triage run.
- Write here ONLY when an **enhancement** is rejected as `wontfix` (never for bugs or already-implemented features).
