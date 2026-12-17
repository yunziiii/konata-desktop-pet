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


class BehaviorStateMachine:
    """Drives autonomous desktop pet behaviors, locking, and user interactions."""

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
        self.remaining_sec: float = self._sample_duration(self.current_action)

    def set_pack(self, pack: CharacterPack) -> StateTransition:
        """Switch to a new character pack cleanly."""
        self.pack = pack
        self.locked_action = None
        self.is_dragging = False
        self.is_falling = False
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
    ) -> StateTransition:
        if action_name not in self.pack.actions:
            action_name = "idle" if "idle" in self.pack.actions else next(iter(self.pack.actions))

        self.current_action = action_name
        if facing_right is not None:
            self.facing_right = facing_right
        elif self.pack.actions[action_name].movable:
            self.facing_right = self.rng.choice([True, False])

        self.remaining_sec = duration if duration is not None else self._sample_duration(action_name)
        return StateTransition(
            action=self.current_action,
            facing_right=self.facing_right,
            dialogue=dialogue,
        )

    def choose_next_autonomous_action(self) -> StateTransition:
        """Weighted random transition to the next autonomous action."""
        candidates = self.pack.autonomous_actions()
        if not candidates:
            return self._enter_action(self.current_action)

        # Slightly reduce the weight of repeating the exact same action back-to-back
        weights = [
            spec.weight * (0.25 if spec.name == self.current_action and len(candidates) > 1 else 1.0)
            for spec in candidates
        ]
        chosen = self.rng.choices(candidates, weights=weights, k=1)[0]

        dialogue = None
        if self.rng.random() < 0.35:
            dialogue = self.pack.pick_dialogue(chosen.name, self.rng)

        return self._enter_action(chosen.name, dialogue=dialogue)

    def tick(self, dt: float) -> StateTransition | None:
        """Advance autonomous timer; returns StateTransition if action changes."""
        if self.is_dragging or self.is_falling:
            return None
        if not self.auto_behavior or self.locked_action is not None:
            return None

        self.remaining_sec -= dt
        if self.remaining_sec <= 0.0:
            return self.choose_next_autonomous_action()
        return None

    def set_manual_action(self, action_name: str, *, lock: bool = False) -> StateTransition:
        """Explicitly switch to a user-selected action."""
        self.is_dragging = False
        self.is_falling = False
        self.locked_action = action_name if lock else None
        dialogue = self.pack.pick_dialogue(action_name, self.rng)
        # Manual actions linger a bit longer than random ticks
        spec = self.pack.actions.get(action_name)
        duration = max(12.0, spec.max_duration) if spec else 15.0
        return self._enter_action(action_name, duration=duration, dialogue=dialogue)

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
        drag_action = "drag" if "drag" in self.pack.actions else self.current_action
        dialogue = self.pack.pick_dialogue("drag", self.rng)
        return self._enter_action(drag_action, duration=999.0, dialogue=dialogue, facing_right=True)

    def end_drag(self, will_fall: bool) -> StateTransition:
        """Transition out of drag state on mouse release."""
        self.is_dragging = False
        if will_fall:
            self.is_falling = True
            # Keep drag swaying animation while falling through air
            fall_action = "drag" if "drag" in self.pack.actions else self.current_action
            return self._enter_action(fall_action, duration=999.0, facing_right=True)
        return self.on_landed(fall_distance=0.0)

    def on_landed(self, fall_distance: float) -> StateTransition:
        """Recover into idle (or locked action) after touching the taskbar."""
        self.is_falling = False
        target = self.locked_action or ("idle" if "idle" in self.pack.actions else next(iter(self.pack.actions)))
        dialogue = None
        if fall_distance >= 180.0:
            dialogue = self.pack.pick_event_dialogue("land_high", self.rng)
        return self._enter_action(target, dialogue=dialogue)

    def on_poke(self) -> StateTransition:
        """Respond to a single left-click poke."""
        if self.current_action == "sleep":
            dialogue = self.pack.pick_event_dialogue("poke_sleep", self.rng) or self.pack.pick_dialogue("idle", self.rng)
            if self.locked_action == "sleep":
                self.locked_action = None
            return self._enter_action("idle", dialogue=dialogue)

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

    def on_double_click(self) -> StateTransition:
        """Cycle through fun signature actions on double-click."""
        cycle = [a for a in ("eat", "gaming", "walk", "idle") if a in self.pack.actions]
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
