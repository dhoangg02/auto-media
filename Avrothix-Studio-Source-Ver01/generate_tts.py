#!/usr/bin/env python3
"""Generate Vietnamese Edge TTS audio for a slide project."""

import argparse
import asyncio
import json
import subprocess
import sys
from pathlib import Path

try:
    import edge_tts
except ModuleNotFoundError:
    edge_tts = None


DEFAULT_VOICE = "vi-VN-HoaiMyNeural"
DEFAULT_RATE = "+0%"


async def get_duration(audio_file: Path) -> float:
    proc = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "quiet",
        "-show_entries",
        "format=duration",
        "-of",
        "csv=p=0",
        str(audio_file),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(stderr.decode("utf-8", "ignore"))
    return float(stdout.decode().strip())


async def generate_line_audio(text: str, audio_file: Path, subtitle_file: Path, voice: str, rate: str) -> None:
    communicate = edge_tts.Communicate(text, voice, rate=rate)
    submaker = edge_tts.SubMaker()

    with audio_file.open("wb") as f:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                f.write(chunk["data"])
            elif chunk["type"] == "WordBoundary":
                submaker.feed(chunk)

    subtitle_file.write_text(submaker.get_srt(), encoding="utf-8")


async def generate_full_audio(text: str, audio_file: Path, subtitle_file: Path, voice: str, rate: str) -> float:
    await generate_line_audio_with_retry(text, audio_file, subtitle_file, voice, rate)
    return await get_duration(audio_file)


def concat_line_audio(output_dir: Path, num_lines: int, has_demo: bool = False) -> Path:
    list_file = output_dir / "concat_list.txt"
    lines = []
    for i in range(num_lines):
        lines.append(f"file 'line_{i}.mp3'\n")
        if i == 0 and has_demo:
            lines.append("file 'silence.mp3'\n")
            
    list_file.write_text("".join(lines), encoding="utf-8")

    concat_file = output_dir / "voiceover_concat.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(list_file),
            "-c",
            "copy",
            str(concat_file),
        ],
        check=True,
    )
    return concat_file


MAX_RETRIES = 4
BASE_DELAY = 5.0
COOLDOWN = 5.0


async def generate_line_audio_with_retry(
    text: str, audio_file: Path, subtitle_file: Path, voice: str, rate: str
) -> None:
    """Wrap generate_line_audio with retry + exponential backoff for rate limits."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            await generate_line_audio(text, audio_file, subtitle_file, voice, rate)
            return
        except Exception as exc:
            if attempt == MAX_RETRIES:
                raise
            wait = BASE_DELAY * (2 ** (attempt - 1))
            print(f"  ⚠ Attempt {attempt} failed ({exc.__class__.__name__}), retrying in {wait:.0f}s...")
            await asyncio.sleep(wait)


async def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Edge TTS voiceover for script-90s.txt.")
    parser.add_argument("slide_dir", nargs="?", default="template/kimi-k2-6")
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    parser.add_argument("--rate", default=DEFAULT_RATE)
    parser.add_argument("--output-dir")
    parser.add_argument("--force", action="store_true", help="Re-generate even if audio files exist")
    args = parser.parse_args()

    if edge_tts is None:
        raise RuntimeError(
            "Thiếu Python package edge-tts. Hãy cài dependencies bằng: "
            "python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt"
        )

    repo_root = Path(__file__).resolve().parent
    slide_dir = (repo_root / args.slide_dir).resolve()
    script_path = slide_dir / "script-90s.txt"
    output_dir = Path(args.output_dir).resolve() if args.output_dir else slide_dir / "output"

    if not script_path.exists():
        raise FileNotFoundError(f"Missing script file: {script_path}")

    lines = [line.strip() for line in script_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"No script lines found in {script_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    line_durations = []

    # Check for demo.mp4
    demo_video = slide_dir / "demo.mp4"
    demo_duration = 0.0
    if demo_video.exists():
        demo_duration = await get_duration(demo_video)
        print(f"\n🎥 Detected demo.mp4 (duration: {demo_duration:.2f}s)")
        print("   Generating silence.mp3 for padding...")
        silence_file = output_dir / "silence.mp3"
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono",
             "-t", f"{demo_duration:.3f}", "-q:a", "9", "-acodec", "libmp3lame", str(silence_file)],
            check=True,
            capture_output=True,
        )

    print(f"Voice: {args.voice} ({args.rate})")
    print("=== Generating per-slide TTS ===")
    for i, line in enumerate(lines):
        audio_file = output_dir / f"line_{i}.mp3"
        srt_file = output_dir / f"line_{i}.srt"

        # Resume: skip if audio already exists and is non-empty
        if not args.force and audio_file.exists() and audio_file.stat().st_size > 0:
            original_duration = await get_duration(audio_file)
            print(f"Slide {i + 1} TTS: {original_duration:.2f}s -> {audio_file} (cached)")
        else:
            await generate_line_audio_with_retry(line, audio_file, srt_file, args.voice, args.rate)
            original_duration = await get_duration(audio_file)
            print(f"Slide {i + 1} TTS: {original_duration:.2f}s -> {audio_file}")

        duration = original_duration
        if i == 0 and demo_duration > 0:
            duration += demo_duration
            print(f"  ↳ Slide 1 total duration padded to {duration:.2f}s")
            
        line_durations.append({
            "line": i, 
            "duration": duration, 
            "original_audio_duration": original_duration,
            "text": line
        })

        # Cooldown between requests to avoid rate limiting
        if i < len(lines) - 1:
            await asyncio.sleep(COOLDOWN)

    timing_file = output_dir / "timing.json"
    timing_file.write_text(json.dumps(line_durations, ensure_ascii=False, indent=2), encoding="utf-8")

    # print("\n=== Generating full reference voiceover ===")
    # full_audio = output_dir / "full_voiceover.mp3"
    # full_srt = output_dir / "full_voiceover.srt"
    # if not args.force and full_audio.exists() and full_audio.stat().st_size > 0:
    #     full_duration = await get_duration(full_audio)
    #     print(f"Full reference: {full_duration:.2f}s -> {full_audio} (cached)")
    # else:
    #     full_text = "\n".join(lines)
    #     await asyncio.sleep(COOLDOWN)
    #     full_duration = await generate_full_audio(
    #         full_text,
    #         full_audio,
    #         full_srt,
    #         args.voice,
    #         args.rate,
    #     )
    #     print(f"Full reference: {full_duration:.2f}s -> {full_audio}")

    print("\n=== Concatenating per-slide audio ===")
    concat_file = concat_line_audio(output_dir, len(lines), has_demo=(demo_duration > 0))
    concat_duration = await get_duration(concat_file)
    print(f"Concatenated voiceover: {concat_duration:.2f}s -> {concat_file}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as exc:
        print(f"\nEdge TTS failed: {exc}", file=sys.stderr)
        sys.exit(1)
