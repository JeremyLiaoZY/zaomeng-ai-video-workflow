# AI 视频 Markdown 能力目录吸收审计

## 结论

用户截图中的能力方向整体有价值，但文件名数量不等于系统能力。截图没有公开
原仓库、正文和许可证，因此本项目不复制这些 Markdown；只把它们作为需求信号，
映射到当前五阶段生产链。

本轮采用“全覆盖、少重复”：

1. 已有 Skill 继续做唯一执行主人；
2. 稳定结构新增模板、Schema、校验和测试；
3. 易变平台资料进入来源注册表；
4. 单一风格、私有供应商和未验证诀窍保留为项目实验；
5. 身份、灵魂、品牌口号和外部人设不导入。

## 能力覆盖矩阵

| 截图能力组 | 涵盖的截图主题 | 本项目主人 | 决策 |
| --- | --- | --- | --- |
| 总导演与生产管线 | AI 漫剧导演、AI 视频生产管线、全流程规范、总控、视频提示词工作流、智能体工作流/技能总图 | `universal-intake`、`story-development`、五阶段托管编排器 | 已覆盖，禁止再建平行总控 |
| 小说与编剧 | 小说分析、小说转剧本、小说场景转设定图、动画执行编剧/主编剧 | `story-development`、`script-breakdown`、`scene-design` | 已覆盖；长文本事实继续保留来源位置 |
| 情绪结构 | 情绪爆发点、爆发点标定、情绪曲线、情绪节奏、情绪到镜头、视听外化词典 | `story-development`、`performance`、`camera`、`lighting`、`sound-design`、`storyboard` | 新增可审批 `emotion_curve`，禁止固定情绪词查表代替导演判断 |
| 分镜与连续性 | 短片分镜、故事板出图、节奏时间、镜间缝合/合并、画面视觉、导演级分镜 QA | `storyboard`、`camera`、`editorial-doctor`、`review`、`auto-edit` | 已覆盖；继续使用 SHOT_IR、transition contract 和独立审核 |
| 打戏与复杂动作 | Seedance 打戏、动作执行编剧、运镜设计、镜头和构图 | `storyboard`、`camera`、`performance`、K09/K10 | 新增可审批 `action_board` 与校验；不是现实格斗或特技指导 |
| 摄影、灯光和风格 | Seedance 灯光、电影级视觉风格、导演风格参考、运镜术语/备份库、风格滤镜、暗黑废土模板 | `camera`、`lighting`、`palette-design`、`reference-reconstruction` | 稳定语法进 Skill；具体风格只做项目 LOOK preset，不设全局默认 |
| 人物、场景和图片资产 | 动画主美人设/场景、人设物理描述、角色场景出图、API 生图 | `character-design`、`scene-design`、`prop-design`、`batch-render` | 已覆盖；未知 Agnes/API 不接入，真实调用受费用与授权门禁 |
| Seedance 编译与诊断 | 提示词规范、反灌水、故障诊断、平台审核词汇 | `motion-prompt`、`review`、K04/K14、平台来源注册表 | 已覆盖；平台词汇属动态来源，真实提交前复查 |
| 音频与文本 | TTS、文本人性化、情绪声音外化 | `audio-render`、`sound-design`、`performance`、`script-breakdown` | 已覆盖；人性化只用于可说文本，不污染结构字段 |
| 工具与导出 | ComfyUI 生图生视频、Markdown 转 Word、分镜合并输出 | provider adapter、`batch-render`、`video-render`、`auto-edit`、文档导出合同 | 只建立可选适配边界；没有真实工具和文件时不冒充执行 |
| Wiki 与记忆 | Wiki 结构、索引、日志、智能体记忆/中间层 | PROJECT_BIBLE、runtime manifest、Wiki 指针层、`EVOLUTION.md` | 新增 Wiki manifest 模板；Wiki 不覆盖正式真值或批准 |
| 智能体身份 | 身份定义、灵魂 | `AGENTS.md`、`Agent.md`、运行协议 | 保留本项目身份，不吸收外部人设、口号或品牌 |

## 新增的稳定合同

### 情绪曲线

`templates/story_engine/emotion_curve.template.json` 记录：

- 戏剧触发；
- 观众状态前后变化；
- 角色内部状态；
- 二到四个可观察行为；
- 摄影、表演、灯光、声音、剪辑和停留时长的上下文方案；
- 修订与人工批准。

它不宣称情感分析能批准剧作，也不把“悲伤=蓝光慢推”之类俗套写成固定规则。

### 动作板

`templates/shot_package/action_board.template.json` 记录：

- 稳定参与者、开场状态和资产引用；
- `CHOREOGRAPHY_FIRST`、`IMPACT_FIRST` 或 `HYBRID`；
- 每阶段的 actor、target、意图、动作、路径/接触、反应/反制；
- 受力结果、摄影观察、声音同步和可读终态；
- 轴线、接触几何、道具/损伤状态和人工批准。

它服务生成式影视预演，不是现实武器、格斗或特技安全方案。

## 外部来源与许可证策略

来源和使用边界登记在
`docs/external_capability_source_registry.json`。MIT/Apache 项目也不自动
复制；AGPL/GPL 项目只借鉴公开架构概念，除非未来单独完成依赖、分发和许可证
决策。

## 下一阶段，不在本轮冒充完成

- ComfyUI 真实本地 API 适配器和节点/模型许可证检查；
- OTIO 与具体 NLE 的真实往返测试；
- 可编辑的 Excalidraw 站位/动作画布；
- Wiki 自动增量摄入与检索服务；
- Word/PDF 真实导出和视觉 QA；
- 真实 Seedance 打戏双项目样片与付费平台证据。
