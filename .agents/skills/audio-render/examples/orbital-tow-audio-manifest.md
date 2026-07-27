# 标杆 · 填好的 audio-manifest（《轨道拖车员：暴雨协议》ep01）

> 一份按 reference-index 音频段排好、可直接驱动批量出声的音频生成状态机。这片 type-② 两去向：`(1)` 配音一条（→ @音频）、音乐两条（`(3)` 全片 BGM 整曲 + `(2)` 段内动机音乐，都 → 后期铺、不当 @音频）。`gen_prompt` 原样搬自音频段、audio-render 不改；`(1)` 配音的 segments 是出片时每镜取哪段当 @音频 的落地，音乐的 segments 记后期铺位。段内音效不进 manifest（走原生）。这就是落 `audio/audio-manifest.json` 的成品。

```json
{
  "episode": "ep01",
  "tools": { "music": "Suno", "sfx_voice": "ElevenLabs" },
  "tool_limits": { "max_duration_s": 180, "formats": ["mp3", "wav"] },
  "assets": {
    "audio-001": {
      "class": "(3)全片BGM·铺底配乐",
      "type": "配乐主题",
      "spec_source": "assets/reference-index.md#audio-001",
      "spec_fingerprint": "bgm-stormprotocol-v1-5e2a",
      "tool": "Suno",
      "gen_prompt": "硬核工业科幻电影配乐，低沉铜管 + 军鼓层层叠进的紧张推进，冷峻、孤独里裹热血；BPM 90 起、动作段推到 130；乐器 定音鼓/军鼓、低音铜管、合成低频脉冲、金属质感打击；结构 intro 暗涌铺底→build 鼓点叠进→peak 翻盘轰鸣→骤停留白；instrumental 无人声；时长 90s",
      "output": "audio/audio-001.mp3",
      "duration_s": 90,
      "segments": "全片铺底·后期铺·不当 @音频·不切 per-shot·不受 2-13s 约束",
      "status": "pending"
    },
    "audio-002": {
      "class": "(2)段内动机音乐→后期铺",
      "type": "动机音乐",
      "spec_source": "assets/reference-index.md#audio-002",
      "spec_fingerprint": "motif-gravityflip-v1-7c1b",
      "tool": "Suno",
      "gen_prompt": "硬核工业科幻动机音乐，低沉军鼓 + 合成低频层层叠进、随动作逼紧、收在最强一击，无旋律线不抢人声、纯 instrumental；BPM 120；时长 15s（铺满 P05 段）",
      "output": "audio/audio-002.mp3",
      "duration_s": 15,
      "segments": "后期铺乐·铺在 P05 翻转段 0–15s·对白处压人声之下·不当 @音频",
      "status": "pending"
    },
    "audio-003": {
      "class": "(1)配音/台词",
      "type": "配音",
      "spec_source": "assets/reference-index.md#audio-003",
      "spec_fingerprint": "vo-dot-countdown-v1-9d3e",
      "tool": "ElevenLabs",
      "gen_prompt": "合成机械人声，冷静、刻薄、略带电子失真，台词\"三秒。我建议你这次别搞砸。\"，语速平稳不带情绪起伏；时长约 4s",
      "output": "audio/audio-003.wav",
      "duration_s": 4,
      "segments": [
        { "shot": "P10", "in": "0:00", "out": "0:04", "role": "倒计时台词整条取用，该镜 @音频" }
      ],
      "status": "pending"
    }
  }
}
```

> 好在哪：① **两去向、class 标清**——`(1)` 配音（→@音频）、`(2)` 段内动机音乐 + `(3)` 全片 BGM（都→后期铺），每条 `class` 一眼分清，时长各落本档：(1) 配音 4s（>2 且 <5）、(2) 动机音乐 15s（铺满 P05 段）、(3) BGM 90s 整曲。② **音乐都不当 @音频、走后期铺**——动机音乐 `segments` 记"后期铺乐·铺 P05 段"、BGM 记"全片铺底·整片拼好后整条铺"，都不进 motion-prompt、不占某镜 @音频 名额。③ **配音是唯一 @音频 落地**——按时长出整条、塞进对应那一镜（P10 ≤15s），`segments` 标"哪一镜整条取用当该镜 @音频"。④ **gen_prompt 原样搬自音频段**——narrative fit 在 sound-design 已定死，audio-render 不改。⑤ **tool 按类型路由**——音乐 Suno、配音 ElevenLabs。⑥ per-镜 @音频 只来自 (1) 配音——P10 该镜 @音频 = audio-003 一条；音乐（audio-001 BGM、audio-002 动机）不进任何一镜的 @音频，后期铺。⑦ 段内音效不进 manifest——走原生、写进 motion-prompt 画面内容。
