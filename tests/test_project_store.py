"""ProjectStore tests."""

from __future__ import annotations

from pathlib import Path

from src.project_store import ProjectStore


def test_copy_doc_to_active_project(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    source = tmp_path / "spec.xlsx"
    source.write_bytes(b"fake")

    copied = store.copy_doc_into_project(project_id, str(source))

    copied_path = Path(copied)
    assert copied_path.exists()
    assert copied_path.parent.name == "docs"
    assert copied_path.name == "spec.xlsx"


def test_archive_project_moves_folder(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    store.ensure_project_dir(project_id).joinpath("docs").mkdir(parents=True, exist_ok=True)

    archived_path = store.archive_project(project_id)

    assert archived_path.exists()
    assert not store.get_active_project_dir(project_id).exists()
    assert archived_path.parent.name == "archive"

