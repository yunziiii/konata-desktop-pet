"""Visual Antigravity quota usage dialog with color-coded progress bars and reset countdowns."""

from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .agy_usage import AgyUsageSnapshot


def _bar_stylesheet(percent: int) -> str:
    if percent >= 50:
        chunk = "#22B180"  # Emerald
    elif percent >= 20:
        chunk = "#EBA82D"  # Warm amber
    else:
        chunk = "#E55353"  # Coral red
    return (
        "QProgressBar {"
        "  border: 1px solid #D8E2F0;"
        "  border-radius: 6px;"
        "  background-color: #EEF3FA;"
        "  height: 12px;"
        "  text-align: center;"
        "}"
        "QProgressBar::chunk {"
        f"  background-color: {chunk};"
        "  border-radius: 5px;"
        "}"
    )


class UsageDialog(QDialog):
    """Displays Antigravity model quota groups, remaining percentages, and reset timers."""

    def __init__(
        self,
        snapshot: AgyUsageSnapshot,
        on_refresh: Callable[[], None],
        is_fetching: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Antigravity 额度用量 — Konata Desktop Pet")
        self.setMinimumWidth(440)
        self._on_refresh = on_refresh

        self._root = QVBoxLayout(self)
        self._root.setSpacing(12)
        self._root.setContentsMargins(16, 16, 16, 16)

        # Header row
        header = QHBoxLayout()
        title = QLabel("📊 Antigravity 账号额度总览")
        title.setStyleSheet("font-size: 15px; font-weight: 700; color: #24344D;")
        header.addWidget(title, stretch=1)

        self._refresh_btn = QPushButton("🔄 立即刷新")
        self._refresh_btn.clicked.connect(self._handle_refresh_click)
        header.addWidget(self._refresh_btn)
        self._root.addLayout(header)

        # Dynamic cards container
        self._cards_container = QWidget(self)
        self._cards_layout = QVBoxLayout(self._cards_container)
        self._cards_layout.setContentsMargins(0, 0, 0, 0)
        self._cards_layout.setSpacing(10)
        self._root.addWidget(self._cards_container)

        # Footer status line
        self._footer_label = QLabel("")
        self._footer_label.setStyleSheet("font-size: 11px; color: #64748B;")
        self._footer_label.setWordWrap(True)
        self._root.addWidget(self._footer_label)

        self.set_refreshing(is_fetching)
        self.update_snapshot(snapshot)

    def _handle_refresh_click(self) -> None:
        self.set_refreshing(True)
        self._on_refresh()

    def set_refreshing(self, fetching: bool) -> None:
        self._refresh_btn.setEnabled(not fetching)
        self._refresh_btn.setText("⏳ 刷新中..." if fetching else "🔄 立即刷新")

    def update_snapshot(self, snapshot: AgyUsageSnapshot) -> None:
        """Rebuild cards from the latest AgyUsageSnapshot."""
        while self._cards_layout.count():
            item = self._cards_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if snapshot.error:
            err_box = QLabel(f"⚠ 无法获取用量：{snapshot.error}\n请确认已登录 `agy` CLI（运行 `agy login`）。")
            err_box.setWordWrap(True)
            err_box.setStyleSheet(
                "padding: 12px; border-radius: 8px; background: #FFF5F5; border: 1px solid #F5C2C7; color: #842029;"
            )
            self._cards_layout.addWidget(err_box)
        elif not snapshot.groups:
            fallback = snapshot.summary_text or "暂无额度数据，点击右上角「立即刷新」获取最新用量。"
            info_box = QLabel(fallback)
            info_box.setWordWrap(True)
            info_box.setStyleSheet(
                "padding: 12px; border-radius: 8px; background: #F8FAFC; border: 1px solid #DCE6F2; color: #334155;"
            )
            self._cards_layout.addWidget(info_box)
        else:
            for group in snapshot.groups:
                card = QFrame(self._cards_container)
                card.setStyleSheet(
                    "QFrame {"
                    "  background-color: #FFFFFF;"
                    "  border: 1px solid #DCE6F2;"
                    "  border-radius: 10px;"
                    "}"
                )
                card_layout = QVBoxLayout(card)
                card_layout.setContentsMargins(14, 12, 14, 12)
                card_layout.setSpacing(8)

                g_title = QLabel(group.name)
                g_title.setStyleSheet("font-size: 13px; font-weight: 700; color: #1E293B; border: none;")
                card_layout.addWidget(g_title)

                if group.description:
                    g_desc = QLabel(group.description)
                    g_desc.setWordWrap(True)
                    g_desc.setStyleSheet("font-size: 11px; color: #64748B; border: none;")
                    card_layout.addWidget(g_desc)

                for bucket in group.buckets:
                    row = QHBoxLayout()
                    row.setSpacing(8)

                    b_name = QLabel(f"{bucket.short_window_label}")
                    b_name.setStyleSheet("font-size: 12px; font-weight: 600; color: #334155; border: none;")
                    row.addWidget(b_name)

                    reset_txt = bucket.reset_label()
                    if reset_txt:
                        b_reset = QLabel(reset_txt)
                        b_reset.setStyleSheet("font-size: 11px; color: #64748B; border: none;")
                        row.addWidget(b_reset)

                    row.addStretch(1)

                    b_pct = QLabel(f"{bucket.percent}%")
                    b_pct.setStyleSheet("font-size: 12px; font-weight: 700; color: #1E293B; border: none;")
                    row.addWidget(b_pct)
                    card_layout.addLayout(row)

                    bar = QProgressBar(card)
                    bar.setRange(0, 100)
                    bar.setValue(bucket.percent)
                    bar.setTextVisible(False)
                    bar.setStyleSheet(_bar_stylesheet(bucket.percent))
                    card_layout.addWidget(bar)

                self._cards_layout.addWidget(card)

        if snapshot.fetched_at > 0:
            ts_str = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snapshot.fetched_at))
            self._footer_label.setText(f"上次同步：{ts_str}  ·  数据来源：agy usage --json")
        else:
            self._footer_label.setText("尚未同步，首次查询大约需要数秒，请稍候…")
        self.adjustSize()
