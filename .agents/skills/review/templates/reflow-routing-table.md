---
name: reflow-routing-table
description: 当你拿到 verdict、要把每条 FAIL 按阶段+类别派回对应生成 skill 修时套它。给"哪类 FAIL → 回哪个 skill → 派什么活"的可填对照表与实例，直接照表派活、不必每次现想路由。
related_docs: verdict-schema.md, verdict-report-template.md
---

# 回流派活表：{{集数}} 第 {{N}} 轮

## 一、固定路由对照

| 阶段 | FAIL 类别 | 命中样态举例 | 回流 skill | 派活动作 |
|---|---|---|---|---|
| Stage 1 | 完整性 | 漏镜、漏节拍、蒙太奇/闪回被错误拆碎或漏拍 | `motion-prompt` | 对照讲戏本补镜、重排被拆碎的蒙太奇（分镜数它定）；仅走位画错才回 `storyboard` |
| Stage 1 | 节奏与气口（赶）| 一条塞太满（文戏≥3回合/塞建场+对白+动作+收尾）、动作默认6-8镜没标狂剪、无反应hold、段落/峰值收尾无落地 | `script-breakdown`（主）/ `motion-prompt` | 节奏意图错回 `script-breakdown`；分镜数/拆条/每镜时长/气口落地归 `motion-prompt`：镜数拆碎、气口被填满、末镜没落地都回 `motion-prompt`（它读 duration-pacing 拆条） |
| Stage 1 | 角色一致性 | 跨镜身份锚点漂移、群演被误当复用主体 | `storyboard` | 统一身份锚点、把一次性配角改文字描述去掉 @引用 |
| Stage 1 | 场景一致性 | 同场景跨镜环境/空间逻辑矛盾、关键道具不连续 | `storyboard` | 修正空间逻辑、续上关键道具 |
| Stage 1 | 光色一致性 | 跨镜光线方向/色调无理由突变 | `storyboard` | 续上光位与色调，或在剧本拆解里明确光色变化理由 |
| Stage 1 | 死引导（blocking）| 引用尚未生成的参考图 | `character-design` / `scene-design` / `prop-design` | 回拥有该资产的设计 skill 先把参考图生成出来；**或**回 `storyboard` 删掉死引用、改文字描述构图 |
| Stage 1 | 画风一致性 | 某资产图提示词没贴全片视觉风格基准、跨资产画风不一致 | `character-design` / `scene-design` / `prop-design` | 把同一段全片视觉风格基准嵌进该图提示词开头、重出 |
| Stage 1 | 死引导（blocking）| 提到剧本拆解里根本没有的角色/场景 | `script-breakdown` | 回剧本拆解补该角色/场景，或回 `storyboard` 删除该引用 |
| Stage 2 | 可跟随性 / Seedance 规范 | @双绑（同素材参考设定+画面内容重复@）/代称撞名/未指明用途、超 12 份、未分段长 blob 过长、按风险该补未补负向、叠互斥独立动作 / 无动机打架运镜 | `motion-prompt` | 重编提示词：@ 单绑按职责绑定并标用途（持久视觉素材参考设定先说明再绑一次、画面内容代称、台词/变体在画面内容描述清楚后再 @、音效原生不 @）；仅未分段单镜过长才压词数（分镜头序列靠镜头N分镜、整条跟动作走的不压）；负向按本镜风险 1–3 个补、不强制固定尾巴；一镜多动作只在叠互斥独立动作时回退，因果动作链不回退；一个主运镜 + 主体动作驱动的衔接运镜合法 |
| Stage 2 | Seedance 规范（blocking）| 场景主参考图被误用：多个场景塞进一张图、或一个场景另起多张打架的主图 | `motion-prompt` | 一个场景＝一张干净主参考图，该场景所有镜头都 @ 这一张当母版、不另起 |
| Stage 2 | Seedance 规范（blocking）| 分镜板/导演笔记被当作视频主参考 | `motion-prompt` | 改为只取干净画面帧当参考，去掉带箭头/分格/标注的板 |
| Stage 2 | 工艺质量 · 运镜 | 叠轴、相机品牌、速度百分比、后期术语 | `motion-prompt` | 收拢 `camera` 重写：单一主运镜、去品牌/百分比/后期词 |
| Stage 2 | 工艺质量 · 表演 | 情绪不可执行、微表情无约束 | `motion-prompt` | 收拢 `performance` 重写：物理动作化、微表情加约束收束 |
| Stage 2 | 工艺质量 · 灯光 | 只写"光线柔和"不具体 | `motion-prompt` | 收拢 `lighting` 重写：给方向/色温/质感 |
| Stage 2 | 工艺质量 · 声音 | 背景/环境/动作/对白语气缺位 | `motion-prompt` | 收拢 `sound-design` 重写：补四类音频与对白语气 |
| Stage 2 | 防漂移 | 未统一负向、未按 [该接] 续接、未锁身份、运动预算被抢 | `motion-prompt` | 统一负向锚定、分段按 beat-splitting [该接] 同时空续接 + 固定身份锚点、弱化抢预算的次要快速运动 |
| 合规 🔴 | 特定真实公众人物肖像/姓名（无授权）| 未授权使用特定公众人物的肖像或姓名 | `character-design`（参考图）`motion-prompt`（文字）| 提示确认授权，或改成不可辨认的原创形象 |
| 合规 🔴 | 版权 IP | IP 角色名/形象/复刻片段 | `script-breakdown` / `character-design`（角色）/ `scene-design`（场景）/ `prop-design`（法宝道具）| 角色名与形象改原创；标志性场景/法宝改原创；复刻片段改原创分镜 |
| 合规 🔴 | 政治/宗教/色情/未成年人/歧视/人身权利/虚假/犯罪教唆 | 见 compliance-checklist 各类 | 对应生成 skill | 从内容上移除或改写敏感元素；剧情设定层问题回 `script-breakdown` |
| 合规 🟡 | 平台误杀规避（不判 FAIL）| 暴露服装、动漫风、解剖场景 | `character-design` / `motion-prompt` | 软化以提通过率，标"非红线" |

