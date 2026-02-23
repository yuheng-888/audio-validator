"""
ResultTableWidget 单元测试

测试校验结果表格的核心功能：数据填充、红色标记样式、状态筛选。
"""

from __future__ import annotations

import sys

import pytest
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import QApplication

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

# PyQt6 要求全局唯一的 QApplication 实例
_app = QApplication.instance() or QApplication(sys.argv)


# ============================================================
# 测试数据工厂
# ============================================================

def _make_comparison(
    field_name: str, actual: object, expected: object, is_match: bool
) -> FieldComparison:
    """创建一个 FieldComparison 实例"""
    return FieldComparison(
        field_name=field_name,
        actual_value=actual,
        expected_value=expected,
        is_match=is_match,
    )


def _make_passed_result() -> ValidationResult:
    """创建一个全部通过的校验结果"""
    return ValidationResult(
        file_name="good.wav",
        status=ValidationStatus.PASSED,
        comparisons=[
            _make_comparison("sample_rate", 44100, 44100, True),
            _make_comparison("bit_depth", 16, 16, True),
            _make_comparison("audio_format", "WAV", "WAV", True),
            _make_comparison("channels", 2, 2, True),
            _make_comparison("duration", 120.0, 120.5, True),
        ],
    )


def _make_failed_result() -> ValidationResult:
    """创建一个有不一致字段的校验结果"""
    return ValidationResult(
        file_name="bad.mp3",
        status=ValidationStatus.FAILED,
        comparisons=[
            _make_comparison("sample_rate", 44100, 48000, False),
            _make_comparison("bit_depth", 16, 24, False),
            _make_comparison("audio_format", "MP3", "MP3", True),
            _make_comparison("channels", 2, 2, True),
            _make_comparison("duration", 180.0, 180.0, True),
        ],
    )


def _make_unmatched_result() -> ValidationResult:
    """创建一个未匹配的校验结果"""
    return ValidationResult(
        file_name="orphan.flac",
        status=ValidationStatus.UNMATCHED,
        comparisons=[],
        audio=AudioMetadata(
            file_name="orphan.flac",
            file_path="/tmp/orphan.flac",
            sample_rate=96000,
            bit_depth=24,
            audio_format="FLAC",
            channels=1,
            duration=60.0,
        ),
    )


def _make_missing_result() -> ValidationResult:
    """创建一个文件缺失的校验结果"""
    return ValidationResult(
        file_name="missing_file",
        status=ValidationStatus.MISSING,
        comparisons=[],
        spec=ExpectedSpec(
            file_name="missing_file",
            sample_rate=44100,
            bit_depth=16,
            audio_format="WAV",
            channels=2,
            duration=90.0,
            row_number=5,
        ),
    )


def _make_report(*results: ValidationResult) -> ValidationReport:
    """根据给定结果列表创建 ValidationReport"""
    result_list = list(results)
    passed = sum(1 for r in result_list if r.status == ValidationStatus.PASSED)
    failed = sum(1 for r in result_list if r.status == ValidationStatus.FAILED)
    unmatched = sum(1 for r in result_list if r.status == ValidationStatus.UNMATCHED)
    missing = sum(1 for r in result_list if r.status == ValidationStatus.MISSING)
    return ValidationReport(
        results=result_list,
        summary=ValidationSummary(
            total=len(result_list),
            passed=passed,
            failed=failed,
            unmatched=unmatched,
            missing=missing,
        ),
    )


# ============================================================
# 测试用例
# ============================================================


class TestSetResults:
    """测试 set_results() 方法"""

    def test_row_count_matches_results(self) -> None:
        """行数应等于校验结果数量"""
        widget = ResultTableWidget()
        report = _make_report(
            _make_passed_result(), _make_failed_result(), _make_unmatched_result()
        )
        widget.set_results(report)
        assert widget.rowCount() == 3

    def test_column_count_is_12(self) -> None:
        """列数应为 12"""
        widget = ResultTableWidget()
        report = _make_report(_make_passed_result())
        widget.set_results(report)
        assert widget.columnCount() == 12

    def test_file_name_column(self) -> None:
        """第 0 列应显示文件名"""
        widget = ResultTableWidget()
        report = _make_report(_make_passed_result())
        widget.set_results(report)
        item = widget.item(0, 0)
        assert item is not None
        assert item.text() == "good.wav"

    def test_status_column_chinese_text(self) -> None:
        """第 11 列应显示中文状态文本"""
        widget = ResultTableWidget()
        report = _make_report(
            _make_passed_result(),
            _make_failed_result(),
            _make_unmatched_result(),
            _make_missing_result(),
        )
        widget.set_results(report)
        assert widget.item(0, 11).text() == "通过"
        assert widget.item(1, 11).text() == "不通过"
        assert widget.item(2, 11).text() == "未匹配"
        assert widget.item(3, 11).text() == "文件缺失"

    def test_actual_and_expected_values(self) -> None:
        """实际值和期望值应正确填充到对应列"""
        widget = ResultTableWidget()
        report = _make_report(_make_passed_result())
        widget.set_results(report)
        # 采样率(实际) = 44100, 采样率(期望) = 44100
        assert widget.item(0, 1).text() == "44100"
        assert widget.item(0, 2).text() == "44100"

    def test_empty_report(self) -> None:
        """空报告应显示 0 行"""
        widget = ResultTableWidget()
        report = _make_report()
        widget.set_results(report)
        assert widget.rowCount() == 0

    def test_set_results_clears_previous(self) -> None:
        """再次调用 set_results 应清除旧数据"""
        widget = ResultTableWidget()
        report1 = _make_report(_make_passed_result(), _make_failed_result())
        widget.set_results(report1)
        assert widget.rowCount() == 2

        report2 = _make_report(_make_passed_result())
        widget.set_results(report2)
        assert widget.rowCount() == 1


