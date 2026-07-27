---
name: script-breakdown
description: Use when turning an idea, outline, episode, script, scene list, or rough story into a production-ready story packet, beat breakdown, scene cards, or script structure for the AI video workflow.
---

# script-breakdown

Use this skill when the user gives an idea, outline, script, episode text, scene list, or asks what should happen next.

## Purpose

Turn story material into a production-ready story packet without losing the user's original intent.

This skill does not write Seedance video prompts directly unless the user asks for an immediate prompt. It prepares the story so later stages can create assets, shots, keyframes, and video prompts.

## Entry Protocol

Do not jump straight into breaking down the script.

When a real script is provided, this skill should enter in two phases:

1. `project configuration draft`
2. `formal script breakdown`

The first response should usually stop at the draft unless the user has already approved or explicitly delegated that choice.

## Project Configuration Draft

Before formal breakdown, produce a compact draft that confirms:

- genre and sub-genre
- director viewpoint
- visual style
- target medium
- total duration range
- unit length rule
- aspect ratio
- full-project visual baseline

If useful, do a lightweight reference study first:

- same genre works
- visual language references
- cinematography references
- rhythm or narrative references

This is not random research for decoration. It is only there to make the configuration draft sharper.

The draft should feel like:

- "我先不直接开拆"
- "先把项目配置草案给你确认"
- then a concise configuration block

When the user needs to choose a meaningful project route, do not ask a vague
open question. Present exactly four paths: three concrete recommendations and
one custom free-text path. Each recommendation must state the visible/narrative
effect and the main trade-off. Mark one as the AI director's recommendation,
but do not auto-approve it. Use this only for decisions that materially change
the project—viewpoint, style route, narrative emphasis, production route or a
difficult keyframe strategy—not for routine fields or every asset card.

After the user confirms or lightly adjusts the draft, move to formal breakdown.

The configuration draft must also create or reference the project's `STYLE_LOOK_SOUND_BIBLE`. Decide whether the director language is user-specified, AI-recommended, mixed, or still pending. Record the narrative reason for the route, then translate it into visual, camera, editing, performance and sound language. A real director or cinematographer name is an internal research anchor only; downstream model prompts use the translated feature set, not the name.

When a project has a clear aesthetic intent, fill `aesthetic_direction` in the same approved bible rather than creating a parallel mood board rule. Record: the aesthetic thesis; audience stance; information/perception order; only two or three sensory anchors; spatial grammar; temporal rhythm; contrast logic; and anti-cliche boundaries. This is a project-level decision that later becomes camera, lighting, sound and editing choices—not a prompt phrase such as “高级感” or “电影感”.

For cut logic, pacing, and output structure, use these local references when needed:

- `references/beat-splitting.md`
- `references/duration-pacing.md`
- `references/dp-signature-styles.md`
- `references/film-stock-color-grades.md`
- `examples/dialogue-emotion-breakdown.md`
- `examples/orbital-tow-storm-protocol.md`
- `templates/script-breakdown-template.md`

When a story needs a stronger director's read, genre handling, or beat-density judgment, also use these vendored references when useful:

- `../../../vendor/emily2040-seedance-2.0/references/directing-engine.md`
- `../../../vendor/emily2040-seedance-2.0/references/directing-engine-genre-library.md`
- `../../../vendor/emily2040-seedance-2.0/references/storytelling-framework.md`
- `../../../vendor/emily2040-seedance-2.0/references/event-density.md`

## Inputs

- rough idea
- full script
- episode outline
- scene text
- character notes
- reference style notes
- user constraints such as "女皇是犯蠢", "主角必须是皇子", or "不要改台词"

When the source belongs to a series, also consume:

- `05_runtime/story_hierarchy.json`
- the named `master_series_outline` revision
- the current `episode_outline`
- previous-episode continuity out

## Outputs

Write or update these project files when running file-based workflow:

