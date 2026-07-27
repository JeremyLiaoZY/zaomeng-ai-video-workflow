# Agent Runtime

这里放智能体运行相关的任务协议、模板和状态约定。

目标不是替代 `prompts/` 里的主用规则大脑，而是让 Codex、Claude Code 或其他智能体知道：

- 接到任务后读什么。
- 输出文件放哪里。
- 每一步怎么记录状态。
- 后一个智能体如何继续前一个智能体的工作。

## 文件

- `task.template.json`：智能体任务文件模板。
- `schemas/task.schema.json`：任务文件结构约定。
- `schemas/project_manifest.schema.json`：项目总索引结构约定。
- `schemas/continuity_state.schema.json`：单镜头连续性状态结构约定。
- `schemas/story_quality_gate.schema.json`：剧本、广告和口播进入资产分镜前的质量闸门。
- `schemas/sequence_project_state.schema.json`：多条 clip / 长剧情 sequence 状态对象。
- `schemas/clip_contract.schema.json`：单条 clip contract 结构。
- `schemas/prompt_spec.schema.json`：编译后的 prompt spec 结构。
- `schemas/take_review.schema.json`：单条 take 的复盘结构。
- `schemas/generation_run.schema.json`：每次生成尝试、单变量返工与尝试预算记录。
- `schemas/provider_execution_queue.schema.json`：图片/视频/声音供应商任务、本地剪辑、技术质检和最终人审的持久队列。

与任务运行直接相关的新模板在 `templates/`：

- `templates/asset_library/reference_index.template.md`
- `templates/runtime/project_manifest.template.json`
- `templates/runtime/render_manifest.template.json`
- `templates/runtime/audio_manifest.template.json`
- `templates/runtime/video_manifest.template.json`
- `templates/runtime/sequence_project_state.template.json`
- `templates/runtime/clip_contract.template.json`
- `templates/runtime/prompt_spec.template.json`
- `templates/runtime/take_review.template.json`
- `templates/runtime/generation_run.template.json`

## 推荐流程

1. 复制 `task.template.json` 为某个真实任务文件。
2. 填入剧本路径、输出目录、目标模型和镜头数提示。
3. 让智能体读取根目录的 `Agent.md`、`memory.md`、`init.md`。
4. 让智能体读取任务文件。
5. 如果任务涉及剧本、广告或口播，先用 `schemas/story_quality_gate.schema.json` 的字段检查创作源头。
6. 让智能体创建项目文件夹并持续更新 `05_runtime/project_manifest.json` 和 `05_runtime/run_log.md`。
7. 处理镜头时，每个镜头的 `continuity_state.json` 必须保留完整字段骨架，不能把 `characters` 或 `props` 写成空数组后交给下游猜。
8. 全项目资产、音频、技能和视觉基准统一登记进 `01_assets/reference-index.md`。
9. 增量执行时优先读取：
   - `01_assets/render_manifest.json`
   - `03_audio/audio_manifest.json`
   - `04_videos/video_manifest.json`

## 本地 Skill Router

`agent_runtime/skill_router.py` 是 Codex、Claude Code 和其他 Agent 宿主共用的确定性路由契约。它不调用 LLM、图片、音频、视频、发布或付费服务，只把输入类型编译为阶段包和 Skill 顺序。

```bash
python3 scripts/skill_router_mvp.py --input-type no_idea
python3 scripts/skill_router_mvp.py --input-type accepted_script --approved-script --target-platform kling
python3 scripts/skill_router_mvp.py --input-type accepted_script --approved-script --image-platform nano-banana
```

唯一生产顺序为：

1. `development_packet`：故事世界、人物与叙事/视听方向。
2. `literary_script_packet`：文学剧本；已有批准剧本时可跳过重写。
3. `directing_packet`：正式分镜表/`SHOT_IR`、调度、摄影、表演、灯光、声音和连续性。正式分镜必需，分镜图片按风险可选。
4. `asset_generation_packet`：资产提示词、审核、manifest 和模拟/手动候选槽位。
5. `video_prompt_packet`：最后按目标平台官方任务格式编译视频提示词。

默认生图平台是 `gpt-image-2`，默认视频平台是 `seedance_2_0`。其他图片平台、`kling` 或 `veo` 必须显式指定；视频平台真实提交前还要依据 `docs/platform_source_registry.md` 复核易变的平台能力和语法。每个阶段包由独立 `review` 检查，定点返修最多五轮，再进入一次整包人工门禁。

## 持久化生产调度器

`agent_runtime/production_orchestrator.py` 把 Skill Router 编译出的五阶段路线保存为项目 sidecar。它不改旧 `project_manifest.json`，不生产创作内容，不调用任何付费服务，也不允许生产者自审。

