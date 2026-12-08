# ADR Format

ADRs live in `docs/adr/` and use sequential four-digit numbering: `0001-slug.md`, `0002-slug.md`. Create `docs/adr/` lazily when the first ADR is needed.

## Template

```markdown
# {Short title of the decision}

{1-3 sentences: what is the context, what did we decide, and why.}
```

Optional sections (include ONLY when they add genuine signal):
- **Status:** `proposed | accepted | deprecated | superseded by ADR-NNNN`
- **Considered Options:** when rejected alternatives are non-obvious and would otherwise be re-suggested in six months
- **Consequences:** when non-obvious downstream trade-offs must be called out

## Three-Part Gate (All Three Required)

1. **Hard to reverse:** High cost to change later.
2. **Surprising without context:** Prevents a future engineer or agent from "fixing" a deliberate choice.
3. **Result of a real trade-off:** Genuine alternatives were weighed.
