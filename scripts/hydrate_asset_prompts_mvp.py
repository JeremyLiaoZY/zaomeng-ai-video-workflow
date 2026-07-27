#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


SPEAKER_STOPWORDS = {
    "内景", "外景", "特写", "字幕", "旁白", "画面", "动作", "镜头", "近景", "远景", "中景"
}
AUTO_REFERENCE_MARKER = "由资产层自动铺稿器生成"
AUTO_PLACEHOLDER_NAMES = {"主角", "主要场景", "关键剧情道具"}
PROP_CANDIDATES = [
    "湿信封", "信封", "旧信", "独普洗发油", "药瓶", "洗发油", "独普", "银盘", "银勺", "婚书", "水晶柜", "书信",
    "手杖", "镜子", "托盘", "钥匙", "手机", "文件", "梳子", "瓶", "刀", "盒", "杯", "枪"
]
PROP_ALIAS_GROUPS = [
    {"湿信封", "旧信", "信封", "书信"},
    {"独普洗发油", "洗发油", "独普", "瓶"},
]


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def is_scaffold_text(text: str) -> bool:
    stripped = text.strip()
    if not stripped:
        return True
    scaffold_markers = [
        "角色名：",
        "场景名：",
        "道具名：",
        "## character_001",
        "## scene_001",
        "## prop_001",
        "### char-001 · 角色名",
        "### scene-001 · 场景名",
        "### prop-001 · 道具名",
        "```text\n\n```",
    ]
    if any(marker in stripped for marker in scaffold_markers):
        return True
    if (
        "# Composition Keyframe Packet" in stripped
        and re.search(r"(?m)^- composition_count:\s*$", stripped)
        and re.search(r"(?m)^- blocking_strategy:\s*$", stripped)
        and re.search(r"(?m)^- first_last_frame_dependency_strategy:\s*$", stripped)
        and re.search(r"(?m)^- state_variant_dependency_strategy:\s*$", stripped)
    ):
        return True
    return False


def is_stale_auto_text(text: str) -> bool:
    return AUTO_REFERENCE_MARKER in text and any(name in text for name in AUTO_PLACEHOLDER_NAMES)


def load_optional_text(path: Path) -> str:
    return read_text(path) if path.exists() else ""


def extract_title(script_text: str) -> str:
    match = re.search(r"(?m)^Title:\s*(.+)$", script_text)
    return match.group(1).strip() if match else ""


def extract_logline(script_text: str) -> str:
    match = re.search(r"(?ms)^Logline:\s*(.*?)(?=^Full script:|\Z)", script_text)
    return match.group(1).strip() if match else ""


def extract_speakers(script_text: str) -> list[str]:
    speakers = []
    for item in re.findall(r"【([^】]+)】", script_text):
        cleaned = item.strip()
        if cleaned in SPEAKER_STOPWORDS:
            continue
        if "｜" in cleaned:
            continue
        if cleaned not in speakers:
            speakers.append(cleaned)
    return speakers


def extract_declared_characters(script_text: str) -> list[str]:
    """Read named roles from an optional ``Characters:`` section.

    Dialogue-only extraction misses silent characters, which is especially
    harmful at the asset stage: a character can be visually essential without
    speaking.  Keep the parser deliberately narrow so prose bullets elsewhere
    are not mistaken for roles.
    """
    match = re.search(r"(?ms)^Characters:\s*(.*?)(?=^Full script:|\Z)", script_text)
    if not match:
        return []
    characters: list[str] = []
    for line in match.group(1).splitlines():
        role = re.match(r"^\s*[-*]\s*([^：:\n]{1,40})\s*[：:]", line)
        if not role:
            continue
        name = role.group(1).strip()
        if name and name not in characters:
            characters.append(name)
    return characters


def extract_characters(script_text: str) -> list[str]:
    characters = extract_declared_characters(script_text)
    for speaker in extract_speakers(script_text):
        if speaker not in characters:
            characters.append(speaker)
    return characters


def extract_scenes(script_text: str) -> list[dict]:
    scenes = []
    seen = set()
    for block in re.findall(r"【([^】]+)】", script_text):
        if "｜" not in block:
            continue
        parts = [part.strip() for part in block.split("｜")]
        if len(parts) < 2:
            continue
        location = parts[1]
        time_text = parts[2] if len(parts) >= 3 else ""
        key = (location, time_text)
        if key in seen:
            continue
        seen.add(key)
        scenes.append({"name": location, "time": time_text or "待确认", "raw": block})
    return scenes


