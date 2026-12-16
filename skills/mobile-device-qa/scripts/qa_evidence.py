#!/usr/bin/env python3
"""회귀 후보 검색과 보고서 근거 대조. Author: JunyoungJung · 2026-12-16."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

from project_store import locate

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from mobile_qa.release import read_json

LABELS = {"pass": "통과", "fail": "실패", "blocked": "준비 필요", "untested": "미검증"}
IDENTIFIER = re.compile(r"[\w.-]{1,100}")
WORKFLOWS = [f"WF-{n:02d}" for n in range(1, 11)]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def local_file(root, name):
    path = Path(name)
    require(not path.is_absolute() and ".." not in path.parts and "\\" not in name, "보고서 경계 밖 경로")
    current = root
    for part in path.parts:
        current /= part
        require(not current.is_symlink(), "링크로 연결된 파일")
    require(current.is_file() and current.stat().st_size > 0, "누락되거나 빈 파일")
    return current


def plan(project, query, previous=None, build=None):
    location = locate(project)
    root = Path(location["store_dir"])
    hits = []
    for name in ("project-qa.md", "knowledge.md", "flows/index.md"):
        if not (root / name).exists():
            continue
        text = local_file(root, name).read_text(encoding="utf-8")
        status_column = None
        for number, row in enumerate(text.splitlines(), 1):
            cells = [cell.strip(" `*") for cell in row.strip().strip("|").split("|")]
            catalog = name == "flows/index.md" and row.strip().startswith("|")
            if catalog and cells[0].lower() == "id":
                status_column = next((i for i, cell in enumerate(cells)
                                      if cell.startswith(("상태", "status", "Status"))), None)
                continue
            if query and query.casefold() not in row.casefold():
                continue
            hit = {"source": name, "line": number}
            if catalog:
                # Some earlier catalogs append the revision to the ID in the same cell.
                identifier, _, revision = cells[0].partition(" ")
                if status_column is None or len(cells) <= status_column or not IDENTIFIER.fullmatch(identifier):
                    continue
                status = cells[status_column]
                if not re.match(r"^verified\b", status, re.I) or re.search(
                        r"\b(draft|stale|superseded|retired|deprecated|unverified)\b", status, re.I):
                    continue
                hit.update(id=identifier, action="review_flow")
                if re.fullmatch(r"[rv][0-9]+(?:[.][0-9]+)*", revision, re.I):
                    hit["revision"] = revision
            elif re.search(r"실패|결함|회귀|미해결|\b(fail(?:ed)?|regression)\b", row, re.I):
                hit["action"] = "review_failure"
            elif query:
                hit["action"] = "review_note"
            else:
                continue
            hits.append(hit)
    retries = []
    if previous:
        data = load_run(previous)
        require(data["project"] == location["project_key"], "다른 프로젝트의 실행 기록")
        for case, by_target in data["cases"].items():
            for key, target in data["targets"].items():
                status = by_target.get(key, {}).get("status", "untested")
                changed = build is not None and build != target["build"]
                if (status != "pass" or changed) and (not query or query.casefold() in case.casefold()):
                    retries.append({"case": case, "target": key, "previous": status, "build_changed": changed})
    return {"project": location["project_key"], "recheck": retries,
            "sources": sorted(hits, key=lambda item: item["action"])}


def load_run(path):
    data = read_json(path)
    require(isinstance(data, dict) and data.get("schema") == 1, "실행 기록 형식 오류")
    require(isinstance(data.get("project"), str) and IDENTIFIER.fullmatch(data["project"]), "프로젝트 키 오류")
    for group in ("targets", "cases"):
        values = data.get(group)
        require(isinstance(values, dict) and values and all(IDENTIFIER.fullmatch(k) for k in values),
                f"{group} 식별자 오류")
    for target in data["targets"].values():
        require(isinstance(target, dict), "대상 형식 오류")
        for key in ("platform", "device", "orientation", "build"):
            require(isinstance(target.get(key), str) and target[key].strip()
                    and not re.search(r"[|\r\n<>]", target[key]), f"대상 {key} 누락 또는 형식 오류")
        if "before_build" in target:
            require(isinstance(target["before_build"], str) and target["before_build"].strip(), "이전 빌드 오류")
    for case, rows in data["cases"].items():
        if re.fullmatch(r"WF-[0-9]+", case):
            require(case in WORKFLOWS, "등록되지 않은 확장 워크플로우")
        require(isinstance(rows, dict) and rows.keys() <= data["targets"].keys(), "대상 불일치")
        for row in rows.values():
            require(isinstance(row, dict) and isinstance(row.get("status"), str) and row["status"] in LABELS, "판정 형식 오류")
            require(isinstance(row.get("assets", []), list), "첨부 목록 오류")
    return data


def matrix(data, workflows=False):
    columns = ["항목"]
    for key, target in data["targets"].items():
        columns.append(" ".join([key, *(target[k] for k in ("platform", "device", "orientation", "build"))]))
    lines = [columns, ["---"] * len(columns)]
    for case in WORKFLOWS if workflows else data["cases"]:
        rows = data["cases"].get(case, {})
        statuses = [LABELS[rows.get(key, {}).get("status", "untested")] for key in data["targets"]]
        lines.append([case, *statuses])
    return "\n".join("| " + " | ".join(row) + " |" for row in lines)


def attachments(report):
    from markdown_it import MarkdownIt
    from PIL import Image
    root = report.parent.resolve()
    images, errors = set(), []
    for token in MarkdownIt("commonmark").enable("table").parse(report.read_text(encoding="utf-8")):
        for child in token.children or []:
            if child.type not in ("image", "link_open"):
                continue
            try:
                image = child.type == "image"
                url = urlsplit(child.attrGet("src" if image else "href") or "")
                if not image and (url.scheme in ("http", "https", "mailto") or (not url.path and url.fragment)):
                    continue
                require(not url.scheme and not url.netloc and url.path, "외부 첨부 또는 잘못된 경로")
                path = local_file(root, unquote(url.path))
                if image:
                    with Image.open(path) as picture:
                        picture.verify()
                    with Image.open(path) as picture:
                        require((path.suffix.lower() == ".gif") == (picture.format == "GIF"), "GIF 형식 불일치")
                        if picture.format == "GIF":
                            require(picture.n_frames > 1, "단일 프레임 GIF")
                            picture.seek(picture.n_frames - 1)
                        picture.load()
                    images.add(path.relative_to(root).as_posix())
            except (OSError, ValueError, EOFError, SyntaxError, Image.DecompressionBombError) as error:
                errors.append(f"line {token.map[0] + 1}: {type(error).__name__} (첨부 또는 링크 확인)")
    return images, errors


def audit(report, run=None):
    images, errors = attachments(report)
    root = report.parent.resolve()
    if not images:
        errors.append("본문 이미지 없음")
    if run is None:
        return {"errors": errors, "images": len(images), "builds": "not_checked"}
    data = load_run(run)
    bound = {}
    for case, rows in data["cases"].items():
        for key, target in data["targets"].items():
            label = f"{case}/{key}"
            row = rows.get(key)
            if not row:
                errors.append(f"{label} 판정 누락")
                continue
            stages = set()
            for item in row.get("assets", []):
                try:
                    require(isinstance(item, dict), "첨부 형식 오류")
                    stage = item.get("stage")
                    require(stage in ("before", "final", "reference"), "단계 오류")
                    name = item.get("path")
                    require(isinstance(name, str) and name in images, "본문 삽입 누락")
                    if stage != "reference":
                        expected = target.get("before_build" if stage == "before" else "build")
                        require(expected and item.get("build") == expected, "빌드 불일치")
                    binding = (key, stage) if stage != "reference" else ("", stage)
                    require(bound.setdefault(name, binding) == binding, "다른 대상 또는 단계의 첨부 혼입")
                    with local_file(root, name).open("rb") as stream:
                        digest = hashlib.file_digest(stream, "sha256").hexdigest()
                    require(item.get("sha256") == digest, "파일 해시 불일치")
                    stages.add(stage)
                except (OSError, ValueError) as error:
                    errors.append(f"{label} {error}")
            if row["status"] in ("pass", "fail") and "final" not in stages:
                errors.append(f"{label} 최종 근거 누락")
            if "final" in stages and target.get("before_build") and "before" not in stages:
                errors.append(f"{label} 수정 전 근거 누락")
            if row["status"] in ("blocked", "untested") and not (
                    isinstance(row.get("reason"), str) and row["reason"].strip()):
                errors.append(f"{label} 미실행 사유 누락")
    if not any(name.lower().endswith(".gif") for name in images) and not (
            isinstance(data.get("gif_omission"), str) and data["gif_omission"].strip()):
        errors.append("대표 GIF 또는 생략 사유 누락")
    if images - bound.keys():
        errors.append("기록에 없는 이미지 포함")
    return {"errors": errors, "images": len(images), "builds": "incomplete" if errors else "matched"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("plan")
    search.add_argument("--project", type=Path, required=True)
    search.add_argument("--query", default="")
    search.add_argument("--previous", type=Path)
    search.add_argument("--build")
    table = commands.add_parser("matrix")
    table.add_argument("run", type=Path)
    table.add_argument("--workflows", action="store_true")
    check = commands.add_parser("check")
    check.add_argument("report", type=Path)
    check.add_argument("--run", type=Path)
    args = parser.parse_args()
    try:
        if args.command == "plan":
            result = plan(args.project, args.query, args.previous, args.build)
        elif args.command == "matrix":
            print(matrix(load_run(args.run), args.workflows))
            return 0
        else:
            result = audit(args.report, args.run)
        print(json.dumps(result, ensure_ascii=False))
        return int(bool(result.get("errors")))
    except (OSError, ValueError, ImportError, subprocess.SubprocessError) as error:
        print(json.dumps({"error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
