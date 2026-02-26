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
        self.trash_root = self.base_dir / "trash"
        self._archive_index_file = self.base_dir / "archive_index.json"
        self._trash_index_file = self.base_dir / "trash_index.json"
        self.active_root.mkdir(parents=True, exist_ok=True)
        self.archive_root.mkdir(parents=True, exist_ok=True)
        self.trash_root.mkdir(parents=True, exist_ok=True)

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

    def _resolve_project_dir(
        self,
        project_id: str,
        *,
        archived: bool,
        archive_path: str | Path | None = None,
    ) -> Path:
        if archived:
            if archive_path is not None:
                return Path(archive_path)
            return self.get_archive_project_dir(project_id)
        return self.get_active_project_dir(project_id)

    def _state_file(
        self,
        project_id: str,
        *,
        archived: bool = False,
        archive_path: str | Path | None = None,
    ) -> Path:
        return self._resolve_project_dir(
            project_id,
            archived=archived,
            archive_path=archive_path,
        ) / "project_state.json"

    def _history_file(
        self,
        project_id: str,
        *,
        archived: bool = False,
        archive_path: str | Path | None = None,
    ) -> Path:
        return self._resolve_project_dir(
            project_id,
            archived=archived,
            archive_path=archive_path,
        ) / "validation_history.json"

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

    def archive_project(
        self,
        project_id: str,
        *,
        archive_root: str | Path | None = None,
    ) -> Path:
        """Move active project folder into archive (custom root supported)."""
        source = self.get_active_project_dir(project_id)
        if not source.exists():
            raise FileNotFoundError(f"项目不存在: {project_id}")

        root = Path(archive_root) if archive_root is not None else self.archive_root
        root.mkdir(parents=True, exist_ok=True)
        target = root / project_id
        if target.exists():
            suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
            target = root / f"{project_id}-{suffix}"
        shutil.move(str(source), str(target))
        self._register_archive_path(target)
        return target

    def restore_project(
        self,
        project_id: str,
        *,
        archive_path: str | Path | None = None,
    ) -> str:
        """Restore an archived project into active projects and return new id."""
        source = self._resolve_archived_project_path(project_id, archive_path=archive_path)
        if source is None or not source.exists():
            raise FileNotFoundError(f"归档项目不存在: {project_id}")

        target = self.get_active_project_dir(project_id)
        new_project_id = project_id
        if target.exists():
            suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
            new_project_id = f"{project_id}-restored-{suffix}"
            target = self.get_active_project_dir(new_project_id)

        shutil.move(str(source), str(target))
        self.ensure_project_dir(new_project_id)
        self._remove_archive_path(source)
        return new_project_id

    def trash_project(
        self,
        project_id: str,
        *,
        scope: str,
        archive_path: str | Path | None = None,
    ) -> dict[str, Any]:
        """Move active/archive project into local trash for safe deletion."""
        if scope == "active":
            source = self.get_active_project_dir(project_id)
        elif scope == "archive":
            source = self._resolve_archived_project_path(project_id, archive_path=archive_path)
            if source is None:
                raise FileNotFoundError(f"归档项目不存在: {project_id}")
        else:
            raise ValueError(f"不支持的项目范围: {scope}")

        if not source.exists():
            raise FileNotFoundError(f"项目不存在: {project_id}")

        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        trash_id = f"trash-{stamp}-{uuid.uuid4().hex[:6]}"
        target = self.trash_root / f"{trash_id}-{project_id}"
        if target.exists():
            target = self._next_available_name(self.trash_root, f"{trash_id}-{project_id}", "")

        original_path = source
        shutil.move(str(source), str(target))
        if scope == "archive":
            self._remove_archive_path(original_path)

        entry = {
            "trash_id": trash_id,
            "project_id": project_id,
            "scope": scope,
            "path": str(target),
            "original_path": str(original_path),
            "deleted_at": datetime.now().isoformat(timespec="seconds"),
        }
        items = self._load_index(self._trash_index_file)
        items.append(entry)
        self._save_index(self._trash_index_file, items)
        return entry

    def list_trash_items(self) -> list[dict[str, Any]]:
        """List trash entries (newest first)."""
        items = self._load_index(self._trash_index_file)
        valid_items: list[dict[str, Any]] = []
        changed = False
        for item in items:
            path = Path(str(item.get("path", "")))
            if path.exists() and path.is_dir():
                valid_items.append(item)
            else:
                changed = True
        if changed:
            self._save_index(self._trash_index_file, valid_items)

        valid_items.sort(key=lambda item: str(item.get("deleted_at", "")), reverse=True)
        return valid_items

    def restore_trash_item(self, trash_id: str) -> str:
        """Restore one trashed project item and return restored path."""
        items = self._load_index(self._trash_index_file)
        restored_path: Path | None = None
        remaining: list[dict[str, Any]] = []

        for item in items:
            if str(item.get("trash_id")) != trash_id:
                remaining.append(item)
                continue

            source = Path(str(item.get("path", "")))
            if not source.exists():
                continue

            project_id = str(item.get("project_id", "")).strip()
            scope = str(item.get("scope", "active")).strip()
            original_path = Path(str(item.get("original_path", "")))

            if scope == "archive":
                target = original_path
                target.parent.mkdir(parents=True, exist_ok=True)
                if target.exists():
                    suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
                    target = target.parent / f"{target.name}-restored-{suffix}"
            else:
                target = self.get_active_project_dir(project_id)
                if target.exists():
                    suffix = datetime.now().strftime("%Y%m%d-%H%M%S")
                    target = self.get_active_project_dir(f"{project_id}-restored-{suffix}")

            shutil.move(str(source), str(target))
            restored_path = target
            if scope == "archive":
                self._register_archive_path(target)
            else:
                (target / "docs").mkdir(parents=True, exist_ok=True)

        self._save_index(self._trash_index_file, remaining)
        if restored_path is None:
            raise FileNotFoundError(f"回收站项目不存在: {trash_id}")
        return str(restored_path)

    def delete_trash_item_permanently(self, trash_id: str) -> None:
        """Permanently remove one trashed project item."""
        items = self._load_index(self._trash_index_file)
        remaining: list[dict[str, Any]] = []
        found = False
        for item in items:
            if str(item.get("trash_id")) != trash_id:
                remaining.append(item)
                continue
            path = Path(str(item.get("path", "")))
            if path.exists() and path.is_dir():
                shutil.rmtree(path)
            found = True
        self._save_index(self._trash_index_file, remaining)
        if not found:
            raise FileNotFoundError(f"回收站项目不存在: {trash_id}")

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
        archive_path: str | Path | None = None,
    ) -> Path:
        """Save JSON state for project."""
        project_dir = self._resolve_project_dir(
            project_id,
            archived=archived,
            archive_path=archive_path,
        )
        if not project_dir.exists():
            if archived:
                raise FileNotFoundError(f"项目不存在: {project_id}")
            self.ensure_project_dir(project_id)
            project_dir = self.get_active_project_dir(project_id)
        state_file = self._state_file(
            project_id,
            archived=archived,
            archive_path=archive_path,
        )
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
        archive_path: str | Path | None = None,
    ) -> dict[str, Any] | None:
        """Load JSON state for project. Return None if missing/invalid."""
        state_file = self._state_file(
            project_id,
            archived=archived,
            archive_path=archive_path,
        )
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
        archive_path: str | Path | None = None,
    ) -> Path:
        """Append one validation history entry for a project."""
        project_dir = self._resolve_project_dir(
            project_id,
            archived=archived,
            archive_path=archive_path,
        )
        if not project_dir.exists():
            if archived:
                raise FileNotFoundError(f"项目不存在: {project_id}")
            self.ensure_project_dir(project_id)
        history_file = self._history_file(
            project_id,
            archived=archived,
            archive_path=archive_path,
        )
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
        archive_path: str | Path | None = None,
    ) -> list[dict[str, Any]]:
        """Load validation history entries (newest first)."""
        history_file = self._history_file(
            project_id,
            archived=archived,
            archive_path=archive_path,
        )
        history = self._read_history(history_file)
        history.reverse()
        if limit > 0:
            return history[:limit]
        return history

    def list_all_history_entries(
        self,
        *,
        project_filter: str | None = None,
        search_text: str | None = None,
        limit_per_project: int = 20,
    ) -> list[dict[str, Any]]:
        """List merged history entries across active and archived projects."""
        project_filter_text = project_filter.strip() if isinstance(project_filter, str) else ""
        search = search_text.strip().lower() if isinstance(search_text, str) else ""
        rows: list[dict[str, Any]] = []

        for record in self.list_active_project_records() + self.list_archived_project_records():
            project_id = str(record.get("project_id", ""))
            if project_filter_text and project_id != project_filter_text:
                continue

            project_path = Path(str(record.get("path", "")))
            history_file = project_path / "validation_history.json"
            history = self._read_history(history_file)
            if limit_per_project > 0:
                history = history[-limit_per_project:]

            for entry in reversed(history):
                payload_text = json.dumps(entry, ensure_ascii=False).lower()
                if search and search not in payload_text and search not in project_id.lower():
                    continue
                rows.append(
                    {
                        "project_id": project_id,
                        "scope": str(record.get("scope", "active")),
                        "project_path": str(project_path),
                        "entry": entry,
                    }
                )

        rows.sort(key=lambda row: str(row.get("entry", {}).get("run_at", "")), reverse=True)
        return rows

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
        return [record["project_id"] for record in self.list_active_project_records()]

    def list_active_project_records(self) -> list[dict[str, str]]:
        """List active projects with absolute paths."""
        records = [
            {
                "project_id": path.name,
                "path": str(path),
                "scope": "active",
            }
            for path in self._list_project_dirs(self.active_root)
        ]
        return records

    def list_archived_projects(self) -> list[str]:
        """List archived project IDs sorted by mtime desc."""
        return [record["project_id"] for record in self.list_archived_project_records()]

    def list_archived_project_records(self) -> list[dict[str, str]]:
        """List archived projects across default/custom roots with absolute paths."""
        records_by_path: dict[str, dict[str, str]] = {}

        for path in self._list_project_dirs(self.archive_root):
            records_by_path[str(path)] = {
                "project_id": path.name,
                "path": str(path),
                "scope": "archive",
            }

        for item in self._load_index(self._archive_index_file):
            archive_path = Path(str(item.get("path", "")))
            if not archive_path.exists() or not archive_path.is_dir():
                continue
            records_by_path[str(archive_path)] = {
                "project_id": archive_path.name,
                "path": str(archive_path),
                "scope": "archive",
            }

        records = list(records_by_path.values())
        records.sort(key=lambda row: Path(row["path"]).stat().st_mtime, reverse=True)
        return records

    def _resolve_archived_project_path(
        self,
        project_id: str,
        *,
        archive_path: str | Path | None = None,
    ) -> Path | None:
        if archive_path is not None:
            candidate = Path(archive_path)
            if candidate.exists() and candidate.is_dir():
                return candidate
            return None

        default_path = self.get_archive_project_dir(project_id)
        if default_path.exists() and default_path.is_dir():
            return default_path

        candidates: list[Path] = []
        for record in self.list_archived_project_records():
            if record.get("project_id") == project_id:
                candidates.append(Path(str(record["path"])))
        if not candidates:
            return None
        candidates.sort(key=lambda path: path.stat().st_mtime, reverse=True)
        return candidates[0]

    def _register_archive_path(self, project_path: Path) -> None:
        """Persist archived path so custom roots can be discovered later."""
        normalized = str(project_path.resolve())
        items = self._load_index(self._archive_index_file)
        filtered = [item for item in items if str(item.get("path", "")) != normalized]
        filtered.append(
            {
                "project_id": project_path.name,
                "path": normalized,
                "archived_at": datetime.now().isoformat(timespec="seconds"),
            }
        )
        self._save_index(self._archive_index_file, filtered)

    def _remove_archive_path(self, project_path: Path) -> None:
        normalized = str(project_path.resolve())
        items = self._load_index(self._archive_index_file)
        filtered = [item for item in items if str(item.get("path", "")) != normalized]
        if len(filtered) != len(items):
            self._save_index(self._archive_index_file, filtered)

    @staticmethod
    def _load_index(index_file: Path) -> list[dict[str, Any]]:
        if not index_file.exists():
            return []
        try:
            payload = json.loads(index_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []
        if not isinstance(payload, list):
            return []
        return [row for row in payload if isinstance(row, dict)]

    @staticmethod
    def _save_index(index_file: Path, items: list[dict[str, Any]]) -> None:
        index_file.write_text(
            json.dumps(items, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    @staticmethod
    def _list_project_dirs(root: Path) -> list[Path]:
        if not root.exists():
            return []
        dirs = [p for p in root.iterdir() if p.is_dir()]
        dirs.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        return dirs

    @staticmethod
    def _next_available_name(folder: Path, stem: str, suffix: str) -> Path:
        index = 1
        while True:
            candidate = folder / f"{stem}_{index}{suffix}"
            if not candidate.exists():
                return candidate
            index += 1
