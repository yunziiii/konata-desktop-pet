"""Pomodoro timer and sedentary stretch reminder logic + Qt controller."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class PomodoroPhase(str, Enum):
    IDLE = "idle"
    WORK = "work"
    BREAK = "break"


@dataclass
class PomodoroTickEvent:
    """Events emitted on a 1-second tick."""

    work_finished: bool = False
    break_finished: bool = False
    stretch_due: bool = False


class PomodoroTracker:
    """Pure-Python Pomodoro and stretch reminder state tracker."""

    def __init__(
        self,
        work_minutes: int = 25,
        break_minutes: int = 5,
        stretch_enabled: bool = False,
        stretch_minutes: int = 45,
    ) -> None:
        self.work_seconds = max(60, work_minutes * 60)
        self.break_seconds = max(60, break_minutes * 60)
        self.stretch_enabled = stretch_enabled
        self.stretch_seconds = max(60, stretch_minutes * 60)

        self.phase: PomodoroPhase = PomodoroPhase.IDLE
        self.paused: bool = False
        self.remaining_seconds: int = 0
        self.completed_cycles: int = 0
        self._stretch_elapsed: int = 0

    def configure(
        self,
        *,
        work_minutes: int,
        break_minutes: int,
        stretch_enabled: bool,
        stretch_minutes: int,
    ) -> None:
        self.work_seconds = max(60, work_minutes * 60)
        self.break_seconds = max(60, break_minutes * 60)
        self.stretch_enabled = stretch_enabled
        self.stretch_seconds = max(60, stretch_minutes * 60)
        if not stretch_enabled:
            self._stretch_elapsed = 0

    @property
    def is_running(self) -> bool:
        return self.phase != PomodoroPhase.IDLE

    def start_work(self) -> None:
        self.phase = PomodoroPhase.WORK
        self.paused = False
        self.remaining_seconds = self.work_seconds

    def start_break(self) -> None:
        self.phase = PomodoroPhase.BREAK
        self.paused = False
        self.remaining_seconds = self.break_seconds

    def toggle_pause(self) -> bool:
        if self.phase == PomodoroPhase.IDLE:
            return False
        self.paused = not self.paused
        return self.paused

    def stop(self) -> None:
        self.phase = PomodoroPhase.IDLE
        self.paused = False
        self.remaining_seconds = 0

    def format_remaining(self) -> str:
        mins, secs = divmod(max(0, self.remaining_seconds), 60)
        return f"{mins:02d}:{secs:02d}"

    def status_text(self) -> str:
        if self.phase == PomodoroPhase.IDLE:
            return "未开启"
        label = "专注中" if self.phase == PomodoroPhase.WORK else "休息中"
        suffix = " (已暂停)" if self.paused else ""
        return f"{label} {self.format_remaining()}{suffix}"

    def tick_one_second(self) -> PomodoroTickEvent:
        event = PomodoroTickEvent()

        if self.phase != PomodoroPhase.IDLE and not self.paused:
            self.remaining_seconds -= 1
            if self.remaining_seconds <= 0:
                if self.phase == PomodoroPhase.WORK:
                    self.completed_cycles += 1
                    event.work_finished = True
                    self.start_break()
                else:
                    event.break_finished = True
                    self.stop()

        if self.stretch_enabled:
            self._stretch_elapsed += 1
            if self._stretch_elapsed >= self.stretch_seconds:
                self._stretch_elapsed = 0
                event.stretch_due = True

        return event


def create_pomodoro_controller(
    work_minutes: int = 25,
    break_minutes: int = 5,
    stretch_enabled: bool = False,
    stretch_minutes: int = 45,
    parent=None,
):
    """Factory for Qt PomodoroController (imports PySide6 lazily so tests run headless)."""
    from PySide6.QtCore import QObject, QTimer, Signal

    class PomodoroController(QObject):
        work_started = Signal()
        work_finished = Signal()
        break_finished = Signal()
        stretch_due = Signal()
        status_changed = Signal(str)

        def __init__(self, tracker: PomodoroTracker, p=None) -> None:
            super().__init__(p)
            self.tracker = tracker
            self._timer = QTimer(self)
            self._timer.setInterval(1000)
            self._timer.timeout.connect(self._on_tick)
            self._timer.start()

        def configure(
            self,
            *,
            work_minutes: int,
            break_minutes: int,
            stretch_enabled: bool,
            stretch_minutes: int,
        ) -> None:
            self.tracker.configure(
                work_minutes=work_minutes,
                break_minutes=break_minutes,
                stretch_enabled=stretch_enabled,
                stretch_minutes=stretch_minutes,
            )
            self.status_changed.emit(self.tracker.status_text())

        def start(self) -> None:
            self.tracker.start_work()
            self.work_started.emit()
            self.status_changed.emit(self.tracker.status_text())

        def toggle_pause(self) -> None:
            self.tracker.toggle_pause()
            self.status_changed.emit(self.tracker.status_text())

        def stop(self) -> None:
            self.tracker.stop()
            self.status_changed.emit(self.tracker.status_text())

        def _on_tick(self) -> None:
            ev = self.tracker.tick_one_second()
            if self.tracker.is_running or ev.work_finished or ev.break_finished:
                self.status_changed.emit(self.tracker.status_text())
            if ev.work_finished:
                self.work_finished.emit()
            if ev.break_finished:
                self.break_finished.emit()
            if ev.stretch_due:
                self.stretch_due.emit()

    tracker = PomodoroTracker(
        work_minutes=work_minutes,
        break_minutes=break_minutes,
        stretch_enabled=stretch_enabled,
        stretch_minutes=stretch_minutes,
    )
    return PomodoroController(tracker, parent)
