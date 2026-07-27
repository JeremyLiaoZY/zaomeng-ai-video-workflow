---
name: motion-prompt
description: Use when assembling final Seedance 2.0, Kling, or Veo video prompts from an approved script, shot plan, registered assets, continuity, camera, performance, lighting, and sound.
---

# motion-prompt

Use this skill when the user asks for Seedance 2.0 video prompts, Kling prompts, shot prompts, prompt conversion, image-to-video prompts, reference-video prompts, AI+live-action prompts, or final per-shot video generation text.

## Purpose

Assemble final target-platform video prompts from the approved script, narrative method, formal shot plan, registered assets, continuity, camera, performance, lighting, and sound.

This skill is the place where the user's Seedance 2.0 prompt format must remain intact.

It is a final compiler, not a substitute for screenwriting or directing. Do not call it before the formal shot table/`SHOT_IR` and the required asset responsibilities are approved.

## Target Platform Compiler Contract

- Default to `seedance_2_0` when the user has not selected another platform.
- Compile `kling` or `veo` only when the target is explicit. Never rename Seedance headings and present that result as another platform's official format.
- Read `../../../docs/platform_source_registry.md` before making current capability, input-limit, model-ID, duration, API-field, price, or availability claims.
- Follow the selected platform's current official task mode and natural prompt structure. Official prompt elements are coverage guidance unless the platform explicitly requires fixed fields.
- Keep internal director talk, `SHOT_IR`, authority maps, review labels, and file paths out of the copy-ready platform prompt.
- Treat an accepted predecessor's observed end state as continuity evidence, not a mandatory duplicate opening. Default a new generation unit to an intentional next shot that advances the action; use literal seamless continuation only for a true extension or deliberately uninterrupted action.
- The internal director layer may explain the predecessor state, omitted action, edit strategy, and inferred next opening. The copy-ready platform prompt describes only the visible opening, current action, camera, sound, and end state; it never exposes sequence-management language.
- A real submission requires current official-source revalidation. A local simulation may compile text but must not claim the platform accepted or generated it.

For Veo, compile the official prompt components that actually apply: subject, action, scene/context, camera angle and movement, lens/optics, lighting/style/mood, temporal development, audio, cinematic terms, and negative guidance. Do not force every component into every prompt, and do not invent a fixed Veo heading schema that the official guide does not require.

## Default Output

Formal Seedance output uses the official task route and a fused natural-language body, not an internal engineering table or eight fixed headings. The eight factors `精准主体、动作细节、场景环境、光影色调、镜头运镜、视觉风格、画质、约束条件` are a semantic coverage contract for every applicable part of the delivered prompt. Run the check silently by default, do not invent content for a non-applicable factor, and show a compact receipt or eight headings only when the user asks for diagnosis, coverage evidence, or an explicit official eight-factor version.

Write `[Seedance 2.0 视频生成指令]` before the body. For multimodal generation, begin with `参考素材与主体定义`, then use `镜头1、镜头2、镜头3` in time order; each shot fuses subject, blocking, action, performance, scene, light, camera path, audio and end state. Finish with `全局收束` for cross-shot style, quality and high-value constraints. A long take has exactly one `镜头1` with continuous stages and no cut language. Video edit, extension, combination and track completion use their respective official route sentence instead of a generic shot template. Never invent reference numbers. For complex work, `【AI导演分析｜导演讲戏】` may appear above `[Seedance 2.0 视频生成指令]`, but neither the director talk nor internal routing terms are copied into Seedance.

For multimodal generation, centralize real upload citations. In `参考素材与主体定义`, cite each real `@图片N`、`@视频N` or `@音频N`, state its narrow authority, and define a stable entity or role name. After that block, use only the defined names in shot timelines, scene summaries and `全局收束`; do not repeat upload tokens in `镜头1/2/3` merely to remind the model. Direct `VIDEO_EDIT`、`EXTEND`、`COMBINE` and `TRACK_COMPLETION` route sentences are the exception because their official syntax must directly cite the real target video.

