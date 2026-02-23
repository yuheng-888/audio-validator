"""Worker utilities for running long tasks with progress in background threads."""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal


class ProgressWorker(QObject):
    """Run a task function in a background thread with progress updates."""

    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    cancelled = pyqtSignal()

    def __init__(self, task_fn):
        super().__init__()
        self._task_fn = task_fn
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def _is_cancelled(self) -> bool:
        return self._cancelled

    def _emit_progress(self, current: int, total: int, message: str) -> None:
        self.progress.emit(current, total, message)

    def run(self) -> None:
        try:
            result = self._task_fn(self._emit_progress, self._is_cancelled)
            if self._cancelled:
                self.cancelled.emit()
            else:
                self.finished.emit(result)
        except InterruptedError:
            self.cancelled.emit()
        except Exception as exc:
            self.failed.emit(str(exc))
