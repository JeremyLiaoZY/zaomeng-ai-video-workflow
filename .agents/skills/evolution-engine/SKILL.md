---
name: evolution-engine
description: Use when repeated production failures or user feedback should become a reusable rule, template, review gate, test case, or workflow improvement.
---

# evolution-engine

Use this skill when the same failure appears repeatedly and should become a reusable rule, template, or test case.

## Purpose

Turn repeated production pain into system improvement without making the prompt brain bloated or chaotic.

This skill is the policy brain for the evolution loop. The execution shell lives in:

- `EVOLUTION.md`
- `evolution/signals.jsonl`
- `evolution/proposals.md`
- `evolution/resolutions.jsonl`
- `.codex/agents/evolution-runner.toml`
- `.codex/hooks/detect-feedback-signal.sh`
- `.codex/hooks/check-evolution.sh`

The structured governance layer additionally lives in:

- `evolution/candidates.jsonl`
- `evolution/decisions.jsonl`
- `evolution/evidence.jsonl`
- `evolution/versions.jsonl`
- `evolution/change_sets/`
- `agent_runtime/evolution_governance.py`
- `scripts/evolution_change_manager.py`

## Signals

Trigger this skill when the user repeatedly says things like:

- "还是没变"
- "又改我台词"
- "承接飘了"
- "人物不像真人"
- "产品漂了"
- "口型变形"
- "白柔没有出来"
- "场景图不对"
- "资产不是这样做的"

## Process

1. Identify the repeated failure.
2. Decide whether it belongs in instructions, knowledge, templates, skill docs, review gates, or tests.
3. Write a small rule, not a whole new doctrine.
4. Add one test case if the failure is important.
5. Record the change in a progress snapshot or docs.

Operational loop:

1. collect signal
2. reject or isolate imported conversation dumps, malformed records, oversized legacy prompts, and weak corrections
3. resolve already-satisfied or superseded signals without changing rules
4. route only medium/high-confidence reusable signals to the smallest current owner
5. digest the remaining signal into a proposal
6. ask user for approval
7. apply only approved parts
8. log the change and regression evidence

Before an approved change is applied:

1. compare at least two alternatives
2. attach authoritative sources or explicitly mark them not applicable
3. attach real internal samples or explicitly explain why none apply
4. pass structural, semantic and real-project test layers
5. create an exact change set with before/after hashes
6. preserve a rollback pointer and refuse rollback over later user edits

## Rules

- Do not add every observation into the main prompt.
- Put execution mechanics into skills.
- Put reusable creative knowledge into Knowledge.
- Put strict behavior rules into Instructions.
- Put project structure into docs/templates.
- Keep the Seedance formal output format stable.
- Do not silently evolve the system behind the user's back.
- Ignore one-off taste comments unless they repeat or have broad workflow impact.
- Prefer proposal-driven evolution over instant mutation.
- Keep source signals append-only. Use `resolutions.jsonl` to record `already_satisfied`, `superseded`, `rejected`, or `not_reusable` instead of deleting history.
- A low-confidence signal does not get a guessed owner; defer it for triage.
- Preview and status modes are read-only. Committing proposals still does not apply production rules.
- A candidate score only controls priority; it never grants approval.
- A test pass only records evidence; it never grants approval.
- An approval record does not modify files. Application is a separate exact-hash action.

## Output

- short diagnosis
- target file
- proposed rule
- applied change if editing is requested
- test suggestion
- queue status: active, ignored, resolved, deferred, pending