An untested person four-view board remains a `DESIGN_MASTER`, not the default Seedance identity input. A project may explicitly mark one exact tested board as `FIELD_VERIFIED_FOUR_VIEW`. For that profile, compile: `参考@图片N中的同一角色设计，提取其角色身份、五官特征、发型、服装配色与身体比例；只提取单一角色设计，不生成四视图、拼贴或重复人物。` Do not generalize this exception to an untested board or changed layout.

For long stories, first output `本集拆条方案`, then the first full prompt unless the user asks to write all prompts at once.

## Timing

Default platform is Seedance 2.0.

- First separate internal storyboard shots from independent generation units. If the complete beat can be performed clearly within Seedance's 15-second single-generation ceiling, default to one prompt and one submission with `镜头1、镜头2、镜头3` inside `动作细节`.
- Do not divide total duration by shot count. Do not put total seconds or per-shot seconds in the formal eight-section prompt; keep the recommended total duration in director talk and runtime metadata.
- Use per-shot generation only for localized retakes, premium shot-by-shot production, or explicit single-image / first-frame / last-frame workflows.
- Use integer total duration when the target workflow requires integer seconds.
- Do not default every shot to 12 seconds.
- Choose duration, shot count, rhythm density, and sound strategy according to the scene type.
- A quiet ritual, atmosphere build, power display, or emotional hold can use fewer shots and longer beats.
- Action, panic, montage, information collision, or comic interruption can use denser beats.

## Platform Mode Routing

Choose the smallest verified mode that matches the shot. Do not treat reference images, action references, camera references, editing, and extension as interchangeable.

- Seedance text / image / multi-reference: define each real uploaded reference's narrow authority at the start of `精准主体` using the official reference sentence.
- Seedance action reference: inherit only body path, weight shift, contact order, and rhythm.
- Seedance camera reference: inherit only framing, camera path, speed, pauses, and cut rhythm.
- Seedance edit / extend: name the edited or continued video, preserve unmentioned material, and add only the requested change or subsequent action.
- Kling image-to-video: lock the image as the start state, then specify trigger, body path, camera, physics, and stable end state.
- Kling first/last frame: use only reachable changes; add a node frame or split the shot when the end state cannot physically follow the start state.
- Kling motion control: separate identity reference from action reference; do not inherit the action reference's face, clothing, setting, or unrequested camera.
- Kling camera control: state one motivated path and its endpoint; do not use a camera reference as an identity or setting reference.
- Kling motion brush: name the moving region and its single motion goal; lock regions that must remain still.
- Kling extension: continue from the accepted real tail frame and add only a related next action.
- Veo text/image task: select the real task surface first, then describe only the applicable official prompt components in a clear natural-language scene direction; keep API parameters outside the prompt body.
- Veo first/last-frame or extension task: use it only when the currently selected Veo model and surface officially support that mode, and bind only real supplied media.

## Director Talk Output

For complex sequences, show a short `【AI导演分析｜导演讲戏】` before the copy-ready Seedance prompt. It is for the user and production handoff, never for the Seedance input box.

Use it for fights, chases, skill scenes, ensembles, multi-reference shots, live-action plus CG, complex product mechanisms, major entrances, emotional peaks, long takes, and major turns. Hide it when the user says `只要提示词` or `不要分析`.

Keep it practical and short:

- `【空间站位图｜俯视】` when an approved blocking map materially controls an
  ensemble, entrance, confrontation, aisle, crowd formation, or action path.
  Show the readable diagram, world direction, subject positions, path and this
  shot's override before the prose fields below. Mark draft/review maps as
  unapproved and do not compile them into the formal prompt.
- `【情绪曲线｜触发到视听】` when an approved emotion curve controls an
  emotional reversal, explosive beat, restraint or aftermath. Show the trigger,
  audience-state change, two to four observable behaviors and the selected
  craft response; do not expose the full JSON or turn an emotion label into a
  fixed camera/color/music recipe.
