---
name: review
description: Use when checking scripts, assets, prompts, keyframes, generated clips, continuity, delivery packages, or diagnosing failures before the next production stage.
---

# review

Use this skill when checking scripts, assets, prompts, keyframes, generated clips, continuity, or delivery packages.

## Purpose

Act as the gate before the next expensive or irreversible stage.

This project uses `packet-based review`, not loose "看看有没有问题". A packet is reviewed before the next major packet starts or before an expensive render step begins.

## Review Types

- story review
- asset review
- prompt review
- continuity review
- image review
- video review
- delivery review

## Review Rhythm

Review happens by **stage package**, never as a demand for a human to approve
every individual document, card, prompt, or image. A stage package may contain
many coupled artifacts. Production automatically completes and cross-checks
them before the package is shown to a human.

Default stage packages are:

1. `development_packet`: world bible, master outline, character biographies,
   character-driven action logic, visual/look bible, costume, makeup, prop and
   scene direction. This is one integrated pre-writing package, not a chain of
   separate human stops.
2. `literary_script_packet`: screenplay, dialogue, scene action and the
   required character-action evidence. This starts only after the development
   package has human approval.
3. `directing_packet`: script breakdown, scene cards, shot plan, storyboard,
   blocking, camera, lighting, performance, sound and production asset list.
   This starts only after the literary script package has human approval.
4. `asset_generation_packet`: asset prompts, render manifest, generated image
   candidates and their image reviews. This starts only after the directing
   package has human approval. Individual prompts and images do not create
   individual human approval stops.
5. `video_packet` plus `delivery` gate: generated takes, edit, continuity,
   sound and delivery review.

Within each stage package, the agent must automatically:

1. create all required coupled artifacts;
2. run independent AI review;
3. route failures to the smallest upstream artifact;
4. repair and re-review, up to the five-round limit;
5. assemble only the AI-passed package for one human decision.

The human sees a concise but substantive package, not only an approval button
or an A/B/C/D label. Before asking for a decision, provide:

1. the current AI-passed story, character, visual, prompt, asset or shot
   content in readable form;
2. every AI rejection and automatic repair in the current cycle, including
   what changed and why;
3. which facts are user-confirmed versus AI proposals still open to change;
4. the exact concrete outputs that will be created in the next stage;
5. A/B/C/D options tied to that reviewed content, including the AI main
   recommendation and its trade-off.

Human review is a package decision, not a request to manually QA every
production detail. The human must be able to understand what they are approving
before the workflow asks them to unlock the next stage.

This is close to an independent reviewer flow:

- production step finishes
- packet is sent for review
- review either passes it forward or routes it back

The review skill should behave as a separate gate, not as self-congratulation from the producing step.

## Two-Stage Judgment

Every packet review must answer:

- `stage_1`: Was it done correctly?
- `stage_2`: Was it done well enough to follow and produce from?
- `compliance`: Did it cross any hard red lines?

Interpretation:

- `stage_1` = correctness, completeness, continuity, preserved premise, preserved dialogue, real references, correct routing
- `stage_2` = craft quality, followability, controllability, production usefulness, not overstuffed, style actually carried, sound/camera/performance usable
- `compliance` = forbidden text leakage, fake generated-media claims, wrong platform promise, unsafe or disallowed output, prohibited readable labels when forbidden

If `stage_1` fails, do not proceed.
If `stage_2` fails, do not proceed unless the user explicitly accepts rough quality.
If `compliance` fails, treat it as hard stop.

## Bounded Rework Loop

For the same packet and the same approved premise, use a bounded AI rework loop instead of asking the user to diagnose every rejection:

1. Review the packet and write a verdict with concrete failure tags and the smallest upstream route-back.
2. When `stage_1` or `stage_2` is rejected, repair only the routed upstream packet. Do not silently redesign unrelated world, character, style, or production decisions.
3. Re-submit the repaired packet to an independent review gate and preserve every request, verdict, and repair record.
4. Allow at most **five AI review rounds** for one packet/premise cycle. A rejection on round five ends automatic rework.
5. On the fifth unresolved rejection, create a `HUMAN_REVIEW_REQUIRED` report: summarize all failed rounds, surviving strengths, unresolved conflicts, the smallest decision the human must make, and any options that would reset the cycle.
6. Do not auto-rework a `compliance` hard stop, a real rights/consent boundary, a user-protected line, or a material user-direction disagreement. These route directly to human review.
7. A material user change to the premise, format, target audience, ending, or protected constraint creates a new packet/premise cycle and resets the five-round counter.