def infer_props(script_text: str, logline: str) -> list[str]:
    source = f"{logline}\n{script_text}"
    found: list[str] = []
    for prop in PROP_CANDIDATES:
        overlaps_existing = any(prop in existing or existing in prop for existing in found)
        alias_group = next((group for group in PROP_ALIAS_GROUPS if prop in group), set())
        alias_already_found = bool(alias_group and any(existing in alias_group for existing in found))
        if prop in source and not overlaps_existing and not alias_already_found:
            found.append(prop)
    return found[:6]


def normalize_text(value: str) -> str:
    return re.sub(r"[\s_\-./\\]+", "", value).lower()


def bind_assets_to_shots(project_dir: Path, asset_manifest: dict) -> dict:
    """Seed only missing per-shot bindings from real registered project assets.

    A production agent can later replace these lightweight text matches with a
    richer breakdown decision. The important part is that the compiler never
    has to guess from a project-wide asset list when a shot already names its
    role, set, or prop.
    """
    records = {
        "character_assets": asset_manifest.get("characters", []),
        "location_assets": asset_manifest.get("locations", []),
        "prop_assets": asset_manifest.get("props", []),
    }
    changes = {key: 0 for key in records}
    for shot_dir in sorted((project_dir / "02_shots").glob("shot_*")):
        manifest_path = shot_dir / "shot_manifest.json"
        brief_path = shot_dir / "shot_brief.md"
        if not manifest_path.exists() or not brief_path.exists():
            continue
        manifest = read_json(manifest_path)
        inputs = manifest.setdefault("inputs", {})
        brief_blob = normalize_text(brief_path.read_text(encoding="utf-8"))
        for input_key, items in records.items():
            existing = [str(item) for item in inputs.get(input_key, []) if str(item).strip()]
            if existing:
                continue
            matched = []
            for item in items:
                asset_id = str(item.get("asset_id", "")).strip()
                name = str(item.get("name", "")).strip()
                if not asset_id:
                    continue
                if normalize_text(asset_id) in brief_blob or (name and normalize_text(name) in brief_blob):
                    matched.append(asset_id)
            if matched:
                inputs[input_key] = list(dict.fromkeys(matched))
                changes[input_key] += len(inputs[input_key])
        write_json(manifest_path, manifest)
    return changes


def infer_palette(script_text: str, logline: str, title: str) -> str:
    blob = f"{title}\n{logline}\n{script_text}"
    tags = []
    if any(word in blob for word in ["雨", "暴雨", "雨后"]):
        tags.append("冷蓝雨光")
    if any(word in blob for word in ["晨", "晨光", "清晨"]):
        tags.append("暖金晨光")
    if any(word in blob for word in ["宫廷", "庄园", "贵族"]):
        tags.append("金粉贵族高光")
    if any(word in blob for word in ["夜", "高塔", "黑影"]):
        tags.append("冷黑压迫阴影")
    return " + ".join(tags[:3]) if tags else "灰蓝环境光 + 单一情绪点亮色"


