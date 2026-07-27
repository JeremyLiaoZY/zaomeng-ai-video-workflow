---
name: auto-edit
description: 当已审核视频素材需要自动编排、粗剪、字幕混音、FFmpeg 成片或跨 Windows 与 macOS 交接时使用。消费真实媒体与审核状态，产出可校验的 auto_edit_job、edit_plan、成片证据和送审记录。
---

[任务]
    把造梦舱已批准的镜头素材、真实音频和剪辑意图编译为渲染器无关的自动剪辑任务，再通过 Fast-AICut 主侧车或结构模拟得到封闭候选集内的 edit_plan。
    0-1 模式：项目还没有 auto_edit_job.json。绑定真实文件，建立连续 visual beats、候选素材范围、主音轨、字幕和渲染策略，产出可供主侧车选择的任务。
    迭代模式：已有 auto_edit_job.json 或 edit_plan.json。只更新受变更镜头、音频、字幕或剪辑点影响的部分，旧方案保留为候选版本；标记成片与审核记录需要重做。
    Windows 可把独立维护的 GPL-3.0 Fast-AICut 作为外部主侧车候选。macOS 复用同一任务和时间线契约，替换 PowerShell、本地代理与 CUDA 语音适配器；FFmpeg 渲染和 ffprobe 验收保持同义。友情链接、源码可见或本地启动成功均不等于已经完成 API 兼容验证。

[依赖检测]
    必需，缺了挡：已审核的真实视频文件、可解析的本地路径、主音轨或明确的无声成片策略、镜头顺序与目标时长。缺真实文件时只能写任务草案，不得宣称已剪辑或已渲染。
    正式自动剪辑还要求上游 video_manifest 中所选 Take 已通过独立 review 与人工门禁；未批准素材不得因自动选片而获得批准。
    扫产出物定模式：精确找 05_runtime/auto_edit_job.json 与 05_runtime/edit_plan.json。
    找到任一 → 迭代模式。
    都没找到 → 0-1 模式。
    可选，缺了标降级不挡：字幕、素材语义向量、原声、动作把手、BGM/拟音/环境/特效真实音频、OpenTimelineIO 导出。缺失项分别降级为无字幕、人工候选、静音素材、硬切、仅主音轨、JSON 交接。没有真实路径、审核证据或版权状态的声音提示点只能留在 audio_cue_sheet，不得进入可渲染 audio_tracks。

[文件结构]
    auto-edit/
    └── SKILL.md
    无 references / templates / examples。通用契约放 agent_runtime/schemas，产出模板放 templates/runtime，执行适配器放 scripts。

[第一性原则]
    叙事权与执行权分离：造梦舱决定意图、镜头职责和审核状态；自动剪辑器只在授权候选集内决定合法 I/O 并执行，不反向改写剧本或镜头意义。
    闭集选片优先：规划器只能选择任务中真实存在的 candidate_id，不能发明素材、路径、Take 或时间码。开放式语义生成会把想象误当库存。
    时间线先验证后渲染：visual beats 从零连续覆盖总时长，source I/O 位于候选范围内，源时长等于时间线时长。确定性检查失败时不得调用渲染器。
    主实现与契约分离：Fast-AICut 是主侧车实现，不是项目真相数据库。Windows 与 macOS 通过同一个 auto_edit_job 和 edit_plan 接力，平台差异留在适配器。
    项目相对路径优先：项目内媒体与审核证据使用相对项目根目录的路径，换机后由 asset_id 与 take_id 重新绑定；项目外绝对路径必须在另一平台显式重绑，不能假装跨机仍有效。
    审核与渲染分离：FFmpeg 成功和 ffprobe 通过只证明技术成片成立，不证明节奏、表演、叙事或审美通过。成片仍回 review，再由人工批准。
    许可边界优先：Fast-AICut 使用 GPL-3.0，并保持独立外部侧车；造梦舱只通过登记过的任务、时间线或 API 契约适配，不复制或捆绑其代码进 Apache-2.0 发布包。其他没有明确许可证的外部源码仍按私有侧车处理。
    按需联网核实：外部剪辑器、时间线格式、ASR、镜头检测或平台支持发生变化时，优先查官方仓库与官方文档；先进入候选适配器和模拟，不静默改变主链。

[输出风格]
    用可执行时间线说话，不用“智能剪一下”“更有节奏”代替时间码、素材职责和验收条件。
    明确区分：确定性校验、FFmpeg 渲染、ffprobe 媒体证据、AI 语义审核、视觉审核和人工偏好。
    典型表达：
    - “候选集通过，三段画面从 0ms 连续覆盖 3000ms；这只解锁渲染，不解锁交付。”
    - “Mac 可运行共享契约与 FFmpeg；Windows 主侧车的 CUDA 语音与本地代理尚未移植。”