```bash
python3 scripts/production_orchestrator_mvp.py init my_project --input-type no_idea
python3 scripts/production_orchestrator_mvp.py status my_project
python3 scripts/production_orchestrator_mvp.py pause my_project --reason "用户暂时离开"
python3 scripts/production_orchestrator_mvp.py resume my_project
```

状态保存在 `05_runtime/production_orchestrator/state.json`，追踪事件追加到 `events.jsonl`。文本/阶段包每个审核周期最多 5 轮 AI 返修；每个图片资产的视觉候选每周期最多 3 次。第三次仍失败时，调度器必须报出资产 ID、名称、最后候选路径和失败理由，然后暂停；人工接受现有候选或给出修改意见后，才能开启新的 3 次周期。

零成本结构验收命令：

```bash
python3 scripts/run_production_orchestrator_simulation.py
```

该命令只生成带 `SIMULATION_ONLY` 标记的文本/JSON 占位证据，不能用来证明剧本、图片或视频质量。

## 自动成片执行中枢

`agent_runtime/provider_execution.py` 负责生产主线之后的执行契约，终点是“可审核的真实成片”，不包含发布。它把以下事实分开记录：

- API 是否配置；
- 供应商适配器是否实现并通过真实账号核验；
- 项目是否有费用授权；
- submit / query / cancel / download 的供应商任务证据；
- 本地 FFmpeg 渲染与 ffprobe 技术证据；
- AI 审核与最终人工验收。

仅检测到 API key 不会解锁付费调用。`prepare` 只写
`05_runtime/provider_execution_queue.json` 和追加事件，`provider_calls=0`：

```bash
python3 scripts/provider_execution_center_mvp.py prepare \
  --project /path/to/project \
  --mode real
```

真实供应商任务从 `ready` 进入 `running` 还需要：

- 全局开关 `ZAOMENGCANG_ENABLE_PAID_PROVIDER_EXECUTION=1`；
- 项目内 `05_runtime/provider_cost_authorization.json`；
- 匹配本次授权编号、供应商、操作类型、任务数、尝试数和有效期。

供应商适配器统一实现 `submit / query_job / cancel / download_result`。成功状态必须同时保存供应商任务号、真实本地结果文件和 SHA-256，不能只凭 HTTP 200 标记生成成功。

当 `edit_plan.json` 只引用已接受真实 Take、声音与审核证据时，本地执行可自动完成 FFmpeg 渲染、ffprobe、版本化候选与技术报告，然后停在最终人工验收：

```bash
python3 scripts/provider_execution_center_mvp.py render-local \
  --project /path/to/project \
  --run-id pexrun_xxx \
  --job-id pexjob_xxx
```

本地零成本模拟会实际生成合成夹具 MP4，用于验证时间线、混音、字幕和 ffprobe，不代表供应商生成或创意批准：

```bash
python3 scripts/provider_execution_center_mvp.py simulate \
  --case both \
  --output-dir /tmp/zaomeng-provider-simulation
```

## 任务类型

当前 schema 已预留这些类型：

- `story_bible`：生成故事圣经。
- `scriptwriting`：兼容旧任务文件的“写剧本”任务类型标签；它不是 `.agents/skills/` 下可调用的 Skill，实际路由使用 `universal-intake` 和 `story-development`。
- `script_revision`：改稿和质量检查。
- `marketing_context`：生成产品营销上下文。
- `ad_creative`：生成广告创意角度、脚本或文案。
- `script_to_shot_package`：把剧本拆成镜头包。
- `asset_library`：生成人物、场景九宫格、道具和色板资产库。
- `asset_prompts`：生成角色、场景、道具资产提示词。
- `shot_package`：生成或补全镜头文件夹。
- `voice_pack`：生成配音和声音文件。
- `export_prompt_pack`：整理最终提示词包。

当前任务入口还支持一个 sequence 相关开关：

- `sequence_state_mode`
  - `auto`
  - `off`
  - `required`

解释：

- `auto`：多镜头、需要 continuity 的项目默认启用
- `off`：保持旧的轻量主线，不写 sequence state
- `required`：强制把项目初始化为 sequence state 运行方式

编剧类任务优先读取：

- `docs/编剧与创意广告引擎增强方案.md`
- `templates/story_engine/`

广告类任务优先读取：

- `docs/编剧与创意广告引擎增强方案.md`
- `templates/marketing/`

资产库任务优先读取：

- `docs/AI短剧资产库结构增强方案.md`
- `templates/asset_library/`

## 当前最小运行入口

可以用这个脚本读取任务文件并初始化项目包：

```bash
./scripts/run_agent_mvp.sh ./agent_runtime/task.template.json
```

真实任务里需要把 `target_project_dir` 填成要输出的目录。

可以用这个脚本验证两镜头连续性接力：

```bash
./scripts/agent_director_mvp.py ./agent_runtime/examples/two_shot_scene.json /tmp/seedance_director_mvp
```

