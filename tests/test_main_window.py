"""MainWindow behavior tests for reset and source display."""

from __future__ import annotations

from pathlib import Path

from src.models import AudioMetadata, ExpectedSpec
from src.project_store import ProjectStore
from src.ui.main_window import MainWindow


def _audio(name: str) -> AudioMetadata:
    return AudioMetadata(
        file_name=name,
        file_path=f"/tmp/{name}",
        sample_rate=44100,
        bit_depth=16,
        audio_format="WAV",
        channels=2,
        duration=100.0,
    )


def _spec(name: str) -> ExpectedSpec:
    return ExpectedSpec(
        file_name=name,
        sample_rate=44100,
        bit_depth=16,
        audio_format="WAV",
        channels=2,
        duration=100.0,
        row_number=2,
    )


def test_clear_audio_keeps_doc_data() -> None:
    window = MainWindow()
    window._audios = [_audio("a.wav")]
    window._specs = [_spec("a.wav")]
    window._audio_source_dirs = ["/tmp/audio_a"]

    window.on_clear_audio()

    assert window._audios == []
    assert len(window._specs) == 1
    assert "未导入" in window._audio_source_label.text()


def test_clear_doc_keeps_audio_data() -> None:
    window = MainWindow()
    window._audios = [_audio("a.wav")]
    window._specs = [_spec("a.wav")]
    window._current_doc_name = "spec.xlsx"
    window._doc_display_path = "/tmp/spec.xlsx"

    window.on_clear_doc()

    assert len(window._audios) == 1
    assert window._specs == []
    assert "未导入" in window._doc_source_label.text()


def test_audio_source_label_shows_folder_name() -> None:
    window = MainWindow()
    window._audio_source_dirs = ["/data/project/Audios"]
    window._update_source_labels()

    assert "Audios" in window._audio_source_label.text()


def test_doc_is_copied_into_project_storage(tmp_path: Path) -> None:
    window = MainWindow()
    window._project_store = ProjectStore(base_dir=tmp_path)
    window._project_id = window._project_store.create_project()
    source = tmp_path / "spec.csv"
    source.write_text("file_name,sample_rate\na.wav,44100\n", encoding="utf-8")

    copied = window._save_doc_to_project(str(source))

    copied_path = Path(copied)
    assert copied_path.exists()
    assert "active" in copied_path.parts
    assert copied_path.name == "spec.csv"

