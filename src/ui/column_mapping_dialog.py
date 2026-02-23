"""
列映射对话框模块

当文档导入时自动映射失败（无法识别列头），弹出此对话框让用户手动选择
每列对应的 ExpectedSpec 字段。支持自动预选（基于已知别名匹配）。
"""

from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QLabel,
    QVBoxLayout,
)


# 可映射的字段选项：显示名称 → ExpectedSpec 字段名
# 第一项 "(不映射)" 表示该列不参与映射
_FIELD_OPTIONS: list[tuple[str, str]] = [
    ("(不映射)", ""),
    ("文件名", "file_name"),
    ("采样率", "sample_rate"),
    ("位深度", "bit_depth"),
    ("音频格式", "audio_format"),
    ("声道数", "channels"),
    ("时长", "duration"),
]

# 已知列头别名 → 字段名的映射（用于自动预选，所有 key 均为小写）
_HEADER_ALIASES: dict[str, str] = {
    # file_name
    "文件名": "file_name",
    "filename": "file_name",
    "file_name": "file_name",
    "名称": "file_name",
    "name": "file_name",
    "音频名": "file_name",
    "audio_name": "file_name",
    # sample_rate
    "采样率": "sample_rate",
    "sample_rate": "sample_rate",
    "samplerate": "sample_rate",
    "采样频率": "sample_rate",
    # bit_depth
    "位深度": "bit_depth",
    "bit_depth": "bit_depth",
    "bitdepth": "bit_depth",
    "位深": "bit_depth",
    "bits": "bit_depth",
    # audio_format
    "音频格式": "audio_format",
    "audio_format": "audio_format",
    "format": "audio_format",
    "格式": "audio_format",
    # channels
    "声道": "channels",
    "channels": "channels",
    "声道数": "channels",
    "channel": "channels",
    # duration
    "时长": "duration",
    "duration": "duration",
    "长度": "duration",
    "时间": "duration",
}


class ColumnMappingDialog(QDialog):
    """
    列映射对话框

    当自动映射失败时弹出，显示文档的列头，让用户手动选择每列对应的字段。
    """

    def __init__(self, headers: list[str], parent=None) -> None:
        """
        初始化列映射对话框。

        Args:
            headers: 文档中的列头字符串列表
            parent: 父窗口
        """
        super().__init__(parent)

        # 保存列头列表
        self._headers = headers
        # 每列对应的下拉框
        self._combos: list[QComboBox] = []

        self._init_ui()

    def _init_ui(self) -> None:
        """初始化界面布局"""
        # 窗口标题和基本属性
        self.setWindowTitle("列映射设置")
        self.setMinimumWidth(400)
        self.setObjectName("mappingDialog")

        # 主布局
        main_layout = QVBoxLayout(self)

        # 提示文字
        hint_label = QLabel("请为每个文档列选择对应的字段：")
        main_layout.addWidget(hint_label)

        # 网格布局：左列为文档列头，右列为字段选择下拉框
        grid_layout = QGridLayout()
        # 表头行
        grid_layout.addWidget(QLabel("文档列"), 0, 0)
        grid_layout.addWidget(QLabel("映射字段"), 0, 1)

        # 为每个列头创建一行
        for row_idx, header in enumerate(self._headers, start=1):
            # 左侧：文档列头名称
            header_label = QLabel(header if header else f"(第 {row_idx} 列)")
            grid_layout.addWidget(header_label, row_idx, 0)

            # 右侧：字段选择下拉框
            combo = QComboBox()
            # 添加所有可选字段
            for display_name, _field_name in _FIELD_OPTIONS:
                combo.addItem(display_name)

            # 尝试根据列头自动预选
            self._auto_select(combo, header)

            grid_layout.addWidget(combo, row_idx, 1)
            self._combos.append(combo)

        main_layout.addLayout(grid_layout)

        # 底部确定/取消按钮
        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        main_layout.addWidget(button_box)

    def _auto_select(self, combo: QComboBox, header: str) -> None:
        """
        根据列头名称自动预选下拉框。

        将列头归一化（去空格 + 转小写）后在别名表中查找，
        如果找到匹配的字段，自动选中对应的下拉项。
        """
        if not header:
            return

        # 归一化列头
        normalized = header.strip().lower()
        field_name = _HEADER_ALIASES.get(normalized)

        if field_name is None:
            return

        # 在 _FIELD_OPTIONS 中查找该字段对应的下拉框索引
        for idx, (_display, fname) in enumerate(_FIELD_OPTIONS):
            if fname == field_name:
                combo.setCurrentIndex(idx)
                break

    def get_mapping(self) -> dict[int, str]:
        """
        获取用户选择的列映射结果。

        Returns:
            字典 {列索引: 字段名}，仅包含用户选择了具体字段（非"不映射"）的列。
            字段名与 ExpectedSpec 的属性名一致：
            "file_name", "sample_rate", "bit_depth", "audio_format", "channels", "duration"
        """
        mapping: dict[int, str] = {}
        for col_idx, combo in enumerate(self._combos):
            # 获取当前选中项的索引
            selected_idx = combo.currentIndex()
            # 索引 0 是 "(不映射)"，跳过
            if selected_idx > 0:
                # 从 _FIELD_OPTIONS 中取出对应的字段名
                _display, field_name = _FIELD_OPTIONS[selected_idx]
                mapping[col_idx] = field_name
        return mapping