- `【动作板｜阶段与接触】` when an approved action board controls a fight,
  chase, collision, crowd escape or repeated physical exchange. Show the
  action-camera mode, participants, causal stages, contact/physics, axis and
  readable final state; label draft or revision-mismatched boards unapproved.
- `核心叙事：`
- `建议时长：` (required)
- `信息顺序：`
- `剪辑密度：`
- `主动作阶段：`
- `摄影策略：`
- `声音策略：`
- `连续性重点：`
- `生成风险：`

Add `【素材职责与缺失资产】`、`【本段技能调用】`、`【上一段状态继承】`、`【失败处理建议】` only when needed.

## Cut Density And Action Stages

Do not treat `15 seconds = 3-4 shots` as a rule.

- `LOW_CUT_DENSITY`: emotional holds, dialogue, authority, ritual.
- `STANDARD_CUT_DENSITY`: ordinary drama and product mechanisms.
- `ACTION_CUT_DENSITY`: fights, chases, accidents, panic.
- `TRAILER_CUT_DENSITY`: teaser, high-impact opening, montage.
- `LONG_TAKE_DENSITY`: one visible take with internal blocking, focus, and pace changes.

Ordinary 15-second scenes commonly use 3-6 main shots. Action, chase, horror, trailer, and montage may use 6-12 or more edit points. For action, first define 2-5 complete action stages, then place fast cuts inside those stages. Every insert, reaction, or impact shot must belong to one causal action chain. Establish positions and attack direction before the fast section, then re-establish positions and result after it.

Never use rapid cutting, music, smoke, or VFX to hide missing action logic.

## Continuity

From the second shot or segment onward, inherit:

- body posture
- gaze direction
- hair and costume state
- prop position
- sound tail
- light/environment state when relevant
- spatial axis when relevant

If a real tail frame is available, it may be used as the first-frame reference for the next prompt. If only text is available, reason about the handoff internally and describe the current clip's visible opening state. Do not put `承接上一条`、`保持上一条尾帧`、`延续上一镜` or an invented reference number in the Seedance body.

## Dialogue

- Preserve user dialogue by default.
- Reality dialogue should specify natural mouth movement only when the mouth is visible.
- If the speaker is back-facing, off-screen, masked, far away, or hidden, describe the line as off-screen or back-facing voice and do not force visible lip sync.
- If platform lip sync is unstable, prioritize natural speaking rhythm and avoid mouth distortion.

## Outputs

Write final prompts into:

- `02_shots/shot_XXX/video_prompt_seedance.txt`
- optional `02_shots/shot_XXX/video_prompt_kling.txt`
- optional `02_shots/shot_XXX/video_prompt_veo.txt`
- `04_exports/full_prompt_pack.md`

Before compiling a complex or approved shot, read
`02_shots/shot_XXX/shot_ir.json` together with the brief and continuity state.
Use only its approved/locked natural-language decisions. A draft IR is planning
material, not an instruction to silently alter the final prompt.

When `SHOT_IR.blocking` cites a scene blocking map, compile it only if the map,
revision and human approval agree. Translate the current shot's visible
position, facing, path, occlusion and end state into natural language. Keep the
map ID, coordinates, internal subject IDs, approval labels and ASCII diagram
outside the formal platform prompt.

When `SHOT_IR.emotion` cites an emotion curve, compile only an approved matching
revision. Translate the active beat's trigger, audience-facing change and
selected observable performance/camera/light/sound/edit decisions into the
current shot. Keep curve IDs, intensity scores, approval labels and generic
emotion taxonomies outside the formal prompt.

When `SHOT_IR.action_and_vfx` cites an action board, compile only an approved
matching revision. Preserve actor, target, path/contact, counter, physics,
camera observation, sound sync and readable end state for the stages visible in
this generation unit. Keep board IDs, stage IDs, internal modes and real-world
stunt language outside the platform prompt.

When an approved `STYLE_LOOK_SOUND_BIBLE` carries `aesthetic_direction`, use
only the visible decisions it has already resolved—viewing distance, spatial
grammar, sensory priority, contrast and rhythm—to compile the prompt. Do not
emit the internal field names, a director name, “高级审美”, or a second
unapproved style route.

