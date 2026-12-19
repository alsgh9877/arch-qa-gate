"""Extract one file's added lines from a unified diff patch."""
from __future__ import annotations

import sys
from pathlib import Path


def extract(patch_path: str, target: str, out_path: str) -> int:
    lines: list[str] = []
    inside = False
    for line in Path(patch_path).read_text(encoding="utf-8", errors="replace").splitlines(keepends=True):
        if line.startswith("diff --git "):
            inside = target in line
            continue
        if not inside:
            continue
        if line.startswith(("+++", "---", "@@")):
            continue
        if line.startswith("+"):
            lines.append(line[1:])
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text("".join(lines), encoding="utf-8")
    print(f"{out_path}: {len(lines)} lines")
    return 0 if lines else 1


if __name__ == "__main__":
    if len(sys.argv) != 4:
        print("usage: extract_patch_file.py PATCH TARGET_SUBSTRING OUT")
        raise SystemExit(2)
    raise SystemExit(extract(sys.argv[1], sys.argv[2], sys.argv[3]))
