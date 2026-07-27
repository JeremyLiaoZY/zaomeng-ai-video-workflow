# 造梦舱本地工作台

这是当前项目的本地半自动生产工作台。它直接读取项目文件与审核证据，不把界面状态冒充真实生成结果。

## 首次运行

```bash
python3 scripts/system_health_check.py
python3 workflow_mvp/server.py
```

打开 `http://127.0.0.1:8765`。

- 有项目时默认进入“项目总览”，先显示当前阶段、阻断项和建议下一步。
- 没有 `work/` 目录或可识别项目时，工作台会进入首次启动页，不会报错或停在加载遮罩。
- 首次启动页可以创建本地空白工程，也可以先在生成中心编译未绑定项目的任务草案。
- 上述操作不会自动调用 GPT Image 2、Seedance 2.0 或其他付费服务。

工作台读取的项目必须位于 `work/`，并包含 `05_runtime/project_manifest.json`。

## 当前界面

- 项目总览与制作路径
- 剧本、角色、资产、关键帧与媒体库
- 生成单元、内部镜头、正式提示词与引用关系
- 本地生成任务草案与真实边界说明
- 审核门禁、候选队列与返工记录
- “自动成片”中枢：供应商连接事实、持久队列、阻断项、本地剪辑与最终文件证据
- 独立生产画布和演化中心

## 为什么先做网页

- 不需要额外安装桌面框架
- 能直接复用现有 Python 脚本
- 方便后面继续接 LLM 编排、日志、状态机和文件浏览
- 真跑起来后，再包成桌面端也不晚

## 当前能力

- 自动发现 work/ 下已有项目
- `work/` 不存在或没有项目时显示可操作的首次启动页
- 已有项目默认进入总览，不再直接落入高密度资产库
- 首次启动可创建 `universal_intake` 本地项目结构；旧 `scriptwriting` 任务标签仅作兼容映射
- 展示角色、场景、道具、色板和组合关键帧真实图片
- 查看每项资产的介绍、提示词、版本和审核状态
- 区分生成单元和内部镜头
- 查看一个 Seedance 生成单元内的镜头1、镜头2、镜头3
- 为选中镜头推荐角色、场景、道具和关键帧引用
- 通过点击或拖拽把素材加入参考素材托盘
- 预览单镜头返工提示词
- 读取视频 manifest 和审核门禁
- 使用本机 Codex 认证安全调用 `gpt-image-2`，密钥不进入前端或仓库
- 缺图资产可由用户显式启动首张候选；有真实参考走 I2I，无参考走 T2I
- 首张候选与 AI / 人工退回共用“目标契约 -> 生成 -> VLM 可见状态复核 -> 最小修复”闭环
- 候选图保存在 `01_assets/candidates/`，最多自动尝试 3 次；第三次仍未通过时明确标记需要人工处理的资产、版本和失败原因，AI通过后仍需人工批准，批准前不覆盖正式资产
- 人工批准后归档旧正式图，再把候选提升到正式资产位
- 右侧检查器显示原文件路径，并可直接在访达中定位
- 项目总览可读取 `production_orchestrator` sidecar，显示五阶段的真实当前步骤、下一动作和精确人工阻断原因
- 工作台可安全暂停/恢复调度记录，不会因暂停修改阶段证据或调用付费生成
- 顶部“退出服务”只关闭当前造梦舱本地 HTTP 服务，不删除项目文件，也不终止其他 Python 或 Agent 进程
- 新增原生节点生产画布，提供“制作流 / 资产关系 / 镜头调度”三种模式
- 画布支持节点拖动、空白平移、光标中心缩放、自动排版、适应内容、缩略图、人工连线和真源检查器
- 画布节点只映射真实阶段、资产、分镜和视频任务；布局按项目保存到 `05_runtime/workbench_canvas_layout.json`，不会改写剧本、分镜或 manifest
- 画布布局保存带修订号冲突保护、输入范围限制和跨项目隔离
- 自动成片中枢以“可审核 MP4”为终点，明确排除自动发布
- 工作台可以建立/刷新 `05_runtime/provider_execution_queue.json`；该动作只写本地队列，外部调用数为 0
- 图片、视频、声音、FFmpeg 分别显示配置、适配器与可执行状态，不在前端显示密钥
- 真实供应商成功必须登记供应商任务号、真实下载文件和 SHA-256；FFmpeg 与 ffprobe 通过仍不冒充最终人工批准
- 视频/声音生成任务后各有独立审核任务；自动剪辑只依赖审核完成任务，不直接依赖“文件已下载”

