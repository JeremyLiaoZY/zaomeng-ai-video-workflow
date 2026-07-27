---
name: audio-manifest-template
description: 当你要为一次批量出声建/更新音频生成状态机时套它。填这个 JSON 骨架——每条 type-② 音频的 class(1配音/台词2-5s→@音频·2音乐〔段内动机+全片BGM〕→后期铺)/gen-prompt 出处/工具/输出/时长/段用（配音记喂哪几镜当@音频；音乐记后期铺位）/状态，落 audio/audio-manifest.json。段内音效不进 manifest（走原生）。平铺无波次。
---

# audio-manifest 母版（音频生成状态机）

落 `audio/audio-manifest.json`。音频之间无依赖，所以**没有波次**——`assets` 直接平铺。`gen_prompt` 搬自 reference-index 音频段（narrative fit 在 sound-design 已定死，这里不改）。每条按去向分类、`class` 标清：`(1)` 配音/台词 2–5s——当 @音频，`segments` 是每镜取哪段当 @音频 的落地映射；`(2)` 音乐（段内动机音乐 + 全片 BGM）——不当 @音频、后期铺，`segments` 记后期铺位（动机铺哪段 / BGM 全片铺）。段内音效不进 manifest（走原生、写进 motion-prompt 画面内容）。

```json
{
  "episode": "{{ep01}}",
  "tools": { "music": "{{Suno}}", "sfx_voice": "{{ElevenLabs}}" },
  "tool_limits": { "max_duration_s": {{180}}, "formats": [{{"mp3", "wav"}}] },
  "assets": {
    "{{audio-001}}": {
      "class": "{{(1)配音/台词→@音频 | (2)段内动机音乐→后期铺 | (3)全片BGM→后期铺}}",
      "type": "{{配音 | 角色·动机主题 | 全片BGM配乐主题}}",
      "spec_source": "{{assets/reference-index.md#audio-001}}",
      "spec_fingerprint": "{{gen-prompt 指纹/哈希，判规格改没改、要不要重出}}",
      "tool": "{{Suno|ElevenLabs，定死一个}}",
      "gen_prompt": "{{从音频段搬来的工具就绪提示词，原样、不改}}",
      "output": "{{audio/audio-001.mp3}}",
      "duration_s": {{12}},
      "segments": [
        { "shot": "{{P05}}", "in": "{{0:03}}", "out": "{{0:12}}", "role": "{{该镜 @音频}}" }
      ],
      "status": "{{pending|done|failed|stale}}"
    },
    "{{audio-002}}": {
      "class": "(3)全片BGM·铺底配乐",
      "type": "配乐主题",
      "spec_source": "{{assets/reference-index.md#audio-002}}",
      "spec_fingerprint": "{{gen-prompt 指纹/哈希}}",
      "tool": "Suno",
      "gen_prompt": "{{全片 BGM 工具就绪提示词，原样搬，时长=全片时长}}",
      "output": "{{audio/audio-002.mp3}}",
      "duration_s": {{90}},
      "segments": "全片铺底·后期铺·不当 @音频·不切 per-shot",
      "status": "{{pending|done|failed|stale}}"
    }
  }
}
```

## 写作要点

1. **平铺无波次**：音频无 @ 依赖，`assets` 直接平铺，没有 batch-render 那种 `waves`，也没有 `blocked` 状态。
2. **class 标清·卡时长**：每条标 `(1)` 配音/台词→@音频 / `(2)` 音乐（段内动机 + 全片 BGM）→后期铺。`duration_s`——(1) 配音 >2 且 <5；(2) 音乐：动机按要铺那段（≤13s 量级）、BGM 整曲（全片时长）。(1) 配音超界退回 sound-design 改规格。段内音效不进 manifest（走原生）。
3. **gen_prompt 搬自音频段、不在这里改**：narrative fit（怎么贴剧情）在 sound-design 定死了，manifest 只搬规格 + 记执行状态。规格还薄（一句描述）就退回 sound-design 设计，别在这硬凑。
4. **tool 定死一个**：音乐 → Suno、音效/配音 → ElevenLabs，按音频段定的来，别一条两个工具都填。
5. **segments 按类填**：(1) 配音标"哪几镜各取哪段"，出片时按 `in/out` 取段当该镜 @音频，一镜 @音频 ≤3、@素材总 ≤12 别超；(2) 音乐的 `segments` 记后期铺位——动机音乐填"铺哪镜哪段·后期铺·不当@音频"、全片 BGM 填"全片铺底·整片拼好后整条铺·不当@音频"、不占某镜 @音频 名额。
6. **status 四态**：`pending` 待出 / `done` 已出 / `failed` 出了但失败（带原因）/ `stale` 音频段 gen-prompt 改了需重出。没有静默漏的。
7. **output＝audio/<@编号>.<ext>**：文件名用 @编号、跟 reference-index 音频段一一对应，Seedance 出片凭 @ 取声。

## 自检（出声前/回填后过一遍）

- [ ] 每条标了 `class`（(1)配音 / (2)音乐），`duration_s`：(1) 配音 >2 且 <5、(2) 音乐〔动机按要铺那段·BGM 整曲〕；(1) 配音超界的已退回 sound-design、没硬填。
- [ ] 每条 gen_prompt 是工具就绪的（风格/情绪/BPM/乐器/结构/时长 齐，不是一句薄描述），tool 定死一个。
- [ ] (1) 配音的 segments 标清哪几镜各取哪段、每镜 @音频 ≤3；(2) 音乐的 segments 记后期铺位（动机铺哪段 / BGM 全片铺）、不当 @音频、不占某镜名额。
- [ ] 每条 status 明确，failed 带原因，没有静默漏的。
- [ ] output 是 audio/<@编号>.<ext>，与 reference-index 音频段编号对得上。
- [ ] manifest 没自己改 gen_prompt（narrative fit 归 sound-design，这里只搬 + 记状态）。
