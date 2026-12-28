"""Context menu builder and system tray manager for Konata Desktop Pet."""

from __future__ import annotations

from typing import TYPE_CHECKING

from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from .agy_integration import is_agy_hook_installed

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
    """Build a fresh context/tray menu reflecting current pet and Antigravity task state."""
    menu = QMenu(parent)

    # Header (disabled info item)
    header_text = f"✨ {window.pack.name}"
    if window.fsm.active_tasks > 0:
        header_text += f"  |  ⚡ {window.fsm.active_tasks} 任务"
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

    special_names = {"pet", "thumbs_up"}
    normal_specs = [s for s in window.pack.selectable_actions() if s.edge_mode == "none" and s.name not in special_names]
    special_specs = [s for s in window.pack.selectable_actions() if s.edge_mode != "none" or s.name in special_names]

    for spec in normal_specs:
        act = QAction(spec.label, actions_menu, checkable=True)
        act.setChecked(window.fsm.current_action == spec.name)
        act.triggered.connect(lambda checked=False, name=spec.name: window.trigger_manual_action(name))
        action_group.addAction(act)
        actions_menu.addAction(act)

    if special_specs:
        actions_menu.addSeparator()
        for spec in special_specs:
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

    # --- Antigravity & Parallel Tasks Submenu ---
    task_specs = window.pack.task_actions()
    if task_specs:
        task_menu = menu.addMenu("⚡ Antigravity / 并行任务")
        cur_tasks = window.fsm.active_tasks
        agy_installed = is_agy_hook_installed()
        agy_snap = window.task_bridge.latest_agy_snapshot

        hook_badge = "🟢 Antigravity Hooks 已接入" if agy_installed else "⚪ 未接入 Antigravity Hooks"
        hook_status = QAction(hook_badge, task_menu)
        hook_status.setEnabled(False)
        task_menu.addAction(hook_status)

        if agy_snap.active_sessions:
            for line in agy_snap.tooltip_lines()[1:]:
                sess_act = QAction(line.strip(), task_menu)
                sess_act.setEnabled(False)
                task_menu.addAction(sess_act)

        hook_btn_label = "🧹 卸载 Antigravity Hooks" if agy_installed else "🔌 一键接入 Antigravity (安装 Hooks)"
        hook_btn = QAction(hook_btn_label, task_menu)
        hook_btn.triggered.connect(window.install_or_uninstall_agy_hook)
        task_menu.addAction(hook_btn)

        agy_sync_act = QAction("🔄 自动同步 Antigravity 任务", task_menu, checkable=True)
        agy_sync_act.setChecked(window.settings.agy_sync_enabled)
        agy_sync_act.triggered.connect(window.toggle_agy_sync)
        task_menu.addAction(agy_sync_act)

        hud_act = QAction("📊 显示任务进度浮标 (HUD)", task_menu, checkable=True)
        hud_act.setChecked(window.settings.show_task_hud)
        hud_act.triggered.connect(window.toggle_task_hud)
        task_menu.addAction(hud_act)

        task_menu.addSeparator()

        task_group = QActionGroup(task_menu)
        task_group.setExclusive(True)

        idle_task_act = QAction("0 · 空闲（恢复日常行为）", task_menu, checkable=True)
        idle_task_act.setChecked(cur_tasks == 0)
        idle_task_act.triggered.connect(lambda checked=False: window.set_active_tasks(0))
        task_group.addAction(idle_task_act)
        task_menu.addAction(idle_task_act)

        for idx, spec in enumerate(task_specs):
            is_last = idx == len(task_specs) - 1
            level = spec.task_level
            checked = (cur_tasks >= level) if is_last else (cur_tasks == level)
            prefix = f"{level}+" if is_last else str(level)
            act = QAction(f"{prefix} · {spec.label}", task_menu, checkable=True)
            act.setChecked(checked)
            act.triggered.connect(lambda checked=False, lv=level: window.set_active_tasks(lv))
            task_group.addAction(act)
            task_menu.addAction(act)

        task_menu.addSeparator()
        inc_act = QAction("➕ 增加 1 个任务", task_menu)
        inc_act.triggered.connect(lambda checked=False: window.set_active_tasks(window.fsm.active_tasks + 1))
        task_menu.addAction(inc_act)

        dec_act = QAction("➖ 减少 1 个任务", task_menu)
        dec_act.setEnabled(cur_tasks > 0)
        dec_act.triggered.connect(lambda checked=False: window.set_active_tasks(max(0, window.fsm.active_tasks - 1)))
        task_menu.addAction(dec_act)

        endpoint = window.task_bridge.endpoint_url
        if endpoint:
            task_menu.addSeparator()
            api_info = QAction(f"🌐 本地接口：{endpoint}", task_menu)
            api_info.setEnabled(False)
            task_menu.addAction(api_info)

    # --- Antigravity Quota / Usage Submenu ---
    usage_menu = menu.addMenu("📊 AGY 额度用量")
    usage_snap = window.usage_poller.latest_snapshot
    if usage_snap.is_valid or usage_snap.error:
        for line in usage_snap.menu_lines():
            u_act = QAction(line, usage_menu)
            u_act.setEnabled(False)
            usage_menu.addAction(u_act)
    else:
        empty_act = QAction("⏳ 尚未获取用量（点击下方刷新）", usage_menu)
        empty_act.setEnabled(False)
        usage_menu.addAction(empty_act)

    usage_menu.addSeparator()
    open_usage_act = QAction("📈 打开详细用量面板...", usage_menu)
    open_usage_act.triggered.connect(window.open_usage_dialog)
    usage_menu.addAction(open_usage_act)

    refresh_label = "⏳ 正在查询用量..." if window.usage_poller.is_fetching else "🔄 立即刷新用量"
    refresh_act = QAction(refresh_label, usage_menu)
    refresh_act.setEnabled(not window.usage_poller.is_fetching)
    refresh_act.triggered.connect(window.refresh_agy_usage)
    usage_menu.addAction(refresh_act)

    auto_usage_act = QAction(
        f"🕒 自动定时刷新（每 {window.settings.agy_usage_interval_min} 分钟）",
        usage_menu,
        checkable=True,
    )
    auto_usage_act.setChecked(window.settings.agy_usage_enabled)
    auto_usage_act.triggered.connect(window.toggle_agy_usage_auto)
    usage_menu.addAction(auto_usage_act)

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
        placeholder = QMenu()
        placeholder.aboutToShow.connect(self._rebuild_tray_menu)
        self.tray.setContextMenu(placeholder)
        self._menu = placeholder
        self.tray.show()

    def refresh_icon(self) -> None:
        pixmap = self.window.sprite_cache.get_icon_pixmap(64)
        self.tray.setIcon(QIcon(pixmap))

    def refresh_tooltip(self, status_text: str | None = None) -> None:
        lines = [f"Konata Desktop Pet — {self.window.pack.name}"]
        agy_snap = self.window.task_bridge.latest_agy_snapshot
        if agy_snap.active_count > 0:
            lines.extend(agy_snap.tooltip_lines())
        elif self.window.fsm.active_tasks > 0:
            lines.append(f"⚡ 并行任务：{self.window.fsm.active_tasks} 个")
        usage_snap = self.window.usage_poller.latest_snapshot
        if usage_snap.is_valid:
            lines.append(f"📊 额度：{usage_snap.compact_summary()}")
        if status_text and status_text != "未开启":
            lines.append(f"🍅 番茄钟：{status_text}")
        self.tray.setToolTip("\n".join(lines))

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
        fresh.setParent(self._menu)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.window.toggle_visibility()
