from __future__ import annotations

import os
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from utils import config


def _truthy(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "y", "on"}


def _run_git(args: list[str], cwd: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=cwd,
        text=True,
        capture_output=True,
        check=False,
    )


def maybe_commit_and_push_output(
    output_dir: str,
    label: str,
    logger: Optional[object] = None,
) -> None:
    """
    Commit and push output_dir changes to Git if ENABLE_GIT_PUSH is truthy.
    Uses GIT_REMOTE (default: origin) and GIT_BRANCH (default: current branch).
    """
    if not _truthy(os.getenv("ENABLE_GIT_PUSH")):
        return

    output_path = Path(output_dir).resolve()
    if not output_path.exists():
        return

    repo_root = Path(config.PROJECT_ROOT).resolve()
    try:
        output_rel = output_path.relative_to(repo_root)
    except ValueError:
        return

    status = _run_git(["status", "--porcelain", "--", str(output_rel)], cwd=str(repo_root))
    if status.returncode != 0:
        if logger:
            logger.warning(f"git status failed: {status.stderr.strip()}")
        return
    if not status.stdout.strip():
        return

    add = _run_git(["add", "--", str(output_rel)], cwd=str(repo_root))
    if add.returncode != 0:
        if logger:
            logger.warning(f"git add failed: {add.stderr.strip()}")
        return

    prefix = os.getenv("GIT_COMMIT_PREFIX", "uc3-output").strip() or "uc3-output"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%SZ")
    message = f"{prefix}: {label} @ {ts}"
    commit = _run_git(["commit", "-m", message], cwd=str(repo_root))
    if commit.returncode != 0:
        # Likely nothing to commit; don't treat as fatal.
        if logger:
            logger.warning(f"git commit skipped: {commit.stderr.strip()}")
        return

    remote = os.getenv("GIT_REMOTE", "origin").strip() or "origin"
    branch = os.getenv("GIT_BRANCH")
    if not branch:
        branch_res = _run_git(["rev-parse", "--abbrev-ref", "HEAD"], cwd=str(repo_root))
        branch = branch_res.stdout.strip() if branch_res.returncode == 0 else ""
    if not branch:
        if logger:
            logger.warning("git push skipped: could not determine branch")
        return

    push = _run_git(["push", remote, f"HEAD:{branch}"], cwd=str(repo_root))
    if push.returncode != 0 and logger:
        logger.warning(f"git push failed: {push.stderr.strip()}")
