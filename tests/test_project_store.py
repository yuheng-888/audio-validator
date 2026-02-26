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


def test_project_state_save_and_load(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    state = {
        "audio_files": ["/tmp/a.wav"],
        "doc_path": "/tmp/spec.xlsx",
        "name_rules": {"prefixes": ["bgm_"], "suffixes": ["_final"]},
    }

    store.save_project_state(project_id, state)
    loaded = store.load_project_state(project_id)

    assert loaded is not None
    assert loaded["audio_files"] == ["/tmp/a.wav"]
    assert loaded["name_rules"]["prefixes"] == ["bgm_"]


def test_list_projects_and_restore_archived(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    store.ensure_project_dir(project_id).joinpath("docs", "a.txt").parent.mkdir(parents=True, exist_ok=True)
    store.ensure_project_dir(project_id).joinpath("docs", "a.txt").write_text("x", encoding="utf-8")

    store.archive_project(project_id)
    archived = store.list_archived_projects()
    assert project_id in archived

    restored_id = store.restore_project(project_id)
    assert restored_id in store.list_active_projects()
    assert project_id not in store.list_archived_projects()


def test_append_and_load_validation_history(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    first = {"run_at": "2026-02-26T20:00:00", "summary": {"failed": 3}}
    second = {"run_at": "2026-02-26T20:10:00", "summary": {"failed": 1}}

    store.append_validation_history(project_id, first)
    store.append_validation_history(project_id, second)
    history = store.load_validation_history(project_id)

    assert len(history) == 2
    assert history[0]["summary"]["failed"] == 1
    assert history[1]["summary"]["failed"] == 3


def test_load_validation_history_with_limit(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    for index in range(5):
        store.append_validation_history(
            project_id,
            {"run_at": f"2026-02-26T20:0{index}:00", "summary": {"failed": index}},
        )

    history = store.load_validation_history(project_id, limit=2)

    assert len(history) == 2
    assert history[0]["summary"]["failed"] == 4
    assert history[1]["summary"]["failed"] == 3


def test_archive_project_to_custom_root(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    custom_archive = tmp_path / "custom_archive"

    archived_path = store.archive_project(project_id, archive_root=custom_archive)

    assert archived_path.parent == custom_archive
    archived_records = store.list_archived_project_records()
    assert any(record["project_id"] == project_id for record in archived_records)


def test_trash_and_restore_active_project(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_id = store.create_project()
    store.ensure_project_dir(project_id).joinpath("docs", "a.txt").write_text("x", encoding="utf-8")

    trashed = store.trash_project(project_id, scope="active")
    trash_id = str(trashed["trash_id"])

    assert not store.get_active_project_dir(project_id).exists()
    trash_items = store.list_trash_items()
    assert any(item["trash_id"] == trash_id for item in trash_items)

    restored_path = store.restore_trash_item(trash_id)
    assert Path(restored_path).exists()
    assert "active" in Path(restored_path).parts


def test_list_all_history_entries_supports_project_filter(tmp_path: Path) -> None:
    store = ProjectStore(base_dir=tmp_path)
    project_a = store.create_project()
    project_b = store.create_project()
    store.append_validation_history(project_a, {"run_at": "2026-02-26T20:00:00", "summary": {"failed": 1}})
    store.append_validation_history(project_b, {"run_at": "2026-02-26T20:01:00", "summary": {"failed": 0}})

    only_a = store.list_all_history_entries(project_filter=project_a)
    all_items = store.list_all_history_entries()

    assert len(only_a) == 1
    assert only_a[0]["project_id"] == project_a
    assert len(all_items) >= 2
