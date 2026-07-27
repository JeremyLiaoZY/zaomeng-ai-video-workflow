# Dynamic Knowledge

This directory contains knowledge that can change with platform rules, account
permissions, product facts, audience behavior, or real project evidence.

## Boundaries

- Stable execution methods belong in `.agents/skills/`.
- Volatile external facts cite `docs/knowledge_source_registry.json`.
- Project or account observations remain scoped experiments until the user
  approves a reusable proposal.
- A score, simulation, or test result never grants approval.
- Approved knowledge changes use an exact change set, regression evidence,
  version record, and rollback pointer.

Current domain baseline:

- `short_video_commerce_knowledge.json`
