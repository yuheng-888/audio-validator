"""
校验结果表格组件

提供 ResultTableWidget，继承 QTableWidget，用于展示音频校验结果。
支持红色标记不一致项、按状态筛选、顶部统计摘要。
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QHeaderView,
    QMenu,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.models import (
    FieldComparison,
    ValidationReport,
    ValidationResult,
    ValidationStatus,
    ValidationSummary,
)

# 状态枚举到中文显示文本的映射
_STATUS_TEXT_MAP: dict[ValidationStatus, str] = {
    ValidationStatus.PASSED: "通过",
    ValidationStatus.FAILED: "不通过",
    ValidationStatus.UNMATCHED: "未匹配",
    ValidationStatus.MISSING: "文件缺失",
    ValidationStatus.READ_ERROR: "读取失败",
}

# 中文筛选文本到状态枚举的映射（用于 set_filter）
_FILTER_STATUS_MAP: dict[str, ValidationStatus] = {
    "通过": ValidationStatus.PASSED,
    "不通过": ValidationStatus.FAILED,
    "未匹配": ValidationStatus.UNMATCHED,
    "文件缺失": ValidationStatus.MISSING,
    "读取失败": ValidationStatus.READ_ERROR,
}

# 表格列头定义
_COLUMN_HEADERS: list[str] = [
    "音频文件名",
    "文档文件名",
    "采样率(实际)", "采样率(期望)",
    "位深度(实际)", "位深度(期望)",
    "音频格式(实际)", "音频格式(期望)",
    "声道数(实际)", "声道数(期望)",
    "时长(实际)", "时长(期望)",
    "校验状态",
]

_STATUS_COLUMN_INDEX = 12

# 字段名到列索引的映射（实际值列, 期望值列）
_FIELD_COLUMN_MAP: dict[str, tuple[int, int]] = {
    "sample_rate": (2, 3),
    "bit_depth": (4, 5),
    "audio_format": (6, 7),
    "channels": (8, 9),
    "duration": (10, 11),
}

_DEFAULT_MISMATCH_BG = QColor(255, 236, 236)
_DEFAULT_MISMATCH_FONT = QColor(185, 28, 28)
_AUDIO_NAME_COLOR = QColor(30, 99, 216)
_DOC_NAME_COLOR = QColor(0, 121, 107)


class ResultTableWidget(QTableWidget):
    """
    校验结果表格，支持红色标记和状态筛选。

    功能：
    - set_results()：填充校验结果，应用红色标记样式
    - set_filter()：按校验状态筛选显示
    - 内部存储完整报告以支持筛选
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        # 内部存储校验报告，用于筛选时重新判断行可见性
        self._report: ValidationReport | None = None
        self._mismatch_bg_color = _DEFAULT_MISMATCH_BG
        self._mismatch_font_color = _DEFAULT_MISMATCH_FONT

        # ---- 表格基础配置 ----
        # 设置为只读，禁止编辑
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        # 启用排序功能
        self.setSortingEnabled(True)
        # 最后一列自动拉伸填满剩余空间
        header = self.horizontalHeader()
        if header is not None:
            header.setStretchLastSection(True)
            header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        # 选择整行
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        # 交替行颜色，提升可读性
        self.setAlternatingRowColors(True)
        # 允许自定义右键菜单
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)

    # ================================================================
    # 公开接口
    # ================================================================

    def set_results(self, report: ValidationReport) -> None:
        """
        填充校验结果到表格，应用红色标记样式。

        参数:
            report: 完整的校验报告，包含结果列表和统计摘要
        """
        # 保存报告引用，供筛选使用
        self._report = report

        # 排序会干扰行插入，先临时关闭
        self.setSortingEnabled(False)

        # 清空现有内容
        self.clearContents()
        self.setRowCount(0)

        # 设置列数和列头
        self.setColumnCount(len(_COLUMN_HEADERS))
        self.setHorizontalHeaderLabels(_COLUMN_HEADERS)

        # 逐行填充校验结果
        for result in report.results:
            row_idx = self.rowCount()
            self.insertRow(row_idx)
            self._fill_row(row_idx, result)

        # 恢复排序功能
        self.setSortingEnabled(True)
        # 自动调整列宽以适应内容
        self.resizeColumnsToContents()
        # 固定前两列（音频/文档文件名）
        header = self.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(0, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(0, 240)
            header.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
            header.resizeSection(1, 240)

    def set_filter(self, status_text: str) -> None:
        """
        按校验状态筛选显示行。

        参数:
            status_text: 筛选文本，如 "全部"、"通过"、"不通过"、"未匹配"、"文件缺失"
        """
        # 没有报告数据时无需筛选
        if self._report is None:
            return

        # "全部" 显示所有行
        if status_text == "全部":
            for row_idx in range(self.rowCount()):
                self.setRowHidden(row_idx, False)
            return

        # 查找目标状态枚举
        target_status = _FILTER_STATUS_MAP.get(status_text)

        # 遍历每一行，根据状态决定显示或隐藏
        for row_idx in range(self.rowCount()):
            status_item = self.item(row_idx, _STATUS_COLUMN_INDEX)
            if status_item is None:
                self.setRowHidden(row_idx, True)
                continue
            item_status = status_item.data(Qt.ItemDataRole.UserRole)
            should_show = (
                target_status is not None
                and item_status == target_status.value
            )
            self.setRowHidden(row_idx, not should_show)

    def set_mismatch_colors(self, bg_hex: str, font_hex: str) -> None:
        """Update mismatch highlight colors and refresh table if needed."""
        self._mismatch_bg_color = QColor(bg_hex)
        self._mismatch_font_color = QColor(font_hex)
        if self._report is not None:
            self.set_results(self._report)

    def clear_results(self) -> None:
        """Clear table and forget current report."""
        self._report = None
        self.setSortingEnabled(False)
        self.clearContents()
        self.setRowCount(0)
        self.setSortingEnabled(True)

    def _show_context_menu(self, pos) -> None:
        item = self.itemAt(pos)
        if item is None:
            return

        menu = QMenu(self)
        copy_action = menu.addAction("复制")
        action = menu.exec(self.viewport().mapToGlobal(pos))
        if action == copy_action:
            from PyQt6.QtWidgets import QApplication
            QApplication.clipboard().setText(item.text())

    # ================================================================
    # 内部方法
    # ================================================================

    def _fill_row(self, row_idx: int, result: ValidationResult) -> None:
        """
        填充单行数据并应用样式。

        参数:
            row_idx: 行索引
            result: 该行对应的校验结果
        """
        # 构建字段对比的快速查找字典（字段名 → FieldComparison）
        comparison_map: dict[str, FieldComparison] = {}
        for comp in result.comparisons:
            comparison_map[comp.field_name] = comp

        # ---- 第 0-1 列：音频/文档文件名 ----
        audio_name = result.audio.file_name if result.audio is not None else "-"
        spec_name = result.spec.file_name if result.spec is not None else "-"
        audio_name_item = QTableWidgetItem(audio_name)
        spec_name_item = QTableWidgetItem(spec_name)
        self._apply_name_item_style(
            audio_name_item,
            is_audio=True,
            has_value=result.audio is not None,
            status=result.status,
        )
        self._apply_name_item_style(
            spec_name_item,
            is_audio=False,
            has_value=result.spec is not None,
            status=result.status,
        )
        self.setItem(row_idx, 0, audio_name_item)
        self.setItem(row_idx, 1, spec_name_item)

        # ---- 第 2-11 列：各字段的实际值和期望值 ----
        for field_name, (actual_col, expected_col) in _FIELD_COLUMN_MAP.items():
            comp = comparison_map.get(field_name)

            if comp is not None:
                # 有对比数据时，填充实际值和期望值
                actual_text = self._format_value(comp.actual_value)
                expected_text = self._format_value(comp.expected_value)
                is_mismatch = not comp.is_match
            else:
                # 无对比数据时（UNMATCHED/MISSING/READ_ERROR），从 audio/spec 取值
                actual_text = self._get_field_from_audio(result, field_name)
                expected_text = self._get_field_from_spec(result, field_name)
                is_mismatch = False

            # 创建单元格并设置文本
            actual_item = QTableWidgetItem(actual_text)
            expected_item = QTableWidgetItem(expected_text)
            self.setItem(row_idx, actual_col, actual_item)
            self.setItem(row_idx, expected_col, expected_item)

            # 对不一致的字段应用红色背景
            self._apply_cell_style(row_idx, actual_col, is_mismatch)
            self._apply_cell_style(row_idx, expected_col, is_mismatch)

        # ---- 第 12 列：校验状态 ----
        status_text = _STATUS_TEXT_MAP.get(result.status, str(result.status.value))
        status_item = QTableWidgetItem(status_text)
        status_item.setData(Qt.ItemDataRole.UserRole, result.status.value)
        self.setItem(row_idx, 12, status_item)

    def _apply_cell_style(self, row: int, col: int, is_mismatch: bool) -> None:
        """
        设置单元格样式：不一致时红色背景。

        参数:
            row: 行索引
            col: 列索引
            is_mismatch: 是否不一致
        """
        item = self.item(row, col)
        if item is None:
            return

        if is_mismatch:
            # 不一致的单元格设置浅红色背景
            item.setBackground(self._mismatch_bg_color)

    def _apply_name_item_style(
        self,
        item: QTableWidgetItem,
        *,
        is_audio: bool,
        has_value: bool,
        status: ValidationStatus,
    ) -> None:
        """Set visual style for audio/doc name cells."""
        if not has_value:
            return
        if is_audio and status == ValidationStatus.UNMATCHED:
            item.setForeground(self._mismatch_font_color)
            return
        if is_audio:
            item.setForeground(_AUDIO_NAME_COLOR)
        else:
            item.setForeground(_DOC_NAME_COLOR)

    def _format_value(self, value: object) -> str:
        """
        将字段值格式化为显示文本。

        参数:
            value: 字段值，可能是 int、float、str 或 None

        返回:
            格式化后的字符串
        """
        if value is None:
            return "-"
        # 浮点数保留两位小数（主要用于时长）
        if isinstance(value, float):
            return f"{value:.2f}"
        return str(value)

    def _get_field_from_audio(
        self, result: ValidationResult, field_name: str
    ) -> str:
        """
        从 AudioMetadata 中获取指定字段的显示文本。

        参数:
            result: 校验结果
            field_name: 字段名

        返回:
            字段值的显示文本，无数据时返回 "-"
        """
        if result.audio is None:
            return "-"
        value = getattr(result.audio, field_name, None)
        return self._format_value(value)

    def _get_field_from_spec(
        self, result: ValidationResult, field_name: str
    ) -> str:
        """
        从 ExpectedSpec 中获取指定字段的显示文本。

        参数:
            result: 校验结果
            field_name: 字段名

        返回:
            字段值的显示文本，无数据时返回 "-"
        """
        if result.spec is None:
            return "-"
        value = getattr(result.spec, field_name, None)
        return self._format_value(value)
