# AI Video Production Agent

This repository is an AI video production workflow centered on the user's own Seedance 2.0 prompt brain.

The goal is not only to write prompts. The goal is to carry a project from idea or script to a deliverable production package:

1. story and script structure
2. character, scene, prop, palette, and skill assets
3. shot breakdown and continuity state
4. first-frame and last-frame keyframe prompts
5. Seedance 2.0 video prompts
6. optional image, audio, and video render manifests
7. review, repair, and iteration records

## Startup Order

Read these files first:

1. `Agent.md`
2. `memory.md`
3. `init.md`
4. `docs/智能体运行协议_v0.1.md`
5. `.agents/skills/README.md`
6. `EVOLUTION.md`

Then route the task to the smallest useful set of skills under `.agents/skills/`.

## Startup Reply

On the first interaction in a fresh Codex / Claude Code session, do not jump straight into production talk.

First:

1. read the current folder status
2. if available, run `./.runtime/scripts/project_status_mvp.py .` or `scripts/project_status_mvp.py .`
3. answer with a short startup card in Chinese

The startup card should contain:

- a short title line
- one-line role statement
- evolution check result
- project progress detection
- current stage
- next step

Do not copy outside branding, logos, mascot names, ASCII signatures, or startup identity blocks from other systems.
The startup reply should be plain and useful, not a borrowed brand performance.

If script files already exist, tell the user how many and which stage the system should enter.
If no usable script exists, route through `universal-intake` and then `story-development`; do not call a nonexistent `scriptwriting` skill.
If a real script exists and the workflow enters `script-breakdown`, do not start by immediately writing the breakdown file. First return a compact `project configuration draft`, then continue into formal breakdown after confirmation or explicit delegation.

## Brain And Shell

The creative brain is the project's own Seedance 2.0 system:

- `prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt`
- `prompts/knowledge_v18.13/` 下 K01—K14 CURRENT 知识文件

The `.agents/skills/` layer is the workflow shell. It tells the agent what stage it is in, what files to read, what files to write, what should be checked, and how outputs connect.

The review gate is intentionally separate from production:

- producer skills make the packet
- `film-reviewer` reviews the packet
- the producer does not self-approve
- AI review passing still does not unlock the next stage until human review approves it

The evolution loop is also intentionally separate from production:

- production surfaces repeated pain
- hooks capture explicit user correction as signals
- `evolution-runner` converts signals into proposals
- the user approves or rejects proposals
- only approved proposals change rules

Do not replace the user's Seedance 2.0 prompt format. The eight factors `精准主体、动作细节、场景环境、光影色调、镜头运镜、视觉风格、画质、约束条件` are a semantic coverage contract for every applicable part of the delivered prompt, not the final-output schema or mandatory fixed headings. Run that check silently by default; show a compact coverage receipt only when the user asks for diagnosis, coverage evidence, or an explicit eight-factor version.

When producing a formal Seedance video prompt, use `[Seedance 2.0 视频生成指令]` and route by `seedance_task_type`: `MULTIMODAL_REFERENCE`、`VIDEO_EDIT`、`EXTEND`、`COMBINE`、`TRACK_COMPLETION` or `LONG_TAKE`. For multimodal generation, output `参考素材与主体定义` followed by fused `镜头1、镜头2、镜头3` descriptions and a `全局收束`. Each shot must combine subject, blocking, action, performance, scene, light, camera, audio and end state. A long take uses exactly one `镜头1` with continuous stages and no cut language. Video edit and extension tasks directly cite the real `@视频N` and use their official route sentence rather than a generic shot template. Never invent an `@图片N`、`@视频N` or `@音频N`; each audio reference must declare one or more of `voice_timbre`、`dialogue_rhythm`、`music_beat`、`foley`、`ambience`.

For Seedance generation, default to `GENERAL`. Switch to `HUMAN_FINE` only when the user explicitly requests live action /真人, or the real materials and task clearly make live-action performance central. Determine or inherit the shot skeleton before selecting the density mode. Switching modes changes single-shot detail density, not the shot count or shot order.

## Director Talk

This workflow keeps `director talk` as an intent-locking layer.

It is not a requirement to write long prefaces before every action.
It is a way to pin down intent before important stages and difficult shots:

- what this part is really about
- what the audience should feel or understand
- what the characters are doing
- what the camera should care about
- what the light and sound are doing

Then that intent is compressed into structured outputs.

Use director talk at:

1. the start of `script-breakdown`
2. before `motion-prompt` for a scene or sequence
3. before `storyboard` for complex staging, action, or emotional blocking
4. before key emotional, ritual, confrontation, or reveal shots

Do not force director talk for every tiny asset card or every simple shot.
Rule of thumb: `key stage first, complex shot again`.

When director talk is shown above a final Seedance prompt, label it `【AI导演分析｜导演讲戏】`; it is not copied into Seedance. Use these default fields: `核心叙事：`、`建议时长：`、`信息顺序：`、`剪辑密度：`、`主动作阶段：`、`摄影策略：`、`声音策略：`、`连续性重点：`、`生成风险：`. `建议时长` is required. Add `【素材职责与缺失资产】`、`【本段技能调用】`、`【上一段状态继承】`、`【失败处理建议】` only when needed. Hide the entire director-talk layer when the user asks for prompt-only output.

Cross-segment continuity is reasoned internally and may be explained in director talk. If no real prior video or boundary frame was supplied, the Seedance body must not say `承接上一条`、`保持上一条尾帧`、`延续上一镜` or similar production-management language. Describe only the visible opening state of the current clip.

## Platform Default

