---
name: skill-builder
description: Use when the project repeatedly needs a new reusable workflow capability that should become a new .agents skill without bloating the main Seedance prompt rules.
---

# skill-builder

Use this skill when the project repeatedly needs a new capability that is not covered by the current skill set.

## Purpose

Add a small reusable workflow skill without disturbing the main Seedance prompt rules.

## When To Add

Add a skill only when:

- the same task appears repeatedly
- it has clear inputs and outputs
- it affects project files or production quality
- it would clutter the main Instructions if inserted there

A polished result from one conversation or one project is evidence for a
candidate workflow, not proof of a universal skill. Before promotion, separate:

- reusable workflow contract, inputs, outputs and review gates;
- project-specific style, duration, cast count, platform, examples and defaults.

Test the reusable part on at least two materially different cases or preserve it
as an experimental project preset until cross-project evidence exists.

## Skill File Structure

Each skill should include:

- when to use
- purpose
- inputs
- outputs
- rules
- handoff
- review checks

## Rules

- Do not clone outside branding or persona.
- Do not copy paid skill text wholesale.
- Write in this project's voice and production needs.
- Keep the skill actionable.
- If a skill only contains one tiny rule, add it to an existing skill instead.
- Do not bake one successful project's content, style, shot count, duration or
  provider setting into a global skill.
- Keep golden examples as fixtures or presets; keep normative rules in the
  skill, with a regression test that demonstrates where each applies.

## Output

Create or update `.agents/skills/<skill-name>/SKILL.md` and register it in `.agents/skills/README.md`.

Use `templates/skill-template.md` when a new skill should follow the same compact structure as the rest of this repo.
