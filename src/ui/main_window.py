"""
主窗口模块

实现音频信息校验工具的主界面，包含工具栏、状态栏、校验结果表格。
负责协调音频导入、文档导入、校验执行、结果导出的完整工作流。
"""

from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt, QSettings, QThread
from PyQt6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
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
        self._audio_source_label = QLabel()
        self._audio_source_label.setObjectName("audioSourceLabel")
        self._doc_source_label = QLabel()
        self._doc_source_label.setObjectName("docSourceLabel")
        source_layout.addWidget(self._project_label)
        source_layout.addWidget(self._audio_source_label)
        source_layout.addWidget(self._doc_source_label)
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
        self._update_summary_cards()
        self._update_source_labels()
        self._update_empty_state()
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
        self._project_label.setText(f"项目：{self._project_id}")
        self._project_label.setToolTip(
            str(self._project_store.get_active_project_dir(self._project_id))
        )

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
        self._update_empty_state()
        self._update_button_states()

    def _start_new_project(self) -> None:
        self._project_id = self._project_store.create_project()
        self._settings.setValue("project/current_id", self._project_id)
        self._reset_project_state()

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
        self._theme_combo.setEnabled(not busy)
        self._filter_combo.setEnabled(not busy)
        self._btn_archive_project.setEnabled(not busy)
        self._btn_reset_project.setEnabled(not busy)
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
            self._audios.extend(results)
            source_dirs = [
                os.path.dirname(path) for path in file_paths if os.path.dirname(path)
            ]
            self._merge_audio_source_dirs(source_dirs)
            self._clear_report_data()
            self._update_status_labels()
            self._update_summary_cards()
            self._update_source_labels()
            self._update_empty_state()
            self._update_button_states()
            first_dir = os.path.dirname(file_paths[0])
            if first_dir:
                self._settings.setValue("paths/audio_file_dir", first_dir)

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
            self._audios.extend(results)
            self._merge_audio_source_dirs([dir_path])
            self._clear_report_data()
            self._update_status_labels()
            self._update_summary_cards()
            self._update_source_labels()
            self._update_empty_state()
            self._update_button_states()
            self._settings.setValue("paths/audio_dir", dir_path)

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
            self._update_empty_state()
            self._update_button_states()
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
        self._update_empty_state()
        self._update_button_states()

    def on_clear_doc(self) -> None:
        """清空已导入文档，保留音频。"""
        if not self._specs and not self._current_doc_name:
            return
        self._clear_doc_data()
        self._update_status_labels()
        self._update_summary_cards()
        self._update_source_labels()
        self._update_empty_state()
        self._update_button_states()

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

        try:
            archived_path = self._project_store.archive_project(self._project_id)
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
            try:
                self._project_store.archive_project(self._project_id)
            except Exception as e:
                QMessageBox.critical(self, "归档失败", str(e))
                return

        self._start_new_project()

    # ================================================================
    # 校验执行
    # ================================================================

    def on_validate(self) -> None:
        """调用 ValidationEngine 执行校验，将结果传递给 ResultTableWidget"""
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
