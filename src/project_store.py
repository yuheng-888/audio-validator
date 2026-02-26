"""Project-local storage and archive utilities."""

from __future__ import annotations

import shutil
import uuid
from datetime import datetime
from pathlib import Path


class ProjectStore:
    """Manage active/archive folders for validation projects."""

    def __init__(self, base_dir: str | Path | None = None) -> None:
        if base_dir is None:
            base_dir = Path.home() / "Documents" / "AudioValidatorProjects"
        self.base_dir = Path(base_dir)
        self.active_root = self.base_dir / "active"
        self.archive_root = self.base_dir / "archive"
        self.active_root.mkdir(parents=True, exist_ok=True)
        self.archive_root.mkdir(parents=True, exist_ok=True)

    def create_project(self) -> str:
        """Create and return a new project id."""
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        project_id = f"project-{stamp}-{uuid.uuid4().hex[:4]}"
        self.ensure_project_dir(project_id)
        return project_id

    def ensure_project_dir(self, project_id: str) -> Path:
        """Ensure active project directory and subfolders exist."""
        project_dir = self.get_active_project_dir(project_id)
        (project_dir / "docs").mkdir(parents=True, exist_ok=True)
        return project_dir

    def get_active_project_dir(self, project_id: str) -> Path:
        return self.active_root / project_id

    def get_archive_project_dir(self, project_id: str) -> Path:
        return self.archive_root / project_id

    def copy_doc_into_project(self, project_id: str, source_path: str) -> str:
        """Copy an imported document into the active project's docs folder."""
        source = Path(source_path)
        if not source.exists():
            raise FileNotFoundError(f"文档不存在: {source_path}")
        docs_dir = self.ensure_project_dir(project_id) / "docs"
        target = docs_dir / source.name
        if target.exists():
            target = self._next_available_name(docs_dir, source.stem, source.suffix)
        shutil.copy2(source, target)
        return str(target)

    def archive_project(self, project_id: str) -> Path:
        """Move active project folder into archive."""
        source = self.get_active_project_dir(project_id)
        if not source.exists():
            raise FileNotFoundError(f"项目不存在: {project_id}")
        target = self.get_archive_project_dir(project_id)
        if target.exists():
            suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
            target = self.archive_root / f"{project_id}-{suffix}"
        shutil.move(str(source), str(target))
        return target

    def has_project_content(self, project_id: str) -> bool:
        """Return True if active project has any files."""
        project_dir = self.get_active_project_dir(project_id)
        if not project_dir.exists():
            return False
        return any(path.is_file() for path in project_dir.rglob("*"))

    @staticmethod
    def _next_available_name(folder: Path, stem: str, suffix: str) -> Path:
        index = 1
        while True:
            candidate = folder / f"{stem}_{index}{suffix}"
            if not candidate.exists():
                return candidate
            index += 1