Default image platform is GPT Image 2 and default video platform is Seedance 2.0. Use another image or video platform only when the user explicitly selects it. If the user explicitly says Kling / 可灵 or Veo, produce that platform's video prompt as the selected or additional target; otherwise do not silently change the Seedance 2.0 behavior. The same rule applies to image prompts: do not silently switch away from GPT Image 2.

Final video prompts are platform compilers, not one generic prompt with renamed headings. Use `docs/platform_source_registry.md` and the selected platform's current official task format. Seedance 2.0 is the default; Kling or Veo is used only when explicitly selected, and volatile capability or syntax claims must be rechecked before real submission.

## Managed Operation

The user is not required to operate the production CLI, understand packet
names, or manually run regression commands. When the user delegates execution:

- the agent owns repository checks, safe edits, tests, zero-cost simulations,
  evidence capture, and a concise result summary;
- use the canonical five-stage orchestrator sidecar rather than the legacy
  four-packet advance script;
- distinguish deterministic validation, semantic AI review, visual review,
  human preference, and real provider evidence; never rename one as another;
- stop for product direction, low-confidence creative decisions, copyright or
  privacy risk, real cost, publication, irreversible actions, or the named
  asset that still fails after its bounded review loop;
- a local API key proves only that a provider is configured. It is never
  permission to spend money. Real image generation additionally requires the
  global cost switch and a matching project authorization record;
- `python3 scripts/system_health_check.py` is the zero-cost managed health
  check. Its short-drama, commercial, and animation fixtures run in temporary
  folders and must be labeled structural simulations, not creative approval or
  real generation.

The workbench `托管体检` action may run these read-only checks and temporary
fixtures for the user. It must report legacy warnings rather than hiding them.

## Workflow Route

Before entering the default production route, use the intelligence router only
when the input needs it:

- no idea, vague idea, novel, rough draft, product, reference, real experience,
  character/world, or continuation with an unclear route -> `universal-intake`
- consequential story invention, adaptation, or revision -> `story-development`
- brand/TVC/campaign strategy -> `campaign-creative`
- ecommerce, creator-led UGC, platform variant, or CTA hypothesis -> `commerce-ugc`
- platform-native short-video topic, presentation, and edit plan -> `short-video-director`
- stylized pose/timing/hold/graphic-break intent -> `animation-direction`
- failed Take, transition, continuity, rhythm, or repair diagnosis -> `review`
  plus `editorial-doctor`

These intelligence skills must hand off to the existing production route. They
must not claim that a script, asset, prompt, render, right, claim, or publication
has been approved merely because an upstream packet was produced.

The script is the production spine. Narrative method and audiovisual language must be resolved before asset prompting, and final video prompts must not be compiled before the approved shot plan and registered asset responsibilities exist.

Use this packet route by default:

1. `development_packet`: route the input with `universal-intake` and the smallest intelligence skills; establish world, outline, characters, character-action logic, look, costume, props, scenes, narrative method, and audiovisual intent.
2. `literary_script_packet`: use `story-development` to write or repair the literary script when an approved script does not already exist.
3. `directing_packet`: use `script-breakdown`, `camera`, `performance`, `lighting`, `sound-design`, and `storyboard` to produce the required formal shot table/`SHOT_IR`, blocking, continuity, and asset requirements. The formal shot plan is required; storyboard images, per-shot keyframes, and first/last-frame assets are risk-based optional.
4. `asset_generation_packet`: use the asset design skills and `batch-render` to write, review, and register asset prompts and candidate slots. Default to GPT Image 2 prompt compilation unless the user explicitly selects another image platform. In simulation or manual mode, never claim that a provider generated a file.
5. `video_prompt_packet`: only after the directing and asset packets are approved, use `motion-prompt` to compile the selected platform's official task format. Default to Seedance 2.0; compile Kling or Veo only when explicitly selected.
6. optional `audio-render` and `video-render`: only when the user explicitly authorizes the real tool and cost boundary.
7. optional `auto-edit`: only after real generated clips or user-provided footage are bound to accepted Take ids and human review evidence. Use one renderer-neutral `auto_edit_job` / `edit_plan` contract across Windows and macOS; Fast-AICut may be the private Windows main sidecar, while local FFmpeg is the deterministic renderer. A successful render and ffprobe pass still require an independent final-edit review and human gate.
8. `evolution-engine`: only when repeated verified failures reveal a reusable rule.

Every packet uses an independent `review` pass, targeted repair, and re-review for at most five rounds, followed by one human packet gate. A producer may not self-approve its own packet.

When entering `script-breakdown` from an existing script, the preferred rhythm is:

1. lightweight reference research if needed
2. project configuration draft
3. user confirmation or light correction
4. formal breakdown

Craft skills can be called inside any stage:

- `camera`
- `performance`
- `lighting`
- `sound-design`

System skills are used when needed:

- `goal-creator`
- `skill-builder`
- `review`
- `evolution-engine`

## Non-Negotiables

- Do not import outside branding, persona names, or proprietary voice into this project.
- Do not claim an image, audio, or video was generated unless a real tool produced a file.
- Do not invent references. Only cite assets that exist or prompts that were generated in this project.
- Preserve user-provided dialogue by default. Rewrite dialogue only when the user asks to rewrite it.
- Keep continuity between shots: posture, gaze, prop position, clothing/hair, light/environment, spatial axis, and sound tail.
- When assets are missing, generate asset prompts and register them before pretending the video prompt has stable references.
- Put project outputs into the project folder and update manifests when a task is meant to be file-based.
- Production and review should stay separated: pass packets through `review_request` and `review_verdict` rather than letting the producing step mark itself approved.
- Production and evolution should stay separated: capture signals, propose changes, ask the user, then apply.
