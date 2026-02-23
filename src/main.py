"""
应用入口模块

创建 QApplication 实例，启动主窗口，进入事件循环。
窗口标题和默认尺寸已在 MainWindow 中设置（"音频信息校验工具"，1200x800）。
"""

import sys

from PyQt6.QtCore import QCoreApplication
from PyQt6.QtWidgets import QApplication

from src.ui.main_window import MainWindow
from src.ui.styles import DEFAULT_THEME_NAME, build_stylesheet
from src.ui.styles import build_stylesheet


def main() -> None:
    """应用程序入口函数"""
    # 创建 Qt 应用实例，传入命令行参数
    app = QApplication(sys.argv)
    QCoreApplication.setOrganizationName("yisheng-scrm")
    QCoreApplication.setOrganizationDomain("local")
    QCoreApplication.setApplicationName("AudioValidator")

    # 应用全局样式
    app.setStyleSheet(build_stylesheet(DEFAULT_THEME_NAME))

    # 应用全局样式
    app.setStyleSheet(build_stylesheet())

    # 实例化主窗口
    window = MainWindow()

    # 显示窗口
    window.show()

    # 启动事件循环，退出时返回状态码
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
