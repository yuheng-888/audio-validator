"""ValidationEngine name normalization and matching tests."""

from __future__ import annotations

from src.models import AudioMetadata, ExpectedSpec
from src.validation_engine import ValidationEngine


def _audio(name: str) -> AudioMetadata:
    return AudioMetadata(
        file_name=name,
        file_path=f"/tmp/{name}",
        sample_rate=44100,
        bit_depth=16,
        audio_format="WAV",
        channels=2,
        duration=120.0,
    )


def _spec(name: str) -> ExpectedSpec:
    return ExpectedSpec(
        file_name=name,
        sample_rate=44100,
        bit_depth=16,
        audio_format="WAV",
        channels=2,
        duration=120.0,
        row_number=2,
    )


def test_prefix_suffix_rules_make_names_match() -> None:
    engine = ValidationEngine()
    engine.set_name_rules(prefixes=["bgm_"], suffixes=["_final"])

    report = engine.validate(
        [_audio("bgm_song_final.wav")],
        [_spec("song")],
    )

    assert report.summary.passed == 1
    assert report.summary.failed == 0
    assert report.summary.unmatched == 0
    assert report.summary.missing == 0


def test_without_rules_same_files_are_unmatched() -> None:
    engine = ValidationEngine()
    report = engine.validate(
        [_audio("bgm_song_final.wav")],
        [_spec("song")],
    )
    assert report.summary.unmatched == 1
    assert report.summary.missing == 1


def test_preview_match_shows_suggested_prefix() -> None:
    engine = ValidationEngine()
    preview = engine.preview_matching(
        [_audio("bgm_song.wav"), _audio("bgm_theme.wav")],
        [_spec("song"), _spec("theme")],
    )
    assert preview.matched_count == 0
    assert preview.unmatched_audio_count == 2
    assert preview.missing_spec_count == 2
    assert "bgm" in preview.suggested_prefixes


def test_preview_match_shows_suggested_suffix() -> None:
    engine = ValidationEngine()
    preview = engine.preview_matching(
        [_audio("song_final.wav"), _audio("theme_final.wav")],
        [_spec("song"), _spec("theme")],
    )
    assert preview.matched_count == 0
    assert "final" in preview.suggested_suffixes


def test_duration_tolerance_can_be_configured() -> None:
    engine = ValidationEngine()
    engine.set_compare_rules(duration_tolerance=0.5)
    report = engine.validate(
        [_audio("song.wav")],
        [
            ExpectedSpec(
                file_name="song",
                sample_rate=44100,
                bit_depth=16,
                audio_format="WAV",
                channels=2,
                duration=120.8,
                row_number=2,
            )
        ],
    )
    assert report.summary.failed == 1


def test_disabled_compare_field_does_not_fail_result() -> None:
    engine = ValidationEngine()
    engine.set_compare_rules(enabled_fields=["sample_rate", "channels"])
    report = engine.validate(
        [_audio("song.wav")],
        [
            ExpectedSpec(
                file_name="song",
                sample_rate=44100,
                bit_depth=24,
                audio_format="FLAC",
                channels=2,
                duration=999.0,
                row_number=2,
            )
        ],
    )
    assert report.summary.passed == 1
    assert report.summary.failed == 0
