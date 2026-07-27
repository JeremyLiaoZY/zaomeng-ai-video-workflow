---
name: video-manifest-template
description: 当你要为一次即梦 CLI 出片建/更新出片状态机时套它。填这个 JSON 骨架——逐条(每条 motion-prompt 成品)记 用的命令/@素材映射/model 参数/submit_id/输出路径/状态,落 videos/video-manifest.json。异步续查与增量幂等都靠它。
---

# video-manifest 母版(即梦 CLI 出片状态机)

落 `videos/video-manifest.json`。逐条一记,无波次(条间无依赖、平铺)。一条 ＝ 一个 motion-prompt 成品 ＝ 一次 multimodal2video ＝ 一条视频(条内的「镜头N」分镜写在 prompt 里、不外拆成多条)。submit_id 是异步续查的命门、必须落盘;inputs 填的是**已出素材的实际路径**(解引用后的 --image/--audio)。

```json
{
  "episode": "{{ep01}}",
  "provider": "dreamina-cli",
  "cli_version": "{{dreamina version 的 commit/版本}}",
  "defaults": { "model_version": "{{seedance2.0fast}}", "ratio": "{{21:9}}", "video_resolution": "{{720p}}", "session": {{0}} },
  "model_limits": "{{以 multimodal2video -h 为准:image<=9 / video<=3 / audio<=3, audio 2-15s, duration 4-15s, 1080p 仅 seedance2.0_vip}}",
  "units": {
    "{{ep01-P05}}": {
      "command": "{{multimodal2video}}",
      "prompt_source": "{{outputs/ep01/motion-prompts.md#P05}}",
      "prompt_fingerprint": "{{上游 motion-prompt 的指纹,判它改没改}}",
      "shot_count": {{这一条 prompt 内的镜头N数,1=一镜到底;仅记录,不改变 submit 次数}},
      "inputs": {
        "image": [{{"images/scenes/scene-001.png","images/characters/char-001.png","images/props/prop-001.png","images/storyboards/storyboard-ep01-P05.png"}}],
        "audio": [{{"audio/audio-006.mp3"}}],
        "video": [{{空数组＝无视频参考}}]
      },
      "params": { "model_version": "{{seedance2.0_vip}}", "duration": {{15}}, "ratio": "{{21:9}}", "video_resolution": "{{1080p}}", "session": {{0}} },
      "submit_id": "{{异步提交返回的 id,续查命门}}",
      "gen_status": "{{querying|success|fail}}",
      "fail_reason": "{{fail 时填具体原因}}",
      "output": "{{videos/video-ep01-P05.mp4}}",
      "is_sample": {{true 表示样片波先出的代表条}},
      "status": "{{pending|submitted|success|failed|stale}}"
    }
  }
}
```

## 写作要点

1. **粒度是「条」、不是「镜头」**:units 的 key 是出片单元——一个 motion-prompt 成品一条,一剧情点默认 1 条(整场一次出),文戏点拆条时 key 用 ep01-P05-u1/-u2。条内的「镜头N」分镜序列写在 prompt 里、由 Seedance 一次生成,绝不拆成多次 submit。shot_count 只是记录这条含几个镜头,不影响 submit 次数。
2. **submit_id 是异步命门**:multimodal2video 是异步任务,submit 后只拿到 submit_id + gen_status=querying;真出好要 `query_result --submit_id` 轮询。submit_id 不落盘,长批中断就续不上、只能重烧积分。每条 submit 完立刻写回 submit_id。
3. **inputs 填实际路径、不是 @编号**:把 motion-prompt 里的 @scene-001/@char-001/@audio-006/@分镜图 经 render-manifest/audio-manifest 解析成 images//audio/ 真实路径再填——这数组直接当 --image/--audio 喂 CLI。image≤9 / audio≤3,超了按职责删次要的、记一句。音乐不进 audio(走后期铺)。
4. **prompt 不抄进 manifest**:用 prompt_source 指回 motion-prompts.md 那条;manifest 只记执行状态 + 解析后的素材映射,不抄 prompt 正文(那边才是真相源)。真正喂 CLI 的 --prompt 是「三块散文去@、剔后期铺乐注脚」的产物,生成时现拼。
5. **status 多态**:`pending` 待出 / `submitted` 已提交在轮询(带 submit_id) / `success` 已出已下载 / `failed` 出了但失败(带 fail_reason) / `stale` 上游 prompt 或引用图改了需重出。判 submit 成功看 submit_id 在且 gen_status∈{querying,success},不靠 shell exit code。
6. **params 照 -h 卡**:model_version/duration/ratio/video_resolution 必须落在 `multimodal2video -h` 当前支持值;要 1080p → seedance2.0_vip,其余只 720p;duration 4-15。
7. **is_sample 标样片**:样片波先出的 1-2 条代表单元标 true,用户确认后再全量;全量条 false。
8. **prompt_fingerprint 管增量**:记上游 motion-prompt 指纹,下次比一比——没变且 success 就跳过,变了标 stale 重出。

## 自检(提交前/回填后过一遍)

- [ ] units 的 key 是「条/出片单元」粒度(一 motion-prompt 成品一条),不是逐镜;文戏拆条用 -uN。
- [ ] 每条 inputs.image/audio 都是真实可达的已出素材路径,image≤9、audio≤3。
- [ ] params 落在 `multimodal2video -h` 当前支持值(model/duration/ratio/分辨率匹配,1080p↔vip)。
- [ ] 每条 status 明确,failed 带 fail_reason,没有静默漏的;submitted 的都有 submit_id。
- [ ] output 路径 videos/video-<集>-P<NN>〔-uN〕.mp4,跟 motion-prompts 的出片单元对得上。
- [ ] manifest 没抄 prompt 正文/设定,只记执行状态 + 素材映射 + submit_id。
