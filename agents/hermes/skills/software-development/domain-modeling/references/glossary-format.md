# GLOSSARY.md Format

## Structure

```markdown
# {Context Name}

{One or two sentence description of what this context is and why it exists.}

## Language

**Order**:
A customer's confirmed request to purchase one or more line items.
_Avoid_: Purchase, transaction, basket

**Invoice**:
A request for payment issued to a customer after order fulfillment.
_Avoid_: Bill, receipt, payment request

**Customer**:
A person or organization that places orders.
_Avoid_: Client, buyer, account
```

## Rules

- **Be opinionated:** Pick one canonical term per concept and list synonyms to reject under `_Avoid_:`.
- **Keep definitions tight:** 1-2 sentences max. Define what the concept IS, not how the code implements it.
- **Domain-specific terms only:** Exclude generic programming concepts (mutex, timeout, retry, DTO).
- **Multi-context repos:** If `GLOSSARY-MAP.md` exists at the root, list each context link and the upstream/downstream relationships between contexts.
