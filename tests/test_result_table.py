"""
ResultTableWidget tests.

覆盖本次 UI 需求中的核心行为：
- 同时显示音频名和文档名
- 按颜色区分音频/文档名称
- 读取失败状态可筛选
- 参数不一致单元格高亮
"""

from __future__ import annotations

from PyQt6.QtGui import QColor

from src.models import (
    AudioMetadata,
    ExpectedSpec,
    FieldComparison,
    ValidationReport,
    ValidationResult,
    ValidationStatus,
    ValidationSummary,
)
from src.ui.result_table import ResultTableWidget


def _make_comparison(
    field_name: str, actual: object, expected: object, is_match: bool
) -> FieldComparison:
    return FieldComparison(
        field_name=field_name,
        actual_value=actual,
        expected_value=expected,
        is_match=is_match,
    )


def _make_audio(name: str) -> AudioMetadata:
    return AudioMetadata(
        file_name=name,
        file_path=f"/tmp/{name}",
        sample_rate=44100,
        bit_depth=16,
        audio_format="WAV",
        channels=2,
        duration=120.0,
        error=None,
    )


def _make_spec(name: str) -> ExpectedSpec:
    return ExpectedSpec(
        file_name=name,
        sample_rate=44100,
        bit_depth=16,
        audio_format="WAV",
        channels=2,
        duration=120.0,
        row_number=2,
    )


def _make_passed_result() -> ValidationResult:
    return ValidationResult(
        file_name="ok.wav",
        status=ValidationStatus.PASSED,
        comparisons=[
            _make_comparison("sample_rate", 44100, 44100, True),
            _make_comparison("bit_depth", 16, 16, True),
            _make_comparison("audio_format", "WAV", "WAV", True),
            _make_comparison("channels", 2, 2, True),
            _make_comparison("duration", 120.0, 120.0, True),
        ],
        audio=_make_audio("ok.wav"),
        spec=_make_spec("ok.wav"),
    )


def _make_failed_result() -> ValidationResult:
    return ValidationResult(
        file_name="bad.wav",
        status=ValidationStatus.FAILED,
        comparisons=[
            _make_comparison("sample_rate", 44100, 48000, False),
            _make_comparison("bit_depth", 16, 16, True),
            _make_comparison("audio_format", "WAV", "WAV", True),
            _make_comparison("channels", 2, 2, True),
            _make_comparison("duration", 120.0, 120.0, True),
        ],
        audio=_make_audio("bad.wav"),
        spec=_make_spec("bad.wav"),
    )


def _make_unmatched_result() -> ValidationResult:
    return ValidationResult(
        file_name="orphan.wav",
        status=ValidationStatus.UNMATCHED,
        comparisons=[],
        audio=_make_audio("orphan.wav"),
        spec=None,
    )


def _make_missing_result() -> ValidationResult:
    return ValidationResult(
        file_name="missing.wav",
        status=ValidationStatus.MISSING,
        comparisons=[],
        audio=None,
        spec=_make_spec("missing.wav"),
    )


def _make_read_error_result() -> ValidationResult:
    audio = _make_audio("broken.wav")
    audio.error = "read failed"
    return ValidationResult(
        file_name="broken.wav",
        status=ValidationStatus.READ_ERROR,
        comparisons=[],
        audio=audio,
        spec=None,
        error="read failed",
    )


def _make_report(*results: ValidationResult) -> ValidationReport:
    rows = list(results)
    return ValidationReport(
        results=rows,
        summary=ValidationSummary(
            total=len(rows),
            passed=sum(1 for r in rows if r.status == ValidationStatus.PASSED),
            failed=sum(1 for r in rows if r.status == ValidationStatus.FAILED),
            unmatched=sum(1 for r in rows if r.status == ValidationStatus.UNMATCHED),
            missing=sum(1 for r in rows if r.status == ValidationStatus.MISSING),
            read_error=sum(1 for r in rows if r.status == ValidationStatus.READ_ERROR),
        ),
    )


class TestSetResults:
    def test_column_count_is_13(self) -> None:
        widget = ResultTableWidget()
        widget.set_results(_make_report(_make_passed_result()))
        assert widget.columnCount() == 13

    def test_audio_and_doc_name_columns_exist(self) -> None:
        widget = ResultTableWidget()
        widget.set_results(_make_report(_make_unmatched_result(), _make_missing_result()))
        assert widget.item(0, 0).text() == "orphan.wav"
        assert widget.item(0, 1).text() == "-"
        assert widget.item(1, 0).text() == "-"
        assert widget.item(1, 1).text() == "missing.wav"

    def test_audio_and_doc_name_colors_are_distinct(self) -> None:
        widget = ResultTableWidget()
        widget.set_results(_make_report(_make_passed_result()))
        audio_color = widget.item(0, 0).foreground().color()
        doc_color = widget.item(0, 1).foreground().color()
        assert isinstance(audio_color, QColor)
        assert isinstance(doc_color, QColor)
        assert audio_color != doc_color

    def test_failed_field_uses_mismatch_background(self) -> None:
        widget = ResultTableWidget()
        widget.set_results(_make_report(_make_failed_result()))
        actual_item = widget.item(0, 2)
        expected_item = widget.item(0, 3)
        assert actual_item is not None
        assert expected_item is not None
        assert actual_item.background().color() == QColor(255, 236, 236)
        assert expected_item.background().color() == QColor(255, 236, 236)

    def test_unmatched_audio_name_uses_mismatch_font_color(self) -> None:
        widget = ResultTableWidget()
        widget.set_results(_make_report(_make_unmatched_result()))
        audio_name_item = widget.item(0, 0)
        assert audio_name_item is not None
        assert audio_name_item.foreground().color() == QColor(185, 28, 28)


class TestFilter:
    def test_filter_read_error(self) -> None:
        widget = ResultTableWidget()
        widget.set_results(
            _make_report(
                _make_passed_result(),
                _make_read_error_result(),
                _make_missing_result(),
            )
        )
        widget.set_filter("读取失败")
        assert widget.isRowHidden(0)
        assert not widget.isRowHidden(1)
        assert widget.isRowHidden(2)
