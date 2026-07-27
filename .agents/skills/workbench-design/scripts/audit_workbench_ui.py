#!/usr/bin/env python3
"""Run deterministic, low-noise checks for the Zaomeng workbench frontend."""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path


TEXT_SUFFIXES = {".html", ".css", ".js", ".jsx", ".ts", ".tsx", ".vue", ".svelte"}


@dataclass
class Finding:
    severity: str
    rule: str
    path: str
    line: int
    message: str


def line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def collect_files(inputs: list[Path]) -> list[Path]:
    files: set[Path] = set()
    for item in inputs:
        if item.is_file() and item.suffix.lower() in TEXT_SUFFIXES:
            files.add(item.resolve())
        elif item.is_dir():
            files.update(
                path.resolve()
                for path in item.rglob("*")
                if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES
            )
        else:
            raise FileNotFoundError(item)
    return sorted(files)


def add_matches(findings: list[Finding], path: Path, text: str, pattern: str, rule: str, severity: str, message: str) -> None:
    for match in re.finditer(pattern, text, flags=re.IGNORECASE | re.MULTILINE):
        findings.append(Finding(severity, rule, str(path), line_number(text, match.start()), message))


def audit_file(path: Path, text: str) -> list[Finding]:
    findings: list[Finding] = []
    add_matches(
        findings,
        path,
        text,
        r"transition\s*:\s*all(?:\s|;)",
        "motion-transition-all",
        "warning",
        "Replace transition: all with the exact properties that communicate state.",
    )
    add_matches(
        findings,
        path,
        text,
        r"\bonclick\s*=",
        "interaction-inline-handler",
        "notice",
        "Prefer the existing event layer over new inline click handlers.",
    )
    for match in re.finditer(r"<img\b[^>]*>", text, flags=re.IGNORECASE | re.DOTALL):
        if not re.search(r"\balt\s*=", match.group(0), flags=re.IGNORECASE):
            findings.append(
                Finding("warning", "media-image-alt", str(path), line_number(text, match.start()), "Image markup is missing an alt attribute.")
            )
    for match in re.finditer(r"<a\b[^>]*target\s*=\s*['\"]_blank['\"][^>]*>", text, flags=re.IGNORECASE | re.DOTALL):
        if not re.search(r"\brel\s*=\s*['\"][^'\"]*(?:noopener|noreferrer)", match.group(0), flags=re.IGNORECASE):
            findings.append(
                Finding("warning", "link-new-window-rel", str(path), line_number(text, match.start()), "target=_blank link is missing noopener or noreferrer.")
            )
    for block in re.finditer(r"([^{}]+)\{([^{}]*)\}", text, flags=re.DOTALL):
        selector, body = block.group(1), block.group(2)
        if "video" in selector.lower() and re.search(r"object-fit\s*:\s*cover", body, flags=re.IGNORECASE):
            findings.append(
                Finding("error", "media-video-crop", str(path), line_number(text, block.start()), "Video selector uses object-fit: cover; vertical media may be cropped.")
            )
    return findings


def project_checks(files: list[Path], texts: dict[Path, str]) -> list[Finding]:
    findings: list[Finding] = []
    combined = "\n".join(texts.values())
    first = str(files[0].parent if files else Path.cwd())
    has_animation = bool(re.search(r"@keyframes|\banimation(?:-name)?\s*:", combined, flags=re.IGNORECASE))
    if has_animation and "prefers-reduced-motion" not in combined:
        findings.append(Finding("error", "motion-reduced-mode", first, 1, "Animation exists without a prefers-reduced-motion path."))
    if not re.search(r":focus(?:-visible)?\b", combined, flags=re.IGNORECASE):
        findings.append(Finding("error", "interaction-visible-focus", first, 1, "No visible focus rule was found for keyboard users."))
    if not re.search(r"@media\b|@container\b", combined, flags=re.IGNORECASE):
        findings.append(Finding("warning", "layout-responsive-rule", first, 1, "No responsive media or container rule was found."))
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path, help="Frontend files or directories")
    parser.add_argument("--json", action="store_true", help="Emit JSON")
    parser.add_argument("--fail-on", choices=("error", "warning", "never"), default="error")
    args = parser.parse_args()

    files = collect_files(args.paths)
    texts = {path: path.read_text(encoding="utf-8") for path in files}
    findings = [finding for path, text in texts.items() for finding in audit_file(path, text)]
    findings.extend(project_checks(files, texts))
    order = {"error": 0, "warning": 1, "notice": 2}
    findings.sort(key=lambda item: (order[item.severity], item.path, item.line, item.rule))

    summary = {
        "files_scanned": len(files),
        "errors": sum(item.severity == "error" for item in findings),
        "warnings": sum(item.severity == "warning" for item in findings),
        "notices": sum(item.severity == "notice" for item in findings),
    }
    if args.json:
        print(json.dumps({"summary": summary, "findings": [asdict(item) for item in findings]}, ensure_ascii=False, indent=2))
    else:
        print(
            f"Scanned {summary['files_scanned']} files: "
            f"{summary['errors']} errors, {summary['warnings']} warnings, {summary['notices']} notices"
        )
        for item in findings:
            print(f"{item.severity.upper()} {item.rule} {item.path}:{item.line} {item.message}")

    if args.fail_on == "never":
        return 0
    if summary["errors"]:
        return 1
    if args.fail_on == "warning" and summary["warnings"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
