#!/usr/bin/env python3
"""Validate the series -> episode outline -> literary script story hierarchy."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any


VERSION = "zaomeng.story_hierarchy.v1"
STATES = {"draft", "review_pending", "approved", "rework_required", "blocked"}
SCRIPT_STATES = STATES | {"missing"}
AI_REVIEW = {"pending", "passed", "failed"}
HUMAN_REVIEW = {"pending", "approved", "rejected"}


class StoryHierarchyError(ValueError):
    pass


def require(condition: bool, message: str) -> None:
    if not condition:
        raise StoryHierarchyError(message)


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise StoryHierarchyError(f"file not found: {path}") from exc
    except json.JSONDecodeError as exc:
        raise StoryHierarchyError(f"invalid JSON in {path}: {exc}") from exc
    require(isinstance(value, dict), "story hierarchy root must be an object")
    return value


def validate_local_path(raw: Any, label: str, base: Path, check_files: bool) -> None:
    require(nonempty(raw), f"{label} is required")
    path = Path(str(raw))
    require(not path.is_absolute(), f"{label} must be project-relative")
    require(".." not in path.parts, f"{label} must not leave the project")
    if check_files:
        target = (base / path).resolve()
        require(target.is_file(), f"{label} file is missing: {target}")
        require(bool(target.read_text(encoding="utf-8").strip()), f"{label} file is empty: {target}")


def validate_review(review: Any, label: str) -> None:
    require(isinstance(review, dict), f"{label} is required")
    require(review.get("ai_review") in AI_REVIEW, f"{label}.ai_review is invalid")
    require(review.get("human_review") in HUMAN_REVIEW, f"{label}.human_review is invalid")
    require(isinstance(review.get("review_note"), str), f"{label}.review_note must be a string")


def validate_string_list(value: Any, label: str) -> None:
    require(isinstance(value, list), f"{label} must be an array")
    require(all(isinstance(item, str) for item in value), f"{label} must contain strings")


def validate_hierarchy(
    hierarchy: dict[str, Any],
    base: Path,
    *,
    check_files: bool = False,
) -> list[str]:
    require(hierarchy.get("version") == VERSION, f"version must be {VERSION}")
    require(hierarchy.get("mode") in {"single", "series"}, "mode must be single or series")

    series = hierarchy.get("series")
    require(isinstance(series, dict), "series is required")
    for key in ("series_id", "series_name", "format", "master_outline_revision"):
        require(nonempty(series.get(key)), f"series.{key} is required")
    require(
        series["format"]
        in {
            "short_drama",
            "series_animation",
            "episodic_commercial",
            "documentary_series",
            "single_film",
            "other",
        },
        "series.format is invalid",
    )
    for key in ("series_bible_path", "master_outline_path", "episode_map_path"):
        validate_local_path(series.get(key), f"series.{key}", base, check_files)
    require(series.get("status") in STATES, "series.status is invalid")
    validate_review(series.get("review"), "series.review")
    if series["status"] == "approved":
        require(series["review"]["ai_review"] == "passed", "approved series requires passed AI review")
        require(series["review"]["human_review"] == "approved", "approved series requires human approval")

    episodes = hierarchy.get("episodes")
    require(isinstance(episodes, list) and episodes, "episodes must not be empty")
    if hierarchy["mode"] == "single":
        require(len(episodes) == 1, "single mode must contain exactly one episode")

    seen_ids: set[str] = set()
    seen_numbers: set[int] = set()
    seen_outline_paths: set[str] = set()
    ordered = sorted(episodes, key=lambda item: item.get("episode_number", 0))
    for index, episode in enumerate(ordered):
        label = f"episodes[{index}]"
        require(isinstance(episode, dict), f"{label} must be an object")
        episode_id = episode.get("episode_id")
        episode_number = episode.get("episode_number")
        require(nonempty(episode_id), f"{label}.episode_id is required")
        require(
            isinstance(episode_number, int) and not isinstance(episode_number, bool) and episode_number > 0,
            f"{label}.episode_number must be positive",
        )
        require(episode_id not in seen_ids, f"duplicate episode_id: {episode_id}")
        require(episode_number not in seen_numbers, f"duplicate episode_number: {episode_number}")
        require(nonempty(episode.get("episode_name")), f"{label}.episode_name is required")
        expected_previous = "" if index == 0 else ordered[index - 1]["episode_id"]
        require(
            episode.get("previous_episode_id") == expected_previous,
            f"{label}.previous_episode_id must be {expected_previous!r}",
        )
        outline_path = str(episode.get("outline_path") or "")
        require(outline_path not in seen_outline_paths, f"duplicate episode outline path: {outline_path}")
        validate_local_path(outline_path, f"{label}.outline_path", base, check_files)
        validate_local_path(
            episode.get("literary_script_path"),
            f"{label}.literary_script_path",
            base,
            check_files and episode.get("literary_script_status") != "missing",
        )
        require(
            nonempty(episode.get("source_master_outline_revision")),
            f"{label}.source_master_outline_revision is required",
        )
        require(
            episode.get("inheritance_status") in {"current", "stale_requires_review"},
            f"{label}.inheritance_status is invalid",
        )
        if episode["inheritance_status"] == "current":
            require(
                episode["source_master_outline_revision"] == series["master_outline_revision"],
                f"{label} does not inherit the current master outline revision",
            )
        else:
            require(episode.get("outline_status") != "approved", f"{label} stale outline cannot be approved")

        inheritance = episode.get("inheritance")
        require(isinstance(inheritance, dict), f"{label}.inheritance is required")
        for key in ("world_rules", "character_state_in", "planted_clues_in", "forbidden_changes"):
            validate_string_list(inheritance.get(key), f"{label}.inheritance.{key}")
        require(
            isinstance(inheritance.get("required_main_arc_advance"), str),
            f"{label}.inheritance.required_main_arc_advance must be a string",
        )

        dramatic = episode.get("dramatic_contract")
        require(isinstance(dramatic, dict), f"{label}.dramatic_contract is required")
        for key in ("episode_goal", "conflict", "irreversible_turn", "reveal", "ending_hook"):
            require(isinstance(dramatic.get(key), str), f"{label}.dramatic_contract.{key} must be a string")

        continuity = episode.get("continuity_out")
        require(isinstance(continuity, dict), f"{label}.continuity_out is required")
        for key in (
            "character_state_out",
            "planted_clues_out",
            "resolved_clues",
            "visual_motifs_out",
            "sound_motifs_out",
        ):
            validate_string_list(continuity.get(key), f"{label}.continuity_out.{key}")

        require(episode.get("outline_status") in STATES, f"{label}.outline_status is invalid")
        require(
            episode.get("literary_script_status") in SCRIPT_STATES,
            f"{label}.literary_script_status is invalid",
        )
        validate_review(episode.get("outline_review"), f"{label}.outline_review")
        validate_review(episode.get("literary_script_review"), f"{label}.literary_script_review")
        if episode["outline_status"] == "approved":
            require(episode["outline_review"]["ai_review"] == "passed", f"{label} outline AI review is not passed")
            require(
                episode["outline_review"]["human_review"] == "approved",
                f"{label} outline lacks human approval",
            )
        if episode["literary_script_status"] == "approved":
            require(episode["outline_status"] == "approved", f"{label} script cannot precede outline approval")
            require(
                episode["literary_script_review"]["ai_review"] == "passed",
                f"{label} literary script AI review is not passed",
            )
            require(
                episode["literary_script_review"]["human_review"] == "approved",
                f"{label} literary script lacks human approval",
            )

        seen_ids.add(str(episode_id))
        seen_numbers.add(int(episode_number))
        seen_outline_paths.add(outline_path)

    require(
        hierarchy.get("current_episode_id") in seen_ids,
        "current_episode_id does not exist in episodes",
    )
    return [
        "series_outline_is_separate",
        "episode_outline_is_separate",
        "episode_order_and_previous_link",
        "master_outline_revision_inheritance",
        "outline_before_literary_script",
        "independent_ai_and_human_review",
        "project_relative_story_paths",
    ]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("hierarchy", help="path to story_hierarchy.json")
    parser.add_argument("--project-root", help="project root; defaults to the hierarchy file parent")
    parser.add_argument("--check-files", action="store_true")
    return parser


def main() -> int:
    args = build_parser().parse_args()
    path = Path(args.hierarchy).expanduser().resolve()
    base = (
        Path(args.project_root).expanduser().resolve()
        if args.project_root
        else (path.parent.parent if path.parent.name == "05_runtime" else path.parent)
    )
    try:
        checks = validate_hierarchy(read_json(path), base, check_files=args.check_files)
    except StoryHierarchyError as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps({"status": "passed", "checks": checks}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
