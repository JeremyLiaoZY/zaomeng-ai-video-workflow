---
name: render-manifest-template
description: 当你要为一次批量出图建/更新出图状态机时套它。填这个 JSON 骨架——记录波次顺序 + 每个资产的提示词出处/参考图/输出路径/状态，落 images/render-manifest.json。引用解析与增量幂等都靠它。
---

# render-manifest 母版（出图状态机）

落 `images/render-manifest.json`。`waves` 是拓扑排序后的出图波次（后出的靠前面的当参考图）；`assets` 是每张图的完整记录。`references` 填的是**已出图的实际路径**，出图时当参考图传给模型——这就是 @ 引用在出图层的落地。

```json
{
  "episode": "{{ep01}}",
  "model": "{{gpt-image-2}}",
  "model_limits": { "max_reference_images": {{12}}, "aspect_ratios": [{{"2.39:1","16:9","9:16"}}] },
  "waves": [
    [{{"char-001","scene-001","prop-001"}}],
    [{{"storyboard-P05"}}]
  ],
  "assets": {
    "{{char-001}}": {
      "type": "{{character|scene|prop|storyboard}}",
      "prompt_source": "{{assets/character-prompts.md#角色名}}",
      "prompt_fingerprint": "{{上游提示词的指纹/哈希，用来判它改没改、要不要重出}}",
      "render_spec": "{{出图要求，如 四视·纯白底·写实硬核工业科幻}}",
      "references": [{{空数组＝叶子无依赖}}],
      "output": "{{images/characters/char-001.png}}",
      "status": "{{pending|done|failed|blocked|stale}}"
    },
    "{{storyboard-P05}}": {
      "type": "storyboard",
      "prompt_source": "{{outputs/ep01/storyboard.md#P05}}",
      "prompt_fingerprint": "{{…}}",
      "render_spec": "{{线框分镜板·16:9·N宫格·草图风}}",
      "references": [{{"images/characters/char-001.png","images/scenes/scene-001.png"}}],
      "output": "{{images/storyboards/storyboard-ep01-P05.png}}",
      "status": "{{pending}}"
    }
  }
}
```

## 写作要点

1. **waves 是拓扑排序结果**：波0 全是 `references: []` 的叶子（角色/道具/纯空场场景）；有 references 的（同源生成的场景、storyboard）排进后面的波。一个资产只能出现在它所有依赖都靠前的波里。
2. **references 填实际路径、不是 @编号**：把提示词里的 `@char-001` 解析成 `images/characters/char-001.png` 再填——出图时这数组直接当参考图喂模型。数量超 `max_reference_images` 就按职责删次要的、并在该行记一句。
3. **status 五态**：`pending` 待出 / `done` 已出 / `failed` 出了但失败（带原因）/ `blocked` 依赖失败被卡 / `stale` 上游提示词改了需重出。没有「静默没出」——每个该出的资产都得有明确一态。
4. **prompt_fingerprint 管增量**：记上游提示词的指纹，下次跑比一比——没变且 done 就跳过，变了标 stale 重出、并把引用它的下游一起标 stale。
5. **output 路径＝images/<类型>/<@编号>.png**：文件名用 @编号，跟 reference-index 一一对应；storyboard 多集加 ep 前缀（storyboard-ep01-P05.png）。
6. **一处真相**：manifest 只记「出图执行状态」，不抄提示词正文（用 prompt_source 指过去）、不抄 reference-index 的设定（那边才是资产真相源）。

## 自检（出图前/回填后过一遍）

- [ ] waves 合法：每个资产的 references 全部出现在更靠前的波；没有循环依赖。
- [ ] 每个 references 项都是真实可达的已出图路径（或该资产在更前的波待出），数量 ≤ max_reference_images。
- [ ] 每个资产 status 明确，failed/blocked 带原因，没有静默漏的。
- [ ] output 路径符合 images/<类型>/<@编号>.png，与 reference-index 的 @编号 对得上。
- [ ] manifest 没抄提示词正文/设定，只记执行状态 + 指向。
