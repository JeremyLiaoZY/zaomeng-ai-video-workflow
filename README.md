# 造梦舱 · AI 视频生产工作流

这是一个直接运行在 `Codex / Claude Code` 里的 AI 影视制作工作流项目，默认图像平台为 GPT Image 2，默认视频平台为 Seedance 2.0。

它的目标不是继续维护一堆旧版提示词包，而是把最新的 Seedance 2.0 主用规则、资产体系、分镜体系、审核门禁和自进化闭环，整理成一套能跑的生产系统。

## 安装

要求：Git、Python 3.11+。`jq` 只在部分 Shell 脚本创建项目时需要，
FFmpeg/ffprobe 只在本地剪辑或媒体检查时需要。

```bash
git clone https://github.com/JeremyLiaoZY/zaomeng-ai-video-workflow.git
cd zaomeng-ai-video-workflow
python3 scripts/system_health_check.py
```

Windows PowerShell 把 `python3` 改成 `python` 即可。完整的小白安装、首次项目和
常见错误处理见 [docs/GETTING_STARTED.md](docs/GETTING_STARTED.md)。

## 5 分钟本地预览

首次预览与零成本体检不会调用图片、音频或视频服务。

```bash
# 1. 先验证本地结构；夹具只写入临时目录
python3 scripts/system_health_check.py

# 2. 启动本地工作台
python3 workflow_mvp/server.py
```

然后打开 `http://127.0.0.1:8765`。

- 仓库里已有 `work/` 项目：默认先进入“项目总览”，显示真实阶段、阻断项和下一步。
- 公开裁剪包里没有项目：进入首次启动页，可先编译一份不花钱的创作草案，或创建一个本地空白工程。
- “创建本地项目”只建立目录与模板；它不调用模型、不产生媒体、不授权发布。
- API Key 只代表服务已配置，不代表允许付费生成。真实生成仍受费用开关、项目授权与审核门禁约束。

## 当前主用大脑

当前运行只使用以下 CURRENT 文件：

- `prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt`
- `prompts/knowledge_v18.13/` 下 K01—K14 CURRENT 知识文件

Instructions 负责总控、输出纪律和平台路由；K01—K14 分别承载：

- Seedance 2.0 视频提示词规则
- 剧本创作与剧本冻结规则
- 资产提示词规则
- 分镜、承接、声音、口型、复合运镜规则
- AI+实拍 / 参考视频规则
- `@char / @scene / @prop / @palette / @style` 资产引用协议

公开版只保留当前主用 Instructions 与 K01—K14，不包含历史部署包或私有表面
编译工具。

如果你已经有剧本，直接走 `script_breakdown`，不需要再先生成剧本。
但进入 `script_breakdown` 后，默认不是立刻开拆文件，而是先回一版 `项目配置草案`，确认导演视野、视觉风格、目标媒介、总时长与单元、画幅和全片视觉基准，再正式拆。

## 导演讲戏层

这套系统保留“导演思维讲戏”，但不是每一步都长篇讲一遍。

它的作用是先把意图钉死：

- 这一段到底在拍什么
- 观众该被什么情绪裹进去
- 人物怎么动
- 镜头为什么这样走
- 光和声音承担什么功能

使用原则是：

- 关键阶段先讲
- 复杂镜头再讲

默认适用：

- `script-breakdown`
- `motion-prompt`
- 复杂 `storyboard`
- 情绪戏、权力戏、对峙戏、揭示戏、复杂动作戏

典型节奏：

1. 先讲这一段为什么这样拍
2. 复杂群像先确认 `空间站位图`
3. 复杂情绪转折确认 `emotion_curve`
4. 打戏、追逐或碰撞确认 `action_board`
5. 再进入正式拆解、分镜或提示词编译

这些都是有修订号和人工批准状态的中间合同。正式平台提示词只吸收当前镜头
可见的自然语言位置、行为、接触、摄影、光和声音结果，不复制 ASCII、JSON、
内部 ID 或审批字段。情绪词不会自动绑定固定镜头；动作板也不是现实格斗、武器
或特技安全指导。

默认不适用：

- 每张普通资产卡
- 每个简单镜头
- 纯 manifest 或 runtime 文件

## 当前系统结构

- `AGENTS.md`
  顶层主控。定义工作流、模式、非协商规则。

- `Agent.md`
  项目助手的长期职责说明。

- `.agents/skills/`
  模块化技能卡，覆盖：
  - 剧本拆解
  - 人物 / 场景 / 道具资产
  - 声音设计
  - storyboard
  - motion-prompt
  - batch-render / audio-render / video-render
  - auto-edit：闭集选片、跨平台剪辑契约、FFmpeg 成片与最终剪辑送审
  - camera / performance / lighting / sound-design
  - review / evolution-engine / goal-creator / skill-builder
  - 情绪曲线、空间站位图和复杂动作板由现有专业 Skill 共同消费，不建立平行总控

- `.codex/agents/film-reviewer.toml`
  独立审核员。

- `.codex/agents/evolution-runner.toml`
  独立进化建议员。

- `agent_runtime/`（导出包里对应为 `.runtime/agent_runtime/`）
  任务模板和 schema。

