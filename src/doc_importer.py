"""
文档导入器模块

负责解析 Excel (.xlsx) 和 CSV (.csv) 文件中的期望音频参数。
支持中英文列名自动识别，多种编码兼容，缺失文件名行自动跳过。
"""

from __future__ import annotations

import csv
import io
import os
from pathlib import Path

import openpyxl

from src.models import DocImportResult, ExpectedSpec, SkippedRow


class DocImporter:
    """文档导入器，解析 Excel/CSV 中的期望音频参数"""

    # 已知列名别名 → ExpectedSpec 字段名的映射（所有别名均为小写，匹配时统一转小写）
    COLUMN_ALIASES: dict[str, str] = {
        # file_name 字段的别名
        "文件名": "file_name",
        "filename": "file_name",
        "file_name": "file_name",
        "名称": "file_name",
        "name": "file_name",
        "音频名": "file_name",
        "audio_name": "file_name",
        # sample_rate 字段的别名
        "采样率": "sample_rate",
        "sample_rate": "sample_rate",
        "samplerate": "sample_rate",
        "采样频率": "sample_rate",
        # bit_depth 字段的别名
        "位深度": "bit_depth",
        "bit_depth": "bit_depth",
        "bitdepth": "bit_depth",
        "位深": "bit_depth",
        "bits": "bit_depth",
        # audio_format 字段的别名
        "音频格式": "audio_format",
        "audio_format": "audio_format",
        "format": "audio_format",
        "格式": "audio_format",
        # channels 字段的别名
        "声道": "channels",
        "channels": "channels",
        "声道数": "channels",
        "channel": "channels",
        # duration 字段的别名
        "时长": "duration",
        "duration": "duration",
        "长度": "duration",
        "时间": "duration",
    }

    # CSV 解析时尝试的编码顺序
    _CSV_ENCODINGS: list[str] = ["utf-8-sig", "utf-8", "gbk", "latin-1"]

    def import_file(self, file_path: str) -> DocImportResult:
        """
        导入文档，根据扩展名分发到对应的解析方法。

        Args:
            file_path: 文档文件路径（.xlsx 或 .csv）

        Returns:
            DocImportResult 包含解析结果、跳过行和列映射

        Raises:
            ValueError: 文件格式不是 .xlsx 或 .csv
            FileNotFoundError: 文件不存在
        """
        # 先检查扩展名是否支持
        ext = Path(file_path).suffix.lower()
        if ext not in (".xlsx", ".csv"):
            raise ValueError(f"不支持的文件格式: {ext}，仅支持 .xlsx 和 .csv")

        # 再检查文件是否存在
        if not os.path.isfile(file_path):
            raise FileNotFoundError(f"文件不存在: {file_path}")

        # 根据扩展名分发到对应解析器
        if ext == ".xlsx":
            return self._parse_xlsx(file_path)
        else:
            return self._parse_csv(file_path)

    def _parse_xlsx(self, file_path: str) -> DocImportResult:
        """
        解析 .xlsx 文件，提取期望参数。

        使用 openpyxl 读取工作簿的活动工作表，
        第一行作为列头进行自动映射，后续行作为数据行。
        """
        # 以只读模式打开，提升大文件性能
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        ws = wb.active

        specs: list[ExpectedSpec] = []
        skipped_rows: list[SkippedRow] = []

        # 读取所有行数据
        rows = list(ws.iter_rows(values_only=True))
        wb.close()

        # 空文件处理
        if not rows:
            return DocImportResult(specs=[], skipped_rows=[], column_mapping={})

        # 第一行作为列头，进行自动映射
        headers = [str(cell) if cell is not None else "" for cell in rows[0]]
        column_mapping = self._map_columns(headers)

        # 逐行解析数据（从第二行开始，行号从 2 开始，因为 Excel 第 1 行是表头）
        for row_idx, row in enumerate(rows[1:], start=2):
            spec = self._row_to_spec(row, column_mapping, row_idx)
            if spec is None:
                # 缺少文件名，记录到跳过行
                skipped_rows.append(SkippedRow(
                    row_number=row_idx,
                    reason="缺少文件名字段"
                ))
            else:
                specs.append(spec)

        return DocImportResult(
            specs=specs,
            skipped_rows=skipped_rows,
            column_mapping=column_mapping,
        )

    def _parse_csv(self, file_path: str) -> DocImportResult:
        """
        解析 .csv 文件，提取期望参数。

        按顺序尝试 UTF-8-sig、UTF-8、GBK、Latin-1 编码，
        使用第一个能成功解码的编码读取文件内容。
        """
        # 尝试多种编码读取文件内容
        content = self._read_csv_content(file_path)

        # 使用 csv.reader 解析
        reader = csv.reader(io.StringIO(content))
        all_rows = list(reader)

        specs: list[ExpectedSpec] = []
        skipped_rows: list[SkippedRow] = []

        # 空文件处理
        if not all_rows:
            return DocImportResult(specs=[], skipped_rows=[], column_mapping={})

        # 第一行作为列头
        headers = all_rows[0]
        column_mapping = self._map_columns(headers)

        # 逐行解析数据（从第二行开始，行号从 2 开始）
        for row_idx, row in enumerate(all_rows[1:], start=2):
            spec = self._row_to_spec(row, column_mapping, row_idx)
            if spec is None:
                skipped_rows.append(SkippedRow(
                    row_number=row_idx,
                    reason="缺少文件名字段"
                ))
            else:
                specs.append(spec)

        return DocImportResult(
            specs=specs,
            skipped_rows=skipped_rows,
            column_mapping=column_mapping,
        )

    def _read_csv_content(self, file_path: str) -> str:
        """
        尝试多种编码读取 CSV 文件内容。

        按 UTF-8-sig → UTF-8 → GBK → Latin-1 顺序尝试，
        返回第一个成功解码的结果。Latin-1 作为兜底编码不会失败。
        """
        raw_bytes = Path(file_path).read_bytes()

        for encoding in self._CSV_ENCODINGS:
            try:
                return raw_bytes.decode(encoding)
            except (UnicodeDecodeError, LookupError):
                continue

        # Latin-1 理论上不会失败，但以防万一
        raise ValueError(f"无法解码文件: {file_path}，已尝试编码: {self._CSV_ENCODINGS}")

    def _map_columns(self, headers: list[str]) -> dict[int, str]:
        """
        自动映射列索引到 ExpectedSpec 字段名。

        对每个列头去首尾空格并转小写后，在 COLUMN_ALIASES 中查找匹配。
        返回 {列索引: 字段名} 的映射字典。
        """
        mapping: dict[int, str] = {}
        for col_idx, header in enumerate(headers):
            # 归一化列头：去首尾空格 + 转小写
            normalized = header.strip().lower()
            if normalized in self.COLUMN_ALIASES:
                field_name = self.COLUMN_ALIASES[normalized]
                # 同一字段只取第一次出现的列
                if field_name not in mapping.values():
                    mapping[col_idx] = field_name
        return mapping

    def _row_to_spec(
        self,
        row: tuple | list,
        column_mapping: dict[int, str],
        row_number: int,
    ) -> ExpectedSpec | None:
        """
        将一行数据转换为 ExpectedSpec。

        如果该行没有 file_name 值（为空或 None），返回 None 表示跳过。
        """
        # 提取各字段的原始值
        raw_values: dict[str, str | None] = {}
        for col_idx, field_name in column_mapping.items():
            # 防止行数据列数不足
            if col_idx < len(row):
                val = row[col_idx]
                # 将值转为字符串，None 保持为 None
                raw_values[field_name] = str(val).strip() if val is not None else None
            else:
                raw_values[field_name] = None

        # 检查 file_name 是否存在且非空
        file_name = raw_values.get("file_name")
        if not file_name:
            return None

        # 解析各字段的数值
        return ExpectedSpec(
            file_name=file_name,
            sample_rate=self._parse_int(raw_values.get("sample_rate")),
            bit_depth=self._parse_int(raw_values.get("bit_depth")),
            audio_format=raw_values.get("audio_format") or None,
            channels=self._parse_int(raw_values.get("channels")),
            duration=self._parse_float(raw_values.get("duration")),
            row_number=row_number,
        )

    @staticmethod
    def _parse_int(value: str | None) -> int | None:
        """安全地将字符串解析为整数，失败返回 None"""
        if value is None or value == "" or value == "None":
            return None
        try:
            # 先转 float 再转 int，兼容 "44100.0" 这种格式
            return int(float(value))
        except (ValueError, TypeError):
            return None

    @staticmethod
    def _parse_float(value: str | None) -> float | None:
        """安全地将字符串解析为浮点数，失败返回 None"""
        if value is None or value == "" or value == "None":
            return None
        try:
            return float(value)
        except (ValueError, TypeError):
            return None
