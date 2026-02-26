"""Project-local storage and archive utilities."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any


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

    def _resolve_project_dir(self, project_id: str, *, archived: bool) -> Path:
        if archived:
            return self.get_archive_project_dir(project_id)
        return self.get_active_project_dir(project_id)

    def _state_file(self, project_id: str, *, archived: bool = False) -> Path:
        return self._resolve_project_dir(project_id, archived=archived) / "project_state.json"

    def _history_file(self, project_id: str, *, archived: bool = False) -> Path:
        return self._resolve_project_dir(project_id, archived=archived) / "validation_history.json"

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

    def restore_project(self, project_id: str) -> str:
        """Restore an archived project into active projects and return new id."""
        source = self.get_archive_project_dir(project_id)
        if not source.exists():
            raise FileNotFoundError(f"归档项目不存在: {project_id}")
        target = self.get_active_project_dir(project_id)
        new_project_id = project_id
        if target.exists():
            suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
            new_project_id = f"{project_id}-restored-{suffix}"
            target = self.get_active_project_dir(new_project_id)
        shutil.move(str(source), str(target))
        self.ensure_project_dir(new_project_id)
        return new_project_id

    def has_project_content(self, project_id: str) -> bool:
        """Return True if active project has any files."""
        project_dir = self.get_active_project_dir(project_id)
        if not project_dir.exists():
            return False
        return any(path.is_file() for path in project_dir.rglob("*"))

    def save_project_state(
        self,
        project_id: str,
        state: dict[str, Any],
        *,
        archived: bool = False,
    ) -> Path:
        """Save JSON state for project."""
        project_dir = self._resolve_project_dir(project_id, archived=archived)
        if not project_dir.exists():
            if archived:
                raise FileNotFoundError(f"项目不存在: {project_id}")
            self.ensure_project_dir(project_id)
            project_dir = self.get_active_project_dir(project_id)
        state_file = self._state_file(project_id, archived=archived)
        state_file.write_text(
            json.dumps(state, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return state_file

    def load_project_state(
        self,
        project_id: str,
        *,
        archived: bool = False,
    ) -> dict[str, Any] | None:
        """Load JSON state for project. Return None if missing/invalid."""
        state_file = self._state_file(project_id, archived=archived)
        if not state_file.exists():
            return None
        try:
            return json.loads(state_file.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return None

    def append_validation_history(
        self,
        project_id: str,
        entry: dict[str, Any],
        *,
        archived: bool = False,
    ) -> Path:
        """Append one validation history entry for a project."""
        project_dir = self._resolve_project_dir(project_id, archived=archived)
        if not project_dir.exists():
            if archived:
                raise FileNotFoundError(f"项目不存在: {project_id}")
            self.ensure_project_dir(project_id)
        history_file = self._history_file(project_id, archived=archived)
        history = self._read_history(history_file)
        history.append(entry)
        history_file.write_text(
            json.dumps(history, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return history_file

    def load_validation_history(
        self,
        project_id: str,
        *,
        limit: int = 20,
        archived: bool = False,
    ) -> list[dict[str, Any]]:
        """Load validation history entries (newest first)."""
        history_file = self._history_file(project_id, archived=archived)
        history = self._read_history(history_file)
        history.reverse()
        if limit > 0:
            return history[:limit]
        return history

    @staticmethod
    def _read_history(history_file: Path) -> list[dict[str, Any]]:
        if not history_file.exists():
            return []
        try:
            payload = json.loads(history_file.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return []
        if not isinstance(payload, list):
            return []
        return [entry for entry in payload if isinstance(entry, dict)]

    def list_active_projects(self) -> list[str]:
        """List active project IDs sorted by mtime desc."""
        return self._list_project_dirs(self.active_root)

    def list_archived_projects(self) -> list[str]:
        """List archived project IDs sorted by mtime desc."""
        return self._list_project_dirs(self.archive_root)

    @staticmethod
    def _list_project_dirs(root: Path) -> list[str]:
        if not root.exists():
            return []
        dirs = [p for p in root.iterdir() if p.is_dir()]
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return [p.name for p in dirs]

    @staticmethod
    def _next_available_name(folder: Path, stem: str, suffix: str) -> Path:
        index = 1
        while True:
            candidate = folder / f"{stem}_{index}{suffix}"
            if not candidate.exists():
                return candidate
            index += 1
