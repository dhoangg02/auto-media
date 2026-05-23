#!/usr/bin/env python3
"""Generate LucyLab cloud TTS audio and render the video."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate LucyLab TTS audio and render the video.")
    parser.add_argument("slide_dir", help="Path to the slide directory")
    parser.add_argument("--speed", type=float, default=1.1, help="Audio speed factor")
    parser.add_argument("--voice-id", required=True, help="LucyLab voice ID")
    parser.add_argument("--force", action="store_true", help="Force regenerate audio")
    args = parser.parse_args()

    slide_dir = Path(args.slide_dir).resolve()
    if not slide_dir.exists():
        print(f"Error: Slide directory {slide_dir} does not exist.")
        sys.exit(1)

    repo_root = Path(__file__).resolve().parent

    try:
        print(f"\n=== 1. Generating LucyLab TTS (Voice: {args.voice_id}, Speed: {args.speed:g}x) ===")
        cmd_tts = [
            sys.executable,
            "-u",
            str(repo_root / "generate_lucylab_tts.py"),
            str(slide_dir),
            "--voice-id",
            args.voice_id,
            "--speed",
            f"{args.speed:g}",
        ]
        if args.force:
            cmd_tts.append("--force")

        subprocess.run(cmd_tts, check=True)

        print("\n=== 2. Running auto_render.py ===")
        cmd_render = [
            sys.executable,
            "-u",
            str(repo_root / "auto_render.py"),
            str(slide_dir),
        ]
        subprocess.run(cmd_render, check=True)

        print(f"\nAll done! Video rendered successfully with LucyLab TTS at {args.speed:g}x.")

    except subprocess.CalledProcessError as exc:
        print(f"\nLỖI: Tiến trình con thất bại với mã thoát {exc.returncode}")
        print(f"Lệnh: {' '.join(exc.cmd)}")
        sys.exit(exc.returncode)
    except Exception as exc:
        print(f"\nLỖI HỆ THỐNG: {exc}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
