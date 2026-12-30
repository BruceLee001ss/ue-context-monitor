"""Small native dialogs used by the main window."""
from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QApplication,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from . import theme


class InfoDialog(QDialog):
    """Selectable text with an optional copy value and one extra action."""

    def __init__(
        self,
        parent: QWidget | None,
        title: str,
        text: str,
        *,
        subtitle: str = "",
        copy_text: str | None = None,
        copy_label: str = "复制",
        extra: tuple[str, Callable[[], None]] | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumSize(620, 400)
        self.resize(700, 480)
        self._copy_text = copy_text
        self._copy_label = copy_label
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 22, 24, 20)
        root.setSpacing(12)
        title_label = QLabel(title)
        title_label.setStyleSheet("font-size: 20px; font-weight: 800;")
        root.addWidget(title_label)
        if subtitle:
            sub = QLabel(subtitle)
            sub.setWordWrap(True)
            sub.setStyleSheet(f"color: {theme.SECONDARY}; font-size: 12px;")
            root.addWidget(sub)
        edit = QPlainTextEdit()
        edit.setReadOnly(True)
        edit.setPlainText(text)
        edit.setStyleSheet(
            "QPlainTextEdit { background: #F7F8FA; border: 1px solid #E3E5EA; border-radius: 10px;"
            " padding: 12px; font-family: 'Cascadia Mono', 'Consolas', 'Menlo', 'DejaVu Sans Mono', monospace;"
            " font-size: 12px; color: #1D1D1F; }"
        )
        root.addWidget(edit, 1)
        row = QHBoxLayout()
        row.setSpacing(10)
        if extra:
            extra_btn = QPushButton(extra[0])
            extra_btn.setObjectName("secondary")
            extra_btn.setCursor(Qt.PointingHandCursor)
            extra_btn.clicked.connect(extra[1])
            row.addWidget(extra_btn)
        row.addStretch(1)
        if copy_text is not None:
            self.copy_btn = QPushButton(copy_label)
            self.copy_btn.setObjectName("primary")
            self.copy_btn.setCursor(Qt.PointingHandCursor)
            self.copy_btn.clicked.connect(self._copy)
            row.addWidget(self.copy_btn)
        else:
            self.copy_btn = None
        close_btn = QPushButton("关闭")
        close_btn.setObjectName("secondary")
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        row.addWidget(close_btn)
        root.addLayout(row)

    def _copy(self) -> None:
        if self._copy_text is None:
            return
        QApplication.clipboard().setText(self._copy_text)
        if self.copy_btn is not None:
            self.copy_btn.setText("已复制")
            QTimer.singleShot(1200, lambda: self.copy_btn and self.copy_btn.setText(self._copy_label))