def build_reference_index(characters: list[str], scenes: list[dict], props: list[str], palette_name: str) -> str:
    lines = [
        "# reference-index（由资产层自动铺稿器生成）",
        "",
        "## 全片视觉风格基准",
        "",
        "### 调色板",
        f"- 主色：{palette_name}",
        "- 辅色：",
        "- 点缀色：",
        "- 禁用色：",
        "",
        "### 画风",
        "- 类型：写实电影感",
        "- 质感：真实皮肤、真实发丝、真实材质",
        "- 时代 / 世界观：按当前剧本设定",
        "",
        "### 光逻辑",
        "- 主光方向：按场景入口与主活动区稳定建立",
        "- 对比关系：按当前剧本气氛建立柔和或硬质反差",
        "- 色温倾向：由场景时间段决定",
        "- 空气感：保留场景真实空气与情绪氛围",
        "",
        "### 一段可直接进提示词的文字",
        f"- {palette_name}",
        "",
        "## 角色",
        "",
    ]
    for idx, name in enumerate(characters, start=1):
        anchor = f"char-{idx:03d}"
        lines.extend(
            [
                f"### {anchor} · {name}",
                f"- 短串：{name}",
                f"- 密版：围绕 {name} 的当前剧情身份继续细化",
                f"- 白底标准资产板：01_assets/characters/{anchor}.md",
                f"- 脸部资产：01_assets/characters/{anchor}.md",
                f"- 妆造资产：01_assets/characters/{anchor}.md",
                f"- 动作资产：01_assets/characters/{anchor}.md",
                "- 状态变体：",
                "- 色板引用：palette-001",
                f"- 参考图位置：01_assets/characters/{anchor}.md",
                "- 状态：新增",
                "- 出现集：ep01",
                "",
            ]
        )
    lines.extend(["## 场景", ""])
    if not scenes:
        scenes = [{"name": "主要场景", "time": "待确认", "raw": ""}]
    for idx, scene in enumerate(scenes, start=1):
        anchor = f"scene-{idx:03d}"
        lines.extend(
            [
                f"### {anchor} · {scene['name']}",
                f"- 短串：{scene['name']}",
                f"- 密版：围绕 {scene['name']} 的当前剧情空间继续细化",
                f"- 主场景全景图：scene-{idx:03d}_master.md",
                f"- 场景九宫格资产板：scene-{idx:03d}_nine_grid.md",
                "- 状态变体：",
                "- 角度变体：",
                f"- 锚定资产：scene-{idx:03d}_master.md",
                "- 场内可被拿走 / 移走 / 打翻 / 打开的物件：",
                "- 关键机位：",
                "- 色板引用：palette-001",
                f"- 参考图位置：01_assets/locations/scene-{idx:03d}_master.md",
                "- 状态：新增",
                "- 出现集：ep01",
                "",
            ]
        )
    lines.extend(["## 道具", ""])
    for idx, prop in enumerate(props or ["关键剧情道具"], start=1):
        anchor = f"prop-{idx:03d}"
        lines.extend(
            [
                f"### {anchor} · {prop}",
                f"- 短串：{prop}",
                f"- 密版：围绕 {prop} 的剧情功能继续细化",
                f"- 道具资产板：01_assets/props/{anchor}.md",
                "- 状态变体：",
                "- 持物 / 接触关系：",
                "- 色板引用：palette-001",
                f"- 参考图位置：01_assets/props/{anchor}.md",
                "- 状态：新增",
                "- 出现集：ep01",
                "",
            ]
        )
    lines.extend(
        [
            "## 组合关键帧",
            "",
            "> 当前项目尚未声明独立组合关键帧层；如后续出现复杂站位、镜面关系或首尾帧难稳定承接，再补 comp-001。",
            "",
            "## 色板",
            "",
            "### palette-001 · 全片基准色板",
            "- 类型：全片",
            f"- 主色：{palette_name}",
            "- 辅色：",
            "- 点缀色：",
            "- 中性色：",
            "- 禁用色：",
            "- 材质映射：",
            "- 光照映射：",
            "- 文件位置：01_assets/palettes/palette-001.md",
            "",
        ]
    )
    return "\n".join(lines) + "\n"


def build_character_prompt(anchor: str, name: str, title: str, logline: str) -> str:
    return (
        f"## {anchor}\n\n"
        f"- asset_id: @{anchor}\n"
        "- purpose: lead or recurring role identity\n\n"
        "```text\n"
        f"任务与输出规格：使用GPT Image 2为{name}生成一张可复用的9:16白底角色DESIGN_MASTER，单一角色、固定四视图版式、无文字。\n"
        f"主体与结构：基于《{title or '当前项目'}》和剧情主线《{logline or '按剧本当前主线'}》锁定同一人物身份、年龄感、脸部、发型、体型、服装、鞋履和基本气质；四个视图必须是同一张脸、同一妆造和同一身材比例。\n"
        "构图：上方40%为正脸胸像和侧脸胸像；下方60%为正面全身造型参考和从后脑勺到鞋底完整入镜的背面全身参考。\n"
        "光线与材质：纯白或极浅灰摄影棚背景，均匀柔光，真实皮肤纹理、真实发丝、自然服装厚度、褶皱与接触阴影。\n"
        "禁止与验收：不要多人合照、不要重复人物、不要裁掉背面头部或鞋履、不要改变四格身份，不要文字、Logo、水印或UI。\n"
        "```\n\n"
    )


