#!/usr/bin/env python3
"""Generate per-slide cloud TTS audio for a slide project.

The provider is configured through environment variables so API keys never need
to appear in command arguments or project files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


DEFAULT_BASE_URL = "https://api.lucylab.io/json-rpc"
MAX_RETRIES = 4
BASE_DELAY = 4.0
COOLDOWN = 1.25
POLL_INTERVAL = 2.0
POLL_TIMEOUT = 420.0


def stable_hash(value: str, size: int = 16) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:size]


def get_duration(media_file: Path) -> float:
    proc = subprocess.run(
        [
            "ffprobe",
            "-v",
            "quiet",
            "-show_entries",
            "format=duration",
            "-of",
            "csv=p=0",
            str(media_file),
        ],
        text=True,
        capture_output=True,
        check=True,
    )
    return float(proc.stdout.strip())


def build_tts_url(base_url: str) -> str:
    clean_base = (base_url or DEFAULT_BASE_URL).strip().rstrip("/")
    if not clean_base:
        raise RuntimeError("LucyLab API endpoint is not configured.")
    return clean_base


def tts_headers(api_key: str) -> dict[str, str]:
    return {
        "Accept": "application/json",
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
        "User-Agent": "ShortVietStudio/0.1",
    }


def lucylab_rpc(api_key: str, base_url: str, method: str, input_payload: dict) -> dict:
    body = {"method": method, "input": input_payload}
    request = urllib.request.Request(
        build_tts_url(base_url),
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers=tts_headers(api_key),
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=90) as response:
        payload = response.read().decode("utf-8", "ignore")
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"LucyLab returned invalid JSON: {payload[-500:]}") from exc

    if data.get("error"):
        raise RuntimeError(f"LucyLab API error: {data['error']}")
    result = data.get("result")
    if not isinstance(result, dict):
        raise RuntimeError(f"LucyLab response missing result: {data}")
    return result


def create_tts_job(text: str, voice_id: str, api_key: str, base_url: str, speed: float) -> str:
    result = lucylab_rpc(
        api_key,
        base_url,
        "ttsLongText",
        {
            "text": text,
            "userVoiceId": voice_id,
            "speed": speed,
        },
    )
    export_id = str(result.get("projectExportId") or "").strip()
    if not export_id:
        raise RuntimeError(f"LucyLab response missing projectExportId: {result}")
    return export_id


def get_export_status(api_key: str, base_url: str, export_id: str) -> dict:
    return lucylab_rpc(api_key, base_url, "getExportStatus", {"projectExportId": export_id})


def wait_for_audio(api_key: str, base_url: str, export_id: str) -> dict:
    deadline = time.monotonic() + float(os.environ.get("LUCYLAB_POLL_TIMEOUT", POLL_TIMEOUT))
    interval = float(os.environ.get("LUCYLAB_POLL_INTERVAL", POLL_INTERVAL))
    last_state = ""

    while True:
        result = get_export_status(api_key, base_url, export_id)
        state = str(result.get("state") or "").strip().lower()
        if state != last_state:
            print(f"  LucyLab export {export_id}: {state or 'unknown'}")
            last_state = state

        if state == "completed":
            url = str(result.get("url") or "").strip()
            if not url:
                raise RuntimeError(f"LucyLab export completed without audio URL: {result}")
            return result
        if state == "failed":
            raise RuntimeError(f"LucyLab export failed: {result}")
        if time.monotonic() >= deadline:
            raise TimeoutError(f"Timed out waiting for LucyLab export {export_id}. Last status: {result}")
        time.sleep(interval)


def download_file(url: str, output_file: Path) -> None:
    request = urllib.request.Request(url, headers={"User-Agent": "ShortVietStudio/0.1"})
    with urllib.request.urlopen(request, timeout=180) as response:
        data = response.read()
    if not data:
        raise RuntimeError(f"LucyLab returned an empty file: {url}")
    output_file.write_bytes(data)


def request_tts(
    text: str,
    audio_file: Path,
    subtitle_file: Path,
    voice_id: str,
    api_key: str,
    base_url: str,
    speed: float,
) -> dict:
    export_id = create_tts_job(text, voice_id, api_key, base_url, speed)
    result = wait_for_audio(api_key, base_url, export_id)
    download_file(str(result["url"]), audio_file)
    srt_url = str(result.get("srtUrl") or "").strip()
    if srt_url:
        download_file(srt_url, subtitle_file)
    result["projectExportId"] = export_id
    return result


def request_tts_with_retry(
    text: str,
    audio_file: Path,
    subtitle_file: Path,
    voice_id: str,
    api_key: str,
    base_url: str,
    speed: float,
) -> dict:
    last_error: Exception | None = None
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            result = request_tts(text, audio_file, subtitle_file, voice_id, api_key, base_url, speed)
            if audio_file.exists() and audio_file.stat().st_size > 0:
                return result
            raise RuntimeError("LucyLab returned an empty audio file.")
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[-900:]
            if exc.code in {401, 403}:
                last_error = RuntimeError("HTTP 401: LucyLab API key khong hop le hoac da bi thu hoi.")
            elif exc.code == 400 and "voice" in detail.lower():
                last_error = RuntimeError(f"HTTP 400: Voice ID khong hop le hoac key khong co quyen dung voice nay. {detail}")
            else:
                last_error = RuntimeError(f"HTTP {exc.code}: {detail}")
            retryable = exc.code in {408, 409, 425, 429, 500, 502, 503, 504}
        except Exception as exc:
            last_error = exc
            retryable = True

        if attempt == MAX_RETRIES or not retryable:
            raise last_error
        wait = BASE_DELAY * (2 ** (attempt - 1))
        print(f"  Attempt {attempt} failed, retrying in {wait:.0f}s...")
        time.sleep(wait)
    raise last_error or RuntimeError("LucyLab TTS failed.")


def prepare_line_audio(raw_file: Path, final_file: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_file),
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(final_file),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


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


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate LucyLab TTS for script-90s.txt.")
    parser.add_argument("slide_dir")
    parser.add_argument("--voice-id", required=True)
    parser.add_argument("--speed", type=float, default=1.1)
    parser.add_argument("--output-dir")
    parser.add_argument("--force", action="store_true", help="Re-generate audio even if cached")
    args = parser.parse_args()

    slide_dir = Path(args.slide_dir).resolve()
    script_path = slide_dir / "script-90s.txt"
    output_dir = Path(args.output_dir).resolve() if args.output_dir else slide_dir / "output"
    raw_dir = output_dir / "lucylab_raw" / stable_hash(f"{args.voice_id}:speed={args.speed:g}")
    api_key = (os.environ.get("LUCYLAB_API_KEY") or "").strip()
    base_url = (os.environ.get("LUCYLAB_BASE_URL") or DEFAULT_BASE_URL).strip()

    if not api_key:
        raise RuntimeError("Missing LUCYLAB_API_KEY.")
    if not 0.5 <= args.speed <= 2.0:
        raise ValueError("LucyLab speed must be between 0.5 and 2.0.")
    if not script_path.exists():
        raise FileNotFoundError(f"Missing script file: {script_path}")

    lines = [line.strip() for line in script_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        raise ValueError(f"No script lines found in {script_path}")

    output_dir.mkdir(parents=True, exist_ok=True)
    raw_dir.mkdir(parents=True, exist_ok=True)

    demo_video = slide_dir / "demo.mp4"
    demo_duration = 0.0
    if demo_video.exists():
        demo_duration = get_duration(demo_video)
        print(f"Detected demo.mp4 ({demo_duration:.2f}s), generating silence padding.")
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=mono",
                "-t",
                f"{demo_duration:.3f}",
                "-q:a",
                "9",
                "-acodec",
                "libmp3lame",
                str(output_dir / "silence.mp3"),
            ],
            check=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    print(f"Provider: LucyLab JSON-RPC ({base_url})")
    print(f"Voice: {args.voice_id}")
    print(f"Native speed: {args.speed:g}x")
    print("=== Generating LucyLab TTS per slide ===")

    line_durations = []
    exports = []
    for i, line in enumerate(lines):
        line_hash = stable_hash(line)
        raw_file = raw_dir / f"line_{i}_{line_hash}.audio"
        raw_srt_file = raw_dir / f"line_{i}_{line_hash}.srt"
        final_file = output_dir / f"line_{i}.mp3"
        final_srt_file = output_dir / f"line_{i}.srt"

        if args.force or not raw_file.exists() or raw_file.stat().st_size == 0:
            export_result = request_tts_with_retry(line, raw_file, raw_srt_file, args.voice_id, api_key, base_url, args.speed)
            print(f"LucyLab line {i + 1}: generated raw audio")
            exports.append(
                {
                    "line": i,
                    "projectExportId": export_result.get("projectExportId"),
                    "jobId": export_result.get("jobId"),
                    "state": export_result.get("state"),
                }
            )
        else:
            print(f"LucyLab line {i + 1}: using cached raw audio")

        prepare_line_audio(raw_file, final_file)
        if raw_srt_file.exists() and raw_srt_file.stat().st_size > 0:
            shutil.copy2(raw_srt_file, final_srt_file)
        original_duration = get_duration(final_file)
        duration = original_duration
        if i == 0 and demo_duration > 0:
            duration += demo_duration
            print(f"  Slide 1 total duration padded to {duration:.2f}s")

        line_durations.append(
            {
                "line": i,
                "duration": duration,
                "original_audio_duration": original_duration,
                "text": line,
            }
        )

        if i < len(lines) - 1:
            time.sleep(COOLDOWN)

    timing_file = output_dir / "timing.json"
    timing_file.write_text(json.dumps(line_durations, ensure_ascii=False, indent=2), encoding="utf-8")
    (output_dir / "lucylab_tts_meta.json").write_text(
        json.dumps(
            {
                "voice_id": args.voice_id,
                "endpoint": base_url,
                "speed": args.speed,
                "script_hash": stable_hash("\n".join(lines), 24),
                "line_count": len(lines),
                "exports": exports,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    print("=== Concatenating per-slide audio ===")
    concat_file = concat_line_audio(output_dir, len(lines), has_demo=(demo_duration > 0))
    concat_duration = get_duration(concat_file)
    print(f"Concatenated voiceover: {concat_duration:.2f}s -> {concat_file}")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"\nLucyLab TTS failed: {exc}", file=sys.stderr)
        sys.exit(1)