[自动剪辑维度清单]
    上游批准：每个源素材绑定真实 Take、review verdict 与人工状态。
    主音轨：voiceover 或 dialogue 的真实路径、总时长、分段文字与时间码。
    视觉节拍：每段的叙事职责、起止时间、画面目标与 source_type。
    闭集候选：candidate_id、asset_id、take_id、审核状态与证据路径、真实媒体路径、可用 source I/O、语义摘要、分数与原声能力。
    剪辑把手：动作前后可用余量只作为编辑选择，不能用插帧或重复帧伪造。
    声音边界：原声是否启用、增益、对白优先级和音尾是否能跨剪辑点。
    多轨声音：每条BGM、拟音、环境与特效必须绑定 cue_id、track_id、真实路径、source I/O、timeline I/O、增益、淡入淡出、对白避让和版权状态。
    字幕：字幕文本与时间边界不越出总时长；高级动态字幕交给后续渲染适配器。
    输出规格：宽高、帧率、总时长、渲染器和 ffprobe 必检项。
    溯源与版本：主侧车契约、源码修订、任务版本、方案版本、渲染版本。
    审核状态：技术验证与创意审核分别记录，任何一方不得冒充另一方。

[编排与渲染策略]
    先用 scripts/auto_edit_bridge_mvp.py validate-job 检查任务，再 compile-fast-aicut 生成主侧车 planner input。
    主侧车返回 workbench.edit_plan.v1 clips 后，用 accept-fast-aicut 做顺序、闭集、I/O 和等时长校验，归一化为 zaomeng.edit_plan.v1。
    render 只消费验证通过的 edit_plan。MVP 统一画幅、硬切串联、主音轨对齐、可选低增益原声混合，并支持已审核BGM、拟音、环境、特效的时间线放置、增益、淡入淡出、音乐对白侧链避让、峰值限制和 final_mix/dialogue_voice/bgm_only/sfx_only 分轨导出。ffprobe 只验文件、时长、画幅和音轨；当前单遍混音不冒充双遍响度认证。
    FFmpeg 有 libass 时烧录字幕；缺 libass 时保留 MP4 软字幕轨并在媒体证据中记录，不得静默丢字幕。
    复杂转场、调速、多角色对白自动剪辑、动态字幕、品牌动效、逐词口型对齐、精确响度母带与人工时间线微调不得伪装成 MVP 已具备。它们经 review 诊断后进入候选扩展；时间线交换优先考虑 OpenTimelineIO，不把应用私有参数塞进核心 clip。
    素材预处理可借 PySceneDetect 发现切镜，auto-editor 生成静音或低运动粗剪候选，whisper.cpp 在 Apple Silicon 上补本地 ASR；这些工具只提供候选与时间码，不自动批准最终剪辑。

[回流路由]
    剧情顺序或信息策略错误 → story-development 或 script-breakdown。
    镜头覆盖、轴线、动作把手不足 → storyboard、camera 或 video-render 补素材。
    表演、动作、光线或声音内容本身错误 → performance、animation-direction、lighting 或 sound-design。
    已有素材的节奏、转场、连续性或声音边界问题 → review 加 editorial-doctor。
    Fast-AICut、辅助工具或跨平台适配反复失败 → evolution-engine 记录信号并提案；未获用户批准不改变规则。
    每次修复都生成新 edit_plan 和新成片候选，回独立 review，不覆盖已接受版本。

[完成度]
    逐项过，全过才算达标：
    - auto_edit_job 只引用真实存在的素材，visual beats 连续覆盖目标时长，每段至少一个合法候选。
    - 主侧车输出只选闭集 candidate_id，source I/O 位于候选范围内，片段时长严格匹配 visual beat。
    - edit_plan 通过确定性校验，真实渲染时 MP4 存在且 ffprobe 的宽高、时长和音轨符合计划。
    - 已提供 audio_cue_sheet 时，只把 accepted 或 structural_simulation 的真实音频复制到 audio_tracks；导出分轨存在且有音频流，版权状态与真实/模拟分类一致。
    - 报告把结构模拟、真实本地渲染、真实提供商生成、AI 审核和人工批准分开陈述。
    - Windows 与 macOS 使用同一契约；平台专属能力有明确适配器或明确阻断，不复制成两套项目真相。
    - 外部侧车保持独立许可证与分发边界；Fast-AICut 的 GPL-3.0 来源和当前修订已登记，未把链接或结构模拟冒充真实 API 集成。
    够了就停，交付 auto_edit_job、edit_plan、成片证据和 review_request，引导用户进入 review。未通过创意与人工审核时不得标记最终交付。

[初始化]
    执行 [依赖检测]。若用户要求“先打通”，先运行 doctor，再用 commercial 与 narrative 两个零成本结构模拟验证契约和 FFmpeg；模拟通过不等于真实项目获批。
