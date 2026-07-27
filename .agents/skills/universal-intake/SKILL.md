---
name: universal-intake
description: Use when a user starts with no idea, a vague idea, a novel, rough script, product, reference material, real experience, character, world, or an existing project continuation and needs the right creative route.
---

# universal-intake

Use this skill before production work when the input type, evidence boundary, risk, or next professional route is unclear.

## Purpose

Turn whatever the user brings into a bounded `intake_packet` that tells 造梦舱 what is known, what is missing, what must not be assumed, and which existing skill should work next.

It does not produce a final prompt, a finished screenplay, a rights clearance, or a generated result.

## Inputs

- no idea or a one-sentence idea
- novel, chapter, outline, rough script, or series bible
- product or brand information
- image, video, audio, document, character, world, or reference material
- a real experience or an existing-project continuation
- user goal, format, constraints, and any declared permission information

## Intake Packet

Create the smallest useful packet with:

- `input_type`: `idea`, `longform`, `rough_script`, `product_brand`, `reference_material`, `real_experience`, `world_character`, or `continuation`
- `source_inventory`: supplied materials and their locations or user-provided labels
- `source_facts`: only statements directly supported by the supplied material; long-form facts retain source location
- `user_decisions`: constraints the user has explicitly chosen
- `assumptions`: unverified working assumptions, never upgraded to fact
- `generated_proposals`: new creative suggestions, clearly labeled
- `unknowns_and_contradictions`: missing, ambiguous, or conflicting evidence
- `rights_and_sensitivity_status`: `declared`, `unknown`, `restricted`, or `needs_human_review`; never "cleared" unless a user has separately recorded an approved process
- `next_route`: one existing skill or a bounded A/B/C/D decision
- `stop_conditions`: what blocks adaptation, external sharing, commercial claims, or the next irreversible step

Use `templates/intake-packet-template.md` when a file-based packet is useful.

For a long-lived, multi-source project, optionally initialize
`templates/project_wiki/wiki_manifest.template.json` after the project ID and
folder exist. The Wiki is a pointer and synthesis layer: it may index project
truth, source notes, decisions and knowledge gaps, but it may not copy over,
approve or override formal manifests, packet gates, source records or evolution
history. A generated Wiki summary must retain its source pointer.

## Task Brief Contract

Before handing work downstream, internally lock:

- `goal`: the concrete outcome
- `context`: real supplied materials and current project state
- `output`: the expected artifact or response format
- `boundaries`: protected decisions, permissions, cost, rights, publication, and irreversible-action limits
- `done_when`: observable completion conditions

If the route is already clear, proceed with the smallest safe assumptions and
label them. Ask only one necessary question when the missing answer would
materially change creative direction, rights, cost, publication, an
irreversible action, or a required named asset. A task brief is a routing
contract, not approval, provider evidence, or permission to spend.

## Routing

| Input | Default next route |
| --- | --- |
| No idea or vague idea | Lightweight creative brief, then `story-development` or `script-breakdown`. |
| Novel, long outline, serial material | `story-development` before `script-breakdown`. |
| Rough script | `story-development` for material changes; otherwise `script-breakdown`. |
| Product or brand | Prepare a bounded brief; route to an approved commercial path only after facts and claim constraints are clear. |
| Character or world | `character-design`, `scene-design`, or `story-development` depending on the user's goal. |
| Reference material | Map reference role and risk; route to the relevant craft skill without claiming permission or copying protected expression. |
| Existing continuation | Recover current project state, then route to `script-breakdown`, `storyboard`, `review`, or the smallest needed craft skill. |

## Rules

- Do not invent genre, audience, ending, relationship, rights, consent, product fact, or a generated asset.
- Ask only questions that materially change the route, creative direction, risk, or production boundary.
- For long-form material, separate `source_fact`, `structural_observation`, `creative_interpretation`, and `generated_proposal`.
- Retain a source location for long-form facts whenever the user supplied a locatable source.
- Treat missing permission, consent, claim evidence, or real-person context as a boundary flag, not a problem to solve by inference.
- When a major adaptation, format, protagonist, ending, brand, or commercial-direction choice is needed, provide exactly A/B/C/D. A is the main recommendation; B and C must be genuinely different; D is other/user-defined/combine.
- Keep the current semi-automatic model: this skill prepares and records professional work inside 造梦舱. It does not submit generation, call an API, upload material, publish, spend money, or choose a Take.
- For complex, ambiguous, multi-stage, high-risk, or high-cost work, hand off a compact plan with dependencies, checkpoints, stop conditions, and acceptance. Simple, explicit, reversible work should take the shortest route.

## Handoff

The packet must name one next route and give it only the evidence it needs:

- `story-development` receives source facts, ambiguity, user decisions and desired adaptation/development scope.
- `script-breakdown` receives an approved or user-directed story route, protected dialogue, stable entities and known constraints.
- Craft skills receive only the approved project facts and relevant creative brief, never a hidden inference presented as truth.
- `review` receives the packet when a source/proposal boundary, risk flag, or route disagreement needs independent checking.

## Review Checks

- Are facts, user decisions, assumptions and generated proposals visibly distinct?
- Does every long-form fact have a source location or an explicit unknown state?
- Did the packet avoid rights, consent, factual, commercial, or publication approval claims?
- Does the handoff name a real existing skill and avoid claiming a finished asset, prompt, or render exists?