def build_scene_prompt(anchor: str, scene: dict) -> str:
    return (
        f"## {anchor}\n\n"
        f"- asset_id: @{anchor}\n"
        "- purpose: master + nine grid\n"
        "- master_scene_required: yes\n"
        "- nine_grid_required: yes\n\n"
        "```text\n"
        f"任务与输出规格：使用GPT Image 2为场景《{scene['name']}》分别生成可复用主场景全景图与九宫格摄影覆盖板，时间段为{scene['time']}；两张图承担不同资产职责，不混成海报。\n"
        "空间结构：锁定入口、出口、主活动区、左右关系、纵深、家具与障碍、人物进出动线和可达摄影机位置。\n"
        "光线与材质：主光方向、色温、天气、空气状态、墙地面与关键材质保持一致；每个角度必须来自同一个可拍摄空间。\n"
        "禁止与验收：无人物、无人影、无背影、无镜中人物；不要改变门窗和家具结构，不把情绪完成帧当基础资产，不要文字、Logo、水印或UI。\n"
        "```\n\n"
    )


def build_prop_prompt(anchor: str, prop: str) -> str:
    return (
        f"## {anchor}\n\n"
        f"- asset_id: @{anchor}\n"
        "- purpose: hero or story prop\n\n"
        "```text\n"
        f"任务与输出规格：使用GPT Image 2为道具《{prop}》生成一张可复用白底或极浅灰底结构资产图，单物体完整入镜。\n"
        "主体与结构：锁定外形轮廓、长宽比例、正反面结构、材质、颜色、握持位置、开合方式、功能部件和当前状态。\n"
        "构图与光线：根据结构使用正面、侧面、背面、45度或局部特写，真实均匀棚拍光，保留极淡接触阴影。\n"
        "禁止与验收：无人物、无手、无剧情场景、无烟雾遮挡，不混入多个状态，不变形、不复制，不生成随机文字、Logo、水印或UI。\n"
        "```\n\n"
    )


def build_palette_prompt(palette_name: str) -> str:
    return (
        "# Palette Prompts\n\n"
        "## palette-001\n\n"
        "- asset_id: @palette-001\n"
        "- purpose: full-project palette baseline\n\n"
        "```text\n"
        f"建立全片基础色板：{palette_name}。要求后续角色、场景、道具和镜头光线围绕这一基准展开，避免颜色系统漂移。\n"
        "```\n"
    )


def build_composition_prompt() -> str:
    return (
        "# Composition Prompts\n\n"
        "## comp_001\n\n"
        "- asset_id: comp-001\n"
        "- purpose: reserved for later complex blocking\n\n"
        "```text\n"
        "当前项目暂未强制独立组合关键帧层；如果后续镜头出现复杂站位、镜面关系、遮挡关系或首尾帧难以稳定承接，再补具体组合关键帧提示词。\n"
        "```\n"
    )


def build_character_card(anchor: str, name: str, title: str) -> str:
    return (
        "# 角色资产卡\n\n"
        "## 基本信息\n\n"
        f"- 资产 ID：`{anchor}`\n"
        f"- 角色名：{name}\n"
        f"- 剧情身份：来自《{title or '当前项目'}》的当前主要角色\n"
        "- 年龄感：按剧本当前线索确认\n"
        "- 职业 / 社会身份：按剧本当前线索确认\n"
        "- 关系定位：后续在正式资产阶段继续细化\n\n"
        "## 固定锚点\n\n"
        f"- 身份固定词：{name}\n"
        "- 外貌固定词：由正式角色设计继续补强\n"
        "- 风格固定词：真实人物逻辑、电影感、可复用\n"
        "- 不能变的特征：身份、脸型逻辑、发型主结构\n\n"
        "## 生图提示词\n\n"
        "```text\n"
        f"为{name}生成白底标准角色资产板，真实人物摄影感，锁定身份、五官、发型、服装和基础气质，不要文字水印。\n"
        "```\n"
    )