`agent_director_mvp.py` 会生成：

- `02_shots/shot_001/continuity_state.json`
- `02_shots/shot_002/continuity_state.json`
- `02_shots/shot_002/director_context.json`
- `05_runtime/director_mvp_result.json`
- `05_runtime/handoff_log.md`

注意：当前 `run_agent_mvp.sh` 已能初始化项目包，`agent_director_mvp.py` 已能证明两镜头状态接力，但还没有真正接入外部 LLM API 自动生成剧本、分镜和提示词。这些是下一步要接入的任务类型。

当前初始化脚手架已经会一并生成：

- `01_assets/reference-index.md`
- `01_assets/render_manifest.json`
- `03_audio/audio_manifest.json`
- `04_videos/video_manifest.json`
- `05_runtime/review_request.md`
- `05_runtime/review_verdict.json`
- `06_delivery/delivery_checklist.md`

这样后续 Codex、Claude Code 或其他 agent 继续跑时，不需要重新猜项目资产和运行状态。

当前还新增了两个最小可运行命令：

```bash
./scripts/run_story_quality_gate_mvp.py /path/to/project
./scripts/run_story_stage_mvp.py /path/to/project
./scripts/prepare_review_request.py /path/to/project story_packet
./scripts/run_packet_review_mvp.py /path/to/project --packet-type story_packet
./scripts/evolution_runner_mvp.py
```

用途：

- `run_story_quality_gate_mvp.py`：先对 `script.md / beat_breakdown.md` 做最小故事质量闸门检查
- `run_story_stage_mvp.py`：从现有 `script.md / beat_breakdown.md` 汇总最小 `story_packet`，并把它送进 AI 审流程
- `prepare_review_request.py`：把某个 packet 送进独立审核流程
- `run_packet_review_mvp.py`：跑一轮确定性最小审核，回填 `review_verdict.json`
- `evolution_runner_mvp.py`：把 `signals.jsonl` 里的纠正信号整理成 `proposals.md`
  - 默认 preview；`--status-only` 只返回 active / ignored / resolved / deferred / pending 计数。
  - 整段导入对话、超长旧 prompt、弱纠正和低置信度目标不会硬生成提案。
  - `resolutions.jsonl` 以追加记录方式说明信号已满足、被新规则替代、被拒绝或不具复用价值，不删除原始历史。
  - `--commit-proposals` 只写待审批提案并结案匹配信号，仍不应用任何生产规则。

当前第二批从外部仓库吸收进来的 runtime 能力包括：

```bash
python3 ./scripts/extract_last_frame.py --self-test
python3 ./scripts/prompt_lint_mvp.py .
python3 ./scripts/sequence_project_state_check.py ./agent_runtime/examples/sequence_project_state.example.json
python3 ./scripts/continuity_chain_check.py ./agent_runtime/examples/sequence_project_state.example.json
python3 ./scripts/generation_run_check.py ./agent_runtime/examples/generation_runs.example.jsonl
python3 ./scripts/source_registry_check.py .
```

用途：

- `extract_last_frame.py`：抽首帧 / 尾帧并输出观察记录骨架
- `prompt_lint_mvp.py`：检查 prompt 里是否泄漏内部控制词或残留占位符
- `sequence_project_state_check.py`：检查 sequence project state 结构
- `continuity_chain_check.py`：检查 sequence clips 之间的承接关系
- `generation_run_check.py`：检查生成尝试是否遵守单变量、重复失败升级和尝试预算规则
- `source_registry_check.py`：检查官方资料登记是否仍在有效期内

当前第四批已经新增一个 sequence 中段闭环脚本：

```bash
python3 ./scripts/apply_take_review_mvp.py /path/to/project
```

用途：

- 把 `05_runtime/take_review.json` 的结果回写进 `sequence_project_state.json`
- 在 clip 被接受时推进 `current_clip_id`
- 用上一条 clip 的 `observed_end_state` 更新下一条 clip 的 `planned_start_state`
- 同步刷新 `clip_contract.json`、`prompt_spec.json` 和下一轮 `take_review.json`
- 让 sequence state 从“状态记录”变成“中段驱动器”

当前还新增了一个最小 compiler：

```bash
python3 ./scripts/compile_shot_artifacts_mvp.py /path/to/project
```

用途：

- 从 `shot_brief + shot_manifest + continuity_state + sequence_project_state + clip_contract + prompt_spec`
  编译：
  - `first_frame_prompt.txt`
  - `last_frame_prompt.txt`
  - `video_prompt_seedance.txt`
  - `video_prompt_kling.txt`
- 保持最终 Seedance 的固定九段输出壳
- 把状态资产、组合关键帧、首尾帧 handoff、sequence opening source 真正压进最终 prompt
- 尽量避免把 runtime 内部字段名和文件路径直接泄漏给最终 Seedance 正文