## 二、本轮实际派活清单（从 verdict 的 reflow 抄填）

| 问题 ID | 镜头 | 回流 skill | 派活指令 | 状态 |
|---|---|---|---|---|
| {{S1-001}} | {{P12}} | {{scene-design}} | {{先生成青云文院主道场景参考图，或回 storyboard 删死引用}} | {{待派 / 修复中 / 待重审}} |
| {{S2-003}} | {{P05}} | {{motion-prompt}} | {{P05 叠了互斥独立动作，按动作节拍拆成镜头；若是因果动作链则保留不拆}} | {{待派}} |
| {{C-001}} | {{P14}} | {{motion-prompt}} | {{按合规弱化坠崖镜、去美化}} | {{待派}} |

## 三、重审约定

- 修完后由你重新派 film-reviewer，从 **Stage 1 起** 整体重审，不只验 FAIL 那条。
- 本轮为第 {{N}} 轮；上限 {{设定的最大轮次}} 轮。{{若达上限：}}已达上限 → 暂停自动循环，升级人工裁决，不无限往返。
- 三线全 PASS 且 blocking 为空 → 放行出图出片；否则继续。

---

## 写作要点

1. **谁用这张表**：导演用，不是 film-reviewer 用。审核者把 `reflow_to` 写进 verdict，导演照表派活。
2. **路由口径**：严守 SKILL.md [回流路由]——按阶段+类别，目标 skill 只在以下内（storyboard / motion-prompt / character-design / scene-design / prop-design / script-breakdown）。
3. **固定对照表**：第一张表是稳定知识，覆盖 Stage 1 / Stage 2 / 合规 🔴🟡 的典型 FAIL→skill 映射；可直接照用，本轮没命中的行删掉。
4. **死引导双出口**：指向未生成参考图 → 对应设计 skill（character/scene/prop-design）先生成或 storyboard 删引用；指向剧本没有的角色/场景 → script-breakdown 补或 storyboard 删。两条都写明，别只给一条。
5. **工艺四维**：运镜/表演/灯光/声音的工艺问题统一回 motion-prompt，由它收拢对应工艺 skill（camera/performance/lighting/sound-design）重写该维度，不直接派工艺 skill。
6. **本轮清单**：第二张表从 verdict 的 reflow 字段抄填，加"状态"列追踪；与 verdict JSON、报告三者编号对齐。
7. **重审与上限**：修完从 Stage 1 整体重审；设轮次上限、超限升级人工，不无限循环。
8. **先审后渲**：过审才放行出图出片，FAIL 不放行——这是回流存在的意义，省废算力。
9. **模板纪律**：`{{占位符}}` 替换后再用；本轮没命中的类别整行删除、保留命中的。
