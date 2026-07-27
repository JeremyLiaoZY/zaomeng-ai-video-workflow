# 造梦舱快速上手

这份说明只讲公开版的安装、启动与第一个项目。零成本体检和项目骨架不会调用
图片、音频或视频供应商，也不会自动发布内容。

## 1. 准备环境

最低要求：

- Git
- Python 3.11 或更高版本

按需安装：

- `jq`：使用 Shell 项目脚手架时需要
- FFmpeg 与 ffprobe：本地剪辑、字幕、混音和媒体证据检查时需要
- Codex 或 Claude Code：希望由智能体按仓库协议持续推进项目时使用

先确认 Python：

```bash
python3 --version
```

Windows PowerShell 通常使用：

```powershell
python --version
```

## 2. 下载项目

macOS、Linux：

```bash
git clone https://github.com/JeremyLiaoZY/zaomeng-ai-video-workflow.git
cd zaomeng-ai-video-workflow
```

Windows PowerShell：

```powershell
git clone https://github.com/JeremyLiaoZY/zaomeng-ai-video-workflow.git
cd zaomeng-ai-video-workflow
```

## 3. 先做零成本体检

macOS、Linux：

```bash
python3 scripts/system_health_check.py
```

Windows：

```powershell
python scripts/system_health_check.py
```

体检中的固定样片是临时结构模拟。它们检查路由、状态、门禁和文件契约，不代表
真实平台已经生成图片、音频或视频，也不代表创意获得批准。

## 4. 打开本地工作台

macOS、Linux：

```bash
python3 workflow_mvp/server.py
```

Windows：

```powershell
python workflow_mvp/server.py
```

浏览器打开：

```text
http://127.0.0.1:8765
```

如果提示 `Address already in use`，说明 8765 端口已有程序占用。可以换一个
端口：

```bash
WORKFLOW_MVP_PORT=8766 python3 workflow_mvp/server.py
```

Windows PowerShell：

```powershell
$env:WORKFLOW_MVP_PORT="8766"
python workflow_mvp/server.py
```

然后访问 `http://127.0.0.1:8766`。

## 5. 创建第一个项目

最简单的方法是在工作台首次启动页点击“创建本地项目”。它只建立目录、模板和
状态文件，不会调用付费服务。

macOS 或 Linux 也可以使用命令行：

```bash
./scripts/scaffold_ai_video_project.sh ./work/my-first-project 3
python3 scripts/project_status_mvp.py ./work/my-first-project
```

其中 `3` 表示预留三个生成单元，不等于强制三个成片镜头。

## 6. 在 Codex 或 Claude Code 中使用

把整个仓库目录作为工作区打开，不要只打开某一个 Prompt 文件。智能体需要读取
顶层运行协议、Skill、Schema、模板与审核规则。

第一次可以直接这样说：

```text
先按仓库启动协议检查状态。我想做一条 15 秒的产品短视频，
目前只有产品信息，没有剧本。先走零成本方案，不调用付费生成。
```

已有剧本时：

```text
读取我提供的剧本，先给项目配置草案，确认后再进入正式拆解。
不要改写我原有对白。
```

已有素材并希望自动剪辑时：

```text
先登记真实视频和审核状态，准备 auto_edit_job 与 edit_plan。
没有真实文件或人工批准时不要声称已经成片。
```

## 7. 应该看到什么

正常工作流会逐步形成：

1. 故事与文学剧本包
2. 导演拆解、站位、情绪、动作与正式镜头计划
3. 人物、场景、道具、色板和关键帧资产
4. 图片与视频生成任务、真实候选和审核证据
5. 自动剪辑计划、技术成片证据和最终人工审核

每个阶段的 AI 检查与人工批准分开。结构校验通过不等于创意正确，真实文件存在
也不等于允许发布。

## 8. 费用与发布边界

- API Key 存在只表示服务已配置，不表示允许消费。
- 真实图片生成需要全局费用开关与项目授权同时成立。
- 视频、声音、剪辑和发布仍分别受真实工具、权限、费用与审核门禁约束。
- 工作台默认终点是“可审核成片”，不是自动公开发布。

## 9. 常见问题

### 缺少 jq

macOS：

```bash
brew install jq
```

Ubuntu/Debian：

```bash
sudo apt-get install jq
```

Windows 可以先通过工作台创建项目，或在 WSL/Git Bash 中安装 `jq`。

### 缺少 FFmpeg

不做本地剪辑时可以暂时不安装。需要自动剪辑和媒体检查时再按系统包管理器安装，
然后运行：

```bash
ffmpeg -version
ffprobe -version
```

### 不知道下一步

在仓库根目录运行：

```bash
python3 scripts/project_status_mvp.py .
```

或直接让 Codex / Claude Code：“检查当前项目阶段，告诉我下一步，并在零成本边界
内继续执行。”