An AI pass does not bypass the human gate between stage packages. The loop
automates production and repair work inside a stage; it does not replace the
one human approval that unlocks the next stage package.

## Gate Questions

Check:

- Is the user's premise preserved?
- For a story, character, or screenplay packet: does every consequential action arise from the character's declared desire, fear, skill, limitation, wound, or current moral choice? If the same action could be performed unchanged by any generic protagonist, route it back for character-action rework.
- Does the action change the character's position, relationship, knowledge, cost, or future choice? Do not accept action that exists only to make the packet look exciting.
- Does the character biography predict the way the character solves problems under pressure, and does the script visibly honor that prediction?
- When the project is marked commercial, branded, or product-claim work: does
  `00_script/compliance_profile.json` declare claims, reference rights,
  likeness/voice rights and independent human approval? This is a routing gate,
  not legal advice.
- Are user-provided lines preserved unless rewriting was requested?
- Are references real and registered?
- When a reference influences style or shots, does its analysis separate
  observable source facts, preserve/change/prohibit intent, transferable rules,
  non-transferable source content, rights status, target owner, and failure
  risks before human approval? A dense prompt or selected success image is not
  proof that the reference transfer is stable.
- Are character identities stable?
- If the story already changed a character, scene, or prop state: is the correct state variant present instead of the clean/base asset being reused by mistake?
- Before calling a continuity departure an error, classify it as `unintended_break`, `declared_reveal_or_subjective_shift`, `deliberate_style_deviation`, or `unknown`. Only the responsible human owner can turn `unknown` into intended storytelling.
- For a principal character or serial entity, was continuity judged against its declared `transformative_arc`, `episodic_reset`, `resisted_change`, `mixed`, or `unknown` model rather than assuming all change or reset is wrong?
- Is the scene axis stable?
- If mirrors, glass, water, or strong reflections are present: are the reflection relationships stable and physically plausible?
- Does the shot inherit prior posture, gaze, prop, light, environment, and sound?
- If an approved `shot_ir.json` exists, do its director, performance,
  blocking, camera, sound and dependency fields agree with the shot brief,
  continuity state and compiled prompt? Route disagreement to the owner of
  the earliest conflicting field; do not fix it directly in the final prompt.
- When an emotion curve controls the scene, is the cited revision approved and
  does each audiovisual choice preserve the trigger, audience-state change and
  observable behavior instead of using a generic emotion cliché?
- For a complex action sequence, is there an approved action board with stable
  participants, ordered stages, actor/target, path/contact,
  reaction/counter, physics/result, axis rule and readable end state? Reject
  teleportation, interpenetration, hidden causality or camera energy that
  replaces choreography.
- If the shot depends on standing positions, removed objects, changed room state, or mirror relations: was a composition/blocking layer prepared before first/last-frame stability was claimed?
- If a script-specified group reaction exists: did the output preserve the whole group result rather than only one person's version of it?
- Does the prompt obey Seedance 2.0 format?
- Is there one clear narrative action, camera emphasis, and sound emphasis?
- Does each shot stay within its current visible/audible scope, and does every
  key action name an actor, target/contact, path or observable result?
- Were real references bound once to narrow authority and then deduplicated
  without deleting identity/action-critical structure or inventing upload
  tokens?
- Was the prompt cleaned of stale template text, placeholders, bilingual
  duplicates, meta-management language, irrelevant prohibitions, and
  conflicting constraints?
- For commercial creative, were claim/evidence and the approved visual
  baseline locked before the selected route was expanded?
- Before claiming an external action or file exists, were the actual tool,
  login, target, permissions, cost boundary, and user authorization verified?
- Was the camera decision chosen for a narrative reason rather than a generic "电影感" label? When a scene needs route, reveal, power reframe, relationship-distance change, mechanism traversal, group movement, or a staged long take, is the selected simple/composite/combination design actually sufficient?
- If a compound path is used, are its primary movement, auxiliary stages, reachable carrier, speed changes, foreground/parallax, reveal, and stable end composition coherent with the action and complexity budget?
- Are no-text constraints repeated where needed?
- Are material behaviors physically plausible?
- For GPT Image 2 character, costume, scene or composite-frame assets: does the
  output preserve natural age, mild facial asymmetry, skin and hairline detail
  without beauty-filter plasticity? Do clothing folds, wetness, gravity,
  ground contact and contact shadows follow the visible pose and light? For a
  narrative keyframe only, do the gaze, hands, shoulders and weight shift show
  a small action-caused behavior rather than a generic posed emotion?
