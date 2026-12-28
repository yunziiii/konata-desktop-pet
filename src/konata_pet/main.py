"""Application bootstrap and CLI entry point for Konata Desktop Pet."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .agy_integration import (
    default_agy_hooks_path,
    install_agy_hook,
    is_agy_hook_installed,
    read_agy_snapshot,
    uninstall_agy_hook,
)
from .agy_usage import fetch_agy_usage_blocking
from .character_pack import builtin_characters_dir, discover_character_packs
from .config import PetSettings, user_characters_dir


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="konata-pet",
        description="Konata Desktop Pet — an extensible PySide6 desktop pet with Antigravity task sync.",
    )
    parser.add_argument(
        "--character",
        type=str,
        default=None,
        help="Character pack ID to load on startup (e.g. konata_winter).",
    )
    parser.add_argument(
        "--scale",
        type=float,
        default=None,
        help="Initial scale multiplier (0.5 - 2.0).",
    )
    parser.add_argument(
        "--characters-dir",
        type=Path,
        default=None,
        help="Optional extra directory to scan for custom character packs.",
    )
    parser.add_argument(
        "--list-characters",
        action="store_true",
        help="List discovered character packs and exit.",
    )
    parser.add_argument(
        "--install-agy-hook",
        action="store_true",
        help="Install konata-pet lifecycle hooks into ~/.gemini/config/hooks.json (preserves existing hooks).",
    )
    parser.add_argument(
        "--uninstall-agy-hook",
        action="store_true",
        help="Remove konata-pet lifecycle hooks from ~/.gemini/config/hooks.json.",
    )
    parser.add_argument(
        "--agy-status",
        action="store_true",
        help="Show Antigravity hook installation status and currently active sessions.",
    )
    parser.add_argument(
        "--agy-usage",
        action="store_true",
        help="Query and print current Antigravity account quota usage via `agy usage --json`.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.install_agy_hook:
        hooks_path, backup = install_agy_hook()
        print(f"Installed 'konata-pet' hooks into: {hooks_path}")
        if backup:
            print(f"Previous hooks.json backed up to: {backup}")
        return 0

    if args.uninstall_agy_hook:
        removed = uninstall_agy_hook()
        if removed:
            print(f"Removed 'konata-pet' hooks from: {default_agy_hooks_path()}")
        else:
            print("No 'konata-pet' hooks found in hooks.json.")
        return 0

    if args.agy_status:
        installed = is_agy_hook_installed()
        snap = read_agy_snapshot()
        print(f"Antigravity hooks.json: {default_agy_hooks_path()}")
        print(f"Hook installed: {'yes' if installed else 'no'}")
        print(f"Active sessions: {snap.active_count}")
        for line in snap.tooltip_lines():
            print(line)
        return 0

    if args.agy_usage:
        snap = fetch_agy_usage_blocking()
        for line in snap.menu_lines():
            print(line)
        return 0 if snap.is_valid else 1

    search_dirs = [builtin_characters_dir(), user_characters_dir()]
    if args.characters_dir is not None:
        search_dirs.append(args.characters_dir)

    packs = discover_character_packs(search_dirs)
    if not packs:
        print(
            "Error: No valid character packs found. Expected character.json under assets/characters/<pack_id>/.",
            file=sys.stderr,
        )
        return 1

    if args.list_characters:
        for pack_id, pack in packs.items():
            actions = ", ".join(pack.actions.keys())
            print(f"- {pack_id}: {pack.name} [{actions}] ({pack.root_dir})")
        return 0

    from PySide6.QtWidgets import QApplication

    from .pet_window import DesktopPetWindow

    settings = PetSettings.load()
    if args.character and args.character in packs:
        settings.character_id = args.character
    if args.scale is not None:
        settings.scale = args.scale
        settings.clamp()

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("Konata Desktop Pet")

    window = DesktopPetWindow(settings=settings, packs=packs)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
