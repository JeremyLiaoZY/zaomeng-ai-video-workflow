# 平台资料登记与时效边界

last_verified: 2026-07-27

本文件只管理会随平台、地区、账号或产品界面变化的外部事实；它不是 Seedance 提示词模板，也不替代项目自己的创作规则。

## 证据标签

- `confirmed`：当前可见的一手公开资料直接支持。
- `volatile`：可能随 API、地区、账号、价格、模型版本或页面更新而变化；回答前必须复查。
- `field-observed`：创作者经验，不是平台承诺。
- `unverified`：尚未由一手资料确认，不能当作能力承诺。
- `internal`：本项目的工作流规则，不应伪装成官方事实。

## 一手资料

| 主题 | 来源 | 标签 | 使用边界 |
| --- | --- | --- | --- |
| Seedance 2.0 总体能力 | https://seed.bytedance.com/en/seedance2_0 | `confirmed` | 可说明文本、图像、音频、视频输入，以及参考、表演、光影与运镜控制方向；不据此推断某一 API surface 的字段或额度。 |
| 多模态参考、编辑、延长与输入上限 | https://seed.bytedance.com/en/blog/seedance-2-0-official-launch | `volatile` | 发布说明列出最多 9 图、3 视频、3 音频及自然语言指令；实际调用前必须按当前 surface 复查。 |
| 火山方舟提示词指南 | https://docs.volcengine.com/docs/82379/2222480?lang=zh；私有核验副本不随公开包分发 | `confirmed` | 用于核对八段公式、主体定义、任务推荐句式、分镜时序、素材配置、声音符号和常见问题。标题无冒号、导演分析字段和双模式属于本项目格式约定，不伪装成官方强制语法。 |
| BytePlus Seedance 2.0 同源提示词指南 | https://docs.byteplus.com/en/docs/modelark/2222480 | `confirmed` | 用于交叉核对高级公式、稳定主体标签、复杂视频时间轴、单镜主要运镜、风格/画质/约束和编辑/延长/拼接句式；适用项应在最终提示词中有语义覆盖，但官方没有要求造梦舱固定输出八栏目或默认展示检查回执。 |
| 火山方舟视频生成系列教程 | https://docs.volcengine.com/docs/82379/2291680?lang=zh | `volatile` | 涉及模型 ID、任务字段、首尾帧、文件引用和调用步骤时必须复查页面及当前账号能力。 |
| 可灵 Motion Brush | https://kling.ai/quickstart/how-to-animate-image-parts | `volatile` | 可将元素与运动描述配对，并用静态笔刷锁定区域；具体元素数量、可用模型和界面前必须复查。 |
| 可灵 Motion Control | https://kling.ai/quickstart/motion-control-user-guide | `volatile` | 身份参考与动作参考分别承担身份/动作职责；动作参考应清楚、稳定，实际版本、多人限制与镜头继承规则必须复查。 |
| 可灵首尾帧 | https://kling.ai/quickstart/ai-video-start-end-frames | `volatile` | 首尾状态应主题一致且动作可达；重大差异可能导致切换，具体支持能力必须复查。 |
| 可灵延长 | https://kling.ai/quickstart/ai-video-extension | `volatile` | 延长仅添加与原片主体/动作相关的新事件；可用时长和模式需在当前界面复查。 |
| 可灵摄影机控制 | https://kling.ai/quickstart/ai-camera-control-guide | `volatile` | 可作为运镜词汇与路径思考参考；控制项和当前模型支持度必须复查。 |
| Veo 提示词构成 | https://docs.cloud.google.com/vertex-ai/generative-ai/docs/video/video-gen-prompt-guide?hl=zh-CN | `confirmed` | 官方把提示拆为可选构成要素，不要求造梦舱固定输出全部标题；按实际任务选择主体、动作、场景、摄影、光线、时间发展、声音和负向约束。 |
| Veo 任务接口与模型能力 | https://cloud.google.com/vertex-ai/generative-ai/docs/video/generate-videos-from-text | `volatile` | 文本、图生视频、首尾帧、延长、声音、时长、语言、模型 ID 与 API 字段随具体模型和 surface 变化，真实提交前必须复查。 |
| 平台价格、额度、地区与模型 ID | 当前火山方舟 / BytePlus / 可灵官方控制台和价格页 | `volatile` | 不能从旧文档、博客或其他 provider 推断；回答时标注复查日期和具体 surface。 |
| 第三方 provider 行为 | provider 自身 API 文档 | `volatile` | 使用前复查；不作为 ByteDance / Volcengine 能力承诺，也不混写到本项目默认模型规则。 |

## 非一手线索与待核验声明

| 主题 | 来源 | 标签 | 使用边界 |
| --- | --- | --- | --- |
| “Seedance 2.5”能力、输入数量、单次时长与 4K 等声明 | 用户提供的私有本地创作者视频（不随公开包分发）；社区文章：https://developer.volcengine.com/articles/7662296461874298886 | `unverified` | 截至 2026-07-19 未找到 ByteDance Seed 或火山方舟一手产品文档确认，不改变造梦舱 Seedance 2.0 默认编译器、输入上限、时长或分辨率规则。可借鉴参考职责、低成本试跑、表演参考和后期工作方法，但不得把视频中的产品数字写成官方能力。 |

## 工作规则

1. 对外回答“能否调用、模型名、价格、上传数量、地区、首尾帧字段、授权限制”前，先查本表对应一手来源并复查。
2. 正式平台提示词不出现本表标签、URL、内部模型 ID 或平台研究笔记；API 参数与可复制提示词正文分离。
3. 社区示例只能帮助理解表达结构；不得当作官方语法或稳定能力保证。
4. 平台事实与项目创作能力分离：平台事实进本表，导演/资产/连续性规则进 v18.10 主脑与 workflow。
