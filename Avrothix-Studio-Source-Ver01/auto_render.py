#!/usr/bin/env python3
"""Render a slide project to video and merge it with Edge TTS voiceover."""

import argparse
import asyncio
import base64
import json
import os
import re
import subprocess
import time
from pathlib import Path


VIDEO_WIDTH = 1080
VIDEO_HEIGHT = 1920
ANTICIPATION_OFFSET = -0.5
HOOK_SLIDE_INDEX = 0

AUDIO_CAPTURE_SCRIPT = """
<script>
(() => {
  const NativeAudioContext = window.AudioContext || window.webkitAudioContext;
  if (!NativeAudioContext || window.__slideAudioPatchInstalled) return;

  window.__slideAudioPatchInstalled = true;
  let captureDestination = null;
  let mediaRecorder = null;
  let chunks = [];
  let armed = false;

  const originalConnect = window.AudioNode && window.AudioNode.prototype.connect;
  if (originalConnect) {
    window.AudioNode.prototype.connect = function(destination, ...args) {
      const result = originalConnect.call(this, destination, ...args);
      if (captureDestination && destination && destination.constructor?.name === 'AudioDestinationNode') {
        try { originalConnect.call(this, captureDestination); } catch (err) {}
      }
      return result;
    };
  }

  function startRecorder() {
    if (!captureDestination || mediaRecorder) return;
    chunks = [];
    const options = MediaRecorder.isTypeSupported('audio/webm;codecs=opus')
      ? { mimeType: 'audio/webm;codecs=opus' }
      : {};
    mediaRecorder = new MediaRecorder(captureDestination.stream, options);
    mediaRecorder.ondataavailable = (event) => {
      if (event.data.size > 0) chunks.push(event.data);
    };
    mediaRecorder.start(250);
  }

  function PatchedAudioContext(...args) {
    const ctx = new NativeAudioContext(...args);
    captureDestination = ctx.createMediaStreamDestination();
    if (armed) startRecorder();
    return ctx;
  }
  PatchedAudioContext.prototype = NativeAudioContext.prototype;
  Object.setPrototypeOf(PatchedAudioContext, NativeAudioContext);

  window.AudioContext = PatchedAudioContext;
  if (window.webkitAudioContext) window.webkitAudioContext = PatchedAudioContext;

  window.__armSlideAudioRecording = () => {
    armed = true;
    startRecorder();
  };

  window.__stopSlideAudioRecording = async () => {
    if (!mediaRecorder) return '';
    if (mediaRecorder.state !== 'inactive') {
      await new Promise((resolve) => {
        mediaRecorder.onstop = resolve;
        mediaRecorder.stop();
      });
    }
    const blob = new Blob(chunks, { type: mediaRecorder.mimeType || 'audio/webm' });
    const buffer = await blob.arrayBuffer();
    const bytes = new Uint8Array(buffer);
    let binary = '';
    for (let i = 0; i < bytes.length; i += 32768) {
      binary += String.fromCharCode(...bytes.subarray(i, i + 32768));
    }
    return btoa(binary);
  };
})();
</script>
"""

RECORDING_CSS = f"""
html, body {{
  margin: 0 !important;
  padding: 0 !important;
  overflow: hidden !important;
  background: #000 !important;
  scrollbar-width: none !important;
}}
html::-webkit-scrollbar, body::-webkit-scrollbar {{
  display: none !important;
}}
.side-controls,
.script-panel,
.audio-panel {{
  display: none !important;
}}
.main-wrapper {{
  display: block !important;
  margin: 0 !important;
  padding: 0 !important;
}}
.slide-container {{
  position: fixed !important;
  top: 0 !important;
  left: 0 !important;
  width: 390px !important;
  height: 693px !important;
  border: 0 !important;
  border-radius: 0 !important;
  box-shadow: none !important;
  transform: scale({VIDEO_WIDTH / 390:.8f}, {VIDEO_HEIGHT / 693:.8f}) !important;
  transform-origin: top left !important;
}}
"""


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]