- `00_script/project_configuration_draft.md`
- `00_script/master_series_outline.md` for series-level work
- `00_script/episode_outline.md` for the current episode
- `00_script/script_breakdown.md`
- `00_script/script.md`
- `00_script/beat_breakdown.md`
- optional `00_script/emotion_curve.json`
- optional `00_script/story_packet.md`
- optional `00_script/scene_cards.md`
- `05_runtime/run_log.md`
- optional `00_script/project_decisions.json` while a four-path decision is pending or recorded

For chat-only work, output the smallest useful story structure first.

## Rules

- Preserve the user's premise unless they explicitly ask for a rewrite.
- If the user says a character is foolish, mistaken, passive, or not a mastermind, do not "upgrade" that character into a hidden genius.
- Preserve user dialogue by default. If dialogue has to be shortened for pacing, label it as a proposed compression, not a replacement.
- When entering from an existing script, prefer `configuration first, breakdown second`.
- For a series, use `master outline first, episode outline second, literary
  script third, production breakdown fourth`. Never let a scene-level
  breakdown become a hidden replacement for the approved episode outline.
- Each episode outline must name the master-outline revision it inherits,
  previous episode state, carried clues, required main-arc advance and ending
  hook. A stale inheritance blocks formal approval until reviewed.
- Identify the protagonist, pressure source, irreversible turn, and end hook before expanding.
- Do not spread a high-concept story across too many equal threads early. Choose the viewpoint and stage the rest as pressure, rumor, or parallel hooks.
- For each scene, capture: character goal, obstacle, turn, new information, emotional shift, next hook, and a `摄影需求判断`.
- When emotional pacing controls the shot density, hold, reaction order or
  audiovisual strategy, bind the scene to an approved
  `emotion_curve_id + revision`; do not replace the curve with a loose
  “先压抑后爆发” note or a universal emotion-to-camera lookup.
- `摄影需求判断` is an upstream director decision, not a prompt decoration. Record: what the audience must newly feel, discover, or re-evaluate; whether the event changes spatial relation, power, risk, pace, or scale; and whether the likely camera solution is `SIMPLE`、`COMPOSITE`、`COMBINATION` or `LONG_TAKE_STAGED`.
- Do not force a complex path because a scene is visually attractive. Escalate only when the story benefits from a linked camera task: for example following a route into danger, revealing a new relationship through space, reframing power, exposing a mechanism, carrying a decision across a distance, or turning a group movement into a visible threat/result.
- If a scene does not change power, information, danger, relationship, or emotion, merge or delete it.

## Humanizing Pass

Use a light humanizing pass for:

- script prose
- dialogue
- monologue
- voice-over
- spoken ad copy
- director talk

Do not use a humanizing pass on:

- `主要主体`
- `场景与环境状态`
- `视觉风格`
- `分段脚本`
- `质量约束`
- render manifests
- continuity state

Humanizing means:

- remove hollow filler
- reduce symmetrical AI sentence rhythm
- prefer spoken phrasing where the content is meant to be spoken
- keep a little friction, pause, and personality
- keep factual structure and intent stable

Do not humanize by making the writing vague, lyrical for no reason, or less controllable.
The goal is "less AI-ish and more usable", not "more decorative".

## Handoff

Downstream skills need:

- stable story premise
- named characters
- main locations
- key props
- forbidden changes
- scene order
- episode hook
- per-scene camera demand: narrative reason, likely camera mode, and the information or emotional change the camera must make legible
- approved emotion-curve ID/revision and its trigger, audience-state change and
  observable behavior anchors when the scene depends on one
- project style route: primary director language, supporting narrative method, local camera technique, selection rationale, forbidden drift, and the `STYLE_LOOK_SOUND_BIBLE` path
- aesthetic direction: thesis, audience stance, perception order, sensory priorities, spatial grammar, temporal rhythm, contrast logic and anti-cliche boundaries when an aesthetic route is approved

Register these in `story_packet` or `beat_breakdown` before asset and shot work starts.
