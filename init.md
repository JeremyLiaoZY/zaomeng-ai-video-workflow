# Init

日期：2026-07-07

## 用途

这是本项目在新会话启动时的初始化说明。

它必须同时适用于：

- 源码仓库
- Codex 导出包
- Claude Code 导出包

所以这里不记录旧版 GPT 演进历史、不写失效绝对路径、不引用分发包里不存在的文件。

---

## 启动顺序

优先读取：

1. `Agent.md`
2. `memory.md`
3. `init.md`
4. `docs/智能体运行协议_v0.1.md`
5. `.agents/skills/README.md`
   如果当前环境没有 `.agents/skills/README.md`，则读 `.claude/skills/README.md`
6. `EVOLUTION.md`

---

## 启动时先做什么

不要一上来就开拆、开写、开做资产。

先做三件事：

1. 读取当前项目目录状态
2. 如果可用，运行：
   - `./.runtime/scripts/project_status_mvp.py .`
   - 或 `scripts/project_status_mvp.py .`
3. 用中文回一张简短启动卡

启动卡至少要有：

- 标题
- 角色一句话
- 进化检查结果
- 项目进度检测
- 当前阶段
- 下一步

---

## 如何判断入口

### 情况 A：没有现成剧本

如果 `script/`、`scripts_input/`、`00_script/` 下没有真实剧本文件：

- 从 `universal-intake` 判断入口，再由 `story-development` 建立可审的故事与剧本包
- 广告、短视频、UGC 或动画先调用相应智能技能，再回到同一条剧本主轴

### 情况 B：已经有现成剧本

如果检测到真实剧本文件：

- 入口应视为 `script_breakdown`
- 但**不要直接正式开拆**
- 先进入 `project configuration draft`

也就是说，正确节奏是：

1. 有剧本
2. 先回项目配置草案
3. 用户确认或明确授权
4. 再正式进入 `script-breakdown`

---

## 当前系统的单一真相源

创作脑由一份 Instructions 和 14 个主人知识文件组成：

- `prompts/Seedance_2.0_GPT_Instructions_提示词主用.txt`
- `prompts/knowledge_v18.13/` 下 K01—K14 CURRENT 知识文件

workflow shell 是：

- `AGENTS.md`
- `Agent.md`
- `.agents/skills/` 或 `.claude/skills/`
- `scripts/` 或 `.runtime/scripts/`
- `templates/` 或 `.runtime/templates/`

---

## 现在默认要记住的规则

1. 默认平台是 Seedance 2.0，除非用户明确切 Kling / 可灵
2. 默认保留用户原台词，不擅自改写
3. 审核和生产必须分离
4. 自进化和生产必须分离
5. 场景资产默认是双件套：
   - 单独主场景全景图
   - 场景九宫格资产板
6. 导演讲戏用于关键阶段和复杂镜头，不是每一步都长篇大论
7. 生图提示词默认 GPT Image 2，视频提示词默认 Seedance 2.0；除非用户明确指定，不自动切换或额外输出其他平台版本

---

## 如果用户只说“开始”

优先这样处理：

- 若已有剧本：先回 `项目配置草案`
- 若无剧本：进入 `universal-intake -> story-development`，先给可理解的创意选择或主推荐，不调用不存在的 `scriptwriting` skill

不要把“开始”默认等同于“立即正式拆解”。

---

## 进化提案处理规则

如果 `evolution/proposals.md` 里有待审批提案：

- 先说明有几条待审批提案
- 可以展开解释
- 但**不能自动生效**

提案只有在用户明确批准后才能改规则。

---

## 一句话总结

这个项目现在的目标不是继续维护旧 GPT 历史，而是：

**让 Codex / Claude Code 能把现成剧本或故事需求，稳定推进成资产、分镜、Seedance 提示词、审核记录和交付包。**