def brand_injection_html() -> str:
    handle = os.environ.get("SHORTVIET_BRAND_HANDLE", "").strip()
    name = os.environ.get("SHORTVIET_BRAND_NAME", "").strip()
    logo_file = os.environ.get("SHORTVIET_BRAND_LOGO_FILE", "").strip()
    logo_url = ""
    if logo_file:
        logo_path = Path(logo_file).expanduser().resolve()
        if logo_path.is_file():
            logo_url = logo_path.as_uri()
    if not handle and not name and not logo_url:
        return ""

    payload = {"handle": handle, "name": name, "logoUrl": logo_url}
    return f"""
<style>
img.brand-logo {{ object-fit: contain !important; }}
</style>
<script>
(() => {{
  const brand = {json.dumps(payload, ensure_ascii=False)};
  const applyBrand = () => {{
    const label = brand.handle || brand.name || "";
    document.querySelectorAll(".brand-top-left, .brand-bottom-right").forEach((node) => {{
      node.hidden = !label && !brand.logoUrl;
    }});
    if (label) {{
      document.querySelectorAll(".brand-top-left span, .brand-bottom-right span").forEach((node) => {{
        node.textContent = label;
      }});
      document.querySelectorAll(".source-tag strong, .follow-tag strong").forEach((node) => {{
        if (node.classList.contains("brand-follow-label") || /^@/.test((node.textContent || "").trim())) node.textContent = label;
      }});
    }}
    if (brand.logoUrl) {{
      document.querySelectorAll("img.brand-logo").forEach((image) => {{
        image.src = brand.logoUrl;
        image.alt = brand.name || label || "Brand";
        image.hidden = false;
      }});
    }} else {{
      document.querySelectorAll("img.brand-logo").forEach((image) => {{
        image.hidden = true;
      }});
    }}
  }};
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", applyBrand);
  else applyBrand();
}})();
</script>
"""


def apply_project_runtime_upgrades(slide_dir: Path) -> None:
    try:
        import web_server

        web_server.ensure_pause_controls(slide_dir)
        web_server.ensure_contextual_hero_logo(slide_dir)
        media_cues = web_server.load_media_cues(slide_dir)
        if media_cues:
            web_server.apply_media_cues_to_index(slide_dir, media_cues)
        web_server.apply_layout_guardrails_to_index(slide_dir)
    except Exception as exc:
        print(f"Warning: could not apply preview/layout upgrades before recording: {exc}")


async def get_duration(media_file: Path) -> float:
    proc = await asyncio.create_subprocess_exec(
        "ffprobe",
        "-v",
        "quiet",
        "-show_entries",
        "format=duration",
        "-of",
        "csv=p=0",
        str(media_file),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(stderr.decode("utf-8", "ignore"))
    return float(stdout.decode().strip())


def prepare_recording_html(slide_dir: Path, output_dir: Path) -> Path:
    apply_project_runtime_upgrades(slide_dir)
    html_path = slide_dir / "index.html"
    html = html_path.read_text(encoding="utf-8")
    base_tag = f'<base href="{slide_dir.as_uri()}/" />'
    html = html.replace("<head>", f"<head>\n{base_tag}", 1)
    html = html.replace("</head>", f"{brand_injection_html()}\n</head>", 1)
    html = html.replace("</head>", f"{AUDIO_CAPTURE_SCRIPT}\n</head>", 1)
    html = html.replace("</head>", f"<style>{RECORDING_CSS}</style>\n</head>", 1)

    recording_html = output_dir / "_recording.html"
    recording_html.write_text(html, encoding="utf-8")
    return recording_html


async def inspect_reveal_units(recording_html: Path) -> list[int]:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True, args=["--allow-file-access-from-files"])
        page = await browser.new_page(viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT})
        await page.goto(recording_html.as_uri())
        units = await page.evaluate(
            """
            () => Array.from(document.querySelectorAll('.slide')).map((slide) => {
              let count = slide.querySelectorAll('.slide-element').length;
              if (slide.dataset.mode === 'highlight') {
                count += slide.querySelectorAll('.highlightable').length;
              }
              if (slide.dataset.mode === 'traffic-light') {
                count += slide.querySelectorAll('.lightable').length;
              }
              return count;
            })
            """
        )
        await browser.close()
        return [int(unit) for unit in units]


