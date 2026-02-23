"""
列映射对话框单元测试

测试 ColumnMappingDialog 的核心逻辑：自动预选、手动映射、get_mapping 返回值。
"""

from __future__ import annotations

import pytest
from PyQt6.QtWidgets import QApplication

from src.ui.column_mapping_dialog import ColumnMappingDialog, _FIELD_OPTIONS

# PyQt6 需要一个 QApplication 实例才能创建 widget
_app = QApplication.instance() or QApplication([])


class TestColumnMappingDialog:
    """列映射对话框测试"""

    def test_dialog_title(self):
        """对话框标题应为"列映射设置" """
        dialog = ColumnMappingDialog(["文件名", "采样率"])
        assert dialog.windowTitle() == "列映射设置"

    def test_auto_select_known_headers(self):
        """已知别名列头应自动预选到对应字段"""
        headers = ["文件名", "采样率", "位深度", "音频格式", "声道数", "时长"]
        dialog = ColumnMappingDialog(headers)
        mapping = dialog.get_mapping()

        # 所有 6 列都应被自动映射
        assert len(mapping) == 6
        assert mapping[0] == "file_name"
        assert mapping[1] == "sample_rate"
        assert mapping[2] == "bit_depth"
        assert mapping[3] == "audio_format"
        assert mapping[4] == "channels"
        assert mapping[5] == "duration"

    def test_auto_select_english_headers(self):
        """英文别名列头也应自动预选"""
        headers = ["filename", "sample_rate", "bit_depth", "format", "channels", "duration"]
        dialog = ColumnMappingDialog(headers)
        mapping = dialog.get_mapping()

        assert mapping[0] == "file_name"
        assert mapping[1] == "sample_rate"
        assert mapping[2] == "bit_depth"
        assert mapping[3] == "audio_format"
        assert mapping[4] == "channels"
        assert mapping[5] == "duration"

    def test_unknown_headers_not_mapped(self):
        """未知列头应默认为"不映射"，不出现在 get_mapping 结果中"""
        headers = ["未知列A", "随机列B", "其他列C"]
        dialog = ColumnMappingDialog(headers)
        mapping = dialog.get_mapping()

        # 未知列头不应有映射
        assert len(mapping) == 0

    def test_mixed_known_unknown_headers(self):
        """混合已知和未知列头时，只映射已知的"""
        headers = ["序号", "文件名", "备注", "采样率"]
        dialog = ColumnMappingDialog(headers)
        mapping = dialog.get_mapping()

        # 只有 "文件名"(索引1) 和 "采样率"(索引3) 被映射
        assert 0 not in mapping  # "序号" 未映射
        assert mapping[1] == "file_name"
        assert 2 not in mapping  # "备注" 未映射
        assert mapping[3] == "sample_rate"

    def test_empty_headers(self):
        """空列头列表应正常创建对话框"""
        dialog = ColumnMappingDialog([])
        mapping = dialog.get_mapping()
        assert mapping == {}

    def test_manual_select_changes_mapping(self):
        """手动修改下拉框后，get_mapping 应返回新的映射"""
        headers = ["未知列"]
        dialog = ColumnMappingDialog(headers)

        # 初始应无映射
        assert dialog.get_mapping() == {}

        # 手动选择 "文件名"（索引 1 在 _FIELD_OPTIONS 中）
        dialog._combos[0].setCurrentIndex(1)
        mapping = dialog.get_mapping()
        assert mapping[0] == "file_name"

    def test_case_insensitive_auto_select(self):
        """列头匹配应忽略大小写"""
        headers = ["FileName", "SAMPLE_RATE", "Bit_Depth"]
        dialog = ColumnMappingDialog(headers)
        mapping = dialog.get_mapping()

        assert mapping[0] == "file_name"
        assert mapping[1] == "sample_rate"
        assert mapping[2] == "bit_depth"

    def test_whitespace_trimmed_auto_select(self):
        """列头匹配应去除首尾空格"""
        headers = ["  文件名  ", " 采样率 "]
        dialog = ColumnMappingDialog(headers)
        mapping = dialog.get_mapping()

        assert mapping[0] == "file_name"
        assert mapping[1] == "sample_rate"

    def test_combo_count_matches_headers(self):
        """下拉框数量应与列头数量一致"""
        headers = ["A", "B", "C", "D"]
        dialog = ColumnMappingDialog(headers)
        assert len(dialog._combos) == 4

    def test_field_options_count(self):
        """每个下拉框应有 7 个选项（1 个不映射 + 6 个字段）"""
        headers = ["测试列"]
        dialog = ColumnMappingDialog(headers)
        assert dialog._combos[0].count() == 7
