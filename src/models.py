"""
数据模型模块

定义音频校验工具中所有核心数据结构，包括音频元信息、期望参数、
校验结果、统计摘要等 dataclass 和枚举类型。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


# ============================================================
# 音频元信息
# ============================================================

@dataclass
class AudioMetadata:
    """音频文件的元信息，由 AudioImporter 读取后填充"""

    file_name: str              # 原始文件名（含扩展名），如 "song.wav"
    file_path: str              # 文件完整路径
    sample_rate: int | None     # 采样率（Hz），如 44100
    bit_depth: int | None       # 位深度（bit），如 16、24
    audio_format: str | None    # 音频格式，如 "WAV"、"MP3"
    channels: int | None        # 声道数，如 1（单声道）、2（立体声）
    duration: float | None      # 时长（秒），如 180.5
    error: str | None = None    # 读取失败时的错误信息


# ============================================================
# 期望参数
# ============================================================

@dataclass
class ExpectedSpec:
    """从 Excel/CSV 文档中解析出的期望音频参数"""

    file_name: str              # 文件名（可能含或不含扩展名）
    sample_rate: int | None     # 期望采样率（Hz）
    bit_depth: int | None       # 期望位深度（bit）
    audio_format: str | None    # 期望音频格式
    channels: int | None        # 期望声道数
    duration: float | None      # 期望时长（秒）
    row_number: int             # 在源文档中的行号（用于错误提示）


# ============================================================
# 字段对比结果
# ============================================================

@dataclass
class FieldComparison:
    """单个字段的对比结果，记录实际值与期望值是否一致"""

    field_name: str             # 字段名，如 "sample_rate"
    actual_value: Any           # 实际值
    expected_value: Any         # 期望值
    is_match: bool              # 是否一致


# ============================================================
# 校验状态枚举
# ============================================================

class ValidationStatus(Enum):
    """校验结果的状态枚举"""

    PASSED = "passed"           # 所有参数一致
    FAILED = "failed"           # 存在不一致参数
    UNMATCHED = "unmatched"     # 音频文件在文档中无匹配
    MISSING = "missing"         # 文档记录在音频中无对应文件
    READ_ERROR = "read_error"   # 音频文件读取失败


# ============================================================
# 校验结果
# ============================================================

@dataclass
class ValidationResult:
    """单个文件的校验结果，包含状态和逐字段对比详情"""

    file_name: str                                          # 文件名
    status: ValidationStatus                                # 校验状态
    comparisons: list[FieldComparison]                      # 逐字段对比结果（仅 PASSED/FAILED 时有值）
    audio: AudioMetadata | None = None                      # 关联的音频元信息
    spec: ExpectedSpec | None = None                        # 关联的期望参数
    error: str | None = None                                # 错误信息


# ============================================================
# 校验统计摘要
# ============================================================

@dataclass
class ValidationSummary:
    """校验结果的统计摘要，用于顶部展示和导出"""

    total: int                  # 总文件数
    passed: int                 # 通过数
    failed: int                 # 不通过数
    unmatched: int              # 未匹配数（音频无对应文档记录）
    missing: int                # 文件缺失数（文档记录无对应音频）
    read_error: int             # 读取失败数


# ============================================================
# 校验报告
# ============================================================

@dataclass
class ValidationReport:
    """完整的校验报告，包含所有结果和统计摘要"""

    results: list[ValidationResult]     # 所有校验结果
    summary: ValidationSummary          # 统计摘要


# ============================================================
# 名称匹配预览
# ============================================================

@dataclass
class NameMatchPreview:
    """导入后名称匹配预览与规则建议。"""

    audio_count: int
    spec_count: int
    matched_count: int
    unmatched_audio_count: int
    missing_spec_count: int
    match_rate: float
    unmatched_audio_names: list[str] = field(default_factory=list)
    missing_spec_names: list[str] = field(default_factory=list)
    suggested_prefixes: list[str] = field(default_factory=list)
    suggested_suffixes: list[str] = field(default_factory=list)


# ============================================================
# 跳过行信息
# ============================================================

@dataclass
class SkippedRow:
    """文档导入时跳过的行，记录行号和跳过原因"""

    row_number: int             # 行号
    reason: str                 # 跳过原因，如 "缺少文件名字段"


# ============================================================
# 文档导入结果
# ============================================================

@dataclass
class DocImportResult:
    """文档导入的完整结果，包含解析成功的记录和跳过的行"""

    specs: list[ExpectedSpec]           # 成功解析的期望参数
    skipped_rows: list[SkippedRow]      # 跳过的行（缺少文件名等）
    column_mapping: dict[int, str]      # 实际使用的列映射（列索引 → 字段名）