def validate_mapping(timing_data: list[dict], reveal_units: list[int]) -> None:
    errors = []
    if len(timing_data) != len(reveal_units):
        errors.append(f"script has {len(timing_data)} lines but HTML has {len(reveal_units)} slides")

    for item in timing_data:
        idx = int(item["line"])
        if idx >= len(reveal_units):
            continue
        sentence_count = len(split_sentences(item["text"]))
        reveal_count = reveal_units[idx]
        # Hook slide is one visual beat. It may have multiple spoken sentences,
        # but it should still reveal as a single UI block.
        if idx == HOOK_SLIDE_INDEX and reveal_count >= 1:
            continue
        if sentence_count != reveal_count:
            errors.append(
                f"Slide {idx + 1}: {sentence_count} script sentences != {reveal_count} reveal units"
            )

    if errors:
        joined = "\n  - ".join(errors)
        raise ValueError(f"Script/UI mapping is not 1:1:\n  - {joined}")


def sentence_start_positions(text: str) -> list[int]:
    positions = []
    cursor = 0
    for sentence in split_sentences(text):
        pos = text.find(sentence, cursor)
        positions.append(max(pos, 0))
        cursor = pos + len(sentence) if pos >= 0 else cursor
    return positions


def build_click_timeline(timing_data: list[dict], reveal_units: list[int]) -> list[dict]:
    timeline = []
    cumulative_time = 0.0

    for item in timing_data:
        slide_idx = int(item["line"])
        duration = float(item["duration"])
        original_audio_duration = float(item.get("original_audio_duration", duration))
        text = item["text"]
        num_actions = reveal_units[slide_idx]
        positions = sentence_start_positions(text)

        if slide_idx == HOOK_SLIDE_INDEX:
            timeline.append(
                {"time": 0.2, "action": "click", "desc": "Start presentation"}
            )
            
        action_range = range(1, num_actions)

        for action_idx in action_range:
            if action_idx < len(positions):
                ratio = positions[action_idx] / max(len(text), 1)
            else:
                ratio = action_idx / max(num_actions, 1)
                
            if slide_idx == HOOK_SLIDE_INDEX and action_idx == 1 and "original_audio_duration" in item:
                # Nếu có thông tin giọng đọc gốc (nghĩa là có demo video), click ngay khi vừa dứt giọng đọc
                click_time = cumulative_time + original_audio_duration
            else:
                # Dùng original_audio_duration để chia tỉ lệ (tránh bị nhiễu do âm thanh câm ở đuôi file)
                click_time = cumulative_time + max(0.55, ratio * original_audio_duration - ANTICIPATION_OFFSET)
                
            timeline.append(
                {
                    "time": round(click_time, 2),
                    "action": "click",
                    "desc": f"Slide {slide_idx + 1}: reveal {action_idx + 1}/{num_actions}",
                }
            )

        cumulative_time += duration
        if slide_idx < len(timing_data) - 1:
            timeline.append(
                {
                    "time": round(cumulative_time, 2),
                    "action": "click",
                    "desc": f"Slide {slide_idx + 1}→{slide_idx + 2}: transition",
                }
            )

    return sorted(timeline, key=lambda event: event["time"])


async def record_video(recording_html: Path, timeline: list[dict], output_dir: Path, voiceover_duration: float = 0) -> tuple[Path, Path, float]:
    from playwright.async_api import async_playwright

    video_dir = output_dir / "playwright-video"
    video_dir.mkdir(parents=True, exist_ok=True)
    # Ensure recording covers the full voiceover, not just the last click
    total_duration = max(timeline[-1]["time"] + 0.5, voiceover_duration + 0.5)

    async with async_playwright() as p:
        browser = await p.chromium.launch(
            headless=True,
            args=[
                "--allow-file-access-from-files",
                "--autoplay-policy=no-user-gesture-required",
                "--disable-dev-shm-usage",
            ],
        )
        context = await browser.new_context(
            viewport={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT},
            record_video_dir=str(video_dir),
            record_video_size={"width": VIDEO_WIDTH, "height": VIDEO_HEIGHT},
        )

        recording_started_at = time.monotonic()
        page = await context.new_page()
        await page.goto(recording_html.as_uri())
        await page.wait_for_load_state("networkidle")
        await asyncio.sleep(0.8)
        trim_start = time.monotonic() - recording_started_at

        print(f"Recording {total_duration:.1f}s with {len(timeline)} click events...")
        await page.evaluate("() => window.__armSlideAudioRecording()")
        start_time = asyncio.get_running_loop().time()
        for event in timeline:
            wait_time = event["time"] - (asyncio.get_running_loop().time() - start_time)
            if wait_time > 0:
                await asyncio.sleep(wait_time)
            await page.click("#slideContainer", force=True)
            print(f"  [{event['time']:6.2f}s] {event['desc']}")

        remaining = total_duration - (asyncio.get_running_loop().time() - start_time)
        if remaining > 0:
            await asyncio.sleep(remaining)

        encoded_audio = await page.evaluate("() => window.__stopSlideAudioRecording()")
        video = page.video
        await context.close()
        await browser.close()

        if video is None:
            raise RuntimeError("Playwright did not produce a video")
        if not encoded_audio:
            raise RuntimeError("Browser did not capture slide audio")

        raw_video = Path(await video.path())
        app_audio = output_dir / "slide_audio.webm"
        app_audio.write_bytes(base64.b64decode(encoded_audio))
        return raw_video, app_audio, trim_start