def build_scene_master_card(anchor: str, scene: dict) -> str:
    return (
        "# 场景主全景资产卡\n\n"
        "## 基本信息\n\n"
        f"- 资产 ID：`{anchor}`\n"
        f"- 场景名：{scene['name']}\n"
        "- 剧情功能：当前叙事主场景\n"
        f"- 时间段：{scene['time']}\n"
        "- 天气 / 空气状态：按剧本当前场景确认\n"
        "- 主光方向：按当前场景入口与主活动区建立\n"
        "- 画幅优先：9:16\n\n"
        "## 基础资产提示词\n\n"
        "```text\n"
        f"为场景《{scene['name']}》生成单独主场景全景图，时间段为{scene['time']}，锁定整体空间、主机位、主活动区、入口方向和光线来源，不做情绪完成帧。\n"
        "```\n"
    )


def build_scene_nine_grid_card(anchor: str, scene: dict) -> str:
    return (
        "# 场景九宫格资产卡\n\n"
        "## 基本信息\n\n"
        f"- 资产 ID：`{anchor}`\n"
        f"- 场景名：{scene['name']}\n"
        f"- 主场景全景图：{anchor.replace('_nine_grid', '_master')}.md\n"
        "- 剧情功能：建立可继续拍的空间关系\n"
        f"- 时间段：{scene['time']}\n"
        "- 光线方向：按主场景母图一致延续\n"
        "- 主要人物动线：后续由 scene card 和 shot brief 继续补细\n\n"
        "## 基础资产提示词\n\n"
        "```text\n"
        f"为场景《{scene['name']}》生成九宫格场景资产板，锁定入口、反打、主活动区、墙面地面光线、关键机位和人物动线，保证后续镜头空间连续。\n"
        "```\n"
    )


def build_prop_card(anchor: str, prop: str) -> str:
    return (
        "# 道具资产卡\n\n"
        "## 基本信息\n\n"
        f"- 资产 ID：`{anchor}`\n"
        f"- 道具名：{prop}\n"
        "- 道具类型：实体道具\n"
        "- 所属角色或场景：按当前剧本继续确认\n"
        "- 剧情功能：当前故事中的关键动作或叙事支点\n\n"
        "## 生图提示词\n\n"
        "```text\n"
        f"为道具《{prop}》生成可复用道具资产图，锁定形状、材质、大小、手持关系和状态变化，不要随机文字和廉价假材质。\n"
        "```\n"
    )


def manifest_needs_hydration(manifest: dict) -> bool:
    if not manifest:
        return True
    if manifest.get("project_name", "") == "":
        return True
    for key in ["characters", "locations", "props", "color_palettes"]:
        entries = manifest.get(key, [])
        if not entries:
            return True
        if entries and any(not entry.get("name", "") for entry in entries):
            return True
    if any(entry.get("name", "") in AUTO_PLACEHOLDER_NAMES for key in ["characters", "locations", "props"] for entry in manifest.get(key, [])):
        return True
    return False


def should_refresh_auto_card(path: Path, placeholder_name: str) -> bool:
    if not path.exists():
        return True
    return placeholder_name in path.read_text(encoding="utf-8", errors="ignore")