- `scripts/`（导出包里对应为 `.runtime/scripts/`）
  可执行脚本，包括：
  - `run_agent_mvp.sh`
  - `scaffold_ai_video_project.sh`
  - `project_status_mvp.py`
  - `prepare_asset_packet.py`
  - `run_asset_stage_mvp.py`
  - `prepare_review_request.py`
  - `run_packet_review_mvp.py`
  - `approve_human_review.py`
  - `check_render_gate.py`
  - `prepare_video_stage_mvp.py`
  - `run_video_stage_mvp.py`
  - `auto_edit_bridge_mvp.py`
  - `evolution_runner_mvp.py`
  - `export_codex_bundle.sh`
  - `export_claude_bundle.sh`

- `templates/`（导出包里对应为 `.runtime/templates/`）
  项目包模板、packet 模板、manifest 模板，包括 `scene_blocking_map`、
  `emotion_curve`、`action_board` 和指针式 project Wiki。

外部开源项目只作为经登记的架构参考。许可证与使用边界见
`docs/external_capability_source_registry.json`；AGPL/GPL 项目不会被静默复制
进 Apache-2.0 公开包。ComfyUI、OTIO、Word/PDF 导出等均是可选适配边界，
未完成真实连接、许可证检查、文件输出和验证前不会显示为已执行。

## 相关开源项目

