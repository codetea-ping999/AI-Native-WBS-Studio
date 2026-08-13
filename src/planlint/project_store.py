from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

from .models import ProjectConfig, ProjectInfo

DEFAULT_WBS = """# WBS\n\n| id | feature | phase | task | owner | estimate | actual | status | note |\n| --- | --- | --- | --- | --- | ---: | ---: | --- | --- |\n"""


@dataclass
class ProjectContext:
    info: ProjectInfo
    path: Path
    config: ProjectConfig
    wbs_path: Path


class ProjectStore:
    def __init__(self, root: str | Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _safe_id(project_id: str) -> bool:
        return bool(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", project_id))

    def list_projects(self) -> list[ProjectInfo]:
        projects: list[ProjectInfo] = []
        for path in sorted(self.root.iterdir()):
            if path.is_dir() and (path / "project.yaml").exists():
                try:
                    projects.append(self._load(path.name).info)
                except (OSError, ValueError, yaml.YAMLError):
                    continue
        return projects

    def _load(self, project_id: str) -> ProjectContext:
        if not self._safe_id(project_id):
            raise FileNotFoundError(project_id)
        path = (self.root / project_id).resolve()
        if path.parent != self.root or not path.is_dir():
            raise FileNotFoundError(project_id)
        config_path = path / "project.yaml"
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8")) or {}
        config = ProjectConfig.model_validate(raw)
        wbs_path = (path / config.wbs).resolve()
        if wbs_path.parent != path:
            raise ValueError("project WBS must stay inside project directory")
        info = ProjectInfo(id=project_id, name=config.name, path=str(path), wbs=config.wbs)
        return ProjectContext(info=info, path=path, config=config, wbs_path=wbs_path)

    def get(self, project_id: str) -> ProjectContext:
        return self._load(project_id)

    def read_wbs(self, project_id: str) -> str:
        context = self.get(project_id)
        return context.wbs_path.read_text(encoding="utf-8")

    def save_wbs(self, project_id: str, text: str) -> None:
        context = self.get(project_id)
        context.wbs_path.write_text(text, encoding="utf-8")

    def create(self, name: str) -> ProjectContext:
        slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "project"
        project_id = slug
        counter = 2
        while (self.root / project_id).exists():
            project_id = f"{slug}-{counter}"
            counter += 1
        path = self.root / project_id
        path.mkdir(parents=True)
        (path / "project.yaml").write_text(
            yaml.safe_dump(
                ProjectConfig(name=name).model_dump(), sort_keys=False, allow_unicode=True
            ),
            encoding="utf-8",
        )
        (path / "wbs.md").write_text(DEFAULT_WBS, encoding="utf-8")
        return self._load(project_id)