async def merge_final_video(
    raw_video: Path,
    tts_path: Path,
    app_audio_path: Path,
    output_path: Path,
    trim_start: float,
    app_audio_delay: float,
) -> Path:
    app_audio_delay_ms = max(0, int(app_audio_delay * 1000))
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{trim_start:.3f}",
        "-i",
        str(raw_video),
        "-i",
        str(tts_path),
        "-i",
        str(app_audio_path),
        "-filter_complex",
        "[1:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,volume=1.0[tts];"
        f"[2:a]aformat=sample_fmts=fltp:sample_rates=44100:channel_layouts=stereo,"
        f"adelay={app_audio_delay_ms}|{app_audio_delay_ms},volume=1.0[slide];"
        "[tts][slide]amix=inputs=2:duration=first:dropout_transition=0[audio]",
        "-map",
        "0:v",
        "-map",
        "[audio]",
        "-c:v",
        "libx264",
        "-preset",
        "medium",
        "-crf",
        "18",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        str(output_path),
    ]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        raise RuntimeError(stderr.decode("utf-8", "ignore")[-1000:])
    return output_path


async def main() -> None:
    parser = argparse.ArgumentParser(description="Auto-render a slide project to video.")
    parser.add_argument("slide_dir", nargs="?", default="template/kimi-k2-6")
    parser.add_argument("--output-dir")
    parser.add_argument("--skip-validation", action="store_true")
    args = parser.parse_args()

    repo_root = Path(__file__).resolve().parent
    slide_dir = (repo_root / args.slide_dir).resolve()
    output_dir = Path(args.output_dir).resolve() if args.output_dir else slide_dir / "output"
    output_dir.mkdir(parents=True, exist_ok=True)

    timing_file = output_dir / "timing.json"
    tts_path = output_dir / "voiceover_concat.mp3"
    if not timing_file.exists() or not tts_path.exists():
        raise FileNotFoundError("Run generate_tts.py first to create timing.json and voiceover_concat.mp3")

    recording_html = prepare_recording_html(slide_dir, output_dir)
    timing_data = json.loads(timing_file.read_text(encoding="utf-8"))
    reveal_units = await inspect_reveal_units(recording_html)

    print("=== Mapping check ===")
    for idx, item in enumerate(timing_data):
        sentence_count = len(split_sentences(item["text"]))
        reveal_count = reveal_units[idx] if idx < len(reveal_units) else "?"
        hook_note = " (hook visual)" if idx == HOOK_SLIDE_INDEX and reveal_count != "?" and sentence_count != reveal_count else ""
        print(f"Slide {idx + 1}: {sentence_count} script sentences / {reveal_count} reveal units{hook_note}")

    if not args.skip_validation:
        validate_mapping(timing_data, reveal_units)

    print("\n=== Click timeline ===")
    timeline = build_click_timeline(timing_data, reveal_units)
    for event in timeline:
        print(f"  [{event['time']:6.2f}s] {event['desc']}")

    voiceover_duration = sum(float(item["duration"]) for item in timing_data)
    print(f"\n=== Recording slides (voiceover: {voiceover_duration:.1f}s) ===")
    raw_video, app_audio_path, trim_start = await record_video(recording_html, timeline, output_dir, voiceover_duration)
    print(f"Raw video: {raw_video}")
    print(f"Original slide audio: {app_audio_path}")

    print("\n=== Merging voiceover + original slide audio ===")
    final_video = output_dir / "final_video.mp4"
    await merge_final_video(raw_video, tts_path, app_audio_path, final_video, trim_start, timeline[0]["time"])
    duration = await get_duration(final_video)
    print(f"Final video: {final_video} ({duration:.1f}s)")


if __name__ == "__main__":
    asyncio.run(main())
