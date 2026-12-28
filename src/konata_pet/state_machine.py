"""Autonomous behavior state machine for the desktop pet."""

from __future__ import annotations

import random
from dataclasses import dataclass

from .character_pack import ActionSpec, CharacterPack


@dataclass
class StateTransition:
    """Describes a state change and any optional UI reaction."""

    action: str
    facing_right: bool
    dialogue: str | None = None
    snap_edge: str | None = None  # "left", "right", or None


class BehaviorStateMachine:
    """Drives autonomous behaviors, head-pat reactions, screen-edge climbing/peeking, and task modes."""

    def __init__(
        self,
        pack: CharacterPack,
        auto_behavior: bool = True,
        rng: random.Random | None = None,
    ) -> None:
        self.pack = pack
        self.auto_behavior = auto_behavior
        self.rng = rng or random.Random()

        self.current_action: str = "idle" if "idle" in pack.actions else next(iter(pack.actions))
        self.facing_right: bool = pack.default_facing != "left"
        self.locked_action: str | None = None
        self.is_dragging: bool = False
        self.is_falling: bool = False
        self.climb_up: bool = True
        self.active_tasks: int = 0
        self.active_task_label: str = ""
        self._temporary_reaction: bool = False
        self.remaining_sec: float = self._sample_duration(self.current_action)

    def set_pack(self, pack: CharacterPack) -> StateTransition:
        """Switch to a new character pack cleanly."""
        self.pack = pack
        self.locked_action = None
        self.is_dragging = False
        self.is_falling = False
        self._temporary_reaction = False
        if self.active_tasks > 0:
            task_act = pack.action_for_task_count(self.active_tasks)
            if task_act:
                return self._enter_action(task_act, dialogue=pack.pick_dialogue(task_act, self.rng))
        action = "idle" if "idle" in pack.actions else next(iter(pack.actions))
        return self._enter_action(action, dialogue=pack.pick_event_dialogue("greet", self.rng))

    @property
    def current_spec(self) -> ActionSpec:
        return self.pack.actions[self.current_action]

    @property
    def is_walking(self) -> bool:
        return (
            not self.is_dragging
            and not self.is_falling
            and self.current_spec.movable
        )

    @property
    def is_climbing(self) -> bool:
        return (
            not self.is_dragging
            and not self.is_falling
            and self.current_spec.edge_mode == "climb"
        )

    @property
    def is_edge_peeking(self) -> bool:
        return (
            not self.is_dragging
            and not self.is_falling
            and self.current_spec.edge_mode == "peek"
        )

    @property
    def is_in_task_mode(self) -> bool:
        return self.active_tasks > 0 and self.pack.action_for_task_count(self.active_tasks) is not None

    def _sample_duration(self, action_name: str) -> float:
        spec = self.pack.actions[action_name]
        lo = max(1.0, spec.min_duration)
        hi = max(lo, spec.max_duration)
        return self.rng.uniform(lo, hi)

    def _enter_action(
        self,
        action_name: str,
        *,
        duration: float | None = None,
        dialogue: str | None = None,
        facing_right: bool | None = None,
        snap_edge: str | None = None,
        temporary_reaction: bool = False,
    ) -> StateTransition:
        if action_name not in self.pack.actions:
            action_name = "idle" if "idle" in self.pack.actions else next(iter(self.pack.actions))

        spec = self.pack.actions[action_name]
        self.current_action = action_name
        self._temporary_reaction = temporary_reaction

        if facing_right is not None:
            self.facing_right = facing_right
        elif spec.movable:
            self.facing_right = self.rng.choice([True, False])

        if spec.edge_mode == "climb":
            self.climb_up = True
            if snap_edge is None:
                snap_edge = "right" if self.facing_right else "left"
        elif spec.edge_mode == "peek":
            if snap_edge is None:
                snap_edge = "right" if self.facing_right else "left"

        self.remaining_sec = duration if duration is not None else self._sample_duration(action_name)
        return StateTransition(
            action=self.current_action,
            facing_right=self.facing_right,
            dialogue=dialogue,
            snap_edge=snap_edge,
        )

    def set_active_tasks(self, count: int, label: str = "") -> StateTransition | None:
        """Update active parallel task count (0 = idle/autonomous, 1/2/3+ = task_1/2/3)."""
        new_count = max(0, int(count))
        prev_count = self.active_tasks
        self.active_tasks = new_count
        self.active_task_label = label.strip()

        if self.is_dragging or self.is_falling:
            return None

        if new_count > 0:
            task_action = self.pack.action_for_task_count(new_count)
            if not task_action:
                return None
            if task_action != self.current_action or prev_count != new_count:
                dialogue = self.pack.pick_dialogue(task_action, self.rng)
                if self.active_task_label:
                    dialogue = f"⚡ [{new_count} 个任务] {self.active_task_label}"
                return self._enter_action(task_action, duration=9999.0, dialogue=dialogue)
            return None

        # Returning from active tasks back to 0
        if prev_count > 0:
            target = self.locked_action or ("idle" if "idle" in self.pack.actions else next(iter(self.pack.actions)))
            dialogue = self.pack.pick_event_dialogue("tasks_all_done", self.rng)
            return self._enter_action(target, dialogue=dialogue)
        return None

    def choose_next_autonomous_action(self, *, near_edge: str | None = None) -> StateTransition:
        """Weighted random transition to the next autonomous action."""
        candidates = self.pack.autonomous_actions()
        if not candidates:
            return self._enter_action(self.current_action)

        # Edge-specific actions (climb / edge_peek) are only picked autonomously when near a screen edge
        if near_edge is None:
            non_edge = [spec for spec in candidates if spec.edge_mode == "none"]
            if non_edge:
                candidates = non_edge

        weights = [
            spec.weight * (0.25 if spec.name == self.current_action and len(candidates) > 1 else 1.0)
            for spec in candidates
        ]
        chosen = self.rng.choices(candidates, weights=weights, k=1)[0]

        dialogue = None
        if self.rng.random() < 0.35:
            dialogue = self.pack.pick_dialogue(chosen.name, self.rng)

        facing = None
        snap = None
        if chosen.edge_mode in ("climb", "peek") and near_edge in ("left", "right"):
            facing = (near_edge == "right")
            snap = near_edge

        return self._enter_action(chosen.name, dialogue=dialogue, facing_right=facing, snap_edge=snap)

    def tick(self, dt: float, *, near_edge: str | None = None) -> StateTransition | None:
        """Advance behavior timer; returns StateTransition if action changes."""
        if self.is_dragging or self.is_falling:
            return None

        # Temporary reactions (like head-pat 'pet') always expire back to resting/task state
        if self._temporary_reaction:
            self.remaining_sec -= dt
            if self.remaining_sec <= 0.0:
                self._temporary_reaction = False
                if self.is_in_task_mode:
                    task_action = self.pack.action_for_task_count(self.active_tasks)
                    if task_action:
                        return self._enter_action(task_action, duration=9999.0)
                target = self.locked_action or ("idle" if "idle" in self.pack.actions else next(iter(self.pack.actions)))
                return self._enter_action(target)
            return None

        # Keep task workload animation active while tasks are running
        if self.is_in_task_mode:
            return None

        if not self.auto_behavior or self.locked_action is not None:
            return None

        self.remaining_sec -= dt
        if self.remaining_sec <= 0.0:
            # After climbing, return cleanly to idle (window handles drop/grounding)
            if self.is_climbing:
                return self._enter_action("idle")
            return self.choose_next_autonomous_action(near_edge=near_edge)
        return None

    def on_reach_screen_edge(self, *, at_right_edge: bool) -> StateTransition | None:
        """Called when walking hits the left or right edge of the screen."""
        edge = "right" if at_right_edge else "left"
        if self.auto_behavior and self.locked_action is None and not self.is_in_task_mode:
            roll = self.rng.random()
            if roll < 0.28 and "edge_peek" in self.pack.actions:
                return self.begin_edge_peek(on_right_edge=at_right_edge)
            if roll < 0.50 and "climb" in self.pack.actions:
                return self.begin_climb(on_right_edge=at_right_edge)

        # Otherwise simply turn around and continue walking
        self.reverse_direction()
        return None

    def begin_climb(self, *, on_right_edge: bool, grabbed: bool = False) -> StateTransition:
        """Enter screen-edge climbing mode on the specified side."""
        self.is_dragging = False
        self.is_falling = False
        edge = "right" if on_right_edge else "left"
        dialogue = (
            self.pack.pick_event_dialogue("climb_grab", self.rng)
            if grabbed
            else self.pack.pick_dialogue("climb", self.rng)
        )
        return self._enter_action(
            "climb",
            facing_right=on_right_edge,
            snap_edge=edge,
            dialogue=dialogue,
        )

    def begin_edge_peek(self, *, on_right_edge: bool) -> StateTransition:
        """Snap to screen edge and play peeking/secretly-gaming animation."""
        self.is_dragging = False
        self.is_falling = False
        edge = "right" if on_right_edge else "left"
        dialogue = self.pack.pick_dialogue("edge_peek", self.rng)
        return self._enter_action(
            "edge_peek",
            facing_right=on_right_edge,
            snap_edge=edge,
            dialogue=dialogue,
        )

    def set_manual_action(
        self,
        action_name: str,
        *,
        lock: bool = False,
        prefer_right_edge: bool = True,
    ) -> StateTransition:
        """Explicitly switch to a user-selected action."""
        self.is_dragging = False
        self.is_falling = False
        self.locked_action = action_name if lock else None
        spec = self.pack.actions.get(action_name)

        # Manual non-task action clears active task override if user deliberately picks another action
        if spec and spec.task_level > 0:
            self.active_tasks = spec.task_level
        elif action_name != "pet":
            self.active_tasks = 0

        if spec and spec.edge_mode == "climb":
            return self.begin_climb(on_right_edge=prefer_right_edge)
        if spec and spec.edge_mode == "peek":
            return self.begin_edge_peek(on_right_edge=prefer_right_edge)

        dialogue = self.pack.pick_dialogue(action_name, self.rng)
        duration = max(12.0, spec.max_duration) if spec else 15.0
        is_temp = action_name == "pet" and not lock
        if is_temp and spec:
            duration = self._sample_duration("pet")
        return self._enter_action(action_name, duration=duration, dialogue=dialogue, temporary_reaction=is_temp)

    def toggle_lock_current(self) -> bool:
        """Toggle locking on the current action. Returns new locked state."""
        if self.locked_action is not None:
            self.locked_action = None
            return False
        self.locked_action = self.current_action
        return True

    def begin_drag(self) -> StateTransition:
        """Transition into drag state when picked up by the mouse."""
        self.is_dragging = True
        self.is_falling = False
        self._temporary_reaction = False
        drag_action = "drag" if "drag" in self.pack.actions else self.current_action
        dialogue = self.pack.pick_dialogue("drag", self.rng)
        return self._enter_action(drag_action, duration=999.0, dialogue=dialogue, facing_right=True)

    def end_drag(self, will_fall: bool) -> StateTransition:
        """Transition out of drag state on mouse release."""
        self.is_dragging = False
        if will_fall:
            self.is_falling = True
            fall_action = "drag" if "drag" in self.pack.actions else self.current_action
            return self._enter_action(fall_action, duration=999.0, facing_right=True)
        return self.on_landed(fall_distance=0.0)

    def on_landed(self, fall_distance: float) -> StateTransition:
        """Recover into active task, locked action, or idle after touching the taskbar."""
        self.is_falling = False
        if self.is_in_task_mode:
            task_action = self.pack.action_for_task_count(self.active_tasks)
            if task_action:
                dialogue = self.pack.pick_event_dialogue("land_high", self.rng) if fall_distance >= 180.0 else None
                return self._enter_action(task_action, duration=9999.0, dialogue=dialogue)

        target = self.locked_action or ("idle" if "idle" in self.pack.actions else next(iter(self.pack.actions)))
        dialogue = None
        if fall_distance >= 180.0:
            dialogue = self.pack.pick_event_dialogue("land_high", self.rng)
        return self._enter_action(target, dialogue=dialogue)

    def on_poke(self) -> StateTransition:
        """Respond to a single left-click head-pat / poke."""
        if self.current_action == "sleep":
            dialogue = self.pack.pick_event_dialogue("poke_sleep", self.rng) or self.pack.pick_dialogue("idle", self.rng)
            if self.locked_action == "sleep":
                self.locked_action = None
            return self._enter_action("idle", dialogue=dialogue)

        if self.is_in_task_mode:
            dialogue = (
                self.pack.pick_event_dialogue("poke_task", self.rng)
                or self.pack.pick_dialogue(self.current_action, self.rng)
            )
            return StateTransition(
                action=self.current_action,
                facing_right=self.facing_right,
                dialogue=dialogue,
            )

        # Trigger adorable head-pat reaction animation when available & not busy/locked
        if (
            "pet" in self.pack.actions
            and self.locked_action is None
            and not self.is_climbing
            and self.current_action not in ("gaming", "eat", "read_manga", "homework")
        ):
            dialogue = self.pack.pick_dialogue("pet", self.rng)
            return self._enter_action("pet", dialogue=dialogue, temporary_reaction=True)

        event_key = f"poke_{self.current_action}"
        dialogue = (
            self.pack.pick_event_dialogue(event_key, self.rng)
            or self.pack.pick_dialogue(self.current_action, self.rng)
        )
        return StateTransition(
            action=self.current_action,
            facing_right=self.facing_right,
            dialogue=dialogue,
        )

    def trigger_celebration(self, dialogue: str | None = None, duration: float = 4.0) -> StateTransition:
        """Play a temporary thumbs-up celebration reaction (e.g. task/Pomodoro done)."""
        self.is_dragging = False
        self.is_falling = False
        action = "thumbs_up" if "thumbs_up" in self.pack.actions else (
            "idle" if "idle" in self.pack.actions else next(iter(self.pack.actions))
        )
        line = dialogue or self.pack.pick_dialogue(action, self.rng)
        return self._enter_action(action, duration=duration, dialogue=line, temporary_reaction=(action == "thumbs_up"))

    def on_double_click(self) -> StateTransition:
        """Cycle through fun signature actions on double-click."""
        if self.is_in_task_mode:
            return self.on_poke()
        cycle = [
            a for a in ("eat", "gaming", "read_manga", "homework", "thumbs_up", "walk", "edge_peek", "idle")
            if a in self.pack.actions
        ]
        if not cycle:
            return self.on_poke()
        if self.current_action in cycle:
            next_action = cycle[(cycle.index(self.current_action) + 1) % len(cycle)]
        else:
            next_action = cycle[0]
        return self.set_manual_action(next_action, lock=False)

    def reverse_direction(self) -> None:
        """Flip horizontal facing direction (e.g. upon reaching a screen edge)."""
        self.facing_right = not self.facing_right