当前 `video_delivery_packet` 的 review gate 也已经开始接项目级 QC：

- `prompt_lint_mvp.py`
- `sequence_project_state_check.py`
- `continuity_chain_check.py`

这意味着最后一道门不再只检查“文件有没有”，而会检查：

- 最终 Seedance prompt 是否保持 九段结构
- 是否泄漏内部控制词
- sequence state 是否结构有效
- continuation 链条是否还成立

最终进入真实渲染前，还可以执行：

```bash
python3 ./scripts/check_render_gate.py /path/to/project --gate video_delivery_packet
```

作用：

- 要求 `video_delivery_packet` 的 AI 审和人审都通过
- 要求 `delivery.status = ready_to_render`
- 再次复核：
  - `prompt_lint_mvp.py`
  - `sequence_project_state_check.py`
  - `continuity_chain_check.py`

这样“已经通过最终审核”和“现在这一刻仍然可安全渲染”会被区分开，避免人审后又偷偷污染 prompt 还继续放行。

如果想把这些检查聚成一份最终交付前总览，可以执行：

```bash
python3 ./scripts/generate_delivery_qc_report_mvp.py /path/to/project
```

产物：

- `06_delivery/final_qc_report.json`
- `06_delivery/final_qc_report.md`

用途：

- 汇总 review gate 状态
- 汇总 prompt lint 结果
- 汇总 sequence / continuity 检查结果
- 汇总关键交付文件是否存在
- 给出当前是否 `render_ready`

如果你手上已经有旧版项目包，而不是用当前 scaffold 新建的项目，可以先运行：

```bash
python3 ./scripts/migrate_legacy_project_package_mvp.py /path/to/legacy_project
```

作用：

- 备份旧版 `project_manifest.json`
- 补齐当前 runtime shell 所需的 `review / delivery / sequence` 文件
- 生成最小 `reference-index.md`
- 衔接当前 `project_status_mvp.py`、`generate_delivery_qc_report_mvp.py`、`check_render_gate.py`

如果旧项目包里的 `video_prompt_seedance.txt` 还是老格式，缺少当前固定九段壳，可以再运行：

```bash
python3 ./scripts/repair_seedance_prompt_shell_mvp.py /path/to/project
```

作用：

- 读取 `prompt_lint_mvp.py` 的结果
- 找出需要重编译的 `shot_xxx/video_prompt_seedance.txt`
- 用当前 compiler 重写这些镜头的最终 Seedance prompt
- 刷新 `video_packet.md`、`video_manifest.json`、`full_prompt_pack.md`

如果旧项目包本来已经做完前几阶段，只是 `review_gates` 还是空的，可以运行：

```bash
python3 ./scripts/backfill_review_history_mvp.py /path/to/project
```

作用：

- 根据现有剧本、资产、shot 包文件，回填：
  - `story_packet`
  - `asset_packet`
  - `shot_keyframe_packet`
- 在状态页里显示为：
  - `AI审=历史通过 / 人审=历史通过`

注意：

- 它不会伪造 `video_delivery_packet` 的最终审批
- 只回填“历史已具备这些产物”的事实

如果你不想每一步都自己记应该先跑哪个脚本，可以用一个最小推进器：

```bash
python3 ./scripts/advance_project_package_mvp.py /path/to/project
python3 ./scripts/advance_project_package_mvp.py /path/to/project --approve-human --reviewer user --note "ok"
```

作用：

- 读取当前 `project_manifest.json`
- 按 `current_stage` 选择下一步该跑的脚本
- 在合适的阶段自动：
  - 准备 packet
  - 发起 AI 审
  - 在你显式加 `--approve-human` 时完成人审放行
  - 到 `ready_to_render` 后触发 final QC / render gate

这批 sequence 能力现在已经开始接入主流水线：

- `run_agent_mvp.sh` 初始化项目后，会调用 `prepare_sequence_state_mvp.py`
- 如果项目是多镜头且 continuity 打开，默认会准备：
  - `05_runtime/sequence_project_state.json`
  - `05_runtime/clip_contract.json`
  - `05_runtime/prompt_spec.json`

并且这些 sequence 文件现在也会进入后续 packet 审查时的上游证据区：

- `prepare_review_request.py` 会把 sequence state / clip contract / prompt spec / take review 一并写进 `review_request.md`

当前第三批新增的 repo 级审查工具包括：

```bash
python3 ./scripts/content_audit_mvp.py .
python3 ./scripts/design_audit_mvp.py .
```

用途：

- `content_audit_mvp.py`：检查主控文件和主脑文件里是否残留过时的 GPT-first 话术或高风险 wording
- `design_audit_mvp.py`：检查当前 repo 的关键主控 / runtime / prompt / template 结构是否齐
