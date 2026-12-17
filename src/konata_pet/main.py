"""Application bootstrap and CLI entry point for Konata Desktop Pet."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .character_pack import builtin_characters_dir, discover_character_packs
from .config import PetSettings, user_characters_dir


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="konata-pet",
        description="Konata Desktop Pet — an extensible PySide6 desktop pet.",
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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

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
