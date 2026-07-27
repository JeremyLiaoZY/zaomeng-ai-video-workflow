#!/usr/bin/env python3
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

FRAME_READABLE = [
    ("summary", "一句话描述画面最后一帧可见内容"),
    ("subject_pose", "人物身体、手部、视线、表情状态"),
    ("screen_position", "人物在画面中的位置和方向"),
    ("wardrobe_props", "服装状态与道具位置"),
    ("environment", "空间布置、门窗、天气、固定环境状态"),
    ("lighting_phase", "主光方向、实景光源、时间感"),
    ("camera_framing", "最后一帧的景别和角度")
]

FRAME_BLIND = [
    ("open_motion", "切点处还有什么在继续运动"),
    ("camera_move_phase", "摄影机是否正处于某个运动过程"),
    ("audio_phase", "切点处的环境声、对白尾音、音乐状态")
]


def build_record() -> str:
    lines = ["OBSERVATION RECORD (用于补 observed_end_state)"]
    lines.append("\n# 这些可由静帧直接读取：")
    lines += [f"- {k}: ...  ({hint})" for k, hint in FRAME_READABLE]
    lines.append("\n# 这些静帧永远看不出来，需要用户或完整 clip 补：")
    lines += [f"- {k}: ...  ({hint})" for k, hint in FRAME_BLIND]
    lines.append("\n# 然后补 observation_confidence / uncertainties / accepted_deviations。")
    return "\n".join(lines)


def run_ffmpeg(ffmpeg: str, clip: Path, out: Path, first: bool) -> int:
    if first:
        cmd = [ffmpeg, "-y", "-i", str(clip), "-frames:v", "1", "-q:v", "2", str(out)]
    else:
        cmd = [ffmpeg, "-y", "-sseof", "-0.5", "-i", str(clip), "-update", "1", "-frames:v", "1", "-q:v", "2", str(out)]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0 or not out.exists() or out.stat().st_size == 0:
        sys.stderr.write(proc.stderr[-800:] + "\n")
        print(f"extraction failed for {clip}")
        return 1
    print(f"{'first' if first else 'last'} frame -> {out}")
    return 0


def self_test() -> int:
    schema = Path(__file__).resolve().parent.parent / "agent_runtime" / "schemas" / "take_review.schema.json"
    errors = []
    if not schema.exists():
        errors.append("agent_runtime/schemas/take_review.schema.json missing")
    record = build_record()
    for key, _ in FRAME_READABLE + FRAME_BLIND:
        if f"- {key}:" not in record:
            errors.append(f"record template missing category {key}")
    if errors:
        print("extract_last_frame self-test FAILED:")
        for error in errors:
            print(f"- {error}")
        return 1
    print(f"extract_last_frame self-test passed: {len(FRAME_READABLE)} frame-readable + {len(FRAME_BLIND)} frame-blind categories.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract the last/first frame of an accepted clip.")
    parser.add_argument("clip", nargs="?", help="path to clip file")
    parser.add_argument("-o", "--output", help="output image path")
    parser.add_argument("--first-frame", action="store_true", help="extract the first frame instead")
    parser.add_argument("--ffmpeg", default=None, help="path to ffmpeg")
    parser.add_argument("--emit-record", action="store_true", help="print the observation-record skeleton")
    parser.add_argument("--self-test", action="store_true", help="offline check, no media needed")
    args = parser.parse_args()

    if args.self_test:
        return self_test()
    if args.emit_record and not args.clip:
        print(build_record())
        return 0
    if not args.clip:
        parser.error("clip path required (or use --self-test / --emit-record)")

    clip = Path(args.clip)
    if not clip.exists():
        print(f"clip not found: {clip}")
        return 1
    ffmpeg = args.ffmpeg or shutil.which("ffmpeg")
    if not ffmpeg:
        print("ffmpeg not found on PATH; install it or pass --ffmpeg /path/to/ffmpeg")
        return 2
    suffix = ".first.png" if args.first_frame else ".last.png"
    out = Path(args.output) if args.output else clip.with_suffix(clip.suffix + suffix)
    rc = run_ffmpeg(ffmpeg, clip, out, args.first_frame)
    if rc == 0 and args.emit_record:
        print()
        print(build_record())
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