- [acrunu-fast-aicut](https://github.com/ksamwang/acrunu-fast-aicut)
  基于 LLM + VLM 的短视频素材分析、编排与 FFmpeg 成片系统，可作为造梦舱
  审核后 `auto_edit_job / edit_plan` 的可选下游执行端。两个项目独立维护、
  独立授权；Fast-AICut 使用 GPL-3.0，造梦舱不复制或捆绑其代码，目前也不把
  友情链接表述成已经完成 API 兼容验证。

## 运行模式

支持两种模式：

- `manual_render`
  生成剧本包、资产包、镜头包、视频提示词、审核结果，图 / 音 / 视频你手动出。

- `full_auto_render`
  在工具可用时，继续自动走出图、出声、出视频链路。

## 入口模式

支持三种入口：

- `entry_stage = auto`
  自动判断。
  - 有剧本文件 -> 进入 `script_breakdown`
  - 没有可用剧本 -> 进入 `universal-intake`，再按需要进入 `story-development`

- `entry_stage = script_breakdown`
  你已经有剧本，直接进入拆解和后续制作。

- `entry_stage = universal_intake`
  从点子、梗概、故事骨架、产品、参考或真实经历开始路由。

另外还支持一条 sequence 相关开关：

- `sequence_state_mode = auto | off | required`

推荐理解：

- `auto`：多镜头项目默认准备 sequence state
- `off`：保持轻量旧路线
- `required`：强制进入 sequence state 管理

## 独立送审

审核和生产是分开的。

生产阶段负责做 packet，审核阶段负责判：

- `stage_1` 做对了没有
- `stage_2` 做好了没有
- `compliance` 有没有踩红线

关键文件：

- `05_runtime/review_request.md`
- `05_runtime/review_verdict.json`
- `05_runtime/human_review.md`

默认节奏不是“做完就过”，而是：

1. 先产出 packet
2. AI 审
3. 人审
4. 人审通过后才进入下一阶段或开始渲染

如果你想看最小人审回填方式，直接看：

- `docs/人审最小协议.md`

渲染前还要再过一层状态检查：

- `asset_packet` 没有双通过，不允许出图
- `shot_keyframe_packet` 没有双通过，不应继续视频级渲染
- `final_edit_packet` 必须绑定已接受 Take、真实渲染证据并再次人审；结构模拟不能进入最终交付

资产这一站现在有一条快捷推进命令：

```bash
python3 ./scripts/run_asset_stage_mvp.py /path/to/project

# 导出包里对应：
# python3 ./.runtime/scripts/run_asset_stage_mvp.py /path/to/project
```

它会顺序执行：

1. 汇总 `asset_packet`
2. 准备 `asset_packet` 的 AI 审请求
3. 把项目状态推进到 `ready_for_ai_review`

当前资产层默认包括：

- `character-design`
- `scene-design`
- `prop-design`
- `palette-design`
- `sound-design`

## `@` 资产标签怎么理解

`@char / @scene / @prop / @palette / @style` 首先是工作流内部锚点。

它们的作用是：

- 在拆解、资产、分镜、提示词之间保持同一真相源
- 避免每一步都重新写一长串外貌和设定

但它们**不等于**所有下游生成器都能直接理解的万能语法。

所以：

- `manual_render` 下，可以由人根据 `reference-index`、提示词包和资产包手动对应
- `full_auto_render` 下，渲染层必须先把 `@` 标签解析成真实素材和路径，再提交给最终工具

## 首尾帧抽取辅助

如果你已经有一条 accepted clip，下一条又要更稳地承接它的真实结尾，可以使用：

```bash
python3 ./scripts/extract_last_frame.py /path/to/accepted_take.mp4 --emit-record
```

它会：

- 抽取最后一帧
- 同时给出一个 observation record 骨架
- 帮你把“上一条真实结束状态”更稳地交给下一条

镜头 / 关键帧这一站也有一条快捷推进命令：

```bash
python3 ./scripts/run_shot_stage_mvp.py /path/to/project

# 导出包里对应：
# python3 ./.runtime/scripts/run_shot_stage_mvp.py /path/to/project
```

它会顺序执行：

1. 汇总 `shot_packet` 和 `keyframe_packet`
2. 准备 `shot_keyframe_packet` 的 AI 审请求
3. 把项目状态推进到 `ready_for_ai_review`

视频包这一站也有同样的推进动作：

```bash
python3 ./scripts/prepare_video_stage_mvp.py /path/to/project
python3 ./scripts/run_video_stage_mvp.py /path/to/project
python3 ./scripts/prepare_review_request.py /path/to/project video_delivery_packet
python3 ./scripts/run_packet_review_mvp.py /path/to/project --packet-type video_delivery_packet
python3 ./scripts/approve_human_review.py /path/to/project video_delivery_packet --reviewer user --note "ok to render"

# 导出包里对应：
# python3 ./.runtime/scripts/prepare_video_stage_mvp.py /path/to/project
# python3 ./.runtime/scripts/run_video_stage_mvp.py /path/to/project
# python3 ./.runtime/scripts/prepare_review_request.py /path/to/project video_delivery_packet
# python3 ./.runtime/scripts/run_packet_review_mvp.py /path/to/project --packet-type video_delivery_packet
# python3 ./.runtime/scripts/approve_human_review.py /path/to/project video_delivery_packet --reviewer user --note "ok to render"
```

## 独立自进化

自进化也和生产分开。

流程：

1. 用户明确纠正 -> `evolution/signals.jsonl`
2. `evolution-runner` 消化 -> `evolution/proposals.md`
3. 用户审批
4. 批准后再改规则

关键文件：

- `EVOLUTION.md`
- `evolution/signals.jsonl`
- `evolution/proposals.md`

## 快速开始

1. 填 `agent_runtime/task.template.json`
   - 导出包里对应：`.runtime/agent_runtime/task.template.json`
2. 设定：
   - `workflow_mode`
   - `entry_stage`
   - `source_script_path`
   - `target_project_dir`
3. 运行：

```bash
./scripts/run_agent_mvp.sh /path/to/task.json

# 导出包里对应：
# ./.runtime/scripts/run_agent_mvp.sh /path/to/task.json
```

如果项目是多镜头，并且 continuity 打开，初始化后还会自动准备：

- `05_runtime/sequence_project_state.json`
- `05_runtime/clip_contract.json`
- `05_runtime/prompt_spec.json`

并且这层不会只停在初始化：

- `review_request` 现在也会把 sequence state / clip contract / prompt spec / take review 带进送审依据里

如果你想先看启动状态卡，可以运行：

```bash
python3 ./scripts/project_status_mvp.py .

# 导出包里对应：
# python3 ./.runtime/scripts/project_status_mvp.py .
```

## 工作流回归测试

项目提供了一条不调用真实图像、音频或视频模型的本地端到端烟测。它会在临时目录中验证：

- 剧本 -> story packet -> AI 审核；
- 自动资产铺稿、资产绑定与 asset packet 审核；
- sequence state 初始化、首尾帧编译、连续性检查与 shot/keyframe 审核；
- 最终官方八段 Seedance prompt 的真实资产引用、主体定义和声音符号；
- video packet 通过 AI 审后，仍必须被人审门禁拦住才能渲染。

```bash
python3 ./tests/smoke_workflow_e2e.py
```

这条测试只验证工作流和交接件，不会声称已经生成真实媒体文件。

## 场景资产双件套

场景资产默认不是只做一张图。

标准交付是两件：

- `主场景全景图`
  用来锁住这个场景的母版机位、整体光线、空间关系和后续复用基准。
- `场景九宫格资产板`
  用来锁入口、反打、主活动区、关键机位、人物动线和空间连续性。

能复用多镜头的场景，默认两件都要有；只有一次性、极简单、不会复用的场景，才可以按需简化。

## 状态资产层与组合关键帧层

当剧情会改变人物、场景或道具状态时，不要继续只复用基础干净资产。

现在建议把资产链理解成：

1. 角色主资产
2. 场景双件套
3. 道具主资产
4. 状态资产层
   - 角色状态变体
   - 场景状态变体
   - 道具状态变体
5. 组合关键帧层
   - 人物在场景中的站位
   - 道具落点
   - 视线关系
   - 镜面关系

首帧 / 尾帧应建立在这些层之上，而不是把明显已经变化的剧情状态重新画回基础干净版。

## 许可证与公开范围

历史无关的公开候选采用 Apache-2.0。除非文件另有说明，许可证覆盖候选包中的代码、Skills、模板、文档、当前 Instructions 和 K01—K14 CURRENT Knowledge。

公开候选不包含真实项目、用户媒体、个人记忆、演化账本、外部 vendor、研究截图、历史 Prompt 归档或旧发布压缩包。第三方平台与模型名称仅用于兼容性说明，不代表品牌授权或隶属关系。
