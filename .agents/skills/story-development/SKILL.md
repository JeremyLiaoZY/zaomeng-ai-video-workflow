---
name: story-development
description: Use when an idea, novel, long outline, rough script, or authorized adaptation needs story alternatives, development questions, beats, scenes, or revision options before formal script breakdown.
---

# story-development

Use this skill after `universal-intake` when story material needs development before it becomes a production-ready script packet.

## Purpose

Develop a story in visible stages while preserving the distinction between source material, user choices, assumptions, and new creative proposals.

This is a development workspace, not an authority to silently rewrite a novel, change an ending, or overwrite user dialogue.

## Inputs

- `intake_packet` when material entered through `universal-intake`
- idea, treatment, rough script, authorized source material, or project continuation
- user constraints, protected dialogue, target format, audience promise, and approved project facts

## Development Packet

Create a packet that includes:

- `development_stage`: premise, alternatives, selected direction, beat map, scene map, draft, or revision
- `source_facts`, `user_decisions`, `assumptions`, and `generated_proposals`
- audience promise and intended screen experience, marked as user-approved or proposed
- stable characters, world facts, timeline observations, and unresolved questions
- a `development_question_ledger` for high-impact story, character, and world questions: current evidence, audience-promise impact, proposed research/draft action, owner, decision deadline, and production-bible impact
- an arc/seriality declaration for each principal entity: `transformative_arc`, `episodic_reset`, `resisted_change`, `mixed`, or `unknown`
- A/B/C/D options for consequential narrative choices
- protected dialogue register and a change ledger for any requested rewrite
- a versioned `emotion_curve` when audience-state changes, emotional reversals,
  explosive beats, restraint, or aftermath materially control pacing
- production implications: characters, locations, props, sound, camera or continuity needs
- one next route: `script-breakdown`, `character-design`, `scene-design`, `storyboard`, or `review`

For a series, separate these authoring levels:

- `series_bible`: stable world, entity, rights, format and audience-promise facts
- `master_series_outline`: whole-series main arc, character arcs, clue ledger,
  episode map, recurring visual/sound motifs and final state
- `episode_outline`: one episode's goal, conflict, irreversible turn, reveal,
  emotional curve, production implications and ending hook
- `literary_script`: scene and dialogue writing created only after the episode
  outline is approved

Register their paths and revision inheritance in
`05_runtime/story_hierarchy.json`. A series total outline never substitutes
for a per-episode outline, and an episode outline never silently rewrites the
approved total outline.

Use `templates/development-packet-template.md` for file-based work.

## Workflow

1. Identify the current stage instead of dumping a full screenplay.
2. State the source facts and user decisions that constrain development.
3. Surface the few unresolved questions with the largest effect on story, format, or production.
4. Offer alternatives before locking a consequential direction.
5. Once the user approves or delegates a route, produce the smallest next development object: premise, beat map, scene map, or revision proposal.
6. Hand approved facts and protected constraints to `script-breakdown`; do not bypass its project-configuration-first protocol.

When an emotion curve is needed, use
`templates/story_engine/emotion_curve.template.json`. Each beat must separate:
the dramatic trigger; audience state before/after; each relevant character's
internal state; two to four observable behaviors; and the proposed camera,
performance, lighting, sound, edit and hold response. An emotion label does not
deterministically select a lens, color, camera move or music cue. Those craft
choices remain contextual proposals until the curve revision is approved.

For serialized work:

7. Approve or explicitly delegate the series direction before treating the
   master outline as project truth.
8. Draft episode outlines against a named master-outline revision.
9. If the master outline changes, mark affected episode inheritance as
   `stale_requires_review`; do not keep an old episode approved by implication.

## Rules

- Preserve user-provided dialogue verbatim unless the user explicitly asks to revise it. Proposed edits must be labeled, never silently substituted.
- Do not state theme, inner life, narrator reliability, character motivation, author intent, adaptation fidelity, or missing events as source facts unless the material explicitly supports them.
- For a novel or long draft, keep source locations, contradictions, timeline uncertainty, and missing sections visible.
- Do not force a three-act structure, a single protagonist, or linear chronology on material that does not call for it.
- The question ledger may rank unresolved questions by impact, but it cannot close them without source evidence or a user decision. Exploration may deliberately keep a question open.
- Review character continuity against the declared arc/seriality model. A reset, resistance to change, or mixed arc is not automatically a contradiction.
- Present exactly A/B/C/D for choices that materially change protagonist focus, ending, adaptation scope, format, major arc, or story world. Do not make the choice invisibly.
- A draft is a proposal until approved; it is not the new project truth merely because it was generated.
- Do not clear rights, consent, product claims, or publication scope. Route these boundaries to the user and `review`.
- Do not generate media, call providers, submit jobs, spend money, publish, auto-select Takes, or advance production on its own.
- Do not collapse a series outline, episode outline and literary script into one
  file merely because they discuss the same events.
- Do not use sentiment analysis, a generic emotion-to-shot dictionary, or one
  numerical intensity score as creative approval. The curve makes decisions
  inspectable; it does not replace director judgment or user approval.

## Handoff

- `script-breakdown`: approved direction, protected dialogue, source/proposal labels, stable entities, scene change map, production implications, and unresolved risks.
- `character-design` / `scene-design`: only approved character/world facts and explicitly proposed variants.
- `storyboard`: an approved beat or scene map and the exact approved emotion
  curve revision when pacing or audiovisual externalization depends on it, not
  a raw novel summary.
- `review`: a development packet with the relevant decision history when logic, dialogue preservation, source labeling, or production feasibility needs a gate.

## Review Checks

- Can every consequential statement be identified as source fact, user decision, assumption, or generated proposal?
- Are user-provided dialogue lines unchanged unless a requested revision is clearly marked?
- Are major choices visible in A/B/C/D rather than already applied?
- Does the handoff name an existing downstream skill and avoid claiming a finished script, asset, shot, or render exists?
