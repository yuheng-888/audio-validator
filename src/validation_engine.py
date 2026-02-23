"""
校验引擎模块

负责对比音频实际参数与期望参数，生成逐字段对比结果和统计摘要。
核心流程：归一化文件名 → 按文件名匹配 → 逐字段对比 → 生成报告。
"""

from __future__ import annotations

import os
from typing import Any

from src.models import (
    AudioMetadata,
    ExpectedSpec,
    FieldComparison,
    ValidationReport,
    ValidationResult,
    ValidationStatus,
    ValidationSummary,
)


class ValidationEngine:
    """校验引擎，对比音频实际参数与期望参数"""

    # 时长对比容差（秒），|actual - expected| <= 1.0 视为一致
    DURATION_TOLERANCE: float = 1.0

    # 需要逐字段对比的 5 个字段名
    _COMPARE_FIELDS: list[str] = [
        "sample_rate",
        "bit_depth",
        "audio_format",
        "channels",
        "duration",
    ]

    @staticmethod
    def normalize_filename(name: str) -> str:
        """
        归一化文件名：去扩展名 → 去首尾空格 → 转小写。

        处理顺序很重要：先用 os.path.splitext 去掉扩展名，
        再 strip 去首尾空格，最后 lower 统一大小写。
        这样 "  Song.WAV  " 和 "song" 都会归一化为 "song"。
        """
        # 去掉扩展名（如 ".wav"、".mp3"）
        stem, _ = os.path.splitext(name)
        # 去首尾空格后转小写
        return stem.strip().lower()

    def validate(
        self,
        audios: list[AudioMetadata],
        specs: list[ExpectedSpec],
    ) -> ValidationReport:
        """
        执行校验，返回完整校验报告。

        匹配逻辑：
        1. 将期望参数按归一化文件名建立字典，O(1) 查找
        2. 遍历每个音频文件，按归一化文件名查找匹配的期望参数
        3. 匹配到则逐字段对比，未匹配则标记 UNMATCHED
        4. 读取失败的音频标记 READ_ERROR
        5. 文档中未被任何音频匹配的记录标记 MISSING
        """
        results: list[ValidationResult] = []

        # 按归一化文件名建立期望参数字典
        spec_dict: dict[str, ExpectedSpec] = {}
        for spec in specs:
            normalized_key = self.normalize_filename(spec.file_name)
            spec_dict[normalized_key] = spec

        # 记录已匹配的期望参数归一化文件名，用于后续找出 MISSING
        matched_spec_keys: set[str] = set()

        # 遍历每个音频文件进行校验
        for audio in audios:
            # 读取失败的音频直接标记 READ_ERROR，不参与参数对比
            if audio.error is not None:
                results.append(ValidationResult(
                    file_name=audio.file_name,
                    status=ValidationStatus.READ_ERROR,
                    comparisons=[],
                    audio=audio,
                    spec=None,
                    error=audio.error,
                ))
                continue

            # 按归一化文件名查找匹配的期望参数
            normalized_audio = self.normalize_filename(audio.file_name)
            spec = spec_dict.get(normalized_audio)

            if spec is None:
                # 音频文件在文档中无匹配记录
                results.append(ValidationResult(
                    file_name=audio.file_name,
                    status=ValidationStatus.UNMATCHED,
                    comparisons=[],
                    audio=audio,
                    spec=None,
                ))
            else:
                # 找到匹配，记录已匹配的 key
                matched_spec_keys.add(normalized_audio)
                # 逐字段对比
                result = self._compare(audio, spec)
                results.append(result)

        # 找出文档中未被任何音频匹配的记录，标记为 MISSING
        for spec in specs:
            normalized_key = self.normalize_filename(spec.file_name)
            if normalized_key not in matched_spec_keys:
                results.append(ValidationResult(
                    file_name=spec.file_name,
                    status=ValidationStatus.MISSING,
                    comparisons=[],
                    audio=None,
                    spec=spec,
                ))

        # 统计各状态数量，生成摘要
        summary = self._build_summary(results)

        return ValidationReport(results=results, summary=summary)

    def validate_with_progress(
        self,
        audios: list[AudioMetadata],
        specs: list[ExpectedSpec],
        progress_cb=None,
        should_cancel=None,
    ) -> ValidationReport:
        """
        执行校验并报告进度，支持取消。

        progress_cb: 回调 (current, total, message)
        should_cancel: 返回 True 表示取消
        """
        results: list[ValidationResult] = []

        # 按归一化文件名建立期望参数字典
        spec_dict: dict[str, ExpectedSpec] = {}
        for spec in specs:
            normalized_key = self.normalize_filename(spec.file_name)
            spec_dict[normalized_key] = spec

        matched_spec_keys: set[str] = set()
        total = len(audios) + len(specs)
        current = 0

        for audio in audios:
            if should_cancel and should_cancel():
                raise InterruptedError("用户取消")

            if audio.error is not None:
                results.append(ValidationResult(
                    file_name=audio.file_name,
                    status=ValidationStatus.READ_ERROR,
                    comparisons=[],
                    audio=audio,
                    spec=None,
                    error=audio.error,
                ))
            else:
                normalized_audio = self.normalize_filename(audio.file_name)
                spec = spec_dict.get(normalized_audio)

                if spec is None:
                    results.append(ValidationResult(
                        file_name=audio.file_name,
                        status=ValidationStatus.UNMATCHED,
                        comparisons=[],
                        audio=audio,
                        spec=None,
                    ))
                else:
                    matched_spec_keys.add(normalized_audio)
                    result = self._compare(audio, spec)
                    results.append(result)

            current += 1
            if progress_cb is not None:
                progress_cb(current, total, audio.file_name)

        for spec in specs:
            if should_cancel and should_cancel():
                raise InterruptedError("用户取消")

            normalized_key = self.normalize_filename(spec.file_name)
            if normalized_key not in matched_spec_keys:
                results.append(ValidationResult(
                    file_name=spec.file_name,
                    status=ValidationStatus.MISSING,
                    comparisons=[],
                    audio=None,
                    spec=spec,
                ))

            current += 1
            if progress_cb is not None:
                progress_cb(current, total, spec.file_name)

        summary = self._build_summary(results)
        return ValidationReport(results=results, summary=summary)

    def _compare(
        self,
        audio: AudioMetadata,
        spec: ExpectedSpec,
    ) -> ValidationResult:
        """
        对比单个音频与期望参数，返回逐字段对比结果。

        对比 5 个字段：sample_rate、bit_depth、audio_format、channels、duration。
        - 如果实际值或期望值任一为 None，视为无法对比，标记为匹配
        - audio_format 对比时忽略大小写
        - duration 对比允许 DURATION_TOLERANCE 秒的容差
        """
        comparisons: list[FieldComparison] = []

        for field_name in self._COMPARE_FIELDS:
            # 获取实际值和期望值
            actual = getattr(audio, field_name)
            expected = getattr(spec, field_name)

            # 判断是否匹配
            is_match = self._field_match(field_name, actual, expected)

            comparisons.append(FieldComparison(
                field_name=field_name,
                actual_value=actual,
                expected_value=expected,
                is_match=is_match,
            ))

        # 所有字段都匹配则 PASSED，否则 FAILED
        all_match = all(c.is_match for c in comparisons)
        status = ValidationStatus.PASSED if all_match else ValidationStatus.FAILED

        return ValidationResult(
            file_name=audio.file_name,
            status=status,
            comparisons=comparisons,
            audio=audio,
            spec=spec,
        )

    def _field_match(
        self,
        field_name: str,
        actual: Any,
        expected: Any,
    ) -> bool:
        """
        判断单个字段是否匹配。

        - 任一值为 None 时无法对比，视为匹配
        - audio_format 忽略大小写
        - duration 允许 DURATION_TOLERANCE 秒容差
        - 其他字段直接比较相等
        """
        # 任一为 None 时无法对比，视为匹配
        if actual is None or expected is None:
            return True

        # 音频格式忽略大小写
        if field_name == "audio_format":
            return str(actual).lower() == str(expected).lower()

        # 时长允许容差
        if field_name == "duration":
            return abs(float(actual) - float(expected)) <= self.DURATION_TOLERANCE

        # 其他字段直接比较
        return actual == expected

    @staticmethod
    def _build_summary(results: list[ValidationResult]) -> ValidationSummary:
        """
        根据校验结果列表生成统计摘要。

        统计各状态的数量，total 等于结果总数。
        """
        passed = sum(1 for r in results if r.status == ValidationStatus.PASSED)
        failed = sum(1 for r in results if r.status == ValidationStatus.FAILED)
        unmatched = sum(1 for r in results if r.status == ValidationStatus.UNMATCHED)
        missing = sum(1 for r in results if r.status == ValidationStatus.MISSING)
        read_error = sum(1 for r in results if r.status == ValidationStatus.READ_ERROR)

        return ValidationSummary(
            total=len(results),
            passed=passed,
            failed=failed,
            unmatched=unmatched,
            missing=missing,
            read_error=read_error,
        )