class TestRedMarkStyles:
    """测试红色标记样式"""

    def test_failed_row_file_name_red_font(self) -> None:
        """不通过行的文件名应为红色字体"""
        widget = ResultTableWidget()
        report = _make_report(_make_failed_result())
        widget.set_results(report)
        item = widget.item(0, 0)
        assert item is not None
        # 检查前景色为红色
        fg_color = item.foreground().color()
        assert fg_color.red() == 255
        assert fg_color.green() == 0
        assert fg_color.blue() == 0

    def test_passed_row_file_name_no_red_font(self) -> None:
        """通过行的文件名不应有红色字体"""
        widget = ResultTableWidget()
        report = _make_report(_make_passed_result())
        widget.set_results(report)
        item = widget.item(0, 0)
        assert item is not None
        # 通过行的前景色不应是红色
        fg_color = item.foreground().color()
        assert not (fg_color.red() == 255 and fg_color.green() == 0 and fg_color.blue() == 0)

    def test_mismatched_cell_red_background(self) -> None:
        """不一致字段的单元格应有红色背景"""
        widget = ResultTableWidget()
        report = _make_report(_make_failed_result())
        widget.set_results(report)
        # sample_rate 不一致，实际值列 = 1，期望值列 = 2
        actual_item = widget.item(0, 1)
        expected_item = widget.item(0, 2)
        assert actual_item is not None
        assert expected_item is not None
        # 检查背景色为浅红色 (255, 204, 204)
        bg_actual = actual_item.background().color()
        assert bg_actual.red() == 255
        assert bg_actual.green() == 204
        assert bg_actual.blue() == 204

    def test_matched_cell_no_red_background(self) -> None:
        """一致字段的单元格不应有红色背景"""
        widget = ResultTableWidget()
        report = _make_report(_make_failed_result())
        widget.set_results(report)
        # audio_format 一致，实际值列 = 5
        item = widget.item(0, 5)
        assert item is not None
        bg = item.background().color()
        # 不应是浅红色
        assert not (bg.red() == 255 and bg.green() == 204 and bg.blue() == 204)


class TestSetFilter:
    """测试 set_filter() 方法"""

    def _make_mixed_report(self) -> ValidationReport:
        """创建包含多种状态的报告"""
        return _make_report(
            _make_passed_result(),
            _make_failed_result(),
            _make_unmatched_result(),
            _make_missing_result(),
        )

    def test_filter_all_shows_all_rows(self) -> None:
        """筛选"全部"应显示所有行"""
        widget = ResultTableWidget()
        report = self._make_mixed_report()
        widget.set_results(report)
        widget.set_filter("全部")
        for row in range(widget.rowCount()):
            assert not widget.isRowHidden(row)

    def test_filter_passed(self) -> None:
        """筛选"通过"应只显示 PASSED 行"""
        widget = ResultTableWidget()
        report = self._make_mixed_report()
        widget.set_results(report)
        widget.set_filter("通过")
        # 第 0 行是 PASSED，应可见
        assert not widget.isRowHidden(0)
        # 其他行应隐藏
        assert widget.isRowHidden(1)
        assert widget.isRowHidden(2)
        assert widget.isRowHidden(3)

    def test_filter_failed(self) -> None:
        """筛选"不通过"应只显示 FAILED 行"""
        widget = ResultTableWidget()
        report = self._make_mixed_report()
        widget.set_results(report)
        widget.set_filter("不通过")
        assert widget.isRowHidden(0)
        assert not widget.isRowHidden(1)
        assert widget.isRowHidden(2)
        assert widget.isRowHidden(3)

    def test_filter_unmatched(self) -> None:
        """筛选"未匹配"应只显示 UNMATCHED 行"""
        widget = ResultTableWidget()
        report = self._make_mixed_report()
        widget.set_results(report)
        widget.set_filter("未匹配")
        assert widget.isRowHidden(0)
        assert widget.isRowHidden(1)
        assert not widget.isRowHidden(2)
        assert widget.isRowHidden(3)

    def test_filter_missing(self) -> None:
        """筛选"文件缺失"应只显示 MISSING 行"""
        widget = ResultTableWidget()
        report = self._make_mixed_report()
        widget.set_results(report)
        widget.set_filter("文件缺失")
        assert widget.isRowHidden(0)
        assert widget.isRowHidden(1)
        assert widget.isRowHidden(2)
        assert not widget.isRowHidden(3)

    def test_filter_then_all_restores(self) -> None:
        """先筛选再选"全部"应恢复所有行可见"""
        widget = ResultTableWidget()
        report = self._make_mixed_report()
        widget.set_results(report)
        widget.set_filter("通过")
        widget.set_filter("全部")
        for row in range(widget.rowCount()):
            assert not widget.isRowHidden(row)

    def test_filter_without_report_no_error(self) -> None:
        """没有报告数据时调用 set_filter 不应报错"""
        widget = ResultTableWidget()
        widget.set_filter("通过")  # 不应抛异常


class TestTableConfig:
    """测试表格基础配置"""

    def test_read_only(self) -> None:
        """表格应为只读"""
        widget = ResultTableWidget()
        from PyQt6.QtWidgets import QAbstractItemView
        assert widget.editTriggers() == QAbstractItemView.EditTrigger.NoEditTriggers

    def test_sorting_enabled(self) -> None:
        """表格应启用排序"""
        widget = ResultTableWidget()
        assert widget.isSortingEnabled()
