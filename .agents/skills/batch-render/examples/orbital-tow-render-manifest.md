# 标杆 · 填好的 render-manifest（《轨道拖车员：暴雨协议》ep01）

> 一份按 reference-index 排好、可直接驱动批量出图的出图状态机。波0 六张设定图无依赖、并行出；波1 的 storyboard-P05 把波0的图当参考图。这就是落 `images/render-manifest.json` 的成品。

```json
{
  "episode": "ep01",
  "model": "gpt-image-2",
  "model_limits": { "max_reference_images": 12, "aspect_ratios": ["2.39:1", "16:9", "9:16", "1:1"] },
  "waves": [
    ["char-001", "char-002", "scene-001", "prop-001", "prop-002", "prop-003"],
    ["storyboard-P05"]
  ],
  "assets": {
    "char-001": {
      "type": "character",
      "prompt_source": "assets/character-prompts.md#玛拉·沃斯",
      "prompt_fingerprint": "mara-v1-a3f9",
      "render_spec": "四视·面部特写+全身正/侧/背·纯白底·写实硬核工业科幻",
      "references": [],
      "output": "images/characters/char-001.png",
      "status": "done"
    },
    "char-002": {
      "type": "character",
      "prompt_source": "assets/character-prompts.md#DOT",
      "prompt_fingerprint": "dot-v1-7b21",
      "render_spec": "四视·纯白底·写实硬核工业科幻",
      "references": [],
      "output": "images/characters/char-002.png",
      "status": "done"
    },
    "scene-001": {
      "type": "scene",
      "prompt_source": "assets/scene-prompts.md#曙光九号·重力控制舱",
      "prompt_fingerprint": "ctrlroom-v1-c4e8",
      "render_spec": "场景主参考图（单图）·写实硬核工业科幻",
      "references": [],
      "output": "images/scenes/scene-001.png",
      "status": "done"
    },
    "prop-001": {
      "type": "prop",
      "prompt_source": "assets/prop-prompts.md#磁力扳手",
      "prompt_fingerprint": "wrench-v1-1d55",
      "render_spec": "四视·带比例参照·纯白底",
      "references": [],
      "output": "images/props/prop-001.png",
      "status": "done"
    },
    "prop-002": {
      "type": "prop",
      "prompt_source": "assets/prop-prompts.md#等离子切割器",
      "prompt_fingerprint": "cutter-v1-9a02",
      "render_spec": "四视·带比例参照·纯白底",
      "references": [],
      "output": "images/props/prop-002.png",
      "status": "done"
    },
    "prop-003": {
      "type": "prop",
      "prompt_source": "assets/prop-prompts.md#重力方向手柄",
      "prompt_fingerprint": "lever-v1-e6f3",
      "render_spec": "单帧/四视·纯白底",
      "references": [],
      "output": "images/props/prop-003.png",
      "status": "done"
    },
    "storyboard-P05": {
      "type": "storyboard",
      "prompt_source": "outputs/ep01/storyboard.md#P05",
      "prompt_fingerprint": "sbP05-v1-4c70",
      "render_spec": "线框分镜板·16:9·7宫格·草图风",
      "references": [
        "images/characters/char-001.png",
        "images/props/prop-001.png",
        "images/props/prop-002.png",
        "images/props/prop-003.png",
        "images/scenes/scene-001.png"
      ],
      "output": "images/storyboards/storyboard-ep01-P05.png",
      "status": "pending"
    }
  }
}
```

> 好在哪：① **两波拓扑分明**——波0 全是 `references: []` 的叶子并行出，波1 才出 storyboard。② **引用解析落地**——storyboard-P05 的 references 是 5 个**实际 PNG 路径**（玛拉 + 三道具 + 场景），不是 @编号，出图时直接当参考图喂模型。③ **状态齐全**——波0 done、storyboard 还 pending（参考图刚齐、待出），没有静默漏的。④ **文件名＝@编号**——`images/characters/char-001.png` 跟 reference-index 的 @char-001 一一对应，Seedance 出片凭 @ 直接取。
