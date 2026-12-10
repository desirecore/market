"""Render the upstream coverage Actions summary without changing audit evidence."""

from __future__ import annotations

import os
from pathlib import Path
import sys


# GitHub caps each step at 1 MiB. Leave headroom without truncating Markdown.
MAX_INLINE_BYTES = 900 * 1024
MISSING = (
    "覆盖报告未生成，来源核验未完成。\n\n"
    "Coverage report was not generated; source verification is incomplete.\n"
).encode("utf-8")


def render(path: Path, run_url: str = "") -> bytes:
    try:
        with path.open("rb") as report:
            data = report.read(MAX_INLINE_BYTES + 1)
            if len(data) <= MAX_INLINE_BYTES:
                return data
            size = os.fstat(report.fileno()).st_size
    except FileNotFoundError:
        return MISSING

    run = f"[本次运行 / this run]({run_url})" if run_url else "本次运行 / this run"
    return (
        "### 逐项覆盖报告过大 / Coverage report too large for the step summary\n\n"
        f"`coverage.md`: **{size:,} bytes**.\n\n"
        f"若上传成功，请从 {run} 的 `audit-results` 工件下载完整的 `coverage.md`。\n\n"
        f"If upload succeeds, download the full `coverage.md` from the "
        f"`audit-results` artifact for {run}.\n"
    ).encode("utf-8")


def main() -> None:
    server = os.environ.get("GITHUB_SERVER_URL")
    repo = os.environ.get("GITHUB_REPOSITORY")
    run_id = os.environ.get("GITHUB_RUN_ID")
    run_url = f"{server.rstrip('/')}/{repo}/actions/runs/{run_id}" if server and repo and run_id else ""
    sys.stdout.buffer.write(render(Path("coverage.md"), run_url))


if __name__ == "__main__":
    main()
