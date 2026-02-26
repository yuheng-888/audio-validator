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
    NameMatchPreview,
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

    def __init__(self) -> None:
        self._name_prefixes: list[str] = []
        self._name_suffixes: list[str] = []
        self._duration_tolerance = self.DURATION_TOLERANCE
        self._enabled_fields: set[str] = set(self._COMPARE_FIELDS)

    def set_name_rules(
        self,
        prefixes: list[str] | None = None,
        suffixes: list[str] | None = None,
    ) -> None:
        """Set filename normalization rules for prefix/suffix stripping."""
        self._name_prefixes = self._normalize_rule_list(prefixes)
        self._name_suffixes = self._normalize_rule_list(suffixes)

    def set_compare_rules(
        self,
        *,
        enabled_fields: list[str] | None = None,
        duration_tolerance: float | None = None,
    ) -> None:
        """Set configurable compare fields and duration tolerance."""
        if enabled_fields is not None:
            normalized_fields = {
                str(field).strip()
                for field in enabled_fields
                if str(field).strip() in self._COMPARE_FIELDS
            }
            self._enabled_fields = normalized_fields or set(self._COMPARE_FIELDS)

        if duration_tolerance is not None:
            tolerance = float(duration_tolerance)
            if tolerance < 0:
                raise ValueError("duration_tolerance 不能小于 0")
            self._duration_tolerance = tolerance

    def get_compare_rules(self) -> tuple[list[str], float]:
        """Return current compare fields and duration tolerance."""
        ordered_fields = [field for field in self._COMPARE_FIELDS if field in self._enabled_fields]
        return ordered_fields, self._duration_tolerance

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

    @staticmethod
    def _normalize_rule_list(values: list[str] | None) -> list[str]:
        if not values:
            return []
        normalized: list[str] = []
        for value in values:
            text = str(value).strip().lower()
            if not text:
                continue
            normalized.append(text)
        # 长串优先，避免短串提前匹配
        normalized.sort(key=len, reverse=True)
        return normalized

    @staticmethod
    def _trim_edge_delimiters(text: str) -> str:
        return text.strip(" _-.")

    def _normalize_with_rules(self, name: str) -> str:
        base = self.normalize_filename(name)
        value = base

        changed = True
        while changed:
            changed = False
            for prefix in self._name_prefixes:
                if prefix and value.startswith(prefix):
                    value = value[len(prefix):]
                    value = self._trim_edge_delimiters(value)
                    changed = True
            for suffix in self._name_suffixes:
                if suffix and value.endswith(suffix):
                    value = value[: -len(suffix)]
                    value = self._trim_edge_delimiters(value)
                    changed = True
        return value or base

    def preview_matching(
        self,
        audios: list[AudioMetadata],
        specs: list[ExpectedSpec],
    ) -> NameMatchPreview:
        """Preview filename matching result and suggest prefix/suffix rules."""
        spec_dict: dict[str, ExpectedSpec] = {}
        for spec in specs:
            normalized_key = self._normalize_with_rules(spec.file_name)
            spec_dict[normalized_key] = spec

        matched_spec_keys: set[str] = set()
        matched_count = 0
        unmatched_audio_names: list[str] = []
        for audio in audios:
            normalized_audio = self._normalize_with_rules(audio.file_name)
            if normalized_audio in spec_dict:
                matched_count += 1
                matched_spec_keys.add(normalized_audio)
            else:
                unmatched_audio_names.append(audio.file_name)

        missing_spec_names: list[str] = []
        for spec in specs:
            normalized_key = self._normalize_with_rules(spec.file_name)
            if normalized_key not in matched_spec_keys:
                missing_spec_names.append(spec.file_name)

        suggested_prefixes, suggested_suffixes = self._suggest_name_rules(
            unmatched_audio_names,
            missing_spec_names,
        )

        audio_count = len(audios)
        unmatched_audio_count = len(unmatched_audio_names)
        missing_spec_count = len(missing_spec_names)
        match_rate = 0.0 if audio_count <= 0 else matched_count / audio_count

        return NameMatchPreview(
            audio_count=audio_count,
            spec_count=len(specs),
            matched_count=matched_count,
            unmatched_audio_count=unmatched_audio_count,
            missing_spec_count=missing_spec_count,
            match_rate=match_rate,
            unmatched_audio_names=unmatched_audio_names,
            missing_spec_names=missing_spec_names,
            suggested_prefixes=suggested_prefixes,
            suggested_suffixes=suggested_suffixes,
        )

    def _suggest_name_rules(
        self,
        unmatched_audio_names: list[str],
        missing_spec_names: list[str],
    ) -> tuple[list[str], list[str]]:
        prefix_counts: dict[str, int] = {}
        suffix_counts: dict[str, int] = {}

        normalized_audios = [self._normalize_with_rules(name) for name in unmatched_audio_names]
        normalized_specs = [self._normalize_with_rules(name) for name in missing_spec_names]

        for audio_name in normalized_audios:
            if not audio_name:
                continue
            for spec_name in normalized_specs:
                if not spec_name or audio_name == spec_name:
                    continue
                if audio_name.endswith(spec_name):
                    prefix = self._trim_edge_delimiters(audio_name[: -len(spec_name)])
                    if prefix and len(prefix) <= 32:
                        prefix_counts[prefix] = prefix_counts.get(prefix, 0) + 1
                if audio_name.startswith(spec_name):
                    suffix = self._trim_edge_delimiters(audio_name[len(spec_name) :])
                    if suffix and len(suffix) <= 32:
                        suffix_counts[suffix] = suffix_counts.get(suffix, 0) + 1

        return self._pick_top_suggestions(prefix_counts), self._pick_top_suggestions(suffix_counts)

    @staticmethod
    def _pick_top_suggestions(counts: dict[str, int], limit: int = 3) -> list[str]:
        ranked = sorted(counts.items(), key=lambda item: (-item[1], -len(item[0]), item[0]))
        return [name for name, _score in ranked[:limit]]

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
            normalized_key = self._normalize_with_rules(spec.file_name)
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
            normalized_audio = self._normalize_with_rules(audio.file_name)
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
            normalized_key = self._normalize_with_rules(spec.file_name)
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
            normalized_key = self._normalize_with_rules(spec.file_name)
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
                normalized_audio = self._normalize_with_rules(audio.file_name)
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

            normalized_key = self._normalize_with_rules(spec.file_name)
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
            if field_name in self._enabled_fields:
                is_match = self._field_match(field_name, actual, expected)
            else:
                is_match = True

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
            return abs(float(actual) - float(expected)) <= self._duration_tolerance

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
