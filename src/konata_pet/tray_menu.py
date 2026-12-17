"""Context menu builder and system tray manager for Konata Desktop Pet."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

if TYPE_CHECKING:
    from .pet_window import DesktopPetWindow


SCALE_PRESETS = [
    ("迷你 (65%)", 0.65),
    ("小号 (80%)", 0.80),
    ("标准 (100%)", 1.00),
    ("中号 (125%)", 1.25),
    ("大号 (150%)", 1.50),
]


def build_pet_menu(window: "DesktopPetWindow", parent=None) -> QMenu:
    """Build a fresh context/tray menu reflecting current pet state."""
    menu = QMenu(parent)

    # Header (disabled info item)
    header_text = f"✨ {window.pack.name}"
    pomo_tracker = window.pomodoro.tracker
    if pomo_tracker.is_running:
        header_text += f"  |  🍅 {pomo_tracker.status_text()}"
    header = QAction(header_text, menu)
    header.setEnabled(False)
    menu.addAction(header)
    menu.addSeparator()

    # --- Actions Submenu ---
    actions_menu = menu.addMenu("🎭 切换动作")
    action_group = QActionGroup(actions_menu)
    action_group.setExclusive(True)
    for spec in window.pack.selectable_actions():
        act = QAction(spec.label, actions_menu, checkable=True)
        act.setChecked(window.fsm.current_action == spec.name)
        act.triggered.connect(lambda checked=False, name=spec.name: window.trigger_manual_action(name))
        action_group.addAction(act)
        actions_menu.addAction(act)

    actions_menu.addSeparator()
    lock_act = QAction("🔒 锁定当前动作", actions_menu, checkable=True)
    lock_act.setChecked(window.fsm.locked_action is not None)
    lock_act.triggered.connect(window.toggle_lock_action)
    actions_menu.addAction(lock_act)

    # --- Pomodoro & Reminder Submenu ---
    pomo_menu = menu.addMenu("🍅 番茄钟 / 提醒")
    status_act = QAction(f"当前状态：{pomo_tracker.status_text()}", pomo_menu)
    status_act.setEnabled(False)
    pomo_menu.addAction(status_act)
    pomo_menu.addSeparator()

    if not pomo_tracker.is_running:
        start_act = QAction(
            f"▶ 开始专注 ({window.settings.pomodoro_work_min} 分钟)",
            pomo_menu,
        )
        start_act.triggered.connect(window.start_pomodoro)
        pomo_menu.addAction(start_act)
    else:
        pause_label = "▶ 继续计时" if pomo_tracker.paused else "⏸ 暂停计时"
        pause_act = QAction(pause_label, pomo_menu)
        pause_act.triggered.connect(window.pomodoro.toggle_pause)
        pomo_menu.addAction(pause_act)

        stop_act = QAction("⏹ 停止番茄钟", pomo_menu)
        stop_act.triggered.connect(window.stop_pomodoro)
        pomo_menu.addAction(stop_act)

    pomo_menu.addSeparator()
    stretch_act = QAction(
        f"💧 久坐提醒（每 {window.settings.stretch_reminder_min} 分钟）",
        pomo_menu,
        checkable=True,
    )
    stretch_act.setChecked(window.settings.stretch_reminder_enabled)
    stretch_act.triggered.connect(window.toggle_stretch_reminder)
    pomo_menu.addAction(stretch_act)

    # --- Scale Submenu ---
    scale_menu = menu.addMenu("📐 缩放大小")
    scale_group = QActionGroup(scale_menu)
    scale_group.setExclusive(True)
    for label, factor in SCALE_PRESETS:
        act = QAction(label, scale_menu, checkable=True)
        act.setChecked(abs(window.settings.scale - factor) < 0.03)
        act.triggered.connect(lambda checked=False, f=factor: window.set_scale(f))
        scale_group.addAction(act)
        scale_menu.addAction(act)

    # --- Character Packs Submenu ---
    char_menu = menu.addMenu("🎀 角色包")
    char_group = QActionGroup(char_menu)
    char_group.setExclusive(True)
    for pack_id, pack in window.packs.items():
        act = QAction(pack.name, char_menu, checkable=True)
        act.setChecked(pack_id == window.pack.id)
        act.triggered.connect(lambda checked=False, pid=pack_id: window.switch_character(pid))
        char_group.addAction(act)
        char_menu.addAction(act)
    char_menu.addSeparator()
    rescan_act = QAction("🔄 重新扫描角色包", char_menu)
    rescan_act.triggered.connect(window.reload_character_packs)
    char_menu.addAction(rescan_act)
    open_dir_act = QAction("📂 打开自定义角色目录", char_menu)
    open_dir_act.triggered.connect(window.open_user_characters_dir)
    char_menu.addAction(open_dir_act)

    menu.addSeparator()

    # --- Quick Toggles ---
    auto_act = QAction("✨ 自主行动", menu, checkable=True)
    auto_act.setChecked(window.settings.auto_behavior)
    auto_act.triggered.connect(window.toggle_auto_behavior)
    menu.addAction(auto_act)

    gravity_act = QAction("🧲 重力落回任务栏", menu, checkable=True)
    gravity_act.setChecked(window.settings.gravity_enabled)
    gravity_act.triggered.connect(window.toggle_gravity)
    menu.addAction(gravity_act)

    top_act = QAction("📌 始终置顶", menu, checkable=True)
    top_act.setChecked(window.settings.always_on_top)
    top_act.triggered.connect(window.toggle_always_on_top)
    menu.addAction(top_act)

    bubble_act = QAction("💬 显示台词气泡", menu, checkable=True)
    bubble_act.setChecked(window.settings.show_bubbles)
    bubble_act.triggered.connect(window.toggle_bubbles)
    menu.addAction(bubble_act)

    menu.addSeparator()

    snap_act = QAction("⬇ 回到任务栏", menu)
    snap_act.triggered.connect(window.snap_to_taskbar)
    menu.addAction(snap_act)

    prefs_act = QAction("⚙ 偏好设置...", menu)
    prefs_act.triggered.connect(window.open_settings_dialog)
    menu.addAction(prefs_act)

    vis_label = "🙈 隐藏桌宠" if window.isVisible() else "👀 显示桌宠"
    vis_act = QAction(vis_label, menu)
    vis_act.triggered.connect(window.toggle_visibility)
    menu.addAction(vis_act)

    menu.addSeparator()

    quit_act = QAction("🚪 退出桌宠", menu)
    quit_act.triggered.connect(window.quit_application)
    menu.addAction(quit_act)

    return menu


class PetTrayManager:
    """Manages the Windows/desktop system tray icon and notifications."""

    def __init__(self, window: "DesktopPetWindow") -> None:
        self.window = window
        self.tray = QSystemTrayIcon(window)
        self._menu: QMenu | None = None
        self.refresh_icon()
        self.refresh_tooltip()

        self.tray.activated.connect(self._on_activated)
        # Rebuild menu right before showing so checkmarks & Pomodoro countdown stay live
        placeholder = QMenu()
        placeholder.aboutToShow.connect(self._rebuild_tray_menu)
        self.tray.setContextMenu(placeholder)
        self._menu = placeholder
        self.tray.show()

    def refresh_icon(self) -> None:
        pixmap = self.window.sprite_cache.get_icon_pixmap(64)
        self.tray.setIcon(QIcon(pixmap))

    def refresh_tooltip(self, status_text: str | None = None) -> None:
        tip = f"Konata Desktop Pet — {self.window.pack.name}"
        if status_text and status_text != "未开启":
            tip += f"\n🍅 番茄钟：{status_text}"
        self.tray.setToolTip(tip)

    def notify(self, title: str, message: str) -> None:
        if QSystemTrayIcon.supportsMessages():
            self.tray.showMessage(title, message, self.tray.icon(), 5000)

    def _rebuild_tray_menu(self) -> None:
        if self._menu is None:
            return
        self._menu.clear()
        fresh = build_pet_menu(self.window, self._menu)
        for action in fresh.actions():
            self._menu.addAction(action)
        # Keep fresh menu alive as child of self._menu so submenu objects stay valid
        fresh.setParent(self._menu)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.window.toggle_visibility()
