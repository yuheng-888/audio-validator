"""
结果导出器模块

负责将校验结果导出为 Excel 文件（.xlsx），保留红色标记样式：
- 不一致字段单元格使用红色背景填充
- 不一致行的文件名单元格使用红色字体
- 第一行包含校验统计摘要信息
"""

from __future__ import annotations

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from src.models import (
    FieldComparison,
    ValidationReport,
    ValidationResult,
    ValidationStatus,
)

# 校验状态到中文标签的映射
STATUS_LABELS: dict[ValidationStatus, str] = {
    ValidationStatus.PASSED: "通过",
    ValidationStatus.FAILED: "不通过",
    ValidationStatus.UNMATCHED: "未匹配",
    ValidationStatus.MISSING: "文件缺失",
    ValidationStatus.READ_ERROR: "读取失败",
}

# 表头定义（第二行）
HEADERS: list[str] = [
    "文件名",
    "采样率(实际)", "采样率(期望)",
    "位深度(实际)", "位深度(期望)",
    "音频格式(实际)", "音频格式(期望)",
    "声道数(实际)", "声道数(期望)",
    "时长(实际)", "时长(期望)",
    "校验状态",
]

# 不一致字段的红色背景填充样式
RED_FILL = PatternFill(start_color="FFCCCC", end_color="FFCCCC", fill_type="solid")

# 不一致行文件名的红色字体样式
RED_FONT = Font(color="FF0000")

# 表头加粗字体样式
BOLD_FONT = Font(bold=True)


class ResultExporter:
    """校验结果导出器，将 ValidationReport 导出为带样式的 Excel 文件"""

    def export_xlsx(self, report: ValidationReport, output_path: str) -> None:
        """
        导出校验结果为 .xlsx 文件，保留红色标记样式。

        文件结构：
        - 第1行：校验统计摘要
        - 第2行：表头（加粗）
        - 第3行起：数据行（不一致项红色标记）
        """
        wb = Workbook()
        ws = wb.active
        ws.title = "校验结果"

        # 第1行：写入统计摘要信息
        summary = report.summary
        summary_text = (
            f"校验统计: 总计 {summary.total} | "
            f"通过 {summary.passed} | "
            f"不通过 {summary.failed} | "
            f"未匹配 {summary.unmatched} | "
            f"文件缺失 {summary.missing} | "
            f"读取失败 {summary.read_error}"
        )
        ws.cell(row=1, column=1, value=summary_text)

        # 第2行：写入表头并设置加粗
        for col_idx, header in enumerate(HEADERS, start=1):
            cell = ws.cell(row=2, column=col_idx, value=header)
            cell.font = BOLD_FONT

        # 第3行起：写入数据行
        for row_idx, result in enumerate(report.results, start=3):
            self._write_result_row(ws, row_idx, result)

        # 保存文件
        wb.save(output_path)

    def _write_result_row(self, ws, row: int, result: ValidationResult) -> None:
        """写入单条校验结果到指定行，并应用样式标记"""

        # 构建字段对比的快速查找字典（字段名 → FieldComparison）
        comparison_map: dict[str, FieldComparison] = {
            c.field_name: c for c in result.comparisons
        }

        # 判断该行是否存在不一致（用于文件名红色字体）
        has_mismatch = result.status == ValidationStatus.FAILED

        # 写入文件名（第1列）
        file_name_cell = ws.cell(row=row, column=1, value=result.file_name)
        if has_mismatch:
            # 不一致行的文件名设置红色字体
            file_name_cell.font = RED_FONT

        # 定义字段列映射：(字段名, 实际值列索引, 期望值列索引)
        field_columns = [
            ("sample_rate", 2, 3),
            ("bit_depth", 4, 5),
            ("audio_format", 6, 7),
            ("channels", 8, 9),
            ("duration", 10, 11),
        ]

        for field_name, actual_col, expected_col in field_columns:
            # 从对比结果中获取该字段的值
            comp = comparison_map.get(field_name)

            if comp is not None:
                # 有对比结果时，写入实际值和期望值
                actual_cell = ws.cell(row=row, column=actual_col, value=comp.actual_value)
                expected_cell = ws.cell(row=row, column=expected_col, value=comp.expected_value)

                # 不一致字段设置红色背景填充
                if not comp.is_match:
                    actual_cell.fill = RED_FILL
                    expected_cell.fill = RED_FILL
            else:
                # 无对比结果时（UNMATCHED/MISSING/READ_ERROR），尝试从关联数据填充
                actual_val = self._get_audio_field(result, field_name)
                expected_val = self._get_spec_field(result, field_name)
                ws.cell(row=row, column=actual_col, value=actual_val)
                ws.cell(row=row, column=expected_col, value=expected_val)

        # 写入校验状态（第12列），映射为中文标签
        ws.cell(row=row, column=12, value=STATUS_LABELS.get(result.status, str(result.status)))

    @staticmethod
    def _get_audio_field(result: ValidationResult, field_name: str):
        """从关联的 AudioMetadata 中获取指定字段值，无数据时返回 None"""
        if result.audio is None:
            return None
        return getattr(result.audio, field_name, None)

    @staticmethod
    def _get_spec_field(result: ValidationResult, field_name: str):
        """从关联的 ExpectedSpec 中获取指定字段值，无数据时返回 None"""
        if result.spec is None:
            return None
        return getattr(result.spec, field_name, None)
