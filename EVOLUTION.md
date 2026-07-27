# Evolution Engine

This repository uses a user-approved evolution loop.

The goal is not to silently mutate the system. The goal is to learn from repeated production pain without bloating the prompt brain or drifting away from the user's intent.

## Core Rule

No automatic rule change without user approval.

The loop is:

1. capture a signal
2. convert it into a proposal
3. ask the user
4. apply only the approved part
5. record the change

## Inputs

Signals should come from real user correction, not from the producer agent congratulating or criticizing itself.

Typical signals:

- "还是没变"
- "又改我台词"
- "承接飘了"
- "人物不像真人"
- "产品漂了"
- "口型变形"
- "白柔没有出来"
- "场景图不对"
- "资产不是这样做的"

## Files

- `evolution/signals.jsonl`
  Queue of raw correction signals.
- `evolution/proposals.md`
  Human-readable proposals waiting for approval.
- `evolution/resolutions.jsonl`
  Append-only audit records for signals already satisfied, superseded, rejected, or judged non-reusable; source signals remain untouched.
- `evolution/candidates.jsonl`
  Structured candidates with score explanation, alternatives, sources, samples, test layers, target home and guardrails.
- `evolution/decisions.jsonl`
  Append-only human decisions. Approval is evidence, not an instruction to apply files automatically.
- `evolution/evidence.jsonl`
  Structural, semantic and real-project test evidence; passing tests never grant approval.
- `evolution/versions.jsonl`
  Applied and rolled-back version records with exact hashes and change-set linkage.
- `evolution/change_sets/`
  Approved candidate files, exact target hashes, backup evidence and rollback pointers.
- `.codex/agents/evolution-runner.toml`
  Independent proposal generator.
- `.codex/hooks/detect-feedback-signal.sh`
  Lightweight signal collector.
- `.codex/hooks/check-evolution.sh`
  Session-start reminder.

## Routing

Approved changes should go to the smallest correct home:

- prompt behavior -> `prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt`
- reusable domain knowledge -> `prompts/knowledge_v18.13/` 中对应的 K01—K14 当前主人文件
- workflow mechanics -> `.agents/skills/*`
- review policy -> `review` skill or review templates
- project structure -> `docs/`, `templates/`, `scripts/`
- regression prevention -> tests or progress snapshots

## Non-Negotiables

- Do not silently alter the main Seedance 2.0 format.
- Do not let film-specific taste leak into global rules.
- Do not add a whole doctrine for a one-off complaint.
- Do not create a new skill unless an existing one truly cannot absorb the pattern.
- Signal records store a redacted excerpt of at most 1000 characters plus a fingerprint; do not place entire conversations or secrets in the queue.
- Imported conversation dumps, oversized legacy prompts, malformed JSON and low-confidence signals stay visible as ignored/deferred audit counts; they do not become proposals.
- Proposal routing must resolve to a current owner file with medium or high confidence. Low-confidence observations wait for triage instead of being forced into an unrelated skill.
- `evolution_runner_mvp.py` defaults to preview. `--commit-proposals` only appends pending proposals and marks matched signals processed; it never applies rules and never drains or overwrites history.
- `evolution_change_manager.py` is the only governed file-application shell. It requires an approved candidate, all three test layers, repository-relative allowlisted targets and exact before/after hashes.
- Rollback refuses to overwrite a target that has changed since the approved version was applied.