def hydrate_asset_manifest(project_dir: Path, script_text: str, title: str, logline: str) -> None:
    manifest_path = project_dir / "01_assets" / "asset_library_manifest.json"
    manifest = read_json(manifest_path) if manifest_path.exists() else {}
    if not manifest_needs_hydration(manifest):
        return

    characters = extract_characters(script_text) or [infer_name_from_logline(logline) or "主角"]
    scenes = extract_scenes(script_text) or [{"name": "主要场景", "time": "待确认", "raw": ""}]
    props = infer_props(script_text, logline) or ["关键剧情道具"]
    palette_name = infer_palette(script_text, logline, title)

    hydrated = {
        "project_name": title or project_dir.name,
        "source_script_path": "00_script/script.md",
        "aspect_ratios": ["9:16", "16:9"],
        "characters": [
            {
                "asset_id": f"char-{idx:03d}",
                "name": name,
                "card_path": f"01_assets/characters/char-{idx:03d}.md",
                "required_views": ["face_front", "face_side", "full_body_front", "full_body_back"],
                "action_assets": [],
                "state_variants": [],
                "continuity_anchors": [],
            }
            for idx, name in enumerate(characters, start=1)
        ],
        "locations": [
            {
                "asset_id": f"scene-{idx:03d}",
                "name": scene["name"],
                "master_scene_path": f"01_assets/locations/scene-{idx:03d}_master.md",
                "nine_grid_path": f"01_assets/locations/scene-{idx:03d}_nine_grid.md",
                "state_variants": [],
                "angle_variants": [],
                "movable_props": [],
                "spatial_rules": [],
                "key_camera_positions": [],
            }
            for idx, scene in enumerate(scenes, start=1)
        ],
        "props": [
            {
                "asset_id": f"prop-{idx:03d}",
                "name": prop,
                "prop_type": "physical",
                "card_path": f"01_assets/props/prop-{idx:03d}.md",
                "state_variants": [],
                "state_transitions": [],
                "story_function": "待在后续正式资产阶段细化",
            }
            for idx, prop in enumerate(props, start=1)
        ],
        "color_palettes": [
            {
                "asset_id": "palette-001",
                "name": palette_name,
                "palette_path": "01_assets/palettes/palette-001.md",
            }
        ],
        "composition_keyframes": [],
        "reference_policy": {
            "base_assets_are_clean_and_reusable": True,
            "mood_frames_are_separate_references": True,
            "do_not_mix_finished_atmosphere_into_base_assets": True,
        },
    }
    write_json(manifest_path, hydrated)


def infer_name_from_logline(logline: str) -> str:
    match = re.search(r"([^\s，。、“”\"《》]{2,8})(?:在|从|被|把)", logline)
    return match.group(1) if match else ""


