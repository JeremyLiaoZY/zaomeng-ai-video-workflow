---
name: orbital-tow-video-manifest
description: 当你要照一个填好的即梦 CLI 出片状态机来核 video-manifest 怎么写时翻它。取自《轨道拖车员：暴雨协议》同一部片,给两条出片单元——一条「一镜到底」prompt-only 简单场(P12 驾驶舱收尾)、一条「7 分镜 storyboard」复杂场(P05 重力舱战斗),正好是样片波「一简一繁」的两个代表。演示粒度=条不是镜头、@素材解引用成 --image/--audio、vip↔1080p、submit_id 落盘。
---

# video-manifest 标杆(《轨道拖车员》ep01)

对照 motion-prompt 标杆 `compiled-prompt-orbital-tow.md` 的样本 A / 样本 B —— 那两条成品在这里各对应一条出片单元。关键看:**P05 是「重力舱战斗」整场一条(prompt 里含镜头1–7),不是出 7 条**;**P12 是「驾驶舱收尾」一镜到底一条**。

```json
{
  "episode": "ep01",
  "provider": "dreamina-cli",
  "cli_version": "54f1bdf (2026-06-18)",
  "defaults": { "model_version": "seedance2.0fast", "ratio": "21:9", "video_resolution": "720p", "session": 0 },
  "model_limits": "multimodal2video -h:image<=9 / video<=3 / audio<=3, audio 2-15s, duration 4-15s, 1080p 仅 seedance2.0_vip",
  "units": {
    "ep01-P05": {
      "command": "multimodal2video",
      "prompt_source": "outputs/ep01/motion-prompts.md#P05",
      "prompt_fingerprint": "sha1:9c2f…(重力舱反击战整场三块散文)",
      "shot_count": 7,
      "inputs": {
        "image": [
          "images/scenes/scene-001.png",
          "images/characters/char-001.png",
          "images/characters/char-003.png",
          "images/storyboards/storyboard-ep01-P05.png"
        ],
        "audio": ["audio/audio-006.mp3"],
        "video": []
      },
      "params": { "model_version": "seedance2.0_vip", "duration": 15, "ratio": "21:9", "video_resolution": "1080p", "session": 0 },
      "submit_id": "550e8400-e29b-41d4-a716-446655440000",
      "gen_status": "success",
      "fail_reason": "",
      "output": "videos/video-ep01-P05.mp4",
      "is_sample": true,
      "status": "success"
    },
    "ep01-P12": {
      "command": "multimodal2video",
      "prompt_source": "outputs/ep01/motion-prompts.md#P12",
      "prompt_fingerprint": "sha1:4a7d…(驾驶舱收尾一镜到底三块散文)",
      "shot_count": 1,
      "inputs": {
        "image": [
          "images/scenes/scene-002.png",
          "images/characters/char-001.png",
          "images/characters/char-002.png"
        ],
        "audio": ["audio/audio-004.mp3", "audio/audio-005.mp3"],
        "video": []
      },
      "params": { "model_version": "seedance2.0", "duration": 12, "ratio": "21:9", "video_resolution": "720p", "session": 0 },
      "submit_id": "7b9c1f22-2c4e-4f8a-bb31-9d0e7f6a1c55",
      "gen_status": "success",
      "fail_reason": "",
      "output": "videos/video-ep01-P12.mp4",
      "is_sample": true,
      "status": "success"
    }
  }
}
```

## 对照学什么

1. **粒度是「条」、不是「镜头」**:P05 是重力舱战斗整场——motion-prompt 里它是一条含镜头1–7 的成品,这里就是 **1 条 submit、1 个 submit_id、1 个 .mp4**(`shot_count: 7` 只记录、不改变 submit 次数)。绝不拆成 7 条。P12 一镜到底 `shot_count: 1`。文戏点若 motion-prompt 拆了多条短单元,才会出现 ep01-Pxx-u1/-u2 多条。
2. **@素材解引用成 --image/--audio**:P05 的 motion-prompt @绑定(@scene-001 重力舱 / @char-001 玛拉 / @char-003 装甲无人机 / @分镜图 storyboard-ep01-P05 / @audio-006 台词)经 manifest 解析成 4 张 image + 1 条 audio 的实际路径——复杂场把 storyboard 走位图也当一张 --image 传。都 ≤9 / ≤3。
3. **vip ↔ 1080p**:P05 动作大场求最高规格 → `seedance2.0_vip` 才能上 `1080p`;P12 情绪长镜用 `seedance2.0`(非 vip)→ 只能 `720p`。这是 -h 卡死的硬约束,不是随便填。
4. **@标签不进 prompt、靠代称**:真正喂 CLI 的 --prompt 是三块散文去掉 @ 符号的产物(谁是玛拉、谁是装甲无人机靠文字代称说清),manifest 不抄 prompt 正文、用 prompt_source 指回去。音乐(段内鼓点动机 + 全片 BGM)不在 audio 里——走后期铺。
5. **submit_id 落盘**:两条都记了 submit_id——异步任务靠它 `query_result` 续查、断点不重烧。判 success 看 gen_status,不看 shell exit code。
6. **样片波**:这两条 `is_sample: true`,正是「一简(P12)一繁(P05)」先出给用户校参数的代表;确认后再铺开全片其余条(那些 is_sample: false)。
