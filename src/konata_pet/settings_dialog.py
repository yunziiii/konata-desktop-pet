"""Preferences dialog for Konata Desktop Pet."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from .agy_integration import is_agy_hook_installed
from .character_pack import CharacterPack
from .config import PetSettings


class SettingsDialog(QDialog):
    """Clean settings window for appearance, behavior, Antigravity hooks, and Pomodoro timers."""

    def __init__(
        self,
        settings: PetSettings,
        packs: dict[str, CharacterPack],
        on_open_characters_dir: Callable[[], None] | None = None,
        on_toggle_agy_hook: Callable[[], None] | None = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("桌宠偏好设置 — Konata Desktop Pet")
        self.setMinimumWidth(460)
        self._packs = packs
        self._result_settings = PetSettings(**settings.__dict__)

        root = QVBoxLayout(self)
        root.setSpacing(12)

        # --- Appearance Group ---
        appearance_group = QGroupBox("外观与角色")
        app_form = QFormLayout(appearance_group)

        self.character_combo = QComboBox()
        for pack_id, pack in packs.items():
            label = f"{pack.name} ({pack.id})"
            self.character_combo.addItem(label, userData=pack_id)
        current_idx = self.character_combo.findData(settings.character_id)
        if current_idx >= 0:
            self.character_combo.setCurrentIndex(current_idx)

        char_row = QHBoxLayout()
        char_row.addWidget(self.character_combo, stretch=1)
        if on_open_characters_dir is not None:
            open_dir_btn = QPushButton("打开角色目录")
            open_dir_btn.clicked.connect(on_open_characters_dir)
            char_row.addWidget(open_dir_btn)
        app_form.addRow("当前角色：", char_row)

        scale_row = QHBoxLayout()
        self.scale_slider = QSlider(Qt.Orientation.Horizontal)
        self.scale_slider.setRange(50, 200)
        self.scale_slider.setValue(int(round(settings.scale * 100)))
        self.scale_label = QLabel(f"{self.scale_slider.value()}%")
        self.scale_label.setMinimumWidth(44)
        self.scale_slider.valueChanged.connect(lambda v: self.scale_label.setText(f"{v}%"))
        scale_row.addWidget(self.scale_slider, stretch=1)
        scale_row.addWidget(self.scale_label)
        app_form.addRow("缩放比例：", scale_row)

        self.always_on_top_chk = QCheckBox("始终置顶显示在所有窗口上方")
        self.always_on_top_chk.setChecked(settings.always_on_top)
        app_form.addRow("", self.always_on_top_chk)

        self.show_bubbles_chk = QCheckBox("显示台词气泡")
        self.show_bubbles_chk.setChecked(settings.show_bubbles)
        app_form.addRow("", self.show_bubbles_chk)

        self.show_hud_chk = QCheckBox("任务进行中显示悬浮进度浮标 (HUD)")
        self.show_hud_chk.setChecked(settings.show_task_hud)
        app_form.addRow("", self.show_hud_chk)

        self.bubble_dur_spin = QDoubleSpinBox()
        self.bubble_dur_spin.setRange(1.5, 12.0)
        self.bubble_dur_spin.setSingleStep(0.5)
        self.bubble_dur_spin.setSuffix(" 秒")
        self.bubble_dur_spin.setValue(settings.bubble_duration_sec)
        app_form.addRow("气泡停留时长：", self.bubble_dur_spin)

        root.addWidget(appearance_group)

        # --- Behavior & Physics Group ---
        behavior_group = QGroupBox("行为与物理")
        beh_form = QFormLayout(behavior_group)

        self.auto_behavior_chk = QCheckBox("启用自主行为（散步、爬墙、靠边偷玩、玩掌机、吃零食、打瞌睡）")
        self.auto_behavior_chk.setChecked(settings.auto_behavior)
        beh_form.addRow("", self.auto_behavior_chk)

        self.gravity_chk = QCheckBox("启用重力（拖拽松手后自然落回任务栏）")
        self.gravity_chk.setChecked(settings.gravity_enabled)
        beh_form.addRow("", self.gravity_chk)

        speed_row = QHBoxLayout()
        self.speed_slider = QSlider(Qt.Orientation.Horizontal)
        self.speed_slider.setRange(40, 200)
        self.speed_slider.setValue(int(round(settings.walk_speed_multiplier * 100)))
        self.speed_label = QLabel(f"{self.speed_slider.value()}%")
        self.speed_label.setMinimumWidth(44)
        self.speed_slider.valueChanged.connect(lambda v: self.speed_label.setText(f"{v}%"))
        speed_row.addWidget(self.speed_slider, stretch=1)
        speed_row.addWidget(self.speed_label)
        beh_form.addRow("移动 / 爬墙速度：", speed_row)

        root.addWidget(behavior_group)

        # --- Antigravity & External Task Bridge Group ---
        task_group = QGroupBox("Antigravity 任务进程联动")
        task_form = QFormLayout(task_group)

        self.agy_sync_chk = QCheckBox("自动接收 Antigravity Hooks（实时展示 1/2/3+ 并行会话进度）")
        self.agy_sync_chk.setChecked(settings.agy_sync_enabled)
        task_form.addRow("", self.agy_sync_chk)

        if on_toggle_agy_hook is not None:
            hook_row = QHBoxLayout()
            installed = is_agy_hook_installed()
            self._hook_status_label = QLabel("🟢 已接入 hooks.json" if installed else "⚪ 尚未接入 hooks.json")
            self._hook_btn = QPushButton("卸载 Hooks" if installed else "一键安装 Hooks")

            def _clicked() -> None:
                on_toggle_agy_hook()
                now_installed = is_agy_hook_installed()
                self._hook_status_label.setText("🟢 已接入 hooks.json" if now_installed else "⚪ 尚未接入 hooks.json")
                self._hook_btn.setText("卸载 Hooks" if now_installed else "一键安装 Hooks")

            self._hook_btn.clicked.connect(_clicked)
            hook_row.addWidget(self._hook_status_label, stretch=1)
            hook_row.addWidget(self._hook_btn)
            task_form.addRow("AGY 钩子状态：", hook_row)

        self.task_api_chk = QCheckBox("开启本地 HTTP 接口（127.0.0.1，兼容其他自定义脚本）")
        self.task_api_chk.setChecked(settings.task_api_enabled)
        task_form.addRow("", self.task_api_chk)

        self.task_port_spin = QSpinBox()
        self.task_port_spin.setRange(1024, 65535)
        self.task_port_spin.setValue(settings.task_api_port)
        task_form.addRow("HTTP 监听端口：", self.task_port_spin)

        self.agy_usage_chk = QCheckBox("定时查询 Antigravity 账号额度用量（调用 agy usage --json）")
        self.agy_usage_chk.setChecked(settings.agy_usage_enabled)
        task_form.addRow("", self.agy_usage_chk)

        self.agy_usage_interval_spin = QSpinBox()
        self.agy_usage_interval_spin.setRange(1, 60)
        self.agy_usage_interval_spin.setSuffix(" 分钟")
        self.agy_usage_interval_spin.setValue(settings.agy_usage_interval_min)
        task_form.addRow("用量刷新间隔：", self.agy_usage_interval_spin)

        self.agy_usage_low_spin = QSpinBox()
        self.agy_usage_low_spin.setRange(0, 50)
        self.agy_usage_low_spin.setSuffix("%（0 为关闭）")
        self.agy_usage_low_spin.setValue(settings.agy_usage_low_threshold)
        task_form.addRow("低额度气泡提醒：", self.agy_usage_low_spin)

        root.addWidget(task_group)

        # --- Pomodoro & Reminder Group ---
        timer_group = QGroupBox("番茄钟与久坐提醒")
        timer_form = QFormLayout(timer_group)

        self.work_min_spin = QSpinBox()
        self.work_min_spin.setRange(1, 180)
        self.work_min_spin.setSuffix(" 分钟")
        self.work_min_spin.setValue(settings.pomodoro_work_min)
        timer_form.addRow("番茄钟专注时长：", self.work_min_spin)

        self.break_min_spin = QSpinBox()
        self.break_min_spin.setRange(1, 60)
        self.break_min_spin.setSuffix(" 分钟")
        self.break_min_spin.setValue(settings.pomodoro_break_min)
        timer_form.addRow("番茄钟休息时长：", self.break_min_spin)

        self.stretch_chk = QCheckBox("开启定时久坐/喝水提醒")
        self.stretch_chk.setChecked(settings.stretch_reminder_enabled)
        timer_form.addRow("", self.stretch_chk)

        self.stretch_min_spin = QSpinBox()
        self.stretch_min_spin.setRange(5, 240)
        self.stretch_min_spin.setSuffix(" 分钟")
        self.stretch_min_spin.setValue(settings.stretch_reminder_min)
        timer_form.addRow("久坐提醒间隔：", self.stretch_min_spin)

        root.addWidget(timer_group)

        # --- Buttons ---
        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("保存并应用")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        root.addWidget(buttons)

    def build_settings(self) -> PetSettings:
        """Return updated PetSettings reflecting dialog inputs."""
        s = PetSettings(**self._result_settings.__dict__)
        selected_id = self.character_combo.currentData()
        if selected_id:
            s.character_id = str(selected_id)
        s.scale = self.scale_slider.value() / 100.0
        s.always_on_top = self.always_on_top_chk.isChecked()
        s.show_bubbles = self.show_bubbles_chk.isChecked()
        s.show_task_hud = self.show_hud_chk.isChecked()
        s.bubble_duration_sec = float(self.bubble_dur_spin.value())
        s.auto_behavior = self.auto_behavior_chk.isChecked()
        s.gravity_enabled = self.gravity_chk.isChecked()
        s.walk_speed_multiplier = self.speed_slider.value() / 100.0
        s.agy_sync_enabled = self.agy_sync_chk.isChecked()
        s.agy_usage_enabled = self.agy_usage_chk.isChecked()
        s.agy_usage_interval_min = int(self.agy_usage_interval_spin.value())
        s.agy_usage_low_threshold = int(self.agy_usage_low_spin.value())
        s.task_api_enabled = self.task_api_chk.isChecked()
        s.task_api_port = int(self.task_port_spin.value())
        s.pomodoro_work_min = int(self.work_min_spin.value())
        s.pomodoro_break_min = int(self.break_min_spin.value())
        s.stretch_reminder_enabled = self.stretch_chk.isChecked()
        s.stretch_reminder_min = int(self.stretch_min_spin.value())
        s.clamp()
        return s