- Are files actually generated, or only prompts planned?
- If the target is script, dialogue, spoken ad copy, or director-talk prose: does it still sound like a person would actually say it, or has it drifted into generic AI wording?

## Failure Tags

Use these tags in review notes:

- `premise_drift`
- `dialogue_changed`
- `continuity_break`
- `continuity_intent_unknown`
- `cross_craft_intent_conflict`
- `asset_missing`
- `state_variant_missing`
- `composition_anchor_missing`
- `identity_drift`
- `space_axis_break`
- `prop_float`
- `reflection_break`
- `group_result_loss`
- `material_failure`
- `identity_realism_failure`
- `beauty_filter_drift`
- `contact_shadow_missing`
- `performance_genericity`
- `lip_sync_distortion`
- `shot_overstuffed`
- `visibility_scope_conflict`
- `action_target_missing`
- `emotion_curve_missing`
- `emotion_curve_revision_mismatch`
- `emotion_cliche_mapping`
- `action_board_missing`
- `action_board_revision_mismatch`
- `action_contact_geometry_failure`
- `reference_binding_failure`
- `prompt_contamination`
- `commercial_baseline_missing`
- `tool_capability_mismatch`
- `sound_not_narrative`
- `text_leak`
- `style_not_carried`
- `camera_flatness`
- `camera_path_unmotivated`
- `camera_path_unreachable`
- `camera_complexity_overload`
- `duration_mismatch`
- `ai_tone`
- `character_action_mismatch`
- `character_genericity`
- `motivation_action_gap`
- `security_risk`

## Outputs

- `templates/review-verdict-template.json` style verdict
- `templates/verdict-report-template.md`
- notes in `05_runtime/run_log.md`
- repair instructions for the upstream skill

The verdict must also specify:

- which packet was reviewed
- whether it passed to the next packet
- which skill must receive the rework if it failed
- whether recheck is required before the flow can move on

Use `references/verdict-schema.md` to keep the three review lines, blocking logic, and routing consistent.
Use `references/compliance-checklist.md` and `references/rehearsal-anchors.md` when compliance and failure prediction need to be written more concretely.
Use `templates/reflow-routing-table.md` when a fail must be routed back to the smallest correct upstream skill instead of being vaguely "sent back".

For continuity-heavy review, retake judgment, and delivery-minded QC, also use these vendored references when useful:

- `../../../vendor/emily2040-seedance-2.0/references/continuity-qc.md`
- `../../../vendor/emily2040-seedance-2.0/references/retake-protocol.md`
- `../../../vendor/emily2040-seedance-2.0/references/delivery-qc.md`

## Rule

Do not rewrite the whole system for one failure. Identify the smallest upstream stage that caused the issue and repair that.

## Packet Routing

Default route-back rules:

- story logic, premise drift, dialogue drift -> `script-breakdown`
- missing or drifting role identity -> `character-design`
- spatial confusion or scene mismatch -> `scene-design`
- product/prop/material failure -> `prop-design`
- broken shot sequencing or handoff -> `storyboard`
- prompt format, timing, platform, or movement assembly problems -> `motion-prompt`
- camera grammar problem -> `camera`
- acting or living-person problem -> `performance`
- light/style mismatch -> `lighting`
- sound narrative or mouth-visibility mismatch -> `sound-design`
- generated-media tracking or manifest issue -> `batch-render`, `audio-render`, or `video-render`
- overly generic AI prose in script/dialogue/ad/director-talk -> `script-breakdown`

When multiple things are wrong, route to the smallest earliest stage that can actually fix the set of failures.

## Light Security Review

When a new third-party skill, hook, script, or automation is introduced, do a lightweight safety pass before trusting it.

Check:

- Does it read only the files it actually needs?
- Does it write only inside expected project paths?
- Does it silently call external services?
- Does it modify prompts, assets, or runtime files without explicit routing?
- Does it introduce destructive shell behavior?

If yes, route to docs/scripts review and mark the issue with `security_risk`.
