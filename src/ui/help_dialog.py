"""Help dialog for usage tutorial."""

from __future__ import annotations

from PyQt6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QTextBrowser


class HelpDialog(QDialog):
    """使用教程对话框。"""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("使用教程")
        self.setMinimumSize(560, 420)

        layout = QVBoxLayout(self)
        browser = QTextBrowser()
        browser.setOpenExternalLinks(False)
        browser.setHtml(self._build_html())
        layout.addWidget(browser)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)

    @staticmethod
    def _build_html() -> str:
        return """
<h2>音频信息校验工具 - 使用教程</h2>
<ol>
  <li>点击“导入音频文件”或“导入音频文件夹”。</li>
  <li>点击“导入参数文档”，选择 Excel（.xlsx）或 CSV（.csv），文档会自动保存到当前项目目录。</li>
  <li>如文件名有固定前缀/后缀，可在界面中填写“去前缀/去后缀”规则后再校验。</li>
  <li>查看“预匹配”提示，可点击“应用匹配建议”自动填充前后缀规则。</li>
  <li>按需设置“时长容差(秒)”和“校验字段”。</li>
  <li>点击“开始校验”，等待完成后查看结果表格。</li>
  <li>可填写“项目别名”，并可点击“打开项目目录”快速定位项目文件。</li>
  <li>如果需要单独重来，可点“清空音频”或“清空文档”。</li>
  <li>项目完成后点击“归档项目”，支持选择归档目录；系统会自动开启新项目。</li>
  <li>可用“切换项目”恢复归档项目，或用“删除项目”移入回收站。</li>
  <li>点击“回收站恢复”可恢复已删除项目。</li>
  <li>点击“校验历史”可按项目筛选并按关键字搜索历史记录。</li>
  <li>点击“导出诊断包”可生成 ZIP 诊断信息，便于排查问题。</li>
  <li>需要导出校验结果时点击“导出结果”。</li>
</ol>

<h3>参数文档格式</h3>
<p>第一行是表头。支持的列名示例：</p>
<ul>
  <li>文件名：文件名 / filename / file_name / 名称 / 音频名</li>
  <li>采样率：采样率 / sample_rate / samplerate / 采样频率</li>
  <li>位深度：位深度 / bit_depth / bitdepth / 位深 / bits</li>
  <li>音频格式：音频格式 / audio_format / format / 格式</li>
  <li>声道数：声道 / channels / 声道数 / channel</li>
  <li>时长：时长 / duration / 长度 / 时间</li>
</ul>

<h3>CSV 示例</h3>
<pre>
文件名,采样率,位深度,音频格式,声道数,时长
song01.wav,44100,16,WAV,2,180.5
song02.mp3,48000,,MP3,2,200
</pre>

<p>若列头不被识别，会弹出“列映射”对话框供手动选择。</p>
"""