保留的底层能力：

- 读取 `agent_runtime/task.template.json`
- 在网页里填写：
  - 项目名
  - 剧本路径
  - 输出目录
  - 镜头数
  - 目标模型
  - 是否需要资产 / 配音
  - 备注
- 自动生成任务 JSON
- 调用 `scripts/run_agent_mvp.sh`
- 初始化项目文件夹
- 初始化 `reference-index.md`
- 初始化 `render_manifest.json / audio_manifest.json / video_manifest.json`
- 初始化 `review_verdict.json`
- 初始化 `06_delivery/delivery_checklist.md`
- 准备独立送审请求 `review_request.md`
- 执行最小 packet 审核并回填 `review_verdict.json`
- 消化 `evolution/signals.jsonl` 为 `evolution/proposals.md`
- 独立 `/evolution` 演化中心展示结构化候选、评分解释、外部来源、内部样本、多方案、三层测试、人工裁决、版本和回滚证据
- 工作台人工裁决只追加 `evolution/decisions.jsonl`，不会自动修改 Skill、Knowledge 或生产文件

## 还没做的

- 调度器会确定下一个阶段和 Skill，但尚不会在网页服务器内自主启动 LLM 去写剧本、分镜或提示词
- 旧四包项目不会被自动改写为新五阶段；需要逐项目显式初始化 sidecar
- 没有授权真实服务和费用时，不会生成或伪造关键帧、音频或视频文件
- Seedance 2.0 与真实声音供应商目前只有统一操作契约，尚缺用真实账号核验后的 submit / query / cancel / download 适配器
- 还没有将五阶段的事件时间线做成完整的可视化追踪界面
- evolution 仍保持独立提案与人工批准，不由生产流程自动改规则；精确应用和回滚由独立 change manager 执行，不在生产工作流中偷偷触发
- 画布尚未提供多人协作、撤销历史、框选分组和画布内直接付费生成；右侧当前是真源检查器，不是假装已接入的聊天式 AI 导演

## 下一步骨架

当前壳子的下一步不是先做花哨界面，而是把项目目录和交接件补齐：

1. `story_packet`
2. `shot_packet`
3. `asset_packet`
4. `skill_packet`
5. `keyframe_packet`
6. `video_packet`

以及四个关键文件：

- `assets/reference-index.md`
- `01_assets/render_manifest.json`
- `03_audio/audio_manifest.json`
- `04_videos/video_manifest.json`

以及两个关键中间层：

- `director_talk_packet`
- `review_verdict`

这样后面无论接 Codex、Claude Code，还是接真正的渲染工具，都会更稳。

## 运行

```bash
python3 workflow_mvp/server.py
```

打开浏览器访问：

```text
http://127.0.0.1:8765
```

自动成片中枢也可从命令行做零成本检查：

```bash
python3 scripts/provider_execution_center_mvp.py doctor
python3 scripts/provider_execution_center_mvp.py simulate \
  --case both \
  --output-dir /tmp/zaomeng-provider-simulation
python3 scripts/provider_execution_center_mvp.py status \
  --project /path/to/project
```

`prepare` 只建立持久队列，不调用供应商：

```bash
python3 scripts/provider_execution_center_mvp.py prepare \
  --project /path/to/project \
  --mode real
```