For ability scenes, compile only the approved `SHOT_IR`'s visible action,
physics, VFX and sound consequences. `ability_id`, loadout names and combat
state stay in project metadata and never enter the final Seedance body.

## Rules

- Do not claim images or videos exist if only prompts exist.
- Do not overstuff one prompt with all assets and all events.
- Do not compile draft, stale, rejected or revision-mismatched blocking maps,
  emotion curves or action boards. Surface the missing approval in director
  talk and stop the dependent final compilation.
- One segment should have one main narrative action, one main camera emphasis, and one main sound emphasis.
- Without a camera-reference video, autonomously design the camera path from story function, information state, emotion curve, action load, spatial clarity, genre rhythm, duration and model load. Compile start/end scale and angle, reachable camera path, one primary move with at most two same-goal auxiliary moves, speed curve, reveal, focus/occlusion, end composition, edit interface and sound perspective into natural language; never expose those internal field names.
- A simple shot has one main move. A composite move is allowed only when its primary move and one or two auxiliary moves happen in sequence and serve the same goal. Reduce camera complexity when action, multi-person blocking, VFX, fluid, product text or dialogue load is high; after fast motion, relock the subject in a readable end composition.
- Use the craft skills as needed: `camera`, `performance`, `lighting`, `sound-design`.
- Internally build a `REFERENCE_AUTHORITY_MAP` when multiple references overlap. Face/identity, current state, space, composition, light/look, action, product, and continuity each have their own authority source. Resolve conflicts by attribute, not by input order.
- Compile that map once: `真实上传引用 → 窄职责 → 稳定主体/场景/道具/声音角色名`. Reuse the stable name after binding; never scatter the same `@` token through later shot prose.

## Convergence Preflight

Before delivery, verify:

1. `visibility_scope`: each shot contains only details visible or audible from
   its current scale, angle, position, depth, and reveal stage. Full project
   truth remains in the bibles; it does not need to be forced into every shot.
2. `action_target`: every key action names the actor, verb, target/contact, and
   a path or observable result. Abstract emotion is translated into a small
   number of visible behaviors.
3. `shot_boundary`: one continuous camera setup remains one fused shot; a real
   cut, new angle, or new camera setup receives a new shot label.
4. `reference_dedup`: omit repeated full appearance only when a real reference
   is reliably bound, its authority is clear, and the platform consumes it.
   Otherwise retain two or three necessary identity anchors and never invent
   an upload token.
5. `prompt_hygiene`: remove bilingual duplicates, stale template text,
   placeholders, meta-management language, irrelevant prohibitions, and
   conflicting constraints while preserving user hard requirements.
6. `observable_acceptance`: every critical requirement can be checked in the
   resulting clip. Establish geometry, path, contact, material, and end state
   positively before retaining only the few high-value prohibitions.

A clean preflight proves only that the text is a candidate for submission. It
does not prove provider acceptance, repeated-generation consistency, visual
quality, or human approval.

When binding assets or fixing drift, use these references:

- `references/asset-binding-table.md`
- `references/failure-fix-table.md`
- `references/strong-weak-phrasing.md`
- `references/negative-lexicon.md`
- `references/slot-compile-card.md`
- `examples/compiled-prompt-orbital-tow.md`
- `templates/compiled-prompt-template.md`
- `templates/single-shot-prompt-template.md`
- `templates/sequence-timeline-template.md`

For stronger compile logic, multishot decisions, and reference-role discipline, also use these vendored references when useful:

- `../../../vendor/emily2040-seedance-2.0/references/prompt-compiler.md`
- `../../../vendor/emily2040-seedance-2.0/references/multishot-grammar.md`
- `../../../vendor/emily2040-seedance-2.0/references/reference-transfer-contract.md`
- `../../../vendor/emily2040-seedance-2.0/references/capability-map.md`
- `../../../vendor/emily2040-seedance-2.0/references/intent-vs-precision.md`
