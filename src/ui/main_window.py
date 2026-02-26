"""
主窗口模块

实现音频信息校验工具的主界面，包含工具栏、状态栏、校验结果表格。
负责协调音频导入、文档导入、校验执行、结果导出的完整工作流。
"""

from __future__ import annotations

import json
import os
import platform
import re
import zipfile
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import Qt, QSettings, QThread, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from src.audio_importer import AudioImporter
from src.doc_importer import DocImporter
from src.models import AudioMetadata, ExpectedSpec, ValidationReport
from src.project_store import ProjectStore
from src.result_exporter import ResultExporter
from src.ui.result_table import ResultTableWidget
from src.ui.styles import DEFAULT_THEME_NAME, get_theme, get_theme_names
from src.ui.workers import ProgressWorker
from src.ui.help_dialog import HelpDialog
from src.validation_engine import ValidationEngine


class MainWindow(QMainWindow):
    """音频信息校验工具主窗口"""

    _COMPARE_FIELD_ITEMS: list[tuple[str, str]] = [
        ("sample_rate", "采样率"),
        ("bit_depth", "位深度"),
        ("audio_format", "音频格式"),
        ("channels", "声道数"),
        ("duration", "时长"),
    ]

    def __init__(self) -> None:
        super().__init__()

        # ---- 内部状态 ----
        # 已导入的音频元信息列表
        self._audios: list[AudioMetadata] = []
        # 已导入的期望参数列表
        self._specs: list[ExpectedSpec] = []
        # 导入来源显示
        self._audio_source_dirs: list[str] = []
        self._current_doc_name: str = ""
        self._doc_display_path: str = ""
        self._project_alias: str = ""
        # 校验报告（校验完成后才有值）
        self._report: ValidationReport | None = None

        # ---- 业务逻辑组件 ----
        self._audio_importer = AudioImporter()
        self._doc_importer = DocImporter()
        self._validation_engine = ValidationEngine()
        self._result_exporter = ResultExporter()
        self._project_store = ProjectStore()
        self._settings = QSettings()
        self._project_id = self._init_project_id()
        self._loading_project = False
        self._busy = False
        self._active_threads: list[QThread] = []

        # ---- 初始化界面 ----
        self._init_ui()

    def _init_ui(self) -> None:
        """初始化界面布局：工具栏 + 状态信息 + 结果表格"""
        # 窗口基本属性
        self.setWindowTitle("音频信息校验工具")
        self.resize(1200, 800)

        # 创建中央容器
        central_widget = QWidget()
        central_widget.setObjectName("centralWidget")
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(18)

        # ---- 工具栏 ----
        self._init_toolbar()
        main_layout.addWidget(self._toolbar)

        # ---- 标题区 ----
        header_card = QWidget()
        header_card.setObjectName("headerCard")
        header_layout = QVBoxLayout(header_card)
        header_layout.setContentsMargins(20, 16, 20, 16)
        header_layout.setSpacing(6)

        title_label = QLabel("音频信息校验工具")
        title_label.setObjectName("title")
        subtitle_label = QLabel("导入音频与参数文档，快速发现异常配置并导出结果。")
        subtitle_label.setObjectName("subtitle")
        header_layout.addWidget(title_label)
        header_layout.addWidget(subtitle_label)
        main_layout.addWidget(header_card)

        # ---- 状态信息栏 ----
        summary_panel = QWidget()
        summary_panel.setObjectName("summaryPanel")
        status_layout = QHBoxLayout(summary_panel)
        status_layout.setContentsMargins(16, 12, 16, 12)
        status_layout.setSpacing(14)

        stats_container = QWidget()
        stats_grid = QGridLayout(stats_container)
        stats_grid.setContentsMargins(0, 0, 0, 0)
        stats_grid.setSpacing(12)
        self._stat_values: dict[str, QLabel] = {}

        stats = [
            ("audio", "已导入音频", "0"),
            ("spec", "已导入参数", "0"),
            ("total", "结果总计", "0"),
            ("passed", "通过", "0"),
            ("failed", "不通过", "0"),
            ("unmatched", "未匹配", "0"),
            ("missing", "文件缺失", "0"),
            ("read_error", "读取失败", "0"),
        ]

        for idx, (key, caption, value) in enumerate(stats):
            row = idx // 4
            col = idx % 4
            card = self._build_stat_card(caption, value, key=key)
            stats_grid.addWidget(card, row, col)
            if key not in ("audio", "spec"):
                card.mousePressEvent = self._make_stat_click_handler(key)

        status_layout.addWidget(stats_container, 1)

        filter_card = QWidget()
        filter_card.setObjectName("filterCard")
        filter_layout = QHBoxLayout(filter_card)
        filter_layout.setContentsMargins(12, 6, 12, 6)
        filter_layout.setSpacing(8)
        filter_label = QLabel("筛选")
        filter_label.setObjectName("filterLabel")
        self._filter_combo = QComboBox()
        self._filter_combo.addItems(["全部", "通过", "不通过", "未匹配", "文件缺失", "读取失败"])
        self._filter_combo.currentTextChanged.connect(self._on_filter_changed)
        filter_layout.addWidget(filter_label)
        filter_layout.addWidget(self._filter_combo)
        status_layout.addWidget(filter_card)

        main_layout.addWidget(summary_panel)

        # ---- 导入来源 + 项目信息 ----
        source_panel = QWidget()
        source_panel.setObjectName("sourcePanel")
        source_layout = QVBoxLayout(source_panel)
        source_layout.setContentsMargins(14, 10, 14, 10)
        source_layout.setSpacing(6)
        self._project_label = QLabel()
        self._project_label.setObjectName("projectLabel")
        self._project_path_label = QLabel()
        self._project_path_label.setObjectName("subtitle")
        self._audio_source_label = QLabel()
        self._audio_source_label.setObjectName("audioSourceLabel")
        self._doc_source_label = QLabel()
        self._doc_source_label.setObjectName("docSourceLabel")
        source_layout.addWidget(self._project_label)
        source_layout.addWidget(self._project_path_label)
        source_layout.addWidget(self._audio_source_label)
        source_layout.addWidget(self._doc_source_label)

        alias_row = QHBoxLayout()
        alias_row.setContentsMargins(0, 0, 0, 0)
        alias_row.setSpacing(8)
        alias_label = QLabel("项目别名")
        alias_label.setObjectName("filterLabel")
        self._project_alias_input = QLineEdit()
        self._project_alias_input.setPlaceholderText("例如：客户A-第二轮")
        self._project_alias_input.editingFinished.connect(self._on_project_alias_changed)
        alias_row.addWidget(alias_label)
        alias_row.addWidget(self._project_alias_input, 1)
        source_layout.addLayout(alias_row)

        name_rule_row = QHBoxLayout()
        name_rule_row.setContentsMargins(0, 0, 0, 0)
        name_rule_row.setSpacing(8)
        prefix_label = QLabel("去前缀")
        prefix_label.setObjectName("filterLabel")
        self._name_prefix_input = QLineEdit()
        self._name_prefix_input.setPlaceholderText("例如：bgm_,mix_")
        self._name_prefix_input.editingFinished.connect(self._on_name_rules_changed)
        suffix_label = QLabel("去后缀")
        suffix_label.setObjectName("filterLabel")
        self._name_suffix_input = QLineEdit()
        self._name_suffix_input.setPlaceholderText("例如：_final,_master")
        self._name_suffix_input.editingFinished.connect(self._on_name_rules_changed)
        name_rule_row.addWidget(prefix_label)
        name_rule_row.addWidget(self._name_prefix_input, 1)
        name_rule_row.addWidget(suffix_label)
        name_rule_row.addWidget(self._name_suffix_input, 1)
        source_layout.addLayout(name_rule_row)

        compare_rule_row = QHBoxLayout()
        compare_rule_row.setContentsMargins(0, 0, 0, 0)
        compare_rule_row.setSpacing(8)
        tolerance_label = QLabel("时长容差(秒)")
        tolerance_label.setObjectName("filterLabel")
        self._duration_tolerance_input = QLineEdit()
        self._duration_tolerance_input.setPlaceholderText("1.0")
        self._duration_tolerance_input.setMaximumWidth(100)
        self._duration_tolerance_input.editingFinished.connect(self._on_compare_rules_changed)
        compare_rule_row.addWidget(tolerance_label)
        compare_rule_row.addWidget(self._duration_tolerance_input)

        field_label = QLabel("校验字段")
        field_label.setObjectName("filterLabel")
        compare_rule_row.addWidget(field_label)
        self._field_checkboxes: dict[str, QCheckBox] = {}
        for field_name, field_text in self._COMPARE_FIELD_ITEMS:
            checkbox = QCheckBox(field_text)
            checkbox.setChecked(True)
            checkbox.stateChanged.connect(self._on_compare_rules_changed)
            self._field_checkboxes[field_name] = checkbox
            compare_rule_row.addWidget(checkbox)
        compare_rule_row.addStretch(1)
        source_layout.addLayout(compare_rule_row)

        preview_row = QHBoxLayout()
        preview_row.setContentsMargins(0, 0, 0, 0)
        preview_row.setSpacing(8)
        self._match_preview_label = QLabel("预匹配：请先导入音频与参数文档。")
        self._match_preview_label.setObjectName("subtitle")
        self._btn_apply_suggestions = QPushButton("应用匹配建议")
        self._btn_apply_suggestions.clicked.connect(self.on_apply_match_suggestions)
        preview_row.addWidget(self._match_preview_label, 1)
        preview_row.addWidget(self._btn_apply_suggestions)
        source_layout.addLayout(preview_row)
        main_layout.addWidget(source_panel)

        # ---- 表格标题 ----
        table_header = QLabel("校验结果")
        table_header.setObjectName("sectionTitle")
        main_layout.addWidget(table_header)

        # ---- 校验结果表格 ----
        self._result_table = ResultTableWidget()
        self._empty_state = QWidget()
        empty_layout = QVBoxLayout(self._empty_state)
        empty_layout.setContentsMargins(24, 24, 24, 24)
        empty_layout.setSpacing(12)
        empty_title = QLabel("还没有校验结果")
        empty_title.setObjectName("sectionTitle")
        empty_hint = QLabel("导入音频与参数文档后，点击“开始校验”生成结果。")
        empty_hint.setObjectName("subtitle")
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        main_layout.addWidget(self._empty_state)
        main_layout.addWidget(self._result_table)

        # ---- 主题初始化 ----
        self._init_theme()
        self._set_default_compare_rules()
        self._apply_name_rules()
        self._apply_compare_rules(show_error=False)
        self._update_summary_cards()
        self._update_source_labels()
        self._refresh_match_preview()
        self._update_empty_state()
        self._refresh_project_selector()
        self._load_project_state(self._project_id, archived=False, show_message=False)
        self._check_archive_path_health()
        self._update_button_states()

    def _init_toolbar(self) -> None:
        """创建顶部工具栏，包含导入、校验、导出按钮"""
        toolbar = QToolBar("主工具栏")
        # 禁止工具栏被拖拽移动
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        self._toolbar = toolbar

        # "导入音频文件"按钮
        self._btn_import_audio = QPushButton("导入音频文件")
        self._btn_import_audio.setProperty("variant", "primary")
        self._btn_import_audio.clicked.connect(self.on_import_audio)
        toolbar.addWidget(self._btn_import_audio)

        # "导入音频文件夹"按钮
        self._btn_import_audio_dir = QPushButton("导入音频文件夹")
        self._btn_import_audio_dir.clicked.connect(self.on_import_audio_dir)
        toolbar.addWidget(self._btn_import_audio_dir)

        # "导入参数文档"按钮
        self._btn_import_doc = QPushButton("导入参数文档")
        self._btn_import_doc.clicked.connect(self.on_import_doc)
        toolbar.addWidget(self._btn_import_doc)

        # "清空音频"按钮
        self._btn_clear_audio = QPushButton("清空音频")
        self._btn_clear_audio.clicked.connect(self.on_clear_audio)
        toolbar.addWidget(self._btn_clear_audio)

        # "清空文档"按钮
        self._btn_clear_doc = QPushButton("清空文档")
        self._btn_clear_doc.clicked.connect(self.on_clear_doc)
        toolbar.addWidget(self._btn_clear_doc)

        # 分隔符
        toolbar.addSeparator()

        # "开始校验"按钮（初始禁用，需同时导入音频和文档后才启用）
        self._btn_validate = QPushButton("开始校验")
        self._btn_validate.setEnabled(False)
        self._btn_validate.setProperty("variant", "primary")
        self._btn_validate.clicked.connect(self.on_validate)
        toolbar.addWidget(self._btn_validate)

        # "导出结果"按钮（初始禁用，需校验完成后才启用）
        self._btn_export = QPushButton("导出结果")
        self._btn_export.setEnabled(False)
        self._btn_export.clicked.connect(self.on_export)
        toolbar.addWidget(self._btn_export)

        # ---- 项目管理 ----
        toolbar.addSeparator()
        self._btn_archive_project = QPushButton("归档项目")
        self._btn_archive_project.clicked.connect(self.on_archive_project)
        toolbar.addWidget(self._btn_archive_project)
        self._btn_reset_project = QPushButton("重置项目")
        self._btn_reset_project.clicked.connect(self.on_reset_project)
        toolbar.addWidget(self._btn_reset_project)
        self._btn_open_project_dir = QPushButton("打开项目目录")
        self._btn_open_project_dir.clicked.connect(self.on_open_current_project_dir)
        toolbar.addWidget(self._btn_open_project_dir)
        self._project_selector = QComboBox()
        self._project_selector.setMinimumWidth(320)
        self._project_selector.currentIndexChanged.connect(self._on_project_selector_changed)
        toolbar.addWidget(self._project_selector)
        self._btn_switch_project = QPushButton("切换项目")
        self._btn_switch_project.clicked.connect(self.on_switch_project)
        toolbar.addWidget(self._btn_switch_project)
        self._btn_refresh_projects = QPushButton("刷新项目")
        self._btn_refresh_projects.clicked.connect(self._refresh_project_selector)
        toolbar.addWidget(self._btn_refresh_projects)
        self._btn_delete_project = QPushButton("删除项目")
        self._btn_delete_project.clicked.connect(self.on_delete_project)
        toolbar.addWidget(self._btn_delete_project)
        self._btn_restore_trash = QPushButton("回收站恢复")
        self._btn_restore_trash.clicked.connect(self.on_restore_from_trash)
        toolbar.addWidget(self._btn_restore_trash)

        # ---- 主题选择 ----
        toolbar.addSeparator()
        theme_label = QLabel("主题")
        theme_label.setObjectName("filterLabel")
        self._theme_combo = QComboBox()
        self._theme_combo.addItems(get_theme_names())
        self._theme_combo.setMinimumWidth(120)
        self._theme_combo.setMinimumContentsLength(6)
        self._theme_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToContents
        )
        self._theme_combo.currentTextChanged.connect(self._on_theme_changed)
        toolbar.addWidget(theme_label)
        toolbar.addWidget(self._theme_combo)

        # ---- 使用教程 ----
        toolbar.addSeparator()
        self._btn_history = QPushButton("校验历史")
        self._btn_history.clicked.connect(self.on_show_history)
        toolbar.addWidget(self._btn_history)
        self._btn_export_diag = QPushButton("导出诊断包")
        self._btn_export_diag.clicked.connect(self.on_export_diagnostics)
        toolbar.addWidget(self._btn_export_diag)
        self._btn_help = QPushButton("使用教程")
        self._btn_help.clicked.connect(self.on_show_help)
        toolbar.addWidget(self._btn_help)

    def _build_stat_card(self, caption: str, value: str, *, key: str) -> QWidget:
        card = QWidget()
        card.setObjectName("statCard")
        if key not in ("audio", "spec"):
            card.setProperty("clickable", "true")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(4)

        value_label = QLabel(value)
        value_label.setObjectName("statValue")
        caption_label = QLabel(caption)
        caption_label.setObjectName("statCaption")
        layout.addWidget(value_label)
        layout.addWidget(caption_label)
        self._stat_values[key] = value_label
        return card

    def _init_theme(self) -> None:
        theme_name = self._get_setting_str("ui/theme", DEFAULT_THEME_NAME)
        if theme_name not in get_theme_names():
            theme_name = DEFAULT_THEME_NAME
        self._theme_combo.blockSignals(True)
        self._theme_combo.setCurrentText(theme_name)
        self._theme_combo.blockSignals(False)
        self._apply_theme(theme_name)

    def _on_theme_changed(self, theme_name: str) -> None:
        self._apply_theme(theme_name)

    def _apply_theme(self, theme_name: str) -> None:
        theme = get_theme(theme_name)
        app = QApplication.instance()
        if app is not None:
            app.setStyleSheet(theme.qss)
        self._result_table.set_mismatch_colors(
            theme.mismatch_bg,
            theme.mismatch_font,
        )
        self._settings.setValue("ui/theme", theme.name)

    def _get_setting_str(self, key: str, default: str = "") -> str:
        value = self._settings.value(key, defaultValue=default)
        if value is None:
            return default
        return str(value)

    def _init_project_id(self) -> str:
        project_id = self._get_setting_str("project/current_id", "").strip()
        if not project_id:
            project_id = self._project_store.create_project()
        else:
            self._project_store.ensure_project_dir(project_id)
        self._settings.setValue("project/current_id", project_id)
        return project_id

    @staticmethod
    def _project_ref(scope: str, project_id: str, path: str = "") -> str:
        payload = {
            "scope": scope,
            "project_id": project_id,
            "path": path,
        }
        return json.dumps(payload, ensure_ascii=False)

    @staticmethod
    def _parse_project_ref(value: str) -> tuple[str, str, str]:
        try:
            payload = json.loads(value)
            if isinstance(payload, dict):
                scope = str(payload.get("scope", "active"))
                project_id = str(payload.get("project_id", ""))
                path = str(payload.get("path", ""))
                return scope, project_id, path
        except (TypeError, ValueError):
            pass

        if ":" not in value:
            return "active", value, ""
        scope, project_id = value.split(":", 1)
        return scope, project_id, ""

    def _project_display_name(self, project_id: str, alias: str) -> str:
        alias_text = alias.strip()
        if alias_text:
            return f"{alias_text} ({project_id})"
        return project_id

    def _get_project_alias(
        self,
        project_id: str,
        *,
        archived: bool,
        archive_path: str = "",
    ) -> str:
        state = self._project_store.load_project_state(
            project_id,
            archived=archived,
            archive_path=archive_path or None,
        )
        if not isinstance(state, dict):
            return ""
        alias = state.get("project_alias", "")
        return str(alias).strip()

    def _refresh_project_selector(self) -> None:
        current_ref = self._project_selector.currentData()
        target_ref = current_ref or self._project_ref("active", self._project_id)

        self._project_selector.blockSignals(True)
        self._project_selector.clear()
        for record in self._project_store.list_active_project_records():
            project_id = str(record["project_id"])
            project_path = str(record["path"])
            alias = self._get_project_alias(project_id, archived=False)
            name = self._project_display_name(project_id, alias)
            ref = self._project_ref("active", project_id, project_path)
            self._project_selector.addItem(f"活动: {name}", ref)
        for record in self._project_store.list_archived_project_records():
            project_id = str(record["project_id"])
            project_path = str(record["path"])
            alias = self._get_project_alias(
                project_id,
                archived=True,
                archive_path=project_path,
            )
            name = self._project_display_name(project_id, alias)
            ref = self._project_ref("archive", project_id, project_path)
            self._project_selector.addItem(f"归档: {name}", ref)

        if self._project_selector.count() == 0:
            ref = self._project_ref(
                "active",
                self._project_id,
                str(self._project_store.get_active_project_dir(self._project_id)),
            )
            self._project_selector.addItem(f"活动: {self._project_id}", ref)

        index = self._project_selector.findData(target_ref)
        if index < 0:
            index = self._project_selector.findData(self._project_ref("active", self._project_id))
        if index < 0:
            index = 0
        self._project_selector.setCurrentIndex(index)
        self._project_selector.blockSignals(False)
        self._on_project_selector_changed(self._project_selector.currentIndex())

    def _on_project_selector_changed(self, _index: int) -> None:
        ref = self._project_selector.currentData()
        if not isinstance(ref, str):
            self._project_selector.setToolTip("")
            return
        scope, project_id, selected_path = self._parse_project_ref(ref)
        if scope == "archive" and selected_path:
            path = selected_path
        else:
            path = str(self._project_store.get_active_project_dir(project_id))
        self._project_selector.setToolTip(path)

    @staticmethod
    def _parse_rule_text(text: str) -> list[str]:
        if not text.strip():
            return []
        parts = re.split(r"[,，;；\n]", text)
        values: list[str] = []
        for part in parts:
            value = part.strip().lower()
            if value:
                values.append(value)
        # 去重但保留顺序
        return list(dict.fromkeys(values))

    def _get_name_rules(self) -> tuple[list[str], list[str]]:
        prefixes = self._parse_rule_text(self._name_prefix_input.text())
        suffixes = self._parse_rule_text(self._name_suffix_input.text())
        return prefixes, suffixes

    def _apply_name_rules(self) -> None:
        prefixes, suffixes = self._get_name_rules()
        self._validation_engine.set_name_rules(prefixes=prefixes, suffixes=suffixes)

    def _on_name_rules_changed(self) -> None:
        self._apply_name_rules()
        self._refresh_match_preview()
        self._save_project_state()

    def _on_project_alias_changed(self) -> None:
        self._project_alias = self._project_alias_input.text().strip()
        self._update_source_labels()
        self._refresh_project_selector()
        self._save_project_state()

    def _check_archive_path_health(self) -> None:
        archive_dir = self._get_setting_str("paths/archive_dir", "").strip()
        if not archive_dir:
            return
        archive_path = Path(archive_dir)
        if archive_path.exists():
            return
        QMessageBox.warning(
            self,
            "归档路径提示",
            f"你配置的归档路径不存在：\n{archive_dir}\n\n请在归档时重新选择路径。",
        )

    def _set_default_compare_rules(self) -> None:
        self._duration_tolerance_input.setText(f"{ValidationEngine.DURATION_TOLERANCE:g}")
        for checkbox in self._field_checkboxes.values():
            checkbox.setChecked(True)

    def _get_enabled_compare_fields(self) -> list[str]:
        enabled_fields: list[str] = []
        for field_name, _field_text in self._COMPARE_FIELD_ITEMS:
            checkbox = self._field_checkboxes.get(field_name)
            if checkbox is not None and checkbox.isChecked():
                enabled_fields.append(field_name)
        return enabled_fields

    def _apply_compare_rules(self, *, show_error: bool = False) -> bool:
        text = self._duration_tolerance_input.text().strip()
        if not text:
            tolerance = ValidationEngine.DURATION_TOLERANCE
        else:
            try:
                tolerance = float(text)
            except ValueError:
                if show_error:
                    QMessageBox.warning(self, "规则配置错误", "时长容差必须是数字")
                self._duration_tolerance_input.setFocus()
                return False
        if tolerance < 0:
            if show_error:
                QMessageBox.warning(self, "规则配置错误", "时长容差不能小于 0")
            self._duration_tolerance_input.setFocus()
            return False

        enabled_fields = self._get_enabled_compare_fields()
        self._validation_engine.set_compare_rules(
            enabled_fields=enabled_fields,
            duration_tolerance=tolerance,
        )
        self._duration_tolerance_input.setText(f"{tolerance:g}")
        return True

    def _on_compare_rules_changed(self) -> None:
        if not self._apply_compare_rules(show_error=True):
            return
        self._save_project_state()

    def _refresh_match_preview(self) -> None:
        if not self._audios and not self._specs:
            self._match_preview_label.setText("预匹配：请先导入音频与参数文档。")
            self._match_preview_label.setToolTip("")
            return
        if not self._audios:
            self._match_preview_label.setText("预匹配：请先导入音频。")
            self._match_preview_label.setToolTip("")
            return
        if not self._specs:
            self._match_preview_label.setText("预匹配：请先导入参数文档。")
            self._match_preview_label.setToolTip("")
            return

        preview = self._validation_engine.preview_matching(self._audios, self._specs)
        summary_text = (
            f"预匹配：匹配 {preview.matched_count}/{preview.audio_count} "
            f"({preview.match_rate * 100:.1f}%)，未匹配音频 {preview.unmatched_audio_count}，"
            f"文档缺失 {preview.missing_spec_count}"
        )
        suggestions: list[str] = []
        if preview.suggested_prefixes:
            suggestions.append(f"建议去前缀: {', '.join(preview.suggested_prefixes)}")
        if preview.suggested_suffixes:
            suggestions.append(f"建议去后缀: {', '.join(preview.suggested_suffixes)}")
        if suggestions:
            summary_text = f"{summary_text}；{'；'.join(suggestions)}"
        self._match_preview_label.setText(summary_text)

        tooltip_lines: list[str] = []
        if preview.unmatched_audio_names:
            examples = "、".join(preview.unmatched_audio_names[:3])
            tooltip_lines.append(f"未匹配音频示例：{examples}")
        if preview.missing_spec_names:
            examples = "、".join(preview.missing_spec_names[:3])
            tooltip_lines.append(f"文档缺失示例：{examples}")
        self._match_preview_label.setToolTip("\n".join(tooltip_lines))

    def _format_dir_names(self, paths: list[str]) -> str:
        if not paths:
            return "未导入"
        names: list[str] = []
        for path in paths:
            folder_name = Path(path).name.strip()
            names.append(folder_name or path)
        unique_names = list(dict.fromkeys(names))
        if len(unique_names) <= 3:
            return "、".join(unique_names)
        head = "、".join(unique_names[:3])
        return f"{head} 等 {len(unique_names)} 个文件夹"

    def _update_source_labels(self) -> None:
        project_path = self._project_store.get_active_project_dir(self._project_id)
        display_name = self._project_display_name(self._project_id, self._project_alias)
        self._project_label.setText(f"项目：{display_name}")
        self._project_label.setToolTip(str(project_path))
        self._project_path_label.setText(f"项目路径：{project_path}")
        self._project_path_label.setToolTip(str(project_path))

        audio_text = self._format_dir_names(self._audio_source_dirs)
        self._audio_source_label.setText(f"音频文件夹：{audio_text}")
        self._audio_source_label.setToolTip("\n".join(self._audio_source_dirs))

        if self._current_doc_name:
            self._doc_source_label.setText(f"参数文档：{self._current_doc_name}")
            self._doc_source_label.setToolTip(self._doc_display_path)
        else:
            self._doc_source_label.setText("参数文档：未导入")
            self._doc_source_label.setToolTip("")

    def _merge_audio_source_dirs(self, dirs: list[str]) -> None:
        merged = list(self._audio_source_dirs)
        for dir_path in dirs:
            if dir_path and dir_path not in merged:
                merged.append(dir_path)
        self._audio_source_dirs = merged

    def _merge_audio_results(self, new_audios: list[AudioMetadata]) -> tuple[int, int]:
        """Merge audio records by file path. Return (added, updated)."""
        added = 0
        updated = 0
        index_by_path = {audio.file_path: idx for idx, audio in enumerate(self._audios)}
        for audio in new_audios:
            idx = index_by_path.get(audio.file_path)
            if idx is None:
                self._audios.append(audio)
                index_by_path[audio.file_path] = len(self._audios) - 1
                added += 1
            else:
                self._audios[idx] = audio
                updated += 1
        return added, updated

    def _save_project_state(self) -> None:
        if self._loading_project:
            return
        self._project_alias = self._project_alias_input.text().strip()
        prefixes, suffixes = self._get_name_rules()
        enabled_fields, tolerance = self._validation_engine.get_compare_rules()
        state = {
            "project_id": self._project_id,
            "project_alias": self._project_alias,
            "updated_at": datetime.now().isoformat(timespec="seconds"),
            "audio_files": [audio.file_path for audio in self._audios],
            "audio_source_dirs": self._audio_source_dirs,
            "doc_path": self._doc_display_path,
            "doc_name": self._current_doc_name,
            "name_rules": {
                "prefixes": prefixes,
                "suffixes": suffixes,
            },
            "compare_rules": {
                "enabled_fields": enabled_fields,
                "duration_tolerance": tolerance,
            },
        }
        self._project_store.save_project_state(self._project_id, state)

    def _load_project_state(
        self,
        project_id: str,
        *,
        archived: bool,
        archive_path: str = "",
        show_message: bool = True,
    ) -> None:
        self._loading_project = True
        try:
            state = self._project_store.load_project_state(
                project_id,
                archived=archived,
                archive_path=archive_path or None,
            )
            self._audios = []
            self._specs = []
            self._audio_source_dirs = []
            self._current_doc_name = ""
            self._doc_display_path = ""
            self._project_alias = ""
            self._clear_report_data()

            missing_audio_files: list[str] = []
            missing_doc = False

            if state is not None:
                self._project_alias = str(state.get("project_alias", "")).strip()
                self._project_alias_input.setText(self._project_alias)

                rules = state.get("name_rules", {})
                prefixes = rules.get("prefixes", []) if isinstance(rules, dict) else []
                suffixes = rules.get("suffixes", []) if isinstance(rules, dict) else []
                self._name_prefix_input.setText(",".join(prefixes))
                self._name_suffix_input.setText(",".join(suffixes))
                self._apply_name_rules()

                compare_rules = state.get("compare_rules", {})
                enabled_fields = (
                    compare_rules.get("enabled_fields", [])
                    if isinstance(compare_rules, dict)
                    else []
                )
                tolerance = (
                    compare_rules.get(
                        "duration_tolerance",
                        ValidationEngine.DURATION_TOLERANCE,
                    )
                    if isinstance(compare_rules, dict)
                    else ValidationEngine.DURATION_TOLERANCE
                )
                try:
                    tolerance_value = float(tolerance)
                except (TypeError, ValueError):
                    tolerance_value = ValidationEngine.DURATION_TOLERANCE
                self._duration_tolerance_input.setText(f"{tolerance_value:g}")
                enabled_set = {str(item) for item in enabled_fields}
                if not enabled_set:
                    enabled_set = {field for field, _ in self._COMPARE_FIELD_ITEMS}
                for field_name, checkbox in self._field_checkboxes.items():
                    checkbox.setChecked(field_name in enabled_set)
                self._apply_compare_rules(show_error=False)

                source_dirs = state.get("audio_source_dirs", [])
                if isinstance(source_dirs, list):
                    self._audio_source_dirs = [str(item) for item in source_dirs if str(item)]

                audio_files_raw = state.get("audio_files", [])
                audio_files: list[str] = []
                if isinstance(audio_files_raw, list):
                    for path in audio_files_raw:
                        path_text = str(path)
                        if os.path.exists(path_text):
                            audio_files.append(path_text)
                        else:
                            missing_audio_files.append(path_text)
                if audio_files:
                    self._audios = self._audio_importer.import_files(audio_files)

                doc_path = str(state.get("doc_path", "")).strip()
                if doc_path:
                    if os.path.exists(doc_path):
                        doc_result = self._doc_importer.import_file(doc_path)
                        self._specs = doc_result.specs
                        self._doc_display_path = doc_path
                        doc_name = str(state.get("doc_name", "")).strip()
                        self._current_doc_name = doc_name or Path(doc_path).name
                    else:
                        missing_doc = True
            else:
                self._project_alias = ""
                self._project_alias_input.clear()
                self._name_prefix_input.clear()
                self._name_suffix_input.clear()
                self._apply_name_rules()
                self._set_default_compare_rules()
                self._apply_compare_rules(show_error=False)

            self._filter_combo.setCurrentIndex(0)
            self._update_status_labels()
            self._update_summary_cards()
            self._update_source_labels()
            self._refresh_match_preview()
            self._update_empty_state()
            self._update_button_states()

            if show_message and (missing_audio_files or missing_doc):
                lines: list[str] = []
                if missing_audio_files:
                    lines.append(f"音频缺失 {len(missing_audio_files)} 个")
                if missing_doc:
                    lines.append("参数文档不存在")
                QMessageBox.warning(self, "项目加载提示", "，".join(lines))
        except Exception as e:
            QMessageBox.critical(self, "项目加载失败", str(e))
        finally:
            self._loading_project = False

    def _save_doc_to_project(self, source_path: str) -> str:
        return self._project_store.copy_doc_into_project(self._project_id, source_path)

    def _clear_report_data(self) -> None:
        self._report = None
        self._result_table.clear_results()

    def _clear_audio_data(self) -> None:
        self._audios = []
        self._audio_source_dirs = []
        self._clear_report_data()

    def _clear_doc_data(self) -> None:
        self._specs = []
        self._current_doc_name = ""
        self._doc_display_path = ""
        self._clear_report_data()

    def _reset_project_state(self) -> None:
        self._clear_audio_data()
        self._clear_doc_data()
        self._filter_combo.setCurrentIndex(0)
        self._update_status_labels()
        self._update_summary_cards()
        self._update_source_labels()
        self._refresh_match_preview()
        self._update_empty_state()
        self._update_button_states()

    def _start_new_project(self) -> None:
        self._project_id = self._project_store.create_project()
        self._project_alias = ""
        self._project_alias_input.clear()
        self._settings.setValue("project/current_id", self._project_id)
        self._reset_project_state()
        self._save_project_state()
        self._refresh_project_selector()

    # ================================================================
    # 按钮状态管理
    # ================================================================

    def _update_button_states(self) -> None:
        """根据当前数据状态更新按钮的启用/禁用"""
        if self._busy:
            self._btn_validate.setEnabled(False)
            self._btn_export.setEnabled(False)
            self._btn_clear_audio.setEnabled(False)
            self._btn_clear_doc.setEnabled(False)
            self._btn_archive_project.setEnabled(False)
            self._btn_reset_project.setEnabled(False)
            self._btn_open_project_dir.setEnabled(False)
            self._btn_switch_project.setEnabled(False)
            self._btn_refresh_projects.setEnabled(False)
            self._btn_delete_project.setEnabled(False)
            self._btn_restore_trash.setEnabled(False)
            self._btn_history.setEnabled(False)
            self._btn_export_diag.setEnabled(False)
            self._btn_apply_suggestions.setEnabled(False)
            self._project_selector.setEnabled(False)
            return
        # 同时有音频和期望参数时才能校验
        has_audios = len(self._audios) > 0
        has_specs = len(self._specs) > 0
        has_project_content = self._project_store.has_project_content(self._project_id)
        self._btn_clear_audio.setEnabled(has_audios)
        self._btn_clear_doc.setEnabled(has_specs)
        self._btn_validate.setEnabled(has_audios and has_specs)

        # 有校验报告时才能导出
        self._btn_export.setEnabled(self._report is not None)
        self._btn_archive_project.setEnabled(has_project_content)
        self._btn_reset_project.setEnabled(True)
        self._btn_open_project_dir.setEnabled(True)
        self._btn_switch_project.setEnabled(True)
        self._btn_refresh_projects.setEnabled(True)
        self._btn_delete_project.setEnabled(self._project_selector.count() > 0)
        self._btn_restore_trash.setEnabled(True)
        self._btn_history.setEnabled(True)
        self._btn_export_diag.setEnabled(True)
        self._btn_apply_suggestions.setEnabled(has_audios and has_specs)
        self._project_selector.setEnabled(True)

    def _update_status_labels(self) -> None:
        """更新状态栏的导入计数标签"""
        self._set_stat_value("audio", len(self._audios))
        self._set_stat_value("spec", len(self._specs))

    def _update_summary_cards(self) -> None:
        summary = self._report.summary if self._report is not None else None
        self._set_stat_value("total", summary.total if summary else 0)
        self._set_stat_value("passed", summary.passed if summary else 0)
        self._set_stat_value("failed", summary.failed if summary else 0)
        self._set_stat_value("unmatched", summary.unmatched if summary else 0)
        self._set_stat_value("missing", summary.missing if summary else 0)
        self._set_stat_value("read_error", summary.read_error if summary else 0)

    def _set_stat_value(self, key: str, value: int) -> None:
        label = self._stat_values.get(key)
        if label is not None:
            label.setText(str(value))

    def _set_busy(self, busy: bool) -> None:
        self._busy = busy
        self._btn_import_audio.setEnabled(not busy)
        self._btn_import_audio_dir.setEnabled(not busy)
        self._btn_import_doc.setEnabled(not busy)
        self._btn_clear_audio.setEnabled(not busy)
        self._btn_clear_doc.setEnabled(not busy)
        self._project_alias_input.setEnabled(not busy)
        self._name_prefix_input.setEnabled(not busy)
        self._name_suffix_input.setEnabled(not busy)
        self._duration_tolerance_input.setEnabled(not busy)
        for checkbox in self._field_checkboxes.values():
            checkbox.setEnabled(not busy)
        self._theme_combo.setEnabled(not busy)
        self._filter_combo.setEnabled(not busy)
        self._btn_archive_project.setEnabled(not busy)
        self._btn_reset_project.setEnabled(not busy)
        self._btn_open_project_dir.setEnabled(not busy)
        self._btn_switch_project.setEnabled(not busy)
        self._btn_refresh_projects.setEnabled(not busy)
        self._btn_delete_project.setEnabled(not busy)
        self._btn_restore_trash.setEnabled(not busy)
        self._btn_history.setEnabled(not busy)
        self._btn_export_diag.setEnabled(not busy)
        self._btn_apply_suggestions.setEnabled(not busy)
        self._project_selector.setEnabled(not busy)
        if not busy:
            self._update_button_states()
        else:
            self._btn_validate.setEnabled(False)
            self._btn_export.setEnabled(False)

    def _make_stat_click_handler(self, key: str):
        def handler(_event):
            mapping = {
                "passed": "通过",
                "failed": "不通过",
                "unmatched": "未匹配",
                "missing": "文件缺失",
                "read_error": "读取失败",
            }
            target = mapping.get(key)
            if target:
                self._filter_combo.setCurrentText(target)
        return handler

    def _update_empty_state(self) -> None:
        has_results = self._report is not None and bool(self._report.results)
        self._empty_state.setVisible(not has_results)
        self._result_table.setVisible(has_results)

    def _collect_audio_files(self, dir_path: str) -> list[str]:
        files: list[str] = []
        for root, _dirs, filenames in os.walk(dir_path):
            for file_name in filenames:
                ext = Path(file_name).suffix.lower()
                if ext in AudioImporter.SUPPORTED_FORMATS:
                    files.append(os.path.join(root, file_name))
        return files

    def _run_with_progress(
        self,
        title: str,
        label: str,
        total: int,
        task_fn,
        on_success,
    ) -> None:
        dialog = QProgressDialog(label, "取消", 0, max(total, 0), self)
        dialog.setWindowTitle(title)
        dialog.setWindowModality(Qt.WindowModality.ApplicationModal)
        dialog.setAutoReset(False)
        dialog.setAutoClose(False)
        if total <= 0:
            dialog.setRange(0, 0)

        worker = ProgressWorker(task_fn)
        thread = QThread(self)
        self._active_threads.append(thread)
        worker.moveToThread(thread)

        def on_progress(current: int, total_count: int, message: str) -> None:
            if total_count > 0:
                dialog.setMaximum(total_count)
                dialog.setValue(current)
            if message:
                dialog.setLabelText(f"{label}\n{message}")

        def cleanup() -> None:
            dialog.close()
            thread.quit()
            thread.wait()
            if thread in self._active_threads:
                self._active_threads.remove(thread)
            self._set_busy(False)

        def on_finished(result) -> None:
            cleanup()
            on_success(result)

        def on_failed(message: str) -> None:
            cleanup()
            QMessageBox.critical(self, "操作失败", message)

        def on_cancelled() -> None:
            cleanup()
            QMessageBox.information(self, "已取消", "操作已取消")

        dialog.canceled.connect(worker.cancel)
        worker.progress.connect(on_progress)
        worker.finished.connect(on_finished)
        worker.failed.connect(on_failed)
        worker.cancelled.connect(on_cancelled)
        thread.started.connect(worker.run)

        self._set_busy(True)
        dialog.show()
        thread.start()

    # ================================================================
    # 音频导入
    # ================================================================

    def on_import_audio(self) -> None:
        """弹出文件选择对话框，选择音频文件并导入"""
        # 支持的音频格式过滤器
        file_filter = "音频文件 (*.wav *.mp3 *.flac *.aac *.ogg)"
        initial_dir = self._get_setting_str("paths/audio_file_dir", "")
        file_paths, _ = QFileDialog.getOpenFileNames(
            self, "选择音频文件", initial_dir, file_filter
        )

        # 用户取消选择
        if not file_paths:
            return

        def task_fn(progress_cb, should_cancel):
            return self._audio_importer.import_files_with_progress(
                file_paths, progress_cb, should_cancel
            )

        def on_success(results):
            added, updated = self._merge_audio_results(results)
            source_dirs = [
                os.path.dirname(path) for path in file_paths if os.path.dirname(path)
            ]
            self._merge_audio_source_dirs(source_dirs)
            self._clear_report_data()
            self._update_status_labels()
            self._update_summary_cards()
            self._update_source_labels()
            self._refresh_match_preview()
            self._update_empty_state()
            self._update_button_states()
            self._save_project_state()
            first_dir = os.path.dirname(file_paths[0])
            if first_dir:
                self._settings.setValue("paths/audio_file_dir", first_dir)
            if updated > 0:
                QMessageBox.information(
                    self,
                    "导入完成",
                    f"新增 {added} 个，覆盖更新 {updated} 个同路径音频。",
                )

        self._run_with_progress("导入音频", "正在读取音频文件...", len(file_paths), task_fn, on_success)

    def on_import_audio_dir(self) -> None:
        """弹出目录选择对话框，递归扫描音频文件并导入"""
        initial_dir = self._get_setting_str("paths/audio_dir", "")
        dir_path = QFileDialog.getExistingDirectory(
            self, "选择音频文件夹", initial_dir
        )

        # 用户取消选择
        if not dir_path:
            return

        file_paths = self._collect_audio_files(dir_path)
        if not file_paths:
            QMessageBox.information(self, "提示", "未找到音频文件")
            return

        def task_fn(progress_cb, should_cancel):
            return self._audio_importer.import_files_with_progress(
                file_paths, progress_cb, should_cancel
            )

        def on_success(results):
            added, updated = self._merge_audio_results(results)
            self._merge_audio_source_dirs([dir_path])
            self._clear_report_data()
            self._update_status_labels()
            self._update_summary_cards()
            self._update_source_labels()
            self._refresh_match_preview()
            self._update_empty_state()
            self._update_button_states()
            self._save_project_state()
            self._settings.setValue("paths/audio_dir", dir_path)
            if updated > 0:
                QMessageBox.information(
                    self,
                    "导入完成",
                    f"新增 {added} 个，覆盖更新 {updated} 个同路径音频。",
                )

        self._run_with_progress("导入音频文件夹", "正在读取音频文件...", len(file_paths), task_fn, on_success)

    # ================================================================
    # 文档导入
    # ================================================================

    def on_import_doc(self) -> None:
        """弹出文件选择对话框，选择 Excel/CSV 文档并导入"""
        file_filter = "文档文件 (*.xlsx *.csv)"
        initial_dir = self._get_setting_str("paths/doc_dir", "")
        file_path, _ = QFileDialog.getOpenFileName(
            self, "选择参数文档", initial_dir, file_filter
        )

        # 用户取消选择
        if not file_path:
            return

        try:
            # 调用 DocImporter 解析文档
            result = self._doc_importer.import_file(file_path)
            saved_doc_path = self._save_doc_to_project(file_path)
            # 替换已有的期望参数（每次只保留最新导入的文档）
            self._specs = result.specs
            self._current_doc_name = os.path.basename(file_path)
            self._doc_display_path = saved_doc_path
            # 导入新文档后清除旧的校验报告
            self._clear_report_data()
            # 更新界面状态
            self._update_status_labels()
            self._update_summary_cards()
            self._update_source_labels()
            self._refresh_match_preview()
            self._update_empty_state()
            self._update_button_states()
            self._save_project_state()
            doc_dir = os.path.dirname(file_path)
            if doc_dir:
                self._settings.setValue("paths/doc_dir", doc_dir)

            # 如果有跳过的行，提示用户
            if result.skipped_rows:
                skipped_info = "\n".join(
                    f"  第 {row.row_number} 行: {row.reason}"
                    for row in result.skipped_rows
                )
                QMessageBox.warning(
                    self,
                    "导入提示",
                    f"成功导入 {len(result.specs)} 条记录，"
                    f"跳过 {len(result.skipped_rows)} 行:\n{skipped_info}",
                )
        except (ValueError, FileNotFoundError) as e:
            # 文件格式不支持或文件不存在
            QMessageBox.critical(self, "导入失败", str(e))
        except Exception as e:
            QMessageBox.critical(self, "导入失败", f"文档导入失败:\n{e}")

    # ================================================================
    # 清空与项目
    # ================================================================

    def on_clear_audio(self) -> None:
        """清空已导入音频，保留文档。"""
        if not self._audios:
            return
        self._clear_audio_data()
        self._update_status_labels()
        self._update_summary_cards()
        self._update_source_labels()
        self._refresh_match_preview()
        self._update_empty_state()
        self._update_button_states()
        self._save_project_state()

    def on_clear_doc(self) -> None:
        """清空已导入文档，保留音频。"""
        if not self._specs and not self._current_doc_name:
            return
        self._clear_doc_data()
        self._update_status_labels()
        self._update_summary_cards()
        self._update_source_labels()
        self._refresh_match_preview()
        self._update_empty_state()
        self._update_button_states()
        self._save_project_state()

    def on_archive_project(self) -> None:
        """归档当前项目并创建新项目。"""
        if not self._project_store.has_project_content(self._project_id):
            QMessageBox.information(self, "提示", "当前项目没有可归档内容")
            return

        reply = QMessageBox.question(
            self,
            "归档项目",
            "归档后将自动创建新项目，是否继续？",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        archive_root = self._choose_archive_root()
        if archive_root is None:
            return

        try:
            archived_path = self._project_store.archive_project(
                self._project_id,
                archive_root=archive_root,
            )
            self._start_new_project()
            QMessageBox.information(
                self,
                "归档完成",
                f"项目已归档到:\n{archived_path}",
            )
        except Exception as e:
            QMessageBox.critical(self, "归档失败", str(e))

    def on_reset_project(self) -> None:
        """重置当前项目，可选择先归档。"""
        reply = QMessageBox.question(
            self,
            "重置项目",
            "是否先归档当前项目后再重置？\n选择“否”将直接清空并开始新项目。",
            QMessageBox.StandardButton.Yes
            | QMessageBox.StandardButton.No
            | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Yes,
        )
        if reply == QMessageBox.StandardButton.Cancel:
            return

        if (
            reply == QMessageBox.StandardButton.Yes
            and self._project_store.has_project_content(self._project_id)
        ):
            archive_root = self._choose_archive_root()
            if archive_root is None:
                return
            try:
                self._project_store.archive_project(
                    self._project_id,
                    archive_root=archive_root,
                )
            except Exception as e:
                QMessageBox.critical(self, "归档失败", str(e))
                return

        self._start_new_project()

    def _choose_archive_root(self) -> str | None:
        default_dir = self._get_setting_str(
            "paths/archive_dir",
            str(self._project_store.archive_root),
        )
        selected_dir = QFileDialog.getExistingDirectory(
            self,
            "选择归档目录",
            default_dir,
        )
        if not selected_dir:
            return None
        self._settings.setValue("paths/archive_dir", selected_dir)
        return selected_dir

    def on_switch_project(self) -> None:
        """切换到选中的活动项目或恢复归档项目。"""
        ref = self._project_selector.currentData()
        if not isinstance(ref, str):
            return
        scope, selected_project_id, selected_path = self._parse_project_ref(ref)
        if scope == "active" and selected_project_id == self._project_id:
            return

        self._save_project_state()

        if scope == "archive":
            reply = QMessageBox.question(
                self,
                "恢复归档项目",
                f"将恢复并切换到归档项目：{selected_project_id}\n是否继续？",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            try:
                restored_project_id = self._project_store.restore_project(
                    selected_project_id,
                    archive_path=selected_path or None,
                )
            except Exception as e:
                QMessageBox.critical(self, "恢复失败", str(e))
                return
            self._project_id = restored_project_id
        else:
            self._project_id = selected_project_id

        self._settings.setValue("project/current_id", self._project_id)
        self._load_project_state(self._project_id, archived=False)
        self._refresh_project_selector()

    def on_open_current_project_dir(self) -> None:
        """Open selected project folder in Finder."""
        path = self._project_store.get_active_project_dir(self._project_id)
        ref = self._project_selector.currentData()
        if isinstance(ref, str):
            scope, selected_project_id, selected_path = self._parse_project_ref(ref)
            if scope == "archive" and selected_path:
                path = Path(selected_path)
            elif scope == "active":
                path = self._project_store.get_active_project_dir(selected_project_id)
        path.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def on_delete_project(self) -> None:
        """Move selected active/archive project into local trash."""
        ref = self._project_selector.currentData()
        if not isinstance(ref, str):
            return
        scope, project_id, project_path = self._parse_project_ref(ref)
        if scope not in ("active", "archive"):
            QMessageBox.warning(self, "删除失败", "仅支持删除活动或归档项目")
            return

        if scope == "active" and project_id == self._project_id:
            tip = f"将把当前项目移入回收站：{project_id}\n并自动创建新项目，是否继续？"
        else:
            tip = f"将把项目移入回收站：{project_id}\n是否继续？"
        reply = QMessageBox.question(
            self,
            "删除项目",
            tip,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return

        try:
            trashed = self._project_store.trash_project(
                project_id,
                scope=scope,
                archive_path=project_path or None,
            )
        except Exception as e:
            QMessageBox.critical(self, "删除失败", str(e))
            return

        if scope == "active" and project_id == self._project_id:
            self._start_new_project()
        else:
            self._refresh_project_selector()
            self._update_button_states()
        QMessageBox.information(
            self,
            "已移入回收站",
            f"项目已移入回收站（ID: {trashed.get('trash_id', '-')})",
        )

    def on_restore_from_trash(self) -> None:
        """Restore one project from local trash."""
        items = self._project_store.list_trash_items()
        if not items:
            QMessageBox.information(self, "回收站", "回收站为空")
            return

        options: list[str] = []
        option_to_id: dict[str, str] = {}
        for item in items:
            option = (
                f"{item.get('trash_id')} | {item.get('project_id')} | "
                f"{item.get('scope')} | {item.get('deleted_at')}"
            )
            options.append(option)
            option_to_id[option] = str(item.get("trash_id"))

        selected, ok = QInputDialog.getItem(
            self,
            "回收站恢复",
            "选择要恢复的项目：",
            options,
            0,
            False,
        )
        if not ok or not selected:
            return

        trash_id = option_to_id.get(selected, "")
        if not trash_id:
            return
        try:
            restored_path = self._project_store.restore_trash_item(trash_id)
        except Exception as e:
            QMessageBox.critical(self, "恢复失败", str(e))
            return

        self._refresh_project_selector()
        self._update_button_states()
        QMessageBox.information(self, "恢复完成", f"项目已恢复到：\n{restored_path}")

    # ================================================================
    # 校验执行
    # ================================================================

    def on_validate(self) -> None:
        """调用 ValidationEngine 执行校验，将结果传递给 ResultTableWidget"""
        self._apply_name_rules()
        if not self._apply_compare_rules(show_error=True):
            return
        self._save_project_state()

        def task_fn(progress_cb, should_cancel):
            return self._validation_engine.validate_with_progress(
                self._audios, self._specs, progress_cb, should_cancel
            )

        def on_success(report):
            self._report = report
            self._result_table.set_results(self._report)
            self._filter_combo.setCurrentIndex(0)
            self._update_summary_cards()
            self._update_empty_state()
            self._update_button_states()
            try:
                self._save_validation_snapshot(self._report)
            except Exception as e:
                QMessageBox.warning(self, "历史保存失败", str(e))
            self._save_project_state()

        total = len(self._audios) + len(self._specs)
        self._run_with_progress("校验中", "正在校验参数...", total, task_fn, on_success)

    # ================================================================
    # 结果导出
    # ================================================================

    def on_export(self) -> None:
        """弹出保存对话框，将校验结果导出为 Excel 文件"""
        # 校验报告为空时不应该走到这里（按钮已禁用），但做防御性检查
        if self._report is None:
            QMessageBox.warning(self, "提示", "没有可导出的校验结果")
            return

        file_filter = "Excel 文件 (*.xlsx)"
        export_dir = self._get_setting_str("paths/export_dir", "")
        default_name = "校验结果.xlsx"
        if export_dir:
            default_name = os.path.join(export_dir, default_name)
        output_path, _ = QFileDialog.getSaveFileName(
            self, "导出校验结果", default_name, file_filter
        )

        # 用户取消保存
        if not output_path:
            return

        try:
            # 调用 ResultExporter 导出
            self._result_exporter.export_xlsx(self._report, output_path)
            QMessageBox.information(self, "导出成功", f"校验结果已导出到:\n{output_path}")
            export_parent = os.path.dirname(output_path)
            if export_parent:
                self._settings.setValue("paths/export_dir", export_parent)
        except Exception as e:
            QMessageBox.critical(self, "导出失败", f"导出过程出错:\n{e}")

    def on_apply_match_suggestions(self) -> None:
        """Apply suggested prefix/suffix rules from preview."""
        if not self._audios or not self._specs:
            QMessageBox.information(self, "提示", "请先同时导入音频与参数文档")
            return
        preview = self._validation_engine.preview_matching(self._audios, self._specs)
        if not preview.suggested_prefixes and not preview.suggested_suffixes:
            QMessageBox.information(self, "提示", "当前没有可应用的匹配建议")
            return

        prefixes, suffixes = self._get_name_rules()
        prefix_set = set(prefixes)
        suffix_set = set(suffixes)
        merged_prefixes = prefixes + [value for value in preview.suggested_prefixes if value not in prefix_set]
        merged_suffixes = suffixes + [value for value in preview.suggested_suffixes if value not in suffix_set]
        self._name_prefix_input.setText(",".join(merged_prefixes))
        self._name_suffix_input.setText(",".join(merged_suffixes))
        self._apply_name_rules()
        self._refresh_match_preview()
        self._save_project_state()

    def _build_validation_snapshot(self, report: ValidationReport) -> dict:
        prefixes, suffixes = self._get_name_rules()
        enabled_fields, tolerance = self._validation_engine.get_compare_rules()
        summary = report.summary
        return {
            "run_at": datetime.now().isoformat(timespec="seconds"),
            "project_id": self._project_id,
            "project_alias": self._project_alias_input.text().strip(),
            "audio_count": len(self._audios),
            "spec_count": len(self._specs),
            "doc_name": self._current_doc_name,
            "name_rules": {
                "prefixes": prefixes,
                "suffixes": suffixes,
            },
            "compare_rules": {
                "enabled_fields": enabled_fields,
                "duration_tolerance": tolerance,
            },
            "summary": {
                "total": summary.total,
                "passed": summary.passed,
                "failed": summary.failed,
                "unmatched": summary.unmatched,
                "missing": summary.missing,
                "read_error": summary.read_error,
            },
        }

    def _save_validation_snapshot(self, report: ValidationReport) -> None:
        snapshot = self._build_validation_snapshot(report)
        self._project_store.append_validation_history(self._project_id, snapshot)

    def on_show_history(self) -> None:
        """Show validation history with project filter and keyword search."""
        records = (
            self._project_store.list_active_project_records()
            + self._project_store.list_archived_project_records()
        )
        project_ids = sorted({str(record["project_id"]) for record in records})
        project_options = ["全部项目"] + project_ids
        default_index = 0
        if self._project_id in project_ids:
            default_index = project_options.index(self._project_id)

        selected_project, ok = QInputDialog.getItem(
            self,
            "校验历史筛选",
            "选择项目：",
            project_options,
            default_index,
            False,
        )
        if not ok:
            return

        keyword, ok = QInputDialog.getText(
            self,
            "校验历史搜索",
            "输入关键字（可空，支持项目名/文档名/时间）：",
            text="",
        )
        if not ok:
            return

        project_filter = None if selected_project == "全部项目" else selected_project
        rows = self._project_store.list_all_history_entries(
            project_filter=project_filter,
            search_text=keyword.strip(),
            limit_per_project=30,
        )
        if not rows:
            QMessageBox.information(self, "校验历史", "没有匹配的历史记录。")
            return

        lines: list[str] = []
        for index, row in enumerate(rows[:80]):
            entry = row.get("entry", {})
            if not isinstance(entry, dict):
                continue
            summary = entry.get("summary", {})
            if not isinstance(summary, dict):
                summary = {}
            run_at = str(entry.get("run_at", "-"))
            project_id = str(row.get("project_id", "-"))
            scope = str(row.get("scope", "-"))
            doc_name = str(entry.get("doc_name", "-"))
            passed = int(summary.get("passed", 0) or 0)
            failed = int(summary.get("failed", 0) or 0)
            unmatched = int(summary.get("unmatched", 0) or 0)
            missing = int(summary.get("missing", 0) or 0)
            line = (
                f"{index + 1}. [{scope}] {project_id} | {run_at} | 文档 {doc_name} | "
                f"通过 {passed}, 失败 {failed}, 未匹配 {unmatched}, 缺失 {missing}"
            )
            lines.append(line)

        QMessageBox.information(self, "校验历史", "\n".join(lines))

    def on_export_diagnostics(self) -> None:
        """Export diagnostics zip for troubleshooting."""
        export_dir = self._get_setting_str("paths/export_dir", "")
        default_name = f"AudioValidator_diagnostics_{self._project_id}.zip"
        if export_dir:
            default_name = os.path.join(export_dir, default_name)
        output_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出诊断包",
            default_name,
            "Zip 文件 (*.zip)",
        )
        if not output_path:
            return
        if not output_path.lower().endswith(".zip"):
            output_path = f"{output_path}.zip"

        enabled_fields, tolerance = self._validation_engine.get_compare_rules()
        diagnostics = {
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "platform": platform.platform(),
            "project_id": self._project_id,
            "project_alias": self._project_alias_input.text().strip(),
            "project_path": str(self._project_store.get_active_project_dir(self._project_id)),
            "archive_dir_config": self._get_setting_str("paths/archive_dir", ""),
            "audio_count": len(self._audios),
            "spec_count": len(self._specs),
            "doc_name": self._current_doc_name,
            "name_rules": {
                "prefixes": self._get_name_rules()[0],
                "suffixes": self._get_name_rules()[1],
            },
            "compare_rules": {
                "enabled_fields": enabled_fields,
                "duration_tolerance": tolerance,
            },
        }

        try:
            with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr(
                    "diagnostics.json",
                    json.dumps(diagnostics, ensure_ascii=False, indent=2),
                )
                current_state = self._project_store.load_project_state(self._project_id) or {}
                archive.writestr(
                    "current_project_state.json",
                    json.dumps(current_state, ensure_ascii=False, indent=2),
                )
                current_history = self._project_store.load_validation_history(
                    self._project_id,
                    limit=100,
                )
                archive.writestr(
                    "current_project_history.json",
                    json.dumps(current_history, ensure_ascii=False, indent=2),
                )
                all_history = self._project_store.list_all_history_entries(limit_per_project=10)
                archive.writestr(
                    "all_project_history_index.json",
                    json.dumps(all_history, ensure_ascii=False, indent=2),
                )
            QMessageBox.information(self, "导出成功", f"诊断包已导出到：\n{output_path}")
        except Exception as e:
            QMessageBox.critical(self, "导出失败", f"诊断包导出失败：\n{e}")

    def on_show_help(self) -> None:
        """显示使用教程对话框"""
        dialog = HelpDialog(self)
        dialog.exec()

    # ================================================================
    # 筛选
    # ================================================================

    def _on_filter_changed(self, status_text: str) -> None:
        """筛选下拉框变化时，通知 ResultTableWidget 更新显示"""
        self._result_table.set_filter(status_text)