def main() -> None:
    parser = argparse.ArgumentParser(description="Hydrate minimal asset prompts/cards from current story files.")
    parser.add_argument("project_dir", type=Path)
    args = parser.parse_args()

    project_dir = args.project_dir.resolve()
    script_path = project_dir / "00_script" / "script.md"
    story_packet_path = project_dir / "00_script" / "story_packet.md"
    beat_path = project_dir / "00_script" / "beat_breakdown.md"

    if not script_path.exists():
        raise SystemExit(f"Missing script file: {script_path}")

    script_text = read_text(script_path)
    title = extract_title(script_text)
    logline = extract_logline(script_text)
    speakers = extract_characters(script_text) or [infer_name_from_logline(logline) or "主角"]
    scenes = extract_scenes(script_text) or [{"name": "主要场景", "time": "待确认", "raw": ""}]
    props = infer_props(script_text, logline) or ["关键剧情道具"]
    palette_name = infer_palette(script_text, logline, title)

    hydrate_asset_manifest(project_dir, script_text, title, logline)
    asset_manifest_path = project_dir / "01_assets" / "asset_library_manifest.json"
    asset_manifest = read_json(asset_manifest_path) if asset_manifest_path.exists() else {}
    shot_binding_counts = bind_assets_to_shots(project_dir, asset_manifest)

    reference_index_path = project_dir / "01_assets" / "reference-index.md"
    if not reference_index_path.exists() or is_scaffold_text(reference_index_path.read_text(encoding="utf-8")) or is_stale_auto_text(reference_index_path.read_text(encoding="utf-8")):
        write_text(reference_index_path, build_reference_index(speakers, scenes, props, palette_name))

    character_prompts = project_dir / "01_assets" / "character-prompts.md"
    if not character_prompts.exists() or is_scaffold_text(character_prompts.read_text(encoding="utf-8")) or "主角" in character_prompts.read_text(encoding="utf-8"):
        text = ["# Character Prompts", ""]
        for idx, name in enumerate(speakers, start=1):
            text.append(build_character_prompt(f"char-{idx:03d}", name, title, logline))
        write_text(character_prompts, "\n".join(text))

    scene_prompts = project_dir / "01_assets" / "scene-prompts.md"
    if not scene_prompts.exists() or is_scaffold_text(scene_prompts.read_text(encoding="utf-8")) or "主要场景" in scene_prompts.read_text(encoding="utf-8"):
        text = ["# Scene Prompts", ""]
        for idx, scene in enumerate(scenes, start=1):
            text.append(build_scene_prompt(f"scene-{idx:03d}", scene))
        write_text(scene_prompts, "\n".join(text))

    prop_prompts = project_dir / "01_assets" / "prop-prompts.md"
    if not prop_prompts.exists() or is_scaffold_text(prop_prompts.read_text(encoding="utf-8")) or "关键剧情道具" in prop_prompts.read_text(encoding="utf-8"):
        text = ["# Prop Prompts", ""]
        for idx, prop in enumerate(props, start=1):
            text.append(build_prop_prompt(f"prop-{idx:03d}", prop))
        write_text(prop_prompts, "\n".join(text))

    palette_prompts = project_dir / "01_assets" / "palette-prompts.md"
    if not palette_prompts.exists() or is_scaffold_text(palette_prompts.read_text(encoding="utf-8")):
        write_text(palette_prompts, build_palette_prompt(palette_name))

    composition_prompts = project_dir / "01_assets" / "composition-prompts.md"
    if not composition_prompts.exists() or is_scaffold_text(composition_prompts.read_text(encoding="utf-8")):
        write_text(composition_prompts, build_composition_prompt())

    composition_packet = project_dir / "01_assets" / "composition_keyframe_packet.md"
    if not composition_packet.exists() or is_scaffold_text(composition_packet.read_text(encoding="utf-8")):
        write_text(
            composition_packet,
            "# Composition Keyframe Packet\n\n## Composition Layer\n\n- composition_count: 0\n- blocking_strategy: 当前项目先按 shot brief 和 continuity state 运行，复杂站位再补独立组合关键帧。\n- first_last_frame_dependency_strategy: 首尾帧先依赖当前 continuity handoff，必要时再加组合关键帧层。\n- state_variant_dependency_strategy: 状态变体优先由角色/场景/道具层承担。\n",
        )

    # Create minimal asset cards/files for traceability.
    for idx, name in enumerate(speakers, start=1):
        card = project_dir / "01_assets" / "characters" / f"char-{idx:03d}.md"
        if should_refresh_auto_card(card, "主角"):
            write_text(card, build_character_card(f"char-{idx:03d}", name, title))

    for idx, scene in enumerate(scenes, start=1):
        master = project_dir / "01_assets" / "locations" / f"scene-{idx:03d}_master.md"
        nine = project_dir / "01_assets" / "locations" / f"scene-{idx:03d}_nine_grid.md"
        if should_refresh_auto_card(master, "主要场景"):
            write_text(master, build_scene_master_card(f"scene-{idx:03d}", scene))
        if should_refresh_auto_card(nine, "主要场景"):
            write_text(nine, build_scene_nine_grid_card(f"scene-{idx:03d}_nine_grid", scene))

    for idx, prop in enumerate(props, start=1):
        card = project_dir / "01_assets" / "props" / f"prop-{idx:03d}.md"
        if should_refresh_auto_card(card, "关键剧情道具"):
            write_text(card, build_prop_card(f"prop-{idx:03d}", prop))

    palette_card = project_dir / "01_assets" / "palettes" / "palette-001.md"
    if not palette_card.exists():
        write_text(
            palette_card,
            "# 色板资产卡\n\n## 基本信息\n\n- 资产 ID：`palette-001`\n- 名称：全片基准色板\n- 主色逻辑：\n\n## 提示词\n\n```text\n"
            + f"建立全片基础色板：{palette_name}，用于统一角色、场景和道具的色彩逻辑。\n"
            + "```\n",
        )

    with (project_dir / "05_runtime" / "run_log.md").open("a", encoding="utf-8") as fh:
        fh.write(
            "\n## Asset Prompt Hydration\n\n"
            f"- title: {title or project_dir.name}\n"
            f"- characters_seeded: {len(speakers)}\n"
            f"- scenes_seeded: {len(scenes)}\n"
            f"- props_seeded: {len(props)}\n"
            f"- palette_seeded: {palette_name}\n"
            f"- shot_character_bindings_seeded: {shot_binding_counts['character_assets']}\n"
            f"- shot_location_bindings_seeded: {shot_binding_counts['location_assets']}\n"
            f"- shot_prop_bindings_seeded: {shot_binding_counts['prop_assets']}\n"
        )

    print(
        json.dumps(
            {
                "ok": True,
                "project_dir": str(project_dir),
                "character_count": len(speakers),
                "scene_count": len(scenes),
                "prop_count": len(props),
                "palette_name": palette_name,
                "shot_binding_counts": shot_binding_counts,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
