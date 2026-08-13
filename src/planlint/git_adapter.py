from __future__ import annotations

import subprocess
from pathlib import Path


class GitAdapter:
    def __init__(self, project_path: Path) -> None:
        self.project_path = project_path

    def _run(self, *args: str) -> str:
        result = subprocess.run(
            ["git", *args], cwd=self.project_path, capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            raise RuntimeError(result.stderr.strip() or "Git command failed")
        return result.stdout

    def snapshot(self) -> dict[str, object]:
        try:
            status = self._run("status", "--short")
            diff = self._run("diff", "--", "wbs.md", "project.yaml")
            log = self._run("log", "-5", "--pretty=format:%h|%ad|%an|%s", "--date=short")
            commits = [
                {"hash": parts[0], "date": parts[1], "author": parts[2], "subject": parts[3]}
                for line in log.splitlines()
                if len(parts := line.split("|", 3)) == 4
            ]
            return {
                "is_git_repo": True,
                "status": status.splitlines(),
                "diff": diff,
                "recent_commits": commits,
            }
        except (OSError, RuntimeError):
            return {"is_git_repo": False, "status": [], "diff": "", "recent_commits": []}
