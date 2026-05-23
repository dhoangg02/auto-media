#!/usr/bin/env python3
"""Local web UI for Avrothix Studio preview and render jobs."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import mimetypes
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
import webbrowser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse


REPO_ROOT = Path(__file__).resolve().parent
TEMPLATE_PROJECT_DIR = REPO_ROOT / "template" / "openclaw-2026-5-2-release"
WORKFLOW_FILE = REPO_ROOT / "worfklow.md"
WORKFLOW_PACK_DIR = REPO_ROOT / "workflow_packs"
CONFIG_DIR = Path(os.environ.get("SHORTVIET_CONFIG_DIR") or (Path.home() / ".shortviet-studio"))
CONFIG_FILE = CONFIG_DIR / "config.json"


def default_slide_root() -> Path:
    env_path = str(os.environ.get("SHORTVIET_DEFAULT_STORAGE_ROOT") or "").strip()
    if env_path:
        return Path(env_path).expanduser()
    if os.environ.get("SHORTVIET_DESKTOP") == "1":
        return Path.home() / "Documents" / "Avrothix Studio Projects"
    return REPO_ROOT / "slide"


DEFAULT_SLIDE_ROOT = default_slide_root()

DEFAULT_HOST = "localhost"
DEFAULT_PORT = 8765
MAX_UPLOAD_BYTES = 200 * 1024 * 1024
MAX_LOGO_BYTES = 8 * 1024 * 1024
MAX_CUE_MEDIA_BYTES = 200 * 1024 * 1024
MAX_LOG_CHARS = 240_000

GEMINI_MODEL = "gemini-2.5-flash"
LUCYLAB_DEFAULT_BASE_URL = "https://api.lucylab.io/json-rpc"
GEMINI_GENERATE_URL = "https://generativelanguage.googleapis.com/v1beta/{model}:generateContent?key={api_key}"
VALID_TRANSITIONS = {"gong", "rise", "bass", "chime", "sweep", "boom", "alarm", "chord", "ascending", "retro", "minimal", "dramatic"}
VALID_REVEALS = {"ping", "pop", "chime", "click", "bubble", "woosh", "sparkle", "drop", "tick", "bell", "blip", "snap"}
VALID_BGMS = {"ambient", "cinematic", "lofi", "piano", "dark", "none"}
MOTION_PACKS = {"orbit", "iceberg", "gravity", "fracture", "radar", "timeline"}
TEMPLATE_PACKS = {"cinematic", "casefile", "commerce", "newsroom", "blueprint", "mythbuster"}
AI_SLIDE_COUNT = 7
VISUAL_SYSTEM_DIR = REPO_ROOT / "template" / "visual-systems"
TEMPLATE_CORE_FILES = ("app.js", "index.html", "script-90s.txt", "style.css")
VISUAL_TEMPLATES = {
    "editorial-paper": {
        "label": "Editorial Paper",
        "description": "Magazine/newsletter sáng màu, nhiều khoảng thở, hợp giải thích và news.",
        "template_pack": "newsroom",
        "motion": "timeline",
    },
    "market-ledger": {
        "label": "Market Ledger",
        "description": "Dashboard thương mại/tài chính, nghiêm túc, hợp brand, sales, market.",
        "template_pack": "commerce",
        "motion": "radar",
    },
    "chalkboard-class": {
        "label": "Chalkboard Class",
        "description": "Bảng học/lớp học, dễ hiểu, hợp education và tutorial.",
        "template_pack": "blueprint",
        "motion": "timeline",
    },
    "broadcast-signal": {
        "label": "Broadcast Signal",
        "description": "Bản tin truyền hình, tương phản mạnh, hợp platform/social/news.",
        "template_pack": "newsroom",
        "motion": "radar",
    },
    "pop-sticker": {
        "label": "Pop Sticker",
        "description": "Poster social rực rỡ, sticker, hợp TikTok, creator, trend.",
        "template_pack": "cinematic",
        "motion": "fracture",
    },
    "lab-glass": {
        "label": "Lab Glass",
        "description": "Lab/science trong trẻo, lớp kính, hợp AI, health, research.",
        "template_pack": "blueprint",
        "motion": "iceberg",
    },
    "luxury-mono": {
        "label": "Luxury Mono",
        "description": "Đen-trắng cao cấp, hợp brand, founder story, case study.",
        "template_pack": "casefile",
        "motion": "orbit",
    },
}
VISUAL_TEMPLATE_IDS = set(VISUAL_TEMPLATES)
WORKFLOW_PROFILES = {
    "ai-news": {
        "label": "AI News",
        "file": "ai-news.workflow.md",
        "template": "newsroom",
        "motion": "radar",
        "visual_template": "lab-glass",
        "keywords": ("ai", "artificial intelligence", "openai", "chatgpt", "gemini", "claude", "anthropic", "grok", "model", "llm", "agent", "nvidia"),
    },
    "education": {
        "label": "Education",
        "file": "education.workflow.md",
        "template": "blueprint",
        "motion": "timeline",
        "visual_template": "chalkboard-class",
        "keywords": ("hoc", "giao duc", "education", "learn", "tutorial", "course", "kien thuc", "truong", "teacher", "student", "lesson"),
    },
    "platform-social": {
        "label": "Platform & Social",
        "file": "platform-social.workflow.md",
        "template": "newsroom",
        "motion": "radar",
        "visual_template": "broadcast-signal",
        "keywords": ("meta", "facebook", "instagram", "threads", "whatsapp", "tiktok", "youtube", "twitter", "linkedin", "reddit", "creator", "ads", "algorithm"),
    },
    "brand-commerce": {
        "label": "Brand & Commerce",
        "file": "brand-commerce.workflow.md",
        "template": "commerce",
        "motion": "orbit",
        "visual_template": "market-ledger",
        "keywords": ("brand", "thuong hieu", "marketing", "ban hang", "sales", "commerce", "ecommerce", "shop", "san pham", "doanh thu", "conversion"),
    },
    "finance-market": {
        "label": "Finance & Market",
        "file": "finance-market.workflow.md",
        "template": "blueprint",
        "motion": "iceberg",
        "visual_template": "market-ledger",
        "keywords": ("finance", "market", "stock", "crypto", "bitcoin", "ethereum", "lai suat", "kinh te", "co phieu", "gia", "fed", "ngan hang"),
    },
    "science-health": {
        "label": "Science & Health",
        "file": "science-health.workflow.md",
        "template": "mythbuster",
        "motion": "iceberg",
        "visual_template": "lab-glass",
        "keywords": ("science", "health", "suc khoe", "y te", "benh", "nghien cuu", "research", "doctor", "dna", "brain", "medical"),
    },
    "case-study": {
        "label": "Case Study",
        "file": "case-study.workflow.md",
        "template": "casefile",
        "motion": "fracture",
        "visual_template": "luxury-mono",
        "keywords": ("case", "case study", "vi du", "cau chuyen", "that bai", "thanh cong", "chien luoc", "growth", "startup"),
    },
    "mythbuster": {
        "label": "Mythbuster",
        "file": "mythbuster.workflow.md",
        "template": "mythbuster",
        "motion": "fracture",
        "visual_template": "pop-sticker",
        "keywords": ("myth", "hieu lam", "su that", "tuong", "sai lam", "fact", "debunk", "lua dao", "scam"),
    },
}
WORKFLOW_PROFILE_IDS = set(WORKFLOW_PROFILES)
BRAND_ICON_RULES = [
    (("meta", "meta ai"), "fa-brands fa-meta"),
    (("facebook", "fb "), "fa-brands fa-facebook"),
    (("instagram", "ig "), "fa-brands fa-instagram"),
    (("threads",), "fa-brands fa-threads"),
    (("whatsapp",), "fa-brands fa-whatsapp"),
    (("tiktok", "tik tok"), "fa-brands fa-tiktok"),
    (("youtube", "yt "), "fa-brands fa-youtube"),
    (("x twitter", "twitter", "x.com"), "fa-brands fa-x-twitter"),
    (("linkedin",), "fa-brands fa-linkedin"),
    (("reddit",), "fa-brands fa-reddit"),
    (("discord",), "fa-brands fa-discord"),
    (("telegram",), "fa-brands fa-telegram"),
    (("openai", "chatgpt"), "fa-brands fa-openai"),
    (("google", "gemini", "deepmind"), "fa-brands fa-google"),
    (("microsoft", "copilot", "azure"), "fa-brands fa-microsoft"),
    (("apple", "ios", "iphone", "macbook"), "fa-brands fa-apple"),
    (("amazon",), "fa-brands fa-amazon"),
    (("aws",), "fa-brands fa-aws"),
    (("github",), "fa-brands fa-github"),
    (("gitlab",), "fa-brands fa-gitlab"),
    (("slack",), "fa-brands fa-slack"),
    (("figma",), "fa-brands fa-figma"),
    (("shopify",), "fa-brands fa-shopify"),
    (("stripe",), "fa-brands fa-stripe"),
    (("paypal",), "fa-brands fa-paypal"),
    (("bitcoin", "btc"), "fa-brands fa-bitcoin"),
    (("ethereum", "eth"), "fa-brands fa-ethereum"),
    (("wordpress",), "fa-brands fa-wordpress"),
    (("chrome",), "fa-brands fa-chrome"),
    (("android",), "fa-brands fa-android"),
    (("windows",), "fa-brands fa-windows"),
    (("spotify",), "fa-brands fa-spotify"),
]
LOCAL_HERO_LOGO_RULES = [
    (("openclaw", "open claw"), "image.png", "OpenClaw"),
]

JOBS: dict[str, dict] = {}
JOBS_LOCK = threading.Lock()


ANSI_ENABLED = os.environ.get("NO_COLOR") is None and (sys.stdout.isatty() or sys.stderr.isatty())
ANSI = {
    "reset": "\033[0m",
    "bold": "\033[1m",
    "dim": "\033[2m",
    "green": "\033[32m",
    "cyan": "\033[36m",
    "yellow": "\033[33m",
    "red": "\033[31m",
    "magenta": "\033[35m",
    "blue": "\033[34m",
    "underline": "\033[4m",
} if ANSI_ENABLED else {key: "" for key in ["reset", "bold", "dim", "green", "cyan", "yellow", "red", "magenta", "blue", "underline"]}


def color_text(text: object, *styles: str) -> str:
    return "".join(ANSI.get(style, "") for style in styles) + str(text) + ANSI["reset"]


def json_dumps(data: object) -> bytes:
    return json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")


def resolve_venv_python() -> Path | None:
    candidates = [
        REPO_ROOT / ".venv" / "bin" / "python",
        REPO_ROOT / ".venv" / "Scripts" / "python.exe",
    ]
    return next((candidate for candidate in candidates if candidate.exists()), None)


def resolve_runtime_python() -> Path | None:
    runtime_dir = os.environ.get("SHORTVIET_RUNTIME_DIR")
    if not runtime_dir:
        return None
    runtime_path = Path(runtime_dir)
    candidates = [
        runtime_path / "python" / "python.exe",
        runtime_path / "python" / "bin" / "python3",
        runtime_path / "python" / "bin" / "python3.11",
        runtime_path / "python" / "bin" / "python",
    ]
    return next((candidate for candidate in candidates if candidate.exists()), None)


RUNTIME_PYTHON = resolve_runtime_python()
VENV_PYTHON = resolve_venv_python()
RENDER_PYTHON = RUNTIME_PYTHON if RUNTIME_PYTHON else VENV_PYTHON if VENV_PYTHON else Path(sys.executable)


def apply_runtime_env(env: dict[str, str]) -> dict[str, str]:
    runtime_dir = os.environ.get("SHORTVIET_RUNTIME_DIR", "").strip()
    if not runtime_dir:
        return env
    runtime_path = Path(runtime_dir)
    path_parts = [
        runtime_path / "bin",
        runtime_path / "python" / "bin",
        runtime_path / "python",
    ]
    existing_path = env.get("PATH", "")
    runtime_path_value = os.pathsep.join(str(part) for part in path_parts if part.exists())
    if runtime_path_value:
        env["PATH"] = f"{runtime_path_value}{os.pathsep}{existing_path}" if existing_path else runtime_path_value
    browsers_dir = runtime_path / "ms-playwright"
    if browsers_dir.exists():
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_dir)
    return env


def config_file_candidates() -> list[Path]:
    candidates = [CONFIG_FILE]
    if os.environ.get("SHORTVIET_DESKTOP") == "1":
        return [CONFIG_FILE.expanduser().resolve()]

    home = Path.home()
    candidates.append(home / ".shortviet-studio" / "config.json")

    appdata = os.environ.get("APPDATA")
    if appdata:
        candidates.extend(
            [
                Path(appdata) / "ShortViet Studio" / "config.json",
                Path(appdata) / "Avrothix Studio" / "config.json",
            ]
        )

    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    if xdg_config:
        xdg_root = Path(xdg_config)
    else:
        xdg_root = home / ".config"
    candidates.extend(
        [
            xdg_root / "ShortViet Studio" / "config.json",
            xdg_root / "Avrothix Studio" / "config.json",
            home / "Library" / "Application Support" / "ShortViet Studio" / "config.json",
            home / "Library" / "Application Support" / "Avrothix Studio" / "config.json",
        ]
    )

    unique: list[Path] = []
    seen: set[Path] = set()
    for candidate in candidates:
        path = candidate.expanduser().resolve()
        if path in seen:
            continue
        seen.add(path)
        unique.append(path)
    return unique


def load_config() -> dict:
    merged: dict = {}
    for path in reversed(config_file_candidates()):
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        if isinstance(data, dict):
            merged.update(data)
    return merged


def save_config(config: dict) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")


def configured_slide_root() -> Path:
    raw_path = str(load_config().get("storage_root") or "").strip()
    if raw_path:
        return Path(raw_path).expanduser().resolve()
    return DEFAULT_SLIDE_ROOT.resolve()


def ensure_writable_storage(path: Path) -> Path:
    storage_root = path.expanduser().resolve()
    storage_root.mkdir(parents=True, exist_ok=True)
    if not storage_root.is_dir():
        raise ValueError("Storage path is not a folder.")
    probe = storage_root / ".shortviet_write_test"
    try:
        probe.write_text("ok", encoding="utf-8")
        probe.unlink(missing_ok=True)
    except Exception as exc:
        raise PermissionError(f"Storage folder is not writable: {storage_root}") from exc
    return storage_root


def clean_tts_base_url(value: str) -> str:
    raw_url = str(value or "").strip().rstrip("/")
    if not raw_url:
        raise ValueError("LucyLab connector chua co API endpoint. Can docs/link API cua LucyLab de noi dung nen tang rieng.")
    parsed = urlparse(raw_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Invalid LucyLab API base URL.")
    return raw_url


def lucylab_base_url() -> str:
    return clean_tts_base_url(os.environ.get("LUCYLAB_BASE_URL") or LUCYLAB_DEFAULT_BASE_URL)


def clean_voice_id(value: str) -> str:
    voice_id = str(value or "").strip()
    if not 1 <= len(voice_id) <= 160 or not re.fullmatch(r"[A-Za-z0-9._:-]+", voice_id):
        raise ValueError("Voice ID khong hop le.")
    return voice_id


def lucylab_voices(config: dict | None = None) -> list[dict]:
    config = config if config is not None else load_config()
    voices: list[dict] = []
    seen: set[str] = set()

    def add_voice(voice_id: str, name: str = "") -> None:
        try:
            clean_id = clean_voice_id(voice_id)
        except ValueError:
            return
        if clean_id in seen:
            return
        seen.add(clean_id)
        clean_name = re.sub(r"\s+", " ", str(name or "")).strip()[:80]
        voices.append({"id": clean_id, "name": clean_name or clean_id})

    if isinstance(config.get("lucylab_voices"), list):
        for item in config["lucylab_voices"]:
            if isinstance(item, dict):
                add_voice(str(item.get("id") or ""), str(item.get("name") or ""))
            else:
                add_voice(str(item or ""))

    add_voice(str(config.get("lucylab_voice_id") or ""), "Voice da luu")
    add_voice(os.environ.get("LUCYLAB_VOICE_ID") or "", "Voice tu moi truong")
    return voices


def clean_lucylab_api_key(value: str) -> str:
    api_key = str(value or "").strip().strip("\"'")
    env_prefix = "LUCYLAB_API_KEY="
    if api_key.upper().startswith(env_prefix):
        api_key = api_key[len(env_prefix):].strip().strip("\"'")
    if not re.fullmatch(r"sk_[A-Za-z0-9_-]{16,200}", api_key):
        raise ValueError("LucyLab API key khong hop le. Key phai bat dau bang 'sk_'.")
    return api_key


def clean_brand_text(value: object, max_len: int = 80) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()[:max_len]


def brand_logo_path(config: dict | None = None) -> Path | None:
    config = config if config is not None else load_config()
    raw_path = str(config.get("brand_logo_path") or "").strip()
    if not raw_path:
        return None
    path = Path(raw_path).expanduser().resolve()
    try:
        path.relative_to(CONFIG_DIR.resolve())
    except ValueError:
        return None
    return path if path.is_file() else None


def brand_settings(config: dict | None = None) -> dict:
    config = config if config is not None else load_config()
    logo_path = brand_logo_path(config)
    logo_mtime = int(logo_path.stat().st_mtime) if logo_path else 0
    return {
        "name": clean_brand_text(config.get("brand_name") or ""),
        "handle": clean_brand_text(config.get("brand_handle") or ""),
        "has_logo": bool(logo_path),
        "logo_url": f"/brand/logo?v={logo_mtime}" if logo_path else "",
        "logo_path": str(logo_path) if logo_path else "",
    }


def decode_brand_logo(logo: dict) -> tuple[bytes, str]:
    if not isinstance(logo, dict):
        raise ValueError("Logo payload khong hop le.")
    filename = clean_filename(str(logo.get("name") or "brand-logo.png"))
    ext = Path(filename).suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".ico"}:
        raise ValueError("Logo chi ho tro png, jpg, jpeg, webp, gif hoac ico.")
    encoded = str(logo.get("data") or "")
    if "," in encoded:
        encoded = encoded.split(",", 1)[1]
    try:
        data = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise ValueError("Logo payload khong phai base64 hop le.") from exc
    if not data:
        raise ValueError("Logo upload bi rong.")
    if len(data) > MAX_LOGO_BYTES:
        raise ValueError("Logo lon hon 8 MB.")
    return data, ext


def save_brand_settings(payload: dict) -> dict:
    config = load_config()
    config["brand_name"] = clean_brand_text(payload.get("name") or "")
    config["brand_handle"] = clean_brand_text(payload.get("handle") or "")
    if not config["brand_name"] and not config["brand_handle"]:
        raise ValueError("Hay nhap handle hoac ten brand de thay watermark trong video.")

    logo = payload.get("logo")
    if isinstance(logo, dict) and logo.get("data"):
        logo_bytes, ext = decode_brand_logo(logo)
        logo_dir = CONFIG_DIR / "brand"
        logo_dir.mkdir(parents=True, exist_ok=True)
        for old_logo in logo_dir.glob("logo.*"):
            try:
                old_logo.unlink()
            except OSError:
                pass
        logo_path = logo_dir / f"logo{ext}"
        logo_path.write_bytes(logo_bytes)
        config["brand_logo_path"] = str(logo_path)

    save_config(config)
    return {"ok": True, "settings": storage_settings()}


def brand_env_updates() -> dict[str, str]:
    brand = brand_settings()
    env: dict[str, str] = {}
    if brand["name"]:
        env["SHORTVIET_BRAND_NAME"] = brand["name"]
    if brand["handle"]:
        env["SHORTVIET_BRAND_HANDLE"] = brand["handle"]
    if brand["logo_path"]:
        env["SHORTVIET_BRAND_LOGO_FILE"] = brand["logo_path"]
    return env


def brand_injection_html() -> str:
    brand = brand_settings()
    if not brand["handle"] and not brand["logo_url"] and not brand["name"]:
        return ""
    payload = {
        "name": brand["name"],
        "handle": brand["handle"],
        "logoUrl": brand["logo_url"],
    }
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


def storage_settings() -> dict:
    slide_root = configured_slide_root()
    config = load_config()
    return {
        "storage_root": str(slide_root),
        "default_storage_root": str(DEFAULT_SLIDE_ROOT.resolve()),
        "config_file": str(CONFIG_FILE),
        "exists": slide_root.exists(),
        "project_count": len(list_projects()),
        "has_gemini_key": bool(os.environ.get("GEMINI_API_KEY") or config.get("gemini_api_key")),
        "gemini_model": str(config.get("gemini_model") or GEMINI_MODEL),
        "has_lucylab_key": bool(os.environ.get("LUCYLAB_API_KEY") or config.get("lucylab_api_key")),
        "lucylab_voices": lucylab_voices(config),
        "brand": brand_settings(config),
    }


def any_running_job() -> bool:
    with JOBS_LOCK:
        return any(job.get("status") in {"queued", "running"} for job in JOBS.values())


def update_storage_root(payload: dict) -> dict:
    if any_running_job():
        raise RuntimeError("Khong the doi noi luu khi dang render.")
    raw_path = str(payload.get("path") or "").strip()
    if not raw_path:
        raise ValueError("Missing storage path.")
    storage_root = ensure_writable_storage(Path(raw_path))
    config = load_config()
    config["storage_root"] = str(storage_root)
    save_config(config)
    return {"ok": True, "settings": storage_settings(), "projects": list_projects()}


def save_gemini_key(payload: dict) -> dict:
    api_key = clean_gemini_api_key(str(payload.get("api_key") or ""))
    config = load_config()
    config["gemini_api_key"] = api_key
    if str(payload.get("model") or "").strip():
        config["gemini_model"] = str(payload.get("model")).strip()
    save_config(config)
    return {"ok": True, "settings": storage_settings()}


def save_lucylab_settings(payload: dict) -> dict:
    api_key = clean_lucylab_api_key(str(payload.get("api_key") or ""))
    if not api_key:
        raise ValueError("Hay nhap LucyLab API key.")
    config = load_config()
    config["lucylab_api_key"] = api_key
    config.pop("lucylab_base_url", None)
    config.pop("lucylab_model", None)
    save_config(config)
    return {"ok": True, "settings": storage_settings()}


def save_lucylab_voice(payload: dict) -> dict:
    voice_id = clean_voice_id(str(payload.get("voice_id") or ""))
    voice_name = re.sub(r"\s+", " ", str(payload.get("name") or "")).strip()[:80]
    config = load_config()
    voices = [voice for voice in lucylab_voices(config) if voice["id"] != voice_id]
    voices.append({"id": voice_id, "name": voice_name or voice_id})
    config["lucylab_voices"] = voices
    save_config(config)
    return {"ok": True, "settings": storage_settings()}


def delete_lucylab_voice(payload: dict) -> dict:
    voice_id = clean_voice_id(str(payload.get("voice_id") or ""))
    config = load_config()
    config["lucylab_voices"] = [voice for voice in lucylab_voices(config) if voice["id"] != voice_id]
    if config.get("lucylab_voice_id") == voice_id:
        config.pop("lucylab_voice_id", None)
    save_config(config)
    return {"ok": True, "settings": storage_settings()}


def lucylab_api_key() -> str:
    api_key = os.environ.get("LUCYLAB_API_KEY") or str(load_config().get("lucylab_api_key") or "")
    if not str(api_key).strip():
        raise ValueError("Chua co LucyLab API key. Hay luu key trong tab LucyLab truoc.")
    return clean_lucylab_api_key(api_key)


def clean_gemini_api_key(value: str) -> str:
    api_key = str(value or "").strip().strip("\"'")
    env_prefix = "GEMINI_API_KEY="
    if api_key.upper().startswith(env_prefix):
        api_key = api_key[len(env_prefix):].strip().strip("\"'")
    if not re.fullmatch(r"[A-Za-z0-9_-]{20,240}", api_key):
        raise ValueError("Gemini API key khong hop le.")
    return api_key


def gemini_api_key() -> str:
    raw_key = os.environ.get("GEMINI_API_KEY") or str(load_config().get("gemini_api_key") or "")
    if not raw_key.strip():
        raise ValueError("Chua co Gemini API key. Hay luu key trong tab Create truoc.")
    return clean_gemini_api_key(raw_key)


def gemini_model_name() -> str:
    model = str(load_config().get("gemini_model") or GEMINI_MODEL).strip() or GEMINI_MODEL
    if model.startswith("models/"):
        model = model.split("/", 1)[1]
    if not re.fullmatch(r"[A-Za-z0-9._:-]+", model):
        raise ValueError("Gemini model khong hop le.")
    return model


def compact_text(value: object, max_len: int = 240) -> str:
    text = html.unescape(str(value or ""))
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:max_len].strip()


def slugify_project_name(value: object, fallback: str = "ai-video") -> str:
    text = compact_text(value, 96) or fallback
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^A-Za-z0-9]+", "-", text).strip("-").lower()
    return (text or fallback)[:72].strip("-") or fallback


def unique_project_dir(base_slug: str) -> Path:
    slide_root = ensure_writable_storage(configured_slide_root())
    base_slug = slugify_project_name(base_slug)
    candidate = slide_root / base_slug
    index = 2
    while candidate.exists():
        suffix = f"-{index}"
        candidate = slide_root / f"{base_slug[:72 - len(suffix)]}{suffix}"
        index += 1
    return candidate


def normalize_search_text(value: object) -> str:
    return unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii").lower()


def clean_workflow_profile(value: object) -> str:
    profile = str(value or "").strip().lower().replace("_", "-")
    return profile if profile in WORKFLOW_PROFILE_IDS else ""


def workflow_profile_label(profile: str) -> str:
    return str(WORKFLOW_PROFILES.get(profile, {}).get("label") or "Auto")


def stable_workflow_profile(seed: str) -> str:
    profiles = sorted(WORKFLOW_PROFILE_IDS)
    digest = hashlib.sha256(f"workflow|{seed}".encode("utf-8", errors="ignore")).hexdigest()
    return profiles[int(digest[:8], 16) % len(profiles)]


def select_workflow_profile(payload: dict, source_text: str) -> str:
    requested = clean_workflow_profile(payload.get("workflow_pack") or payload.get("workflow_profile"))
    if requested:
        return requested

    context = normalize_search_text(
        " ".join(
            [
                str(payload.get("idea") or ""),
                str(payload.get("source_url") or ""),
                str(payload.get("project_name") or ""),
                source_text[:7000],
            ]
        )
    )
    scores: list[tuple[int, str]] = []
    for profile, data in WORKFLOW_PROFILES.items():
        keywords = data.get("keywords") if isinstance(data, dict) else ()
        score = sum(1 for keyword in keywords if keyword_matches_text(str(keyword), context))
        if score:
            scores.append((score, profile))
    if scores:
        scores.sort(key=lambda item: (-item[0], item[1]))
        return scores[0][1]
    return stable_workflow_profile(context or str(payload.get("project_name") or payload.get("idea") or "default"))


def read_workflow_brain(workflow_profile: str = "") -> str:
    if not WORKFLOW_FILE.exists():
        raise FileNotFoundError("Khong tim thay worfklow.md, AI Builder can workflow nay de tao project.")
    base_workflow = WORKFLOW_FILE.read_text(encoding="utf-8", errors="replace")[:20_000]
    return base_workflow


def fetch_source_text(source_url: str) -> str:
    source_url = str(source_url or "").strip()
    if not source_url:
        return ""
    parsed = urlparse(source_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL nguon phai bat dau bang http:// hoac https://.")
    request = urllib.request.Request(
        source_url,
        headers={"User-Agent": "AvrothixStudio/0.2 (+local-ai-builder)"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            content_type = response.headers.get("Content-Type", "")
            charset = response.headers.get_content_charset() or "utf-8"
            raw = response.read(450_000)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Khong doc duoc URL nguon: HTTP {exc.code}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Khong doc duoc URL nguon: {exc.reason}") from exc

    text = raw.decode(charset, errors="replace")
    if "html" in content_type.lower() or "<html" in text[:800].lower():
        text = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", text)
        text = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", text)
        text = re.sub(r"(?is)<noscript[^>]*>.*?</noscript>", " ", text)
        text = re.sub(r"(?is)<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:22_000]


def extract_json_object(text: str) -> dict:
    raw = str(text or "").strip()
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE).strip()
    raw = re.sub(r"\s*```$", "", raw).strip()
    start = raw.find("{")
    end = raw.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Gemini khong tra ve JSON hop le.")
    try:
        data = json.loads(raw[start:end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"Gemini JSON loi tai dong {exc.lineno}, cot {exc.colno}.") from exc
    if not isinstance(data, dict):
        raise ValueError("Gemini JSON phai la object.")
    return data


def gemini_generate_json(prompt: str, *, repair: bool = False) -> dict:
    model = gemini_model_name()
    model_path = f"models/{model}"
    url = GEMINI_GENERATE_URL.format(model=model_path, api_key=quote(gemini_api_key(), safe=""))
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0.45 if repair else 0.75,
            "responseMimeType": "application/json",
        },
    }
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            raw_response = response.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        message = body[:800]
        try:
            parsed = json.loads(body)
            message = parsed.get("error", {}).get("message") or message
        except Exception:
            pass
        raise RuntimeError(f"Gemini API loi HTTP {exc.code}: {message}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Khong ket noi duoc Gemini API: {exc.reason}") from exc

    try:
        data = json.loads(raw_response)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Gemini API tra ve response khong phai JSON.") from exc

    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    text = "\n".join(str(part.get("text") or "") for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise RuntimeError("Gemini khong tra ve noi dung. Hay kiem tra model/API key.")
    return extract_json_object(text)


def render_slide_blocks(slide_data: dict) -> str:
    return ""


def clean_sentence(value: object, fallback: str) -> str:
    text = compact_text(value, 170) or fallback
    text = re.sub(r"[\r\n]+", " ", text)
    text = re.sub(r"(?<=[.!?])\s+(?=\S)", ", ", text)
    text = text.strip(" ,;:-")
    text = re.sub(r"[.!?]+$", "", text).strip()
    if not text:
        text = fallback
    return f"{text}."


def split_script_sentences(value: object) -> list[str]:
    if isinstance(value, list):
        raw_items = value
    else:
        raw_items = [value]
    parts: list[str] = []
    for item in raw_items:
        text = compact_text(item, 900)
        if not text:
            continue
        chunks = [chunk.strip() for chunk in re.split(r"(?<=[.!?])\s+", text) if chunk.strip()]
        parts.extend(chunks or [text])
    return parts


def fit_script_sentences(value: object, expected: int, fallbacks: list[str]) -> list[str]:
    pieces = [clean_sentence(piece, fallbacks[0]) for piece in split_script_sentences(value)]
    if not pieces:
        pieces = []
    while len(pieces) < expected:
        fallback = fallbacks[min(len(pieces), len(fallbacks) - 1)]
        pieces.append(clean_sentence(fallback, fallback))
    if len(pieces) > expected:
        kept = pieces[:expected - 1]
        tail = " ".join(piece.rstrip(".!?") for piece in pieces[expected - 1:])
        kept.append(clean_sentence(tail, fallbacks[-1]))
        pieces = kept
    return pieces


def clean_slide_mode(value: object) -> str:
    mode = str(value or "normal").strip().lower()
    return mode if mode in {"normal", "highlight", "traffic-light"} else "normal"


def count_reveal_units_in_blocks(blocks: list[str], mode: str) -> int:
    count = sum(1 for block in blocks if "slide-element" in block)
    if mode == "highlight":
        count += sum(len(re.findall(r'\bhighlightable\b', block)) for block in blocks)
    if mode == "traffic-light":
        count += sum(len(re.findall(r'\blightable\b', block)) for block in blocks)
    return count


def clean_fa_icon(value: object, fallback: str) -> str:
    icon = compact_text(value, 80)
    if "fa-" not in icon:
        return fallback
    if not re.search(r"\bfa-(solid|regular|brands)\b", icon):
        icon = f"fa-solid {icon}"
    return re.sub(r"[^A-Za-z0-9_\- ]+", "", icon).strip() or fallback


def title_from_sentence(sentence: str, fallback: str) -> str:
    text = re.sub(r"[.!?]+$", "", compact_text(sentence, 90))
    words = text.split()
    if len(words) > 7:
        text = " ".join(words[:7])
    return text or fallback


def stable_motion_pack(seed: str) -> str:
    packs = sorted(MOTION_PACKS)
    digest = hashlib.sha256(seed.encode("utf-8", errors="ignore")).hexdigest()
    return packs[int(digest[:8], 16) % len(packs)]


def clean_motion_pack(value: object, seed: str) -> str:
    pack = str(value or "").strip().lower().replace("_", "-")
    return pack if pack in MOTION_PACKS else stable_motion_pack(seed)


def stable_template_pack(seed: str) -> str:
    packs = sorted(TEMPLATE_PACKS)
    digest = hashlib.sha256(f"template|{seed}".encode("utf-8", errors="ignore")).hexdigest()
    return packs[int(digest[:8], 16) % len(packs)]


def clean_template_pack(value: object, seed: str) -> str:
    pack = str(value or "").strip().lower().replace("_", "-")
    return pack if pack in TEMPLATE_PACKS else stable_template_pack(seed)


def stable_visual_template(seed: str) -> str:
    templates = sorted(VISUAL_TEMPLATE_IDS)
    digest = hashlib.sha256(f"visual-template|{seed}".encode("utf-8", errors="ignore")).hexdigest()
    return templates[int(digest[:8], 16) % len(templates)]


def clean_visual_template(value: object, seed: str) -> str:
    template = str(value or "").strip().lower().replace("_", "-")
    if not template or template == "auto":
        return "auto"
    return template if template in VISUAL_TEMPLATE_IDS else "auto"


def visual_template_label(template: str) -> str:
    if str(template or "").strip().lower() == "auto":
        return "Auto"
    return str(VISUAL_TEMPLATES.get(template, {}).get("label") or template or "Auto")


def keyword_match_index(keyword: str, haystack: str) -> int:
    term = normalize_search_text(keyword).strip()
    if not term:
        return -1
    if "." in term or " " in term:
        return haystack.find(term)
    match = re.search(rf"(?<![a-z0-9]){re.escape(term)}(?![a-z0-9])", haystack)
    return match.start() if match else -1


def keyword_matches_text(keyword: str, haystack: str) -> bool:
    return keyword_match_index(keyword, haystack) >= 0


def brand_icon_for_text(text: str) -> str:
    haystack = normalize_search_text(text)
    candidates: list[tuple[int, int, str]] = []
    for rule_index, (keywords, icon) in enumerate(BRAND_ICON_RULES):
        indexes = [keyword_match_index(keyword, haystack) for keyword in keywords]
        indexes = [index for index in indexes if index >= 0]
        if indexes:
            candidates.append((min(indexes), rule_index, icon))
    return min(candidates)[2] if candidates else ""


def local_hero_logo_for_text(text: str) -> tuple[str, str]:
    haystack = normalize_search_text(text)
    candidates: list[tuple[int, int, str, str]] = []
    for rule_index, (keywords, src, alt) in enumerate(LOCAL_HERO_LOGO_RULES):
        indexes = [keyword_match_index(keyword, haystack) for keyword in keywords]
        indexes = [index for index in indexes if index >= 0]
        if indexes:
            candidates.append((min(indexes), rule_index, src, alt))
    if not candidates:
        return "", ""
    _, _, src, alt = min(candidates)
    return src, alt


def brand_icon_matches_text(icon: str, text: str) -> bool:
    normalized_icon = " ".join(str(icon or "").split())
    if not normalized_icon.startswith("fa-brands "):
        return True
    haystack = normalize_search_text(text)
    for keywords, brand_icon in BRAND_ICON_RULES:
        if " ".join(brand_icon.split()) == normalized_icon:
            return any(keyword_matches_text(keyword, haystack) for keyword in keywords)
    return False


def choose_contextual_fa_icon(value: object, context: str, fallback: str) -> str:
    cleaned = clean_fa_icon(value, fallback)
    brand_icon = brand_icon_for_text(context)
    raw_icon = compact_text(value, 80)
    if brand_icon and (not raw_icon or cleaned == fallback or cleaned.startswith("fa-solid ")):
        return brand_icon
    if cleaned.startswith("fa-brands ") and not brand_icon_matches_text(cleaned, context):
        return fallback
    return cleaned


def guess_fa_icon(text: str, fallback: str) -> str:
    brand_icon = brand_icon_for_text(text)
    if brand_icon:
        return brand_icon
    haystack = normalize_search_text(text)
    icon_rules = [
        (("sang tao", "creative", "noi dung", "content"), "fa-solid fa-wand-magic-sparkles"),
        (("lap luan", "reasoning", "suy luan", "logic"), "fa-solid fa-brain"),
        (("tu dong hoa", "automation", "workflow", "quy trinh", "toi uu hoa"), "fa-solid fa-gears"),
        (("bao mat", "privacy", "du lieu", "data", "an toan"), "fa-solid fa-shield-halved"),
        (("money", "coin", "gia", "tien", "doanh thu", "revenue", "sales", "ban hang"), "fa-solid fa-coins"),
        (("video", "short", "tiktok", "reels", "youtube", "kenh", "noi dung"), "fa-solid fa-clapperboard"),
        (("brand", "logo", "thuong hieu", "marketing"), "fa-solid fa-gem"),
        (("data", "du lieu", "thong ke", "analytics", "report"), "fa-solid fa-chart-simple"),
        (("risk", "rui ro", "canh bao", "danger", "khung hoang"), "fa-solid fa-triangle-exclamation"),
        (("health", "suc khoe", "benh", "bac si", "y te"), "fa-solid fa-heart-pulse"),
        (("law", "legal", "luat", "chinh sach", "quy dinh"), "fa-solid fa-scale-balanced"),
        (("energy", "dien", "pin", "nang luong"), "fa-solid fa-bolt"),
        (("food", "nha hang", "coffee", "cafe", "am thuc"), "fa-solid fa-utensils"),
        (("travel", "du lich", "flight", "bay", "dia diem"), "fa-solid fa-plane-departure"),
        (("security", "bao mat", "hack", "scam", "lua dao"), "fa-solid fa-shield-halved"),
        (("growth", "tang truong", "co hoi", "trend", "xu huong"), "fa-solid fa-arrow-trend-up"),
        (("time", "toc do", "nhanh", "deadline", "speed"), "fa-solid fa-gauge-high"),
        (("community", "nguoi dung", "mang xa hoi", "cong dong"), "fa-solid fa-users"),
        (("ai", "model", "agent", "chatgpt", "gemini", "automation", "tu dong"), "fa-solid fa-robot"),
    ]
    for keywords, icon in icon_rules:
        if any(keyword_matches_text(keyword, haystack) for keyword in keywords):
            return icon
    return fallback


def normalize_items(raw_items: object, count: int, sentences: list[str], defaults: list[dict], context_prefix: str = "") -> list[dict]:
    items = raw_items if isinstance(raw_items, list) else []
    normalized: list[dict] = []
    for idx in range(count):
        raw = items[idx] if idx < len(items) and isinstance(items[idx], dict) else {}
        default = defaults[min(idx, len(defaults) - 1)]
        sentence = sentences[min(idx + 1, len(sentences) - 1)] if sentences else default["text"]
        title = compact_text(raw.get("title") or raw.get("label") or raw.get("name") or "", 52)
        text = compact_text(raw.get("text") or raw.get("body") or raw.get("description") or "", 120)
        icon_context = " ".join([title, text, sentence])
        icon_fallback = guess_fa_icon(icon_context, default["icon"])
        normalized.append(
            {
                "title": title or title_from_sentence(sentence, default["title"]),
                "text": text or sentence.rstrip(".!?"),
                "icon": choose_contextual_fa_icon(raw.get("icon"), icon_context, icon_fallback),
            }
        )
    return normalized


def normalize_reveal_blocks(value: object) -> list[str]:
    if not isinstance(value, list):
        return []
    blocks: list[str] = []
    for item in value[:8]:
        if not isinstance(item, str):
            continue
        block = item.strip()
        if "slide-element" not in block:
            continue
        block = re.sub(r"(?is)<script[^>]*>.*?</script>", "", block)
        block = re.sub(r"(?is)<iframe[^>]*>.*?</iframe>", "", block)
        block = re.sub(r"\son[a-zA-Z]+\s*=\s*(['\"]).*?\1", "", block)
        blocks.append(block)
    return blocks


def normalize_reveal_blocks_for_slide(value: object, mode: str, sentence_count: int) -> list[str]:
    blocks = normalize_reveal_blocks(value)
    if not blocks:
        return []
    if count_reveal_units_in_blocks(blocks, mode) != sentence_count:
        return []
    if sum(len(re.sub(r"<[^>]+>", " ", block)) for block in blocks) > 720:
        return []
    return blocks


def count_class_in_blocks(blocks: list[str], class_name: str) -> int:
    return sum(len(re.findall(rf'\b{re.escape(class_name)}\b', block)) for block in blocks)


def block_has_animation_class(block: str) -> bool:
    return bool(re.search(r'\bslide-element\b(?=[^>]*\b(fade-up|scale-in)\b)', block))


SEMANTIC_STOPWORDS = {
    "dang", "dung", "day", "mot", "nhung", "va", "voi", "cho", "cua", "cac", "nhung",
    "trong", "ngoai", "khong", "duoc", "la", "thi", "khi", "neu", "nen", "nay", "kia",
    "that", "su", "hien", "tai", "tieo", "theo", "slide", "cau",
}


def html_text_for_semantic(blocks: list[str]) -> str:
    text = " ".join(blocks)
    text = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", text)
    text = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", text)
    text = re.sub(r"<[^>]+>", " ", text)
    return normalize_search_text(html.unescape(text))


def sentence_keywords(sentence: str) -> list[str]:
    normalized = normalize_search_text(sentence)
    words = re.findall(r"[a-z0-9]{4,}", normalized)
    return [word for word in words if word not in SEMANTIC_STOPWORDS][:8]


def reveal_blocks_semantically_match(blocks: list[str], sentences: list[str]) -> bool:
    haystack = html_text_for_semantic(blocks)
    for sentence in sentences:
        keywords = sentence_keywords(sentence)
        if not keywords:
            continue
        hits = sum(1 for keyword in keywords if keyword in haystack)
        needed = 1 if len(keywords) == 1 else 2
        if hits < needed:
            return False
    return True


def normalize_workflow_reveal_blocks(value: object, slide_index: int, mode: str, sentences: list[str]) -> list[str]:
    sentence_count = len(sentences)
    blocks = normalize_reveal_blocks_for_slide(value, mode, sentence_count)
    if not blocks:
        return []
    if any(not block_has_animation_class(block) for block in blocks):
        return []

    slide_elements = count_class_in_blocks(blocks, "slide-element")
    highlightables = count_class_in_blocks(blocks, "highlightable")
    lightables = count_class_in_blocks(blocks, "lightable")

    if slide_index == 3:
        if mode != "highlight" or len(blocks) != 1 or slide_elements != 1 or highlightables != 4:
            return []
        if "core-module-grid" not in blocks[0] and "workflow-grid" not in blocks[0]:
            return []
    elif slide_index == 4:
        if mode != "traffic-light" or len(blocks) != 1 or slide_elements != 1 or lightables != 3:
            return []
        if "risk-cards-container" not in blocks[0]:
            return []
        if not all(f'data-light-color="{color}"' in blocks[0] for color in ("red", "yellow", "green")):
            return []
    elif slide_index == 6:
        if mode != "normal" or len(blocks) != 2 or slide_elements != 2 or highlightables or lightables:
            return []
        if "conclusion-box" not in blocks[0] or "source-tag" not in blocks[1]:
            return []
    else:
        if mode != "normal" or slide_elements != sentence_count or highlightables or lightables:
            return []
    if not reveal_blocks_semantically_match(blocks, sentences):
        return []
    return blocks


def sanitize_style_css_append(value: object) -> str:
    if not isinstance(value, str):
        return ""
    css = value.strip()
    if not css:
        return ""
    css = css[:12_000]
    css = re.sub(r"(?is)<\/?style[^>]*>", "", css)
    css = re.sub(r"(?is)<script[^>]*>.*?</script>", "", css)
    css = re.sub(r"(?im)^\s*@import\b.*?;\s*", "", css)
    css = re.sub(r"(?is)url\s*\([^)]*\)", "none", css)
    css = re.sub(r"(?is)expression\s*\([^)]*\)", "", css)
    css = re.sub(r"(?is)(:root|body|\.main-wrapper|\.slide-container|\.slide|\.slide-content|\.hero-content|\.kinetic-grid)\s*\{.*?\}", "", css)
    css = re.sub(r"(?is)font-family\s*:[^;{}]+;", "", css)
    css = css.replace("javascript:", "")
    if not css.strip():
        return ""
    return "\n\n/* AI Builder workflow custom visual CSS */\n" + css.strip() + "\n"


def clean_color(value: object, fallback: str) -> str:
    color = str(value or "").strip()
    return color if re.fullmatch(r"#[0-9A-Fa-f]{6}", color) else fallback


def clean_choice(value: object, valid: set[str], fallback: str) -> str:
    item = str(value or "").strip().lower()
    return item if item in valid else fallback


def normalize_audio_choices(value: object, valid: set[str], fallback: list[str], count: int = AI_SLIDE_COUNT) -> list[str]:
    items = value if isinstance(value, list) else []
    cleaned = [clean_choice(item, valid, fallback[min(i, len(fallback) - 1)]) for i, item in enumerate(items[:count])]
    while len(cleaned) < count:
        cleaned.append(fallback[len(cleaned) % len(fallback)])
    return cleaned


def template_terms_allowed(payload: dict, source_text: str) -> bool:
    context = " ".join(
        [
            str(payload.get("idea") or ""),
            str(payload.get("source_url") or ""),
            str(payload.get("project_name") or ""),
            source_text[:5000],
        ]
    ).lower()
    return "openclaw" in context or "open claw" in context


def sanitize_template_leaks(spec: dict, payload: dict, source_text: str) -> dict:
    if template_terms_allowed(payload, source_text):
        return spec

    safe_title = compact_text(payload.get("idea") or payload.get("project_name") or "Câu chuyện đáng chú ý", 86)
    project = spec.get("project") if isinstance(spec.get("project"), dict) else {}
    project_title = str(project.get("title") or safe_title)

    if re.search(r"(?i)\bopen\s*claw\b|\bopenclaw\b|\bescbase\b", project_title):
        project_title = safe_title
        project["title"] = project_title
        project["slug"] = slugify_project_name(str(payload.get("project_name") or project_title))

    def clean_value(value: object) -> object:
        if isinstance(value, str):
            replacement_title = project_title or safe_title
            text = re.sub(r"(?i)\bopen\s*claw\b|\bopenclaw\b", replacement_title, value)
            text = re.sub(r"(?i)\bclawhub\b", "nền tảng cũ", text)
            text = re.sub(r"(?i)\bescbase\b", "brand", text)
            return text
        if isinstance(value, list):
            return [clean_value(item) for item in value]
        if isinstance(value, dict):
            return {key: clean_value(item) for key, item in value.items()}
        return value

    return clean_value(spec)  # type: ignore[return-value]


def normalize_ai_spec(raw_spec: dict, payload: dict) -> dict:
    project_raw = raw_spec.get("project") if isinstance(raw_spec.get("project"), dict) else {}
    slides_raw = raw_spec.get("slides") if isinstance(raw_spec.get("slides"), list) else []
    idea = compact_text(payload.get("idea"), 180)
    source_url = str(payload.get("source_url") or "").strip()
    requested_name = compact_text(payload.get("project_name"), 96)
    source_label = compact_text(project_raw.get("source_label"), 90)
    if not source_label and source_url:
        source_label = urlparse(source_url).netloc or source_url[:90]

    project_title = compact_text(project_raw.get("title") or idea or "Video AI Builder", 86)
    project_slug = slugify_project_name(requested_name or project_raw.get("slug") or project_title)
    requested_workflow = clean_workflow_profile(payload.get("workflow_pack") or payload.get("workflow_profile") or project_raw.get("workflow_pack") or raw_spec.get("workflow_pack"))
    workflow_profile = requested_workflow or stable_workflow_profile(f"{project_title}|{source_url}|{idea}")
    workflow_defaults = WORKFLOW_PROFILES.get(workflow_profile, {})
    requested_visual_template = str(payload.get("visual_template") or "").strip().lower().replace("_", "-")
    if requested_visual_template == "auto":
        visual_template_source = "auto"
    elif requested_visual_template in VISUAL_TEMPLATE_IDS:
        visual_template_source = requested_visual_template
    else:
        visual_template_source = project_raw.get("visual_template") or raw_spec.get("visual_template") or workflow_defaults.get("visual_template")
    visual_template = clean_visual_template(visual_template_source, f"{project_title}|{source_url}|{idea}|{workflow_profile}")
    visual_defaults = VISUAL_TEMPLATES.get(visual_template, {})
    requested_template = str(payload.get("template_pack") or "").strip().lower().replace("_", "-")
    requested_motion = str(payload.get("motion_pack") or "").strip().lower().replace("_", "-")
    template_source = requested_template if requested_template in TEMPLATE_PACKS else project_raw.get("template_pack") or raw_spec.get("template_pack") or workflow_defaults.get("template") or visual_defaults.get("template_pack")
    motion_source = requested_motion if requested_motion in MOTION_PACKS else project_raw.get("motion_pack") or raw_spec.get("motion_pack") or workflow_defaults.get("motion") or visual_defaults.get("motion")
    topic_context = " ".join([idea, source_url, requested_name, project_title, source_label, workflow_profile_label(workflow_profile)])

    project = {
        "title": project_title,
        "slug": project_slug,
        "description": compact_text(project_raw.get("description") or f"Video ve {project_title}", 160),
        "source_label": source_label or "AI Builder",
        "workflow_pack": workflow_profile,
        "visual_template": visual_template,
        "bgm": clean_choice(project_raw.get("bgm"), VALID_BGMS, "ambient"),
        "template_pack": clean_template_pack(template_source, f"{project_title}|{source_url}|{idea}"),
        "motion_pack": clean_motion_pack(motion_source, f"{project_title}|{source_url}|{idea}"),
        "theme": {
            "primary": clean_color((project_raw.get("theme") or {}).get("primary") if isinstance(project_raw.get("theme"), dict) else "", "#00e676"),
            "accent": clean_color((project_raw.get("theme") or {}).get("accent") if isinstance(project_raw.get("theme"), dict) else "", "#ffab40"),
            "bg_dark": clean_color((project_raw.get("theme") or {}).get("bg_dark") if isinstance(project_raw.get("theme"), dict) else "", "#030807"),
        },
    }

    fallback_titles = [
        project_title,
        "Vấn đề thật sự nằm ở đâu?",
        "Cơ chế phía sau câu chuyện",
        "Bốn điểm đáng nhớ",
        "Ba tín hiệu cần để ý",
        "Bài học cho người xem",
        "Chốt lại",
    ]
    fallback_sentences = [
        [f"{project_title} đang có một chi tiết rất đáng chú ý"],
        ["Điểm đầu tiên là câu chuyện không đơn giản như vẻ ngoài", "Có một thay đổi đang kéo cả hệ thống đi theo", "Và đây là lý do nó đáng để xem đến cuối"],
        ["Cơ chế thật sự nằm ở lớp vận hành phía sau", "Khi dữ liệu đổi nhịp, quyết định cũng đổi theo", "Phần khó nhất là nhìn ra tín hiệu trước đám đông", "Đó là lúc lợi thế bắt đầu xuất hiện"],
        ["Bốn điểm cốt lõi nằm ở đây", "Điểm một là thứ kéo sự chú ý ban đầu", "Điểm hai là tác động trực tiếp tới người dùng", "Điểm ba là rủi ro nếu bỏ qua", "Điểm bốn là cơ hội để hành động sớm"],
        ["Nhưng câu chuyện nào cũng có mặt cần kiểm tra", "Tín hiệu đỏ là thứ dễ gây hiểu nhầm", "Tín hiệu vàng là phần cần theo dõi thêm", "Tín hiệu xanh là cơ hội rõ nhất hiện tại"],
        ["Bài học lớn không nằm ở bề mặt", "Người đi trước sẽ nhìn vào hệ quả dài hạn", "Người đi sau thường chỉ thấy kết quả cuối", "Vì vậy tốc độ ra quyết định mới là lợi thế"],
        ["Chốt lại, đây không chỉ là một xu hướng nhỏ mà là tín hiệu đáng theo dõi", "Follow kênh để cập nhật những câu chuyện giá trị tiếp theo"],
    ]

    slide_defaults = [
        [{"title": "Tín hiệu mới", "text": project_title, "icon": "fa-solid fa-bolt"}],
        [{"title": "Bề nổi", "text": "Điều ai cũng thấy", "icon": "fa-solid fa-eye"}, {"title": "Điểm ngoặt", "text": "Điều đang thay đổi", "icon": "fa-solid fa-arrow-trend-up"}],
        [{"title": "Dữ liệu", "text": "Nguồn tín hiệu", "icon": "fa-solid fa-database"}, {"title": "Tốc độ", "text": "Nhịp lan truyền", "icon": "fa-solid fa-gauge-high"}, {"title": "Kết quả", "text": "Tác động cuối", "icon": "fa-solid fa-chart-line"}],
        [{"title": "01", "text": "Luận điểm chính", "icon": "fa-solid fa-star"}, {"title": "02", "text": "Cơ chế", "icon": "fa-solid fa-gears"}, {"title": "03", "text": "Rủi ro", "icon": "fa-solid fa-triangle-exclamation"}, {"title": "04", "text": "Cơ hội", "icon": "fa-solid fa-rocket"}],
        [{"title": "Đỏ", "text": "Rủi ro cần tránh", "icon": "fa-solid fa-xmark"}, {"title": "Vàng", "text": "Điểm cần theo dõi", "icon": "fa-solid fa-triangle-exclamation"}, {"title": "Xanh", "text": "Cơ hội rõ ràng", "icon": "fa-solid fa-check"}],
        [{"title": "Bài học 1", "text": "Nhìn sâu hơn bề mặt", "icon": "fa-solid fa-lightbulb"}, {"title": "Bài học 2", "text": "Ra quyết định sớm", "icon": "fa-solid fa-compass"}, {"title": "Bài học 3", "text": "Biến tín hiệu thành hành động", "icon": "fa-solid fa-bullseye"}],
        [{"title": "CTA", "text": "Theo dõi kênh", "icon": "fa-solid fa-bell"}],
    ]

    expected_counts = [1, 3, 4, 5, 4, 4, 2]
    workflow_modes = ["normal", "normal", "normal", "highlight", "traffic-light", "normal", "normal"]
    slides = []
    for idx in range(AI_SLIDE_COUNT):
        raw = slides_raw[idx] if idx < len(slides_raw) and isinstance(slides_raw[idx], dict) else {}
        mode = workflow_modes[idx]
        title = compact_text(raw.get("title") or fallback_titles[idx], 76)
        sentences = fit_script_sentences(
            raw.get("sentences") or raw.get("script") or raw.get("voiceover"),
            expected_counts[idx],
            fallback_sentences[idx],
        )
        safe_blocks = normalize_workflow_reveal_blocks(raw.get("reveal_blocks"), idx, mode, sentences)
        slide = {
            "title": title,
            "subtitle": compact_text(raw.get("subtitle") or raw.get("caption") or "", 92),
            "sentences": sentences,
            "reveal_blocks": safe_blocks,
            "mode": mode,
            "icon": choose_contextual_fa_icon(
                raw.get("icon"),
                " ".join([title, " ".join(sentences)]),
                guess_fa_icon(" ".join([title, " ".join(sentences)]), slide_defaults[idx][0]["icon"]),
            ),
        }
        if idx == 0:
            chips = raw.get("chips") if isinstance(raw.get("chips"), list) else []
            slide["chips"] = [compact_text(item, 24) for item in chips[:3] if compact_text(item, 24)]
            while len(slide["chips"]) < 3:
                slide["chips"].append(["Hook", "Insight", "2026"][len(slide["chips"])])
        elif idx in {1, 2}:
            slide["cards"] = normalize_items(raw.get("cards") or raw.get("items"), min(3, max(1, len(sentences))), sentences, slide_defaults[idx], " ".join([topic_context, title]))
        elif idx == 3:
            slide["modules"] = normalize_items(raw.get("modules") or raw.get("cards") or raw.get("items"), min(4, max(1, len(sentences))), sentences, slide_defaults[idx], " ".join([topic_context, title]))
        elif idx == 4:
            slide["risks"] = normalize_items(raw.get("risks") or raw.get("cards") or raw.get("items"), min(3, max(1, len(sentences))), sentences, slide_defaults[idx], " ".join([topic_context, title]))
        elif idx == 5:
            slide["messages"] = normalize_items(raw.get("messages") or raw.get("cards") or raw.get("items"), min(3, max(1, len(sentences))), sentences, slide_defaults[idx], " ".join([topic_context, title]))
        slides.append(slide)

    return {
        "project": project,
        "slides": slides,
        "slideTransitions": normalize_audio_choices(raw_spec.get("slideTransitions") or raw_spec.get("transitions"), VALID_TRANSITIONS, ["dramatic", "bass", "sweep", "rise", "alarm", "chord", "minimal"], AI_SLIDE_COUNT),
        "slideReveals": normalize_audio_choices(raw_spec.get("slideReveals") or raw_spec.get("reveals"), VALID_REVEALS, ["sparkle", "pop", "blip", "bubble", "tick", "snap", "bell"], AI_SLIDE_COUNT),
        "style_css_append": sanitize_style_css_append(raw_spec.get("style_css_append") or raw_spec.get("custom_css")),
    }


def build_ai_builder_prompt(payload: dict, source_text: str, workflow_text: str, validation_output: str = "", previous_spec: dict | None = None) -> str:
    idea = compact_text(payload.get("idea"), 900)
    source_url = str(payload.get("source_url") or "").strip()
    requested_workflow = clean_workflow_profile(payload.get("workflow_pack") or payload.get("workflow_profile"))
    workflow_label = workflow_profile_label(requested_workflow) if requested_workflow else "Auto"
    requested_visual_template = str(payload.get("visual_template") or "auto").strip().lower().replace("_", "-") or "auto"
    visual_template_options = ", ".join(f"{key} ({data['label']})" for key, data in VISUAL_TEMPLATES.items())
    requested_template = str(payload.get("template_pack") or "auto").strip().lower() or "auto"
    requested_motion = str(payload.get("motion_pack") or "auto").strip().lower() or "auto"
    schema = {
        "project": {
            "title": "Ten video ngan gon",
            "slug": "ten-project-khong-dau",
            "description": "Mo ta 1 cau",
            "source_label": "Nguon ngan gon",
            "workflow_pack": "ai-news",
            "visual_template": "broadcast-signal",
            "bgm": "ambient",
            "template_pack": "casefile",
            "motion_pack": "iceberg",
            "theme": {"primary": "#00e676", "accent": "#ffab40", "bg_dark": "#030807"},
        },
        "slides": [
            {
                "mode": "normal",
                "sentences": ["Dung 1 cau."],
                "reveal_blocks": [
                    "<div class=\"slide-element fade-up\"><div class=\"hero-orbit\">...</div><h1 class=\"title-main\">Slide 1</h1></div>"
                ]
            },
            {
                "mode": "normal",
                "sentences": ["Cau 1.", "Cau 2.", "Cau 3."],
                "reveal_blocks": [
                    "<div class=\"slide-element fade-up\"><h2 class=\"slide-title\">...</h2><div class=\"flow-diagram\">...</div></div>",
                    "<div class=\"slide-element scale-in\"><div class=\"info-card\">...</div></div>",
                    "<div class=\"slide-element scale-in\"><div class=\"info-card\">...</div></div>"
                ]
            },
            {
                "mode": "normal",
                "sentences": ["Cau 1.", "Cau 2.", "Cau 3.", "Cau 4."],
                "reveal_blocks": [
                    "<div class=\"slide-element fade-up\"><h2 class=\"slide-title\">...</h2></div>",
                    "<div class=\"slide-element scale-in\"><div class=\"info-unit\">...</div></div>",
                    "<div class=\"slide-element scale-in\"><div class=\"info-unit\">...</div></div>",
                    "<div class=\"slide-element scale-in\"><div class=\"info-unit\">...</div></div>"
                ]
            }
        ],
        "slideTransitions": ["dramatic", "bass", "sweep", "rise", "alarm", "chord", "minimal"],
        "slideReveals": ["sparkle", "pop", "blip", "bubble", "tick", "snap", "bell"],
        "style_css_append": "Chi CSS custom append cuoi style.css, khong @import, khong url(), khong global font-family.",
    }
    repair_note = ""
    if validation_output or previous_spec:
        repair_note = f"""

DAY LA LAN SUA LOI. Validation hien tai:
{validation_output[:4000]}

JSON truoc do:
{json.dumps(previous_spec or {}, ensure_ascii=False)[:8000]}
"""
    return f"""
Ban la AI Builder noi bo cua Avrothix Studio. Nhiem vu: doc workflow chuan, tao noi dung video web tieng Viet, sau do tra ve DUY NHAT JSON hop le.

QUY TAC KHONG DUOC PHA:
- Workflow ben duoi la nao cua he thong. Tat ca y tuong phai di theo workflow.
- TUYET DOI KHONG override workflow goc bang workflow pack, visual template, style rieng, hay thoi quen san co.
- Khong dong cham provider voice/TTS. Voice chi doc lai text trong script.
- Tao DUNG 7 slide, khong it hon va khong nhieu hon.
- So cau voiceover bat buoc theo tung slide la: [1, 3, 4, 5, 4, 4, 2].
- Cau truc workflow bat buoc: Slide 4 luon la `data-mode="highlight"` voi 1 `.slide-element` + 4 `.highlightable`; Slide 5 luon la `data-mode="traffic-light"` voi 1 `.slide-element` + 3 `.lightable`; Slide 7 luon co 2 reveal units.
- Neu kich ban dai, tom tat/thau gom y thay vi tao them slide. Khong nhoi qua nhieu chu vao mot slide.
- Moi phan tu trong "sentences" phai la 1 cau doc ngan, uu tien duoi 22 tu.
- Text hien tren visual phai la cum ngan/keyword, khong nhet nguyen cau voiceover dai vao card. Moi label nen duoi 5 tu, moi body visual duoi 8 tu.
- Moi phan tu trong `reveal_blocks` phai la 1 chuoi HTML hoan chinh bat dau bang `<div class="slide-element fade-up">` (cho block dau tien) hoac `<div class="slide-element scale-in">` (cho cac block sau).
- Bat buoc uu tien class/component co san trong template goc: `hero-orbit`, `flow-diagram`, `mock-terminal`, `model-badge-card`, `speed-gauge`, `perf-compare`, `cpu-chip`, `stream-visual`, `core-module-grid`, `core-module highlightable`, `risk-cards-container`, `risk-card lightable`, `conclusion-box`, `source-tag`.
- `reveal_blocks` duoc phep sang tao, nhung phai dung cau truc DOM cua workflow va moi reveal phai khop Y NGHIA voi cau voiceover cung thu tu.
- CSS custom chi duoc de trong `style_css_append`, append cuoi `style.css`; khong dung @import/url/font-family global, khong sua safe-zone, khong doi engine JS.
- FONT va MAU SAC phai theo workflow: giu font cua template goc; mau chi set qua `project.theme` (`--primary`, `--primary-light`, `--accent`, `--bg-dark`) va CSS custom dung `var(--primary)`, `var(--accent)`, `var(--success)`.
- Uu tien DOM gon, can doi, icon dung ngu canh. Tranh icon qua lon hoac dat lech lam bo cuc mat can bang.
- Slide 1 phai bam template goc: neu chu de la OpenClaw/Open Claw thi dung `<div class="hero-core hero-core-img"><img src="image.png" ... class="hero-core-image" /></div>` thay vi FontAwesome icon generic.
- Dam bao SỐ CÂU VOICEOVER (`sentences`) KHỚP VỚI SỐ REVEAL UNITS. (1 slide-element = 1 reveal. Trong mode highlight, 1 highlightable = 1 reveal. Trong traffic-light, 1 lightable = 1 reveal).
- `slideTransitions` va `slideReveals` phai co dung 7 item.
- Visual/icon phai lien quan truc tiep toi noi dung tung slide. Khi nhac truc tiep toi brand, uu tien FontAwesome brand icon.
- Neu Visual template user chon la `auto`, phai de `project.visual_template` = `auto`; AUTO la design mac dinh da duoc khoa, khong tu doi sang template khac.
- Neu user chon mot Visual template cu the, phai de dung ID do trong `project.visual_template` de he thong copy folder visual tuong ung.
- Chon "template_pack" theo loai cau chuyen, KHONG lap lai may moc: cinematic, casefile, commerce, newsroom, blueprint, mythbuster.
- Chon "motion_pack" theo insight cua video: orbit, iceberg, gravity, fracture, radar, hoac timeline. Moi video nen co cam giac motion khac nhau.
- Neu user chon motion cu the khac auto, phai uu tien motion do. Neu user de auto, hay chon motion phu hop noi dung.
- Workflow goc la nen tang bat buoc. Bat ky lua chon workflow pack / visual template nao chi duoc dung de chon chu de noi dung, KHONG duoc lam sai font, mau, safe-zone, mode, reveal order, JS engine trong `worfklow.md`.
- Khong chen markdown, khong giai thich ngoai JSON. Mảng `reveal_blocks` phải chứa HTML hợp lệ, không chứa ký tự xuống dòng bị lỗi cú pháp JSON.

JSON schema can tra ve:
{json.dumps(schema, ensure_ascii=False, indent=2)}

Y tuong user:
{idea or "(khong co, hay dua vao URL/source)"}

URL nguon:
{source_url or "(khong co)"}

Template user chon:
{requested_template}

Motion user chon:
{requested_motion}

Workflow pack dang dung:
{workflow_label} ({requested_workflow or "auto"})

Visual template user chon:
{requested_visual_template}

Noi dung nguon da doc:
{source_text or "(khong co noi dung nguon)"}

WORKFLOW CHUAN:
{workflow_text}
{repair_note}
""".strip()


def bgm_options_html(selected: str) -> str:
    labels = {"ambient": "Ambient", "cinematic": "Cinematic", "lofi": "Lo-fi", "piano": "Piano", "dark": "Dark", "none": "Tắt"}
    return "".join(
        f'<option value="{key}"{" selected" if key == selected else ""}>{html.escape(label)}</option>'
        for key, label in labels.items()
    )


def slide_title_html(title: str) -> str:
    words = compact_text(title, 70).split()
    if len(words) <= 3:
        return html.escape(" ".join(words))
    mid = max(2, len(words) // 2)
    return f'{html.escape(" ".join(words[:mid]))}<br/><span class="gradient-text">{html.escape(" ".join(words[mid:]))}</span>'


def render_workflow_slide_blocks(slide_data: dict, slide_idx: int, source_label: str) -> str:
    e = html.escape

    sentences = [compact_text(sentence, 170) for sentence in (slide_data.get("sentences") or [""])]
    title = compact_text(slide_data.get("title") or title_from_sentence(sentences[0] if sentences else "", "Slide"), 76)
    base_icon = str(slide_data.get("icon") or "fa-solid fa-bolt")

    def sent(index: int) -> str:
        if index < len(sentences):
            return sentences[index]
        return sentences[-1] if sentences else title

    def visual_text(text: str, fallback: str = "Insight", max_words: int = 7, max_chars: int = 54) -> str:
        label = re.sub(r"[.!?]+$", "", compact_text(text, max_chars * 2)).strip()
        words = label.split()
        if len(words) > max_words:
            label = " ".join(words[:max_words])
        label = compact_text(label, max_chars).strip(" ,;:-")
        return label or fallback

    def clean_label(text: str, fallback: str = "Insight") -> str:
        return visual_text(text, fallback, 5, 38)

    def clean_body(text: str, fallback: str = "Chi tiết") -> str:
        return visual_text(text, fallback, 8, 62)

    def icon_for(text: str, fallback: str = "") -> str:
        return e(guess_fa_icon(text, fallback or base_icon), quote=True)

    def item_text(items: object, index: int, fallback: str) -> tuple[str, str, str]:
        if isinstance(items, list) and index < len(items) and isinstance(items[index], dict):
            raw = items[index]
            item_title = clean_label(raw.get("title") or raw.get("label") or "", "")
            item_body = clean_body(raw.get("text") or raw.get("body") or raw.get("description") or fallback)
            item_icon = clean_fa_icon(raw.get("icon"), guess_fa_icon(f"{item_title} {item_body}", base_icon))
            return item_title or clean_label(item_body), item_body, item_icon
        return clean_label(fallback), clean_body(fallback), guess_fa_icon(fallback, base_icon)

    def title_html() -> str:
        return slide_title_html(visual_text(title, "Slide", 7, 62))

    if slide_idx == 0:
        chips = slide_data.get("chips") if isinstance(slide_data.get("chips"), list) else []
        chip_values = [compact_text(chip, 24) for chip in chips[:3] if compact_text(chip, 24)]
        while len(chip_values) < 3:
            chip_values.append(["Hook", "Insight", "2026"][len(chip_values)])
        hero_logo_src, hero_logo_alt = local_hero_logo_for_text(" ".join([title, *sentences]))
        hero_core = (
            f'<div class="hero-core hero-core-img"><img src="{e(hero_logo_src, quote=True)}" alt="{e(hero_logo_alt or title, quote=True)}" class="hero-core-image" /></div>'
            if hero_logo_src
            else f'<div class="hero-core"><i class="{icon_for(sent(0))}"></i></div>'
        )
        return f"""
          <div class="slide-element fade-up">
            <div class="hero-orbit">
              <div class="orbit-ring ring-a"></div><div class="orbit-ring ring-b"></div>
              {hero_core}
              <span class="orbit-chip chip-slack">{e(chip_values[0])}</span><span class="orbit-chip chip-docs">{e(chip_values[1])}</span><span class="orbit-chip chip-sheets">{e(chip_values[2])}</span>
            </div>
            <h1 class="title-main title-shimmer title-glitch"><span class="gradient-text">{title_html()}</span></h1>
            <p class="hero-caption">{e(clean_body(sent(0)))}</p>
          </div>"""

    if slide_idx == 1:
        card_a = item_text(slide_data.get("cards"), 0, sent(1))
        card_b = item_text(slide_data.get("cards"), 1, sent(2))
        return f"""
          <div class="slide-element fade-up">
            <h2 class="slide-title">{title_html()}</h2>
            <div class="flow-diagram">
              <div class="flow-node flow-old"><i class="{icon_for(sent(0), 'fa-solid fa-circle-question')}"></i><span>{e(clean_label(sent(0), 'Bề nổi'))}</span><div class="flow-strike"></div></div>
              <div class="flow-arrow"><i class="fa-solid fa-arrow-right-long"></i></div>
              <div class="flow-node flow-new"><i class="{icon_for(sent(1), 'fa-solid fa-arrow-trend-up')}"></i><span>{e(clean_label(sent(1), 'Điểm ngoặt'))}</span><div class="flow-glow"></div></div>
            </div>
            <p class="perf-caption">{e(clean_body(sent(0)))}</p>
          </div>
          <div class="slide-element scale-in">
            <div class="mock-terminal">
              <div class="terminal-bar"><span class="td red"></span><span class="td yellow"></span><span class="td green"></span><span class="terminal-title">{e(card_a[0])}</span></div>
              <div class="terminal-body">
                <code class="terminal-line"><span class="t-prompt">&gt;</span> <span class="t-cmd typing-anim">{e(card_a[1])}</span></code>
                <code class="terminal-line t-output"><span class="t-success">✓</span> {e(clean_label(sent(1), 'đã rõ tín hiệu'))}</code>
              </div>
            </div>
          </div>
          <div class="slide-element scale-in">
            <div class="model-badge-card">
              <div class="model-icon"><i class="{e(card_b[2], quote=True)}"></i></div>
              <div class="model-info"><span class="model-name">{e(card_b[0])}</span><span class="model-provider">{e(card_b[1])}</span></div>
              <div class="model-default-tag">KEY</div>
            </div>
          </div>"""

    if slide_idx == 2:
        return f"""
          <div class="slide-element fade-up">
            <div class="speed-gauge"><div class="gauge-arc"></div><div class="gauge-needle"></div><div class="gauge-center"><i class="{icon_for(sent(0), 'fa-solid fa-gauge-high')}"></i></div></div>
            <h2 class="slide-title">{title_html()}</h2>
            <p class="perf-caption">{e(clean_body(sent(0)))}</p>
          </div>
          <div class="slide-element scale-in">
            <div class="perf-compare">
              <div class="perf-row"><span class="perf-label">Before</span><div class="perf-bar-track"><div class="perf-bar perf-slow"></div></div><span class="perf-time" data-count-to="3.2">0.0s</span></div>
              <div class="perf-row"><span class="perf-label">After</span><div class="perf-bar-track"><div class="perf-bar perf-fast"></div></div><span class="perf-time" data-count-to="0.8">0.0s</span></div>
              <p class="perf-caption"><strong>{e(clean_label(sent(1), 'Tín hiệu'))}</strong> {e(clean_body(sent(1)))}</p>
            </div>
          </div>
          <div class="slide-element scale-in">
            <div class="cpu-chip"><div class="chip-body"><div class="chip-pins left"></div><div class="chip-core"><i class="{icon_for(sent(2), 'fa-solid fa-microchip')}"></i><span>CORE</span></div><div class="chip-pins right"></div></div><p class="chip-label">{e(clean_body(sent(2)))}</p></div>
          </div>
          <div class="slide-element scale-in">
            <div class="stream-visual"><div class="stream-pipe"><div class="stream-data d1"></div><div class="stream-data d2"></div><div class="stream-data d3"></div></div><div class="stream-status"><i class="{icon_for(sent(3), 'fa-solid fa-check-circle')}"></i> Insight</div><p class="stream-caption">{e(clean_body(sent(3)))}</p></div>
          </div>"""

    if slide_idx == 3:
        modules = [item_text(slide_data.get("modules"), i, sent(i + 1)) for i in range(4)]
        module_html = "\n".join(
            f"""              <div class="core-module highlightable">
                <div class="module-icon"><div class="module-ring"></div><i class="{e(icon, quote=True)}"></i></div>
                <div class="module-info"><span>{i + 1:02d}</span><p>{e(label)}</p></div>
              </div>"""
            for i, (label, _body, icon) in enumerate(modules)
        )
        return f"""
          <div class="slide-element fade-up">
            <div class="icon-badge icon-badge-large icon-badge-accent"><i class="{icon_for(sent(0), 'fa-solid fa-screwdriver-wrench')}"></i></div>
            <h2 class="slide-title">{title_html()}</h2>
            <p class="perf-caption">{e(clean_body(sent(0)))}</p>
            <div class="core-module-grid">
{module_html}
            </div>
          </div>"""

    if slide_idx == 4:
        colors = ["red", "yellow", "green"]
        risks = [item_text(slide_data.get("risks"), i, sent(i + 1)) for i in range(3)]
        risk_html = "\n".join(
            f"""              <div class="risk-card lightable" data-light-color="{colors[i]}">
                <div class="risk-icon"><i class="{e(icon, quote=True)}"></i></div>
                <div class="risk-text"><strong>{e(label)}</strong><span>{e(body)}</span></div>
              </div>"""
            for i, (label, body, icon) in enumerate(risks)
        )
        return f"""
          <div class="slide-element fade-up">
            <div class="icon-badge icon-badge-large icon-badge-danger"><i class="{icon_for(sent(0), 'fa-solid fa-triangle-exclamation')}"></i></div>
            <h2 class="slide-title">{title_html()}</h2>
            <p class="perf-caption">{e(clean_body(sent(0)))}</p>
            <div class="risk-cards-container">
{risk_html}
            </div>
          </div>"""

    if slide_idx == 5:
        msg_a = item_text(slide_data.get("messages"), 0, sent(1))
        msg_b = item_text(slide_data.get("messages"), 1, sent(2))
        msg_c = item_text(slide_data.get("messages"), 2, sent(3))
        return f"""
          <div class="slide-element fade-up">
            <div class="icon-badge icon-badge-large icon-badge-purple"><i class="{icon_for(sent(0), 'fa-solid fa-lightbulb')}"></i></div>
            <h2 class="slide-title">{title_html()}</h2>
            <div class="quote-box"><i class="fa-solid fa-quote-left"></i><p>{e(clean_body(sent(0)))}</p></div>
          </div>
          <div class="slide-element scale-in"><div class="info-card card-info"><div class="card-icon"><i class="{e(msg_a[2], quote=True)}"></i></div><p><strong>{e(msg_a[0])}</strong><span>{e(msg_a[1])}</span></p></div></div>
          <div class="slide-element scale-in"><div class="info-card card-warning"><div class="card-icon"><i class="{e(msg_b[2], quote=True)}"></i></div><p><strong>{e(msg_b[0])}</strong><span>{e(msg_b[1])}</span></p></div></div>
          <div class="slide-element scale-in"><div class="info-card card-success"><div class="card-icon"><i class="{e(msg_c[2], quote=True)}"></i></div><p><strong>{e(msg_c[0])}</strong><span>{e(msg_c[1])}</span></p></div></div>"""

    return f"""
          <div class="slide-element fade-up">
            <div class="icon-badge icon-badge-large icon-badge-success"><i class="{icon_for(sent(0), 'fa-solid fa-flag-checkered')}"></i></div>
            <h2 class="slide-title">{title_html()}</h2>
            <div class="conclusion-box"><p class="conclusion-text">{e(visual_text(sent(0), 'Kết luận chính', 12, 96))}</p><div class="divider"></div><p class="conclusion-sub">Avrothix Studio</p></div>
          </div>
          <div class="slide-element fade-up">
            <div class="source-tag"><i class="fa-solid fa-bell"></i><span>{e(clean_body(sent(1) if len(sentences) > 1 else source_label, source_label))}</span></div>
          </div>"""


def render_ai_index_html(spec: dict) -> str:
    e = html.escape
    project = spec["project"]
    slides = spec["slides"]
    bgm_options = bgm_options_html(project["bgm"])
    source_label_raw = str(project.get("source_label") or "AI Builder")
    source_label = e(source_label_raw)
    title = e(project["title"])
    description = e(project["description"])
    slide_count = len(slides)
    template_pack = clean_template_pack(project.get("template_pack"), project["title"])
    motion_pack = clean_motion_pack(project.get("motion_pack"), project["title"])
    visual_template = clean_visual_template(project.get("visual_template"), project["title"])
    pack_class = f"template-pack-{template_pack} motion-pack-{motion_pack} visual-template-{visual_template}"
    fx_sets = {
        "orbit": ["lorenz", "particles", "flow", "rings", "noise", "scan", "lorenz"],
        "iceberg": ["particles", "flow", "rings", "scan", "noise", "lorenz", "particles"],
        "gravity": ["rings", "noise", "lorenz", "flow", "scan", "particles", "rings"],
        "fracture": ["noise", "scan", "particles", "lorenz", "rings", "flow", "noise"],
        "radar": ["scan", "rings", "particles", "noise", "flow", "lorenz", "scan"],
        "timeline": ["flow", "lorenz", "scan", "particles", "rings", "noise", "flow"],
    }
    fx = fx_sets[motion_pack]

    def render_slide_blocks(slide_data: dict, idx: int) -> str:
        return render_workflow_slide_blocks(slide_data, idx, source_label_raw)

    def render_slide_html(idx: int, slide_data: dict) -> str:
        mode = slide_data.get("mode", "normal")
        mode_attr = f' data-mode="{mode}"' if mode in ["highlight", "traffic-light"] else ""
        return f"""
      <div class="slide" data-slide="{idx}"{mode_attr}>
        <div class="slide-bg slide-bg-{(idx % 7) + 1}"></div><canvas class="fx-canvas" data-fx="{fx[idx % len(fx)]}"></canvas><div class="kinetic-grid"></div>
        <div class="slide-content{' hero-content' if idx == 0 else ''}">
          {render_slide_blocks(slide_data, idx)}
        </div>
      </div>"""

    rendered_slides: list[str] = []
    for i, slide in enumerate(slides):
        rendered_slides.append(render_slide_html(i, slide))
    slides_html = "\n".join(rendered_slides)

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{title}</title>
  <meta name="description" content="{description}" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800;900&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.5.1/css/all.min.css" />
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div class="main-wrapper">
    <div class="script-panel" id="scriptPanel"><div class="script-panel-title"><i class="fa-solid fa-scroll"></i> Script</div><div class="script-panel-badge" id="scriptSlideBadge">Ready</div><div class="script-panel-text" id="scriptText">Bấm vào slide để bắt đầu...</div></div>
    <div class="audio-panel" id="audioPanel"><div class="audio-panel-title"><i class="fa-solid fa-sliders"></i> Âm Thanh</div><div class="audio-group"><label class="audio-label"><i class="fa-solid fa-music"></i> Nhạc nền</label><select id="bgmSelect" onchange="switchBGM(this.value)">{bgm_options}</select></div><div class="audio-panel-divider"></div><div class="audio-slide-header"><span class="audio-slide-badge" id="audioPanelSlide">Ready</span><div class="audio-slide-nav"><button class="audio-nav-btn" onclick="audioPanelPrev()"><i class="fa-solid fa-chevron-left"></i></button><button class="audio-nav-btn" onclick="audioPanelNext()"><i class="fa-solid fa-chevron-right"></i></button></div></div><div class="audio-group"><label class="audio-label"><i class="fa-solid fa-forward"></i> Chuyển slide</label><select id="transitionSelect" onchange="setSlideTransition(currentSlide, this.value)"><option value="gong">Gong</option><option value="rise">Rise</option><option value="bass">Bass</option><option value="chime">Chime</option><option value="sweep">Sweep</option><option value="boom">Boom</option><option value="alarm">Alarm</option><option value="chord">Chord</option><option value="ascending">Ascending</option><option value="retro">Retro</option><option value="minimal">Minimal</option><option value="dramatic">Dramatic</option></select></div><div class="audio-group"><label class="audio-label"><i class="fa-solid fa-wand-magic-sparkles"></i> Hiện element</label><select id="revealSelect" onchange="setSlideReveal(currentSlide, this.value)"><option value="ping">Ping</option><option value="pop">Pop</option><option value="chime">Chime</option><option value="click">Click</option><option value="bubble">Bubble</option><option value="woosh">Woosh</option><option value="sparkle">Sparkle</option><option value="drop">Drop</option><option value="tick">Tick</option><option value="bell">Bell</option><option value="blip">Blip</option><option value="snap">Snap</option></select></div><div class="audio-btn-row"><button class="audio-test-btn" onclick="testTransition()"><i class="fa-solid fa-forward"></i> Test</button><button class="audio-test-btn" onclick="testReveal()"><i class="fa-solid fa-wand-magic-sparkles"></i> Test</button></div></div>

    <div id="slideContainer" class="slide-container {pack_class}">
      <div class="progress-bar"><div class="progress-fill" id="progressFill"></div></div>
      <div class="brand-top-left" hidden><img src="" alt="Brand" class="brand-logo" hidden /><span></span></div>
      <div class="brand-bottom-right" hidden><img src="" alt="Brand" class="brand-logo" hidden /><span></span></div>

      {slides_html}
    </div>

    <div class="side-controls"><button class="side-btn" id="muteBtn" onclick="toggleMute()" title="Tắt/bật âm"><i class="fa-solid fa-volume-high"></i></button><button class="side-btn" id="pauseBtn" onclick="togglePause()" title="Dừng preview"><i class="fa-solid fa-pause"></i></button><div class="side-divider"></div><button class="side-btn" id="prevBtn" onclick="prevSlide()"><i class="fa-solid fa-chevron-up"></i></button><div class="side-counter"><span id="currentSlide">1</span>/<span id="totalSlides">{slide_count}</span></div><button class="side-btn" id="nextBtn" onclick="nextSlide()"><i class="fa-solid fa-chevron-down"></i></button></div>
  </div>
  <script src="app.js"></script>
</body>
</html>
"""


def replace_js_string_array(js: str, name: str, values: list[str]) -> str:
    array = ",\n  ".join(json.dumps(value, ensure_ascii=False) for value in values)
    replacement = f"const {name} = [\n  {array}\n];"
    updated = re.sub(rf"const\s+{re.escape(name)}\s*=\s*\[.*?\];", replacement, js, flags=re.DOTALL)
    if updated == js:
        raise ValueError(f"Khong tim thay {name} trong app.js template.")
    return updated


def render_ai_style_css(style_css: str, spec: dict) -> str:
    theme = spec["project"]["theme"]
    style_css = re.sub(r"--primary:\s*([^;]+);", f"--primary: {theme['primary']};", style_css)
    style_css = re.sub(r"--accent:\s*([^;]+);", f"--accent: {theme['accent']};", style_css)
    style_css = re.sub(r"--bg-dark:\s*([^;]+);", f"--bg-dark: {theme['bg_dark']};", style_css)
    style_css = style_css.replace("OpenClaw 2026.5.2", "Avrothix generated video")
    style_css = style_css.replace("OpenClaw", "Avrothix")
    style_css = style_css.replace("ClawHub", "legacy source")
    style_css = style_css.replace("ESCBase", "Avrothix")
    style_css = style_css.replace("escbase", "avrothix")
    style_css = style_css.rstrip() + sanitize_style_css_append(spec.get("style_css_append"))
    return style_css


def template_project_dir_for_spec(spec: dict) -> Path:
    project = spec.get("project") if isinstance(spec.get("project"), dict) else {}
    visual_template = clean_visual_template(project.get("visual_template"), str(project.get("title") or ""))
    if visual_template in VISUAL_TEMPLATE_IDS:
        visual_dir = VISUAL_SYSTEM_DIR / visual_template
        if visual_dir.is_dir():
            return visual_dir
    return TEMPLATE_PROJECT_DIR


def write_ai_project_files(project_dir: Path, spec: dict) -> None:
    scripts = [" ".join(slide["sentences"]) for slide in spec["slides"]]
    (project_dir / "script-90s.txt").write_text("\n".join(scripts) + "\n", encoding="utf-8")

    app_path = project_dir / "app.js"
    app_js = app_path.read_text(encoding="utf-8")
    app_js = app_js.replace("OpenClaw 2026.5.2 Release", "Avrothix Generated Project")
    app_js = replace_js_string_array(app_js, "slideTransitions", spec["slideTransitions"])
    app_js = replace_js_string_array(app_js, "slideReveals", spec["slideReveals"])
    app_js = replace_js_string_array(app_js, "slideScripts", scripts)
    app_path.write_text(app_js, encoding="utf-8")

    style_path = project_dir / "style.css"
    style_path.write_text(render_ai_style_css(style_path.read_text(encoding="utf-8"), spec), encoding="utf-8")
    (project_dir / "index.html").write_text(render_ai_index_html(spec), encoding="utf-8")

    icon_source = REPO_ROOT / "web" / "avrothix.ico"
    if icon_source.exists():
        shutil.copy2(icon_source, project_dir / "avrothix.ico")


def create_ai_project_from_spec(spec: dict) -> Path:
    template_dir = template_project_dir_for_spec(spec)
    if not template_dir.is_dir():
        raise FileNotFoundError(f"Khong tim thay template: {template_dir}")
    project_dir = unique_project_dir(spec["project"]["slug"])
    shutil.copytree(template_dir, project_dir)
    write_ai_project_files(project_dir, spec)
    return project_dir


def validate_ai_project(project_dir: Path) -> dict:
    proc = subprocess.run(
        [str(RENDER_PYTHON), str(REPO_ROOT / "validate_slide.py"), str(project_dir)],
        cwd=str(REPO_ROOT),
        env=apply_runtime_env(os.environ.copy()),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        timeout=35,
    )
    return {"ok": proc.returncode == 0, "output": proc.stdout[-12_000:], "returncode": proc.returncode}


def project_payload(project_name: str) -> dict:
    return next((project for project in list_projects() if project["name"] == project_name), {})


def generate_ai_project(payload: dict) -> dict:
    if not compact_text(payload.get("idea"), 200) and not str(payload.get("source_url") or "").strip():
        raise ValueError("Hay nhap y tuong hoac URL nguon.")

    source_text = fetch_source_text(str(payload.get("source_url") or "").strip())
    workflow_profile = select_workflow_profile(payload, source_text)
    payload = {**payload, "workflow_pack": workflow_profile}
    workflow_text = read_workflow_brain(workflow_profile)
    prompt = build_ai_builder_prompt(payload, source_text, workflow_text)
    raw_spec = gemini_generate_json(prompt)
    spec = sanitize_template_leaks(normalize_ai_spec(raw_spec, payload), payload, source_text)
    project_dir = create_ai_project_from_spec(spec)
    validation = validate_ai_project(project_dir)

    if not validation["ok"]:
        repair_prompt = build_ai_builder_prompt(
            payload,
            source_text,
            workflow_text,
            validation_output=validation["output"],
            previous_spec=spec,
        )
        try:
            repaired_raw = gemini_generate_json(repair_prompt, repair=True)
            repaired_spec = sanitize_template_leaks(normalize_ai_spec(repaired_raw, payload), payload, source_text)
            repaired_spec["project"]["slug"] = project_dir.name
            write_ai_project_files(project_dir, repaired_spec)
            spec = repaired_spec
            validation = validate_ai_project(project_dir)
        except Exception as exc:
            validation["output"] = f"{validation['output']}\n\nRepair failed: {exc}"

    return {
        "ok": True,
        "project_name": project_dir.name,
        "project_path": str(project_dir),
        "project": project_payload(project_dir.name),
        "preview_url": f"/preview/{quote(project_dir.name)}/",
        "workflow_pack": workflow_profile,
        "workflow_label": workflow_profile_label(workflow_profile),
        "visual_template": spec["project"].get("visual_template"),
        "visual_template_label": visual_template_label(str(spec["project"].get("visual_template") or "")),
        "validation_ok": bool(validation["ok"]),
        "validation_output": validation["output"],
    }


def list_projects() -> list[dict]:
    slide_root = configured_slide_root()
    if not slide_root.exists():
        return []

    def project_sort_key(path: Path) -> tuple[float, str]:
        try:
            updated_at = path.stat().st_mtime
        except OSError:
            updated_at = 0
        return (-updated_at, path.name.lower())

    projects = []
    for project_dir in sorted(slide_root.iterdir(), key=project_sort_key):
        if not project_dir.is_dir() or not (project_dir / "index.html").exists():
            continue
        script_path = project_dir / "script-90s.txt"
        final_video = project_dir / "output" / "final_video.mp4"
        output_url = f"/slide/{quote(project_dir.name)}/output/final_video.mp4"
        script_count = 0
        if script_path.exists():
            script_count = len([line for line in script_path.read_text(encoding="utf-8").splitlines() if line.strip()])
        projects.append(
            {
                "name": project_dir.name,
                "url": f"/slide/{quote(project_dir.name)}/",
                "preview_url": f"/preview/{quote(project_dir.name)}/",
                "path": str(project_dir),
                "storage_root": str(slide_root),
                "has_script": script_path.exists(),
                "script_count": script_count,
                "has_output": final_video.exists(),
                "output_url": output_url,
                "video_url": output_url if final_video.exists() else None,
            }
        )
    return projects


def require_slide_project(project: str) -> Path:
    slide_root = configured_slide_root()
    project = unquote(str(project or "")).strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+", project):
        raise ValueError("Invalid project name.")
    project_dir = (slide_root / project).resolve()
    try:
        project_dir.relative_to(slide_root.resolve())
    except ValueError as exc:
        raise ValueError("Invalid project path.") from exc
    if not project_dir.is_dir() or not (project_dir / "index.html").exists():
        raise FileNotFoundError(f"Slide project not found: {project}")
    return project_dir


def resolve_slide_asset(path: str) -> Path:
    raw_path = unquote(path)
    if raw_path == "/slide":
        raise FileNotFoundError("Missing slide asset path.")
    relative = raw_path.split("/slide/", 1)[1].strip("/")
    if not relative:
        raise FileNotFoundError("Missing slide asset path.")
    parts = [part for part in relative.split("/") if part]
    project = parts[0]
    project_dir = require_slide_project(project)
    target = (project_dir / Path(*parts[1:])).resolve() if len(parts) > 1 else project_dir / "index.html"
    try:
        target.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise ValueError("Invalid slide asset path.") from exc
    if target.is_dir():
        target = target / "index.html"
    if not target.exists() or not target.is_file():
        raise FileNotFoundError(f"Slide asset not found: {relative}")
    if target.name == "index.html":
        ensure_pause_controls(project_dir)
        ensure_contextual_hero_logo(project_dir)
        media_cues = load_media_cues(project_dir)
        if media_cues:
            apply_media_cues_to_index(project_dir, media_cues)
        apply_layout_guardrails_to_index(project_dir)
    return target


def coerce_speed(value: object) -> float:
    try:
        speed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("Speed must be a number.") from exc
    if not 0.5 <= speed <= 2.0:
        raise ValueError("Speed must be between 0.5 and 2.0.")
    return speed


def clean_filename(name: str) -> str:
    fallback = "voiceover.mp3"
    cleaned = Path(name or fallback).name
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", cleaned).strip("._")
    return (cleaned or fallback)[:96]


def decode_audio_payload(audio: dict, project_dir: Path) -> Path:
    if not isinstance(audio, dict):
        raise ValueError("Missing ElevenLabs audio payload.")
    encoded = str(audio.get("data") or "")
    if "," in encoded:
        encoded = encoded.split(",", 1)[1]
    if not encoded:
        raise ValueError("Missing ElevenLabs audio data.")
    try:
        audio_bytes = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise ValueError("Audio payload is not valid base64.") from exc
    if not audio_bytes:
        raise ValueError("Uploaded audio is empty.")
    if len(audio_bytes) > MAX_UPLOAD_BYTES:
        raise ValueError("Uploaded audio is too large.")
    upload_dir = project_dir / "input_audio"
    upload_dir.mkdir(parents=True, exist_ok=True)
    audio_path = upload_dir / f"{time.strftime('%Y%m%d-%H%M%S')}_{clean_filename(str(audio.get('name') or 'voiceover.mp3'))}"
    audio_path.write_bytes(audio_bytes)
    return audio_path


def split_script_for_cues(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(text or "").strip()) if part.strip()]


def media_manifest_path(project_dir: Path) -> Path:
    return project_dir / "media-cues.json"


def user_media_dir(project_dir: Path) -> Path:
    return project_dir / "user_media"


def load_media_cues(project_dir: Path) -> list[dict]:
    path = media_manifest_path(project_dir)
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []
    cues = data.get("cues") if isinstance(data, dict) else data
    if not isinstance(cues, list):
        return []
    cleaned = []
    for cue in cues:
        if not isinstance(cue, dict):
            continue
        try:
            slide = int(cue.get("slide"))
            cue_index = int(cue.get("cue"))
            start = max(0.0, float(cue.get("start") or 0.0))
        except (TypeError, ValueError):
            continue
        src = str(cue.get("src") or "").strip()
        if not src:
            continue
        fit_raw = clean_choice(cue.get("fit"), {"cover", "contain"}, "cover")
        fit_user_set = bool(cue.get("fit_user_set"))
        if fit_raw == "contain" and not fit_user_set:
            fit_raw = "cover"
        cleaned.append(
            {
                "id": str(cue.get("id") or f"s{slide}-c{cue_index}"),
                "slide": slide,
                "cue": cue_index,
                "type": "video" if str(cue.get("type") or "").lower() == "video" else "image",
                "src": src,
                "name": compact_text(cue.get("name") or Path(src).name, 96),
                "layout": clean_choice(cue.get("layout"), {"smart", "wide", "square", "portrait", "cinematic"}, "smart"),
                "fit": fit_raw,
                "fit_user_set": fit_user_set,
                "start": start,
            }
        )
    return cleaned


def save_media_cues(project_dir: Path, cues: list[dict]) -> None:
    media_manifest_path(project_dir).write_text(
        json.dumps({"version": 1, "cues": cues}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def decode_media_file_payload(file_payload: dict, project_dir: Path, slide: int, cue: int) -> dict:
    if not isinstance(file_payload, dict):
        raise ValueError("Media payload khong hop le.")
    encoded = str(file_payload.get("data") or "")
    if "," in encoded and encoded.split(",", 1)[0].startswith("data:"):
        encoded = encoded.split(",", 1)[1]
    if not encoded:
        raise ValueError("Media payload bi rong.")
    try:
        media_bytes = base64.b64decode(encoded, validate=True)
    except Exception as exc:
        raise ValueError("Media payload khong phai base64 hop le.") from exc
    if not media_bytes:
        raise ValueError("File media bi rong.")
    if len(media_bytes) > MAX_CUE_MEDIA_BYTES:
        raise ValueError("File media lon hon 200 MB.")

    mime = str(file_payload.get("type") or "").lower()
    original_name = clean_filename(str(file_payload.get("name") or "media"))
    suffix = Path(original_name).suffix.lower()
    if mime.startswith("image/"):
        media_type = "image"
        if suffix not in {".png", ".jpg", ".jpeg", ".webp", ".gif", ".avif"}:
            suffix = ".png"
    elif mime.startswith("video/"):
        media_type = "video"
        if suffix not in {".mp4", ".webm", ".mov", ".m4v"}:
            suffix = ".mp4"
    else:
        raise ValueError("Chi ho tro anh hoac video cho media cue.")

    media_dir = user_media_dir(project_dir)
    media_dir.mkdir(parents=True, exist_ok=True)
    filename = f"slide-{slide + 1}-cue-{cue + 1}-{uuid.uuid4().hex[:8]}{suffix}"
    media_path = media_dir / filename
    media_path.write_bytes(media_bytes)
    return {"type": media_type, "src": f"user_media/{filename}", "name": original_name}


MEDIA_CUE_BEGIN = "<!-- AVROTHIX_MEDIA_CUES_BEGIN -->"
MEDIA_CUE_END = "<!-- AVROTHIX_MEDIA_CUES_END -->"
LAYOUT_GUARD_BEGIN = "<!-- AVROTHIX_LAYOUT_GUARD_BEGIN -->"
LAYOUT_GUARD_END = "<!-- AVROTHIX_LAYOUT_GUARD_END -->"


def media_cue_injection_html(cues: list[dict]) -> str:
    if not cues:
        return ""
    cue_json = json.dumps(cues, ensure_ascii=False).replace("</", "<\\/")
    return f"""{MEDIA_CUE_BEGIN}
<style>
.cue-media {{
  position: relative;
  display: block;
  width: 100%;
  height: 100%;
  margin: 0 auto;
  overflow: hidden;
  opacity: 0;
  transform: translateY(10px) scale(.96);
  border: 1px solid rgba(255,255,255,.2);
  border-radius: 18px;
  padding: var(--cue-media-pad, 8px);
  background: linear-gradient(135deg, rgba(255,255,255,.1), rgba(0,230,118,.055), rgba(255,171,64,.045));
  box-shadow: 0 20px 44px rgba(0,0,0,.28);
  transition: opacity .45s ease, transform .45s ease, filter .45s ease;
  pointer-events: none;
}}
.cue-media-stage {{
  position: relative;
  z-index: 70;
  width: var(--cue-stage-width, 268px);
  height: 0;
  max-width: calc(100% - 64px);
  max-height: 0;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: center;
  overflow: hidden;
  opacity: 0;
  transform: translateY(8px) scale(.98);
  transition: opacity .42s ease, transform .42s ease, width .32s ease, height .32s ease, max-height .32s ease, margin .32s ease;
  pointer-events: none;
}}
.cue-media-stage.is-active {{
  height: var(--cue-stage-height, 150px);
  max-height: 190px;
  margin: var(--cue-stage-margin, 8px auto 0);
  opacity: 1;
  transform: translateY(0) scale(1);
}}
.cue-media-stage .cue-media {{
  position: absolute;
  inset: 0;
  max-width: none;
  max-height: none;
  opacity: 0;
  transform: translateY(4px) scale(.98);
  transition: opacity .35s ease, transform .35s ease;
}}
.cue-media-stage .cue-media.is-active {{
  opacity: 1;
  transform: translateY(0) scale(1);
}}
.slide.has-cue-media .kinetic-grid {{
  inset: 72px 20px 48px 20px;
  border-radius: 32px;
}}
.slide.has-cue-media .slide-content {{
  gap: 6px;
  justify-content: flex-start;
}}
.slide.has-cue-media .slide-element {{
  gap: 6px;
  min-height: 0;
}}
.slide.has-cue-media .slide-title {{
  max-width: 274px;
  font-size: 20px;
  line-height: 1.06;
}}
.slide.has-cue-media .title-main {{
  max-width: 278px;
  font-size: 28px;
  line-height: 1.04;
}}
.slide.has-cue-media .hero-caption,
.slide.has-cue-media .chip-label,
.slide.has-cue-media .stream-caption {{
  max-width: 260px;
  font-size: 10.5px;
  line-height: 1.2;
  -webkit-line-clamp: 1;
  line-clamp: 1;
}}
.slide.has-cue-media .perf-caption {{
  max-width: 252px;
  margin-bottom: 2px;
  font-size: 10.2px;
  line-height: 1.24;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}}
.slide.has-cue-media .flow-diagram {{
  gap: 6px;
  margin-top: 2px;
}}
.slide.has-cue-media .flow-node {{
  width: 88px;
  height: 58px;
  border-radius: 15px;
}}
.slide.has-cue-media .flow-node i,
.slide.has-cue-media .flow-new i {{
  font-size: 17px;
}}
.slide.has-cue-media .flow-node span {{
  max-width: 72px;
  font-size: 9.5px;
  line-height: 1.04;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}}
.slide.has-cue-media .mock-terminal,
.slide.has-cue-media .model-badge-card,
.slide.has-cue-media .perf-compare,
.slide.has-cue-media .quote-box,
.slide.has-cue-media .conclusion-box {{
  max-width: 260px;
}}
.slide.has-cue-media .mock-terminal {{
  border-radius: 14px;
}}
.slide.has-cue-media .terminal-bar {{
  padding: 6px 10px;
}}
.slide.has-cue-media .terminal-body {{
  padding: 8px 10px;
}}
.slide.has-cue-media .terminal-line {{
  font-size: 10px;
  line-height: 1.22;
}}
.slide.has-cue-media .model-badge-card,
.slide.has-cue-media .info-card {{
  padding: 9px 11px;
  gap: 8px;
}}
.slide.has-cue-media .model-icon,
.slide.has-cue-media .card-icon,
.slide.has-cue-media .risk-icon {{
  width: 31px;
  height: 31px;
  min-width: 31px;
  border-radius: 10px;
  font-size: 14px;
}}
.slide.has-cue-media .model-name,
.slide.has-cue-media .risk-text strong {{
  font-size: 12px;
  line-height: 1.1;
}}
.slide.has-cue-media .model-provider,
.slide.has-cue-media .risk-text span,
.slide.has-cue-media .info-card p {{
  font-size: 10px;
  line-height: 1.16;
}}
.slide.has-cue-media .icon-badge-large {{
  width: 42px;
  height: 42px;
  border-radius: 14px;
  font-size: 19px;
}}
.slide.has-cue-media .core-module-grid {{
  gap: 6px;
  margin-top: 2px;
}}
.slide.has-cue-media .core-module {{
  min-height: 66px;
  padding: 7px 6px;
  gap: 4px;
}}
.slide.has-cue-media .module-icon {{
  width: 27px;
  height: 27px;
  font-size: 11px;
}}
.slide.has-cue-media .module-info p {{
  font-size: 9.4px;
  line-height: 1.08;
  -webkit-line-clamp: 2;
  line-clamp: 2;
}}
.slide.has-cue-media .risk-cards-container {{
  gap: 6px;
  margin-top: 2px;
}}
.slide.has-cue-media .risk-card {{
  min-height: 48px;
  padding: 8px 10px;
  border-radius: 12px;
}}
.slide.has-cue-media .cue-media {{
  flex: 0 0 auto;
  border-radius: 15px;
}}
.slide.has-cue-media .slide-element.cue-media-active-target:not(:first-child),
.slide.has-cue-media .highlightable.cue-media-active-target,
.slide.has-cue-media .lightable.cue-media-active-target {{
  max-height: 0 !important;
  min-height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
  border-width: 0 !important;
  opacity: 0 !important;
  overflow: hidden !important;
  transform: none !important;
  filter: none !important;
  pointer-events: none !important;
}}
.cue-media::after {{
  content: "";
  position: absolute;
  inset: 0;
  border: 1px solid rgba(255,255,255,.16);
  border-radius: inherit;
  pointer-events: none;
}}
.cue-media img,
.cue-media video {{
  width: 100%;
  height: 100%;
  display: block;
  object-fit: cover;
  border-radius: 11px;
  background: transparent;
}}
.cue-media-fit-contain img,
.cue-media-fit-contain video {{
  object-fit: contain;
}}
.cue-media-fit-cover img,
.cue-media-fit-cover video {{
  object-fit: cover;
}}
.cue-media-stage.is-natural-wide .cue-media img,
.cue-media-stage.is-natural-wide .cue-media video {{
  border-radius: 10px;
}}
.cue-media-layout-square,
.cue-media-layout-portrait,
.cue-media-layout-cinematic,
.cue-media-layout-wide {{
  width: 100%;
  height: 100%;
}}
.visual-template-editorial-paper .cue-media {{ border-radius: 6px; box-shadow: 0 10px 0 rgba(23,20,17,.1); }}
.visual-template-market-ledger .cue-media {{ border-radius: 2px; box-shadow: inset 4px 0 #e2a639, 0 16px 30px rgba(18,50,37,.15); }}
.visual-template-chalkboard-class .cue-media {{ border-style: dashed; border-color: rgba(244,230,179,.42); }}
.visual-template-broadcast-signal .cue-media {{ border-radius: 0; border: 2px solid #d9002a; box-shadow: 5px 5px 0 rgba(217,0,42,.5); }}
.visual-template-pop-sticker .cue-media {{ border: 3px solid #1b1422; border-radius: 20px 8px 20px 8px; box-shadow: 6px 6px 0 #1b1422; }}
.visual-template-lab-glass .cue-media {{ border-radius: 24px; backdrop-filter: blur(10px); box-shadow: 0 18px 44px rgba(42,133,150,.18); }}
.visual-template-luxury-mono .cue-media {{ border-radius: 4px; border-color: rgba(214,188,118,.45); }}
</style>
<script id="avrothixMediaCues" type="application/json">{cue_json}</script>
<script>
(() => {{
  const dataNode = document.getElementById("avrothixMediaCues");
  if (!dataNode || window.__avrothixMediaCuesReady) return;
  window.__avrothixMediaCuesReady = true;
  let cues = [];
  try {{ cues = JSON.parse(dataNode.textContent || "[]"); }} catch (error) {{ cues = []; }}

  const isLit = (node) => Array.from(node.classList || []).some((name) => name.startsWith("lit-"));
  const targetActive = (target) => {{
    if (!target) return false;
    if (target.classList.contains("highlightable")) return target.classList.contains("highlighted");
    if (target.classList.contains("lightable")) return isLit(target);
    return target.classList.contains("visible");
  }};
  const cueTarget = (slide, cueIndex) => {{
    const mode = slide.dataset.mode || "normal";
    const elements = slide.querySelectorAll(".slide-element");
    if (cueIndex < elements.length || mode === "normal") {{
      return {{ node: elements[Math.min(cueIndex, Math.max(elements.length - 1, 0))], unit: false }};
    }}
    const unitIndex = cueIndex - elements.length;
    if (mode === "highlight") {{
      return {{ node: slide.querySelectorAll(".highlightable")[unitIndex], unit: true }};
    }}
    if (mode === "traffic-light") {{
      return {{ node: slide.querySelectorAll(".lightable")[unitIndex], unit: true }};
    }}
    return {{ node: elements[Math.min(cueIndex, Math.max(elements.length - 1, 0))], unit: false }};
  }};
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const slideScale = (slide) => {{
    const rect = slide.getBoundingClientRect();
    return {{
      x: rect.width / Math.max(slide.offsetWidth || rect.width || 1, 1),
      y: rect.height / Math.max(slide.offsetHeight || rect.height || 1, 1),
    }};
  }};
  const frameRatio = (frame) => clamp(Number(frame.dataset.cueRatio || "1.777") || 1.777, 0.52, 1.82);
  const queueStageUpdate = (stage) => {{
    if (!stage) return;
    cancelAnimationFrame(stage.__avrothixCueRaf || 0);
    stage.__avrothixCueRaf = requestAnimationFrame(() => {{
      updateStage(stage);
      setTimeout(() => updateStage(stage), 90);
    }});
  }};
  const stageForSlide = (slide) => {{
    let stage = slide.querySelector(".cue-media-stage");
    if (stage) return stage;
    stage = document.createElement("div");
    stage.className = "cue-media-stage";
    stage.setAttribute("aria-hidden", "true");
    (slide.querySelector(".slide-content") || slide).appendChild(stage);
    new MutationObserver(() => queueStageUpdate(stage)).observe(slide, {{
      subtree: true,
      attributes: true,
      attributeFilter: ["class"],
    }});
    return stage;
  }};
  const stageAnchorForTarget = (target) => {{
    if (!target) return null;
    return target.closest(".slide-element") || target;
  }};
  const placeStageAfterTarget = (stage, target) => {{
    const slide = stage.closest(".slide");
    const content = slide?.querySelector(".slide-content");
    const anchor = stageAnchorForTarget(target);
    if (!content || !anchor) return anchor;
    if (stage.parentElement !== content) content.appendChild(stage);
    if (stage.previousElementSibling !== anchor) anchor.insertAdjacentElement("afterend", stage);
    return anchor;
  }};
  const layoutMediaStage = (stage, activeFrame) => {{
    const slide = stage.closest(".slide");
    if (!slide || !activeFrame) return;
    const anchor = placeStageAfterTarget(stage, activeFrame.__avrothixCueTarget);
    const slideRect = slide.getBoundingClientRect();
    const scale = slideScale(slide);
    const grid = slide.querySelector(".kinetic-grid");
    const gridRect = (grid || slide).getBoundingClientRect();
    const visibleNodes = Array.from(slide.querySelectorAll(".slide-element.visible, .highlightable.highlighted, .lightable[class*='lit-']"))
      .filter((node) => !node.closest(".cue-media-stage") && !node.classList.contains("cue-media-active-target"));
    const visibleRects = visibleNodes.map((node) => node.getBoundingClientRect());
    const visibleBottom = visibleRects.length
      ? (Math.max(...visibleRects.map((rect) => rect.bottom)) - slideRect.top) / scale.y
      : (gridRect.top - slideRect.top) / scale.y + 190;
    const ratio = frameRatio(activeFrame);
    const gridTop = (gridRect.top - slideRect.top) / scale.y;
    const gridBottom = (gridRect.bottom - slideRect.top) / scale.y;
    const gridWidth = gridRect.width / scale.x;
    const pad = ratio >= 1.35 ? 7 : 8;
    const horizontalMax = Math.max(120, gridWidth - 54);
    const contentMaxWidth = Math.max(90, horizontalMax - pad * 2);
    const preferredContentWidth = ratio >= 1.35 ? Math.min(278, contentMaxWidth) : ratio >= 0.86 ? Math.min(156, contentMaxWidth) : Math.min(100, contentMaxWidth);
    const hardMaxHeight = ratio >= 1.35 ? 174 : ratio >= 0.86 ? 186 : 198;
    let contentWidth = preferredContentWidth;
    let contentHeight = contentWidth / ratio;
    if (contentHeight + pad * 2 > hardMaxHeight) {{
      contentHeight = hardMaxHeight - pad * 2;
      contentWidth = contentHeight * ratio;
    }}
    let width = contentWidth + pad * 2;
    let height = contentHeight + pad * 2;

    const gap = 10;
    const bottomLimit = gridBottom - 22;
    const anchorRect = anchor?.getBoundingClientRect();
    const anchorBottom = anchorRect ? (anchorRect.bottom - slideRect.top) / scale.y : visibleBottom;
    let top = Math.max(anchorBottom + gap, visibleBottom + gap, gridTop + 205);
    const availableHeight = bottomLimit - top;
    if (availableHeight < height) {{
      height = Math.max(0, Math.min(height, availableHeight));
      contentHeight = Math.max(1, height - pad * 2);
      contentWidth = contentHeight * ratio;
      width = contentWidth + pad * 2;
    }}
    if (width > horizontalMax) {{
      width = horizontalMax;
      contentWidth = Math.max(40, width - pad * 2);
      contentHeight = contentWidth / ratio;
      height = contentHeight + pad * 2;
    }}
    height = Math.max(0, Math.min(height, Math.max(0, bottomLimit - top)));
    width = Math.min(width, horizontalMax);
    if (height <= pad * 2 + 4) {{
      stage.classList.add("is-too-tight");
    }} else {{
      stage.classList.remove("is-too-tight");
    }}

    stage.style.setProperty("--cue-stage-width", `${{Math.round(width)}}px`);
    stage.style.setProperty("--cue-stage-height", `${{Math.round(height)}}px`);
    stage.style.setProperty("--cue-stage-margin", `${{gap}}px auto 0`);
    activeFrame.style.setProperty("--cue-media-pad", `${{pad}}px`);
    stage.classList.toggle("is-natural-wide", ratio >= 1.35);
    stage.classList.toggle("is-natural-square", ratio >= 0.86 && ratio < 1.35);
    stage.classList.toggle("is-natural-portrait", ratio < 0.86);
  }};
  const updateStage = (stage) => {{
    const frames = Array.from(stage.querySelectorAll(".cue-media"));
    const activeFrames = frames.filter((frame) => targetActive(frame.__avrothixCueTarget));
    const activeFrame = activeFrames[activeFrames.length - 1] || null;
    frames.forEach((frame) => frame.__avrothixCueTarget?.classList.remove("cue-media-active-target"));
    if (activeFrame && canReplaceCueTarget(activeFrame.__avrothixCueTarget)) activeFrame.__avrothixCueTarget?.classList.add("cue-media-active-target");
    stage.classList.toggle("is-active", Boolean(activeFrame));
    if (activeFrame) layoutMediaStage(stage, activeFrame);
    frames.forEach((frame) => {{
      const isActive = frame === activeFrame;
      frame.classList.toggle("is-active", isActive);
      const video = frame.querySelector("video");
      if (!video) return;
      if (isActive) {{
        if (video.dataset.cuePlaying !== "1") {{
          try {{ video.currentTime = Number(frame.dataset.cueStart || 0); }} catch (error) {{}}
          video.dataset.cuePlaying = "1";
        }}
        video.play?.().catch(() => {{}});
      }} else {{
        video.dataset.cuePlaying = "0";
        video.pause?.();
      }}
    }});
  }};
  const watchTarget = (target, stage) => {{
    new MutationObserver(() => queueStageUpdate(stage)).observe(target, {{ attributes: true, attributeFilter: ["class"] }});
  }};
  const canReplaceCueTarget = (target) => {{
    if (!target) return false;
    if (target.classList.contains("highlightable") || target.classList.contains("lightable")) return true;
    if (!target.classList.contains("slide-element")) return false;
    return !target.matches(".slide-element:first-child");
  }};
  const rememberNaturalRatio = (frame, media) => {{
    const readRatio = () => {{
      const width = Number(media.naturalWidth || media.videoWidth || 0);
      const height = Number(media.naturalHeight || media.videoHeight || 0);
      if (width > 0 && height > 0) {{
        frame.dataset.cueRatio = String(clamp(width / height, 0.52, 1.82));
        queueStageUpdate(frame.closest(".cue-media-stage"));
      }}
    }};
    media.addEventListener("load", readRatio, {{ once: true }});
    media.addEventListener("loadedmetadata", readRatio, {{ once: true }});
    if (media.complete || media.readyState >= 1) readRatio();
  }};

  cues.forEach((cue) => {{
    const slide = document.querySelector(`.slide[data-slide="${{Number(cue.slide) || 0}}"]`);
    if (!slide) return;
    const targetInfo = cueTarget(slide, Number(cue.cue) || 0);
    const target = targetInfo.node;
    if (!target) return;
    const stage = stageForSlide(slide);
    slide.classList.add("has-cue-media");
    slide.dataset.cueMediaCount = String(Number(slide.dataset.cueMediaCount || "0") + 1);
    slide.dataset.cueMediaMode = targetInfo.unit ? "unit" : "slide";
    target.classList.add("has-cue-media-target");
    const cueId = String(cue.id || "");
    const alreadyMounted = Array.from(stage.querySelectorAll("[data-cue-id]")).some((node) => node.dataset.cueId === cueId);
    if (alreadyMounted) return;

    const frame = document.createElement("figure");
    frame.className = `cue-media cue-media-${{cue.type || "image"}} cue-media-layout-${{cue.layout || "smart"}} cue-media-fit-${{cue.fit || "cover"}} ${{targetInfo.unit ? "cue-media-target-unit" : "cue-media-target-slide"}}`;
    frame.dataset.cueId = cueId;
    frame.dataset.cueStart = String(Number(cue.start || 0));
    frame.__avrothixCueTarget = target;
    frame.setAttribute("aria-label", cue.name || "Media cue");

    const media = document.createElement(cue.type === "video" ? "video" : "img");
    media.src = cue.src;
    media.alt = cue.name || "Media cue";
    if (cue.type === "video") {{
      media.muted = true;
      media.loop = true;
      media.playsInline = true;
      media.preload = "metadata";
    }}
    frame.appendChild(media);
    stage.appendChild(frame);
    rememberNaturalRatio(frame, media);
    watchTarget(target, stage);
    queueStageUpdate(stage);
  }});
}})();
</script>
{MEDIA_CUE_END}"""


def apply_media_cues_to_index(project_dir: Path, cues: list[dict]) -> None:
    index_path = project_dir / "index.html"
    if not index_path.exists():
        return
    html_text = index_path.read_text(encoding="utf-8")
    pattern = re.compile(rf"\n?{re.escape(MEDIA_CUE_BEGIN)}.*?{re.escape(MEDIA_CUE_END)}", re.DOTALL)
    html_text = pattern.sub("", html_text)
    injection = media_cue_injection_html(cues)
    if injection:
        if "</body>" in html_text:
            html_text = html_text.replace("</body>", f"{injection}\n</body>", 1)
        else:
            html_text = f"{html_text}\n{injection}"
    index_path.write_text(html_text, encoding="utf-8")


def layout_guard_injection_html() -> str:
    return """<!-- AVROTHIX_LAYOUT_GUARD_BEGIN -->
<style>
.slide .slide-content {
  --avx-fit-scale: 1;
  --avx-panel-top: 104px;
  --avx-panel-bottom: 82px;
  --avx-panel-x: 42px;
  padding: var(--avx-panel-top) var(--avx-panel-x) var(--avx-panel-bottom) var(--avx-panel-x) !important;
  justify-content: flex-start !important;
  gap: 8px !important;
  overflow: visible !important;
}
.slide .avx-fit-stack {
  width: 100%;
  max-width: 292px;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: inherit;
  transform: scale(var(--avx-fit-scale));
  transform-origin: top center;
  will-change: transform;
}
.slide .avx-fit-stack > .slide-element,
.slide .avx-fit-stack > .cue-media-stage {
  flex: 0 0 auto;
  width: 100%;
}
.slide .slide-title,
.slide .title-main {
  max-width: 286px !important;
  overflow-wrap: anywhere;
}
.slide .title-main {
  font-size: clamp(25px, var(--avx-title-scale, 31px), 33px) !important;
  line-height: 1.04 !important;
}
.slide .slide-title {
  font-size: clamp(19px, var(--avx-slide-title-scale, 23px), 25px) !important;
  line-height: 1.08 !important;
}
.slide .hero-caption,
.slide .perf-caption,
.slide .chip-label,
.slide .stream-caption,
.slide .conclusion-sub {
  max-width: 272px !important;
  line-height: 1.24 !important;
  overflow-wrap: anywhere;
}
.slide .perf-caption,
.slide .chip-label,
.slide .stream-caption {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.slide .core-module-grid {
  width: min(100%, 260px) !important;
  gap: 7px !important;
  margin-top: 4px !important;
  grid-auto-rows: minmax(0, 1fr);
}
.slide .core-module {
  min-height: 0 !important;
  height: 76px !important;
  padding: 7px 6px !important;
  gap: 4px !important;
  border-radius: 13px !important;
  overflow: hidden !important;
}
.slide .core-module.highlighted {
  transform: scale(1.01) !important;
}
.slide .module-icon {
  width: 27px !important;
  height: 27px !important;
  font-size: 11px !important;
}
.slide .module-info p {
  max-width: 104px !important;
  font-size: 9.8px !important;
  line-height: 1.08 !important;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.slide .module-info span {
  font-size: 8.8px !important;
  line-height: 1 !important;
}
.slide .risk-cards-container,
.slide .core-module-grid {
  flex: 0 1 auto;
}
.slide .cue-media-stage {
  max-width: min(100%, 276px) !important;
  flex-shrink: 1 !important;
}
.slide .cue-media-stage.is-active {
  max-height: min(150px, var(--avx-media-max-height, 150px)) !important;
}
.slide .cue-media-active-target,
.slide .cue-media-stage {
  z-index: 8;
}
</style>
<script>
(() => {
  if (window.__avrothixLayoutGuardReady) return;
  window.__avrothixLayoutGuardReady = true;

  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const setVar = (node, name, value) => {
    const next = String(value);
    if (node.style.getPropertyValue(name) !== next) node.style.setProperty(name, next);
  };
  const slideScale = (slide) => {
    const rect = slide.getBoundingClientRect();
    return {
      x: rect.width / Math.max(slide.offsetWidth || rect.width || 1, 1),
      y: rect.height / Math.max(slide.offsetHeight || rect.height || 1, 1),
    };
  };
  const localHeight = (node, scaleY) => Math.max(
    node.scrollHeight || 0,
    node.offsetHeight || 0,
    (node.getBoundingClientRect().height || 0) / scaleY,
  );
  const localWidth = (node, scaleX) => Math.max(
    node.scrollWidth || 0,
    node.offsetWidth || 0,
    (node.getBoundingClientRect().width || 0) / scaleX,
  );

  function ensureStack(slide) {
    const content = slide.querySelector(".slide-content");
    if (!content) return null;
    let stack = content.querySelector(":scope > .avx-fit-stack");
    if (!stack) {
      stack = document.createElement("div");
      stack.className = "avx-fit-stack";
      const children = Array.from(content.children).filter((node) => !node.matches("script, style"));
      children.forEach((node) => stack.appendChild(node));
      content.appendChild(stack);
    }
    return stack;
  }

  function visibleVisualChildren(stack) {
    return Array.from(stack.children).filter((node) => {
      if (node.matches("script, style")) return false;
      if (node.classList.contains("cue-media-stage")) return node.classList.contains("is-active");
      if (node.classList.contains("slide-element")) return node.classList.contains("visible");
      return true;
    });
  }

  function fitSlide(slide) {
    const content = slide.querySelector(".slide-content");
    const grid = slide.querySelector(".kinetic-grid");
    const stack = ensureStack(slide);
    if (!content || !grid || !stack) return;

    const slideRect = slide.getBoundingClientRect();
    const renderScale = slideScale(slide);
    const gridRect = grid.getBoundingClientRect();
    const topPad = Math.max(84, Math.round((gridRect.top - slideRect.top) / renderScale.y + 18));
    const bottomPad = Math.max(68, Math.round((slideRect.bottom - gridRect.bottom) / renderScale.y + 24));
    const sidePad = Math.max(34, Math.round((slideRect.width - gridRect.width) / renderScale.x / 2 + 22));
    setVar(content, "--avx-panel-top", `${topPad}px`);
    setVar(content, "--avx-panel-bottom", `${bottomPad}px`);
    setVar(content, "--avx-panel-x", `${sidePad}px`);

    const nodes = visibleVisualChildren(stack);
    const availableHeight = Math.max(180, gridRect.height / renderScale.y - 44);
    const availableWidth = Math.max(180, gridRect.width / renderScale.x - 48);
    const rawHeight = Math.max(1, nodes.reduce((sum, node, index) => {
      const height = localHeight(node, renderScale.y);
      return sum + height + (index ? 8 : 0);
    }, 0));
    const rawWidth = Math.max(1, Math.max(...nodes.map((node) => localWidth(node, renderScale.x)), stack.scrollWidth || 0, stack.offsetWidth || 0));
    const scale = clamp(Math.min(1, availableHeight / rawHeight, availableWidth / rawWidth), 0.66, 1);
    setVar(content, "--avx-fit-scale", scale.toFixed(3));
    setVar(stack, "--avx-fit-scale", scale.toFixed(3));

    const mediaStage = stack.querySelector(".cue-media-stage.is-active");
    if (mediaStage) {
      const visibleWithoutMedia = nodes.filter((node) => node !== mediaStage);
      const used = visibleWithoutMedia.reduce((sum, node, index) => {
        const height = localHeight(node, renderScale.y);
        return sum + height * scale + (index ? 8 : 0);
      }, 0);
      const mediaMax = clamp(availableHeight - used - 14, 78, 150);
      setVar(content, "--avx-media-max-height", `${Math.round(mediaMax)}px`);
    } else {
      if (content.style.getPropertyValue("--avx-media-max-height")) content.style.removeProperty("--avx-media-max-height");
    }
  }

  function fitAll() {
    document.querySelectorAll(".slide").forEach(fitSlide);
  }

  const scheduleFit = (() => {
    let raf = 0;
    return () => {
      cancelAnimationFrame(raf);
      raf = requestAnimationFrame(() => {
        fitAll();
        setTimeout(fitAll, 80);
      });
    };
  })();

  document.addEventListener("DOMContentLoaded", scheduleFit);
  window.addEventListener("load", scheduleFit);
  window.addEventListener("resize", scheduleFit);
  new MutationObserver(scheduleFit).observe(document.documentElement, {
    subtree: true,
    childList: true,
    attributes: true,
    attributeFilter: ["class", "style"],
  });
  scheduleFit();
})();
</script>
<!-- AVROTHIX_LAYOUT_GUARD_END -->"""


def apply_layout_guardrails_to_index(project_dir: Path) -> None:
    index_path = project_dir / "index.html"
    if not index_path.exists():
        return
    html_text = index_path.read_text(encoding="utf-8")
    pattern = re.compile(rf"\n?{re.escape(LAYOUT_GUARD_BEGIN)}.*?{re.escape(LAYOUT_GUARD_END)}", re.DOTALL)
    html_text = pattern.sub("", html_text)
    injection = layout_guard_injection_html()
    if "</body>" in html_text:
        html_text = html_text.replace("</body>", f"{injection}\n</body>", 1)
    else:
        html_text = f"{html_text}\n{injection}"
    index_path.write_text(html_text, encoding="utf-8")


def ensure_contextual_hero_logo(project_dir: Path) -> None:
    index_path = project_dir / "index.html"
    if not index_path.exists():
        return
    context_parts = []
    script_path = project_dir / "script-90s.txt"
    if script_path.exists():
        context_parts.append(script_path.read_text(encoding="utf-8", errors="ignore")[:4000])
    context_parts.append(index_path.read_text(encoding="utf-8", errors="ignore")[:5000])
    logo_src, logo_alt = local_hero_logo_for_text(" ".join(context_parts))
    if not logo_src or not (project_dir / logo_src).exists():
        return

    html_text = index_path.read_text(encoding="utf-8")
    if 'data-slide="0"' not in html_text or "hero-core-img" in html_text:
        return
    replacement = f'<div class="hero-core hero-core-img"><img src="{html.escape(logo_src, quote=True)}" alt="{html.escape(logo_alt, quote=True)}" class="hero-core-image" /></div>'
    updated = re.sub(
        r'(<div class="[^"]*\bslide\b[^"]*"[^>]*data-slide="0"[\s\S]*?<div class="hero-orbit"[\s\S]*?<div class="orbit-ring ring-a"></div><div class="orbit-ring ring-b"></div>\s*)<div class="hero-core"><i class="[^"]+"></i></div>',
        rf'\1{replacement}',
        html_text,
        count=1,
    )
    if updated != html_text:
        index_path.write_text(updated, encoding="utf-8")


def ensure_pause_controls(project_dir: Path) -> None:
    index_path = project_dir / "index.html"
    app_path = project_dir / "app.js"
    style_path = project_dir / "style.css"

    if index_path.exists():
        html_text = index_path.read_text(encoding="utf-8")
        if 'id="pauseBtn"' not in html_text:
            pause_button = '<button class="side-btn" id="pauseBtn" onclick="togglePause()" title="Dừng preview"><i class="fa-solid fa-pause"></i></button>'
            if '<div class="side-divider"' in html_text:
                html_text = html_text.replace('<div class="side-divider"', f'{pause_button}<div class="side-divider"', 1)
            else:
                html_text = re.sub(
                    r'(<button[^>]+id="muteBtn"[\s\S]*?</button>)',
                    rf'\1{pause_button}',
                    html_text,
                    count=1,
                )
            index_path.write_text(html_text, encoding="utf-8")

    if app_path.exists():
        app_js = app_path.read_text(encoding="utf-8")
        original = app_js
        if "let isPaused" not in app_js:
            app_js = app_js.replace("let isMuted = false;", "let isMuted = false;\nlet isPaused = false;", 1)
        app_js = app_js.replace("if (!audioCtx || isMuted) return;", "if (!audioCtx || isMuted || isPaused) return;")
        app_js = app_js.replace(
            "if (!audioCtx || !bgMusicGain || isMuted) return;",
            "if (!audioCtx || !bgMusicGain || isMuted || isPaused) return;",
        )
        if "function togglePause()" not in app_js:
            toggle_pause = """
function togglePause() {
  isPaused = !isPaused;
  const pauseBtn = document.getElementById('pauseBtn');
  if (isPaused) {
    pauseBtn?.classList.add('is-active');
    if (pauseBtn) pauseBtn.innerHTML = '<i class="fa-solid fa-play"></i>';
    stopBackgroundMusic();
    audioCtx?.suspend?.().catch(() => {});
  } else {
    pauseBtn?.classList.remove('is-active');
    if (pauseBtn) pauseBtn.innerHTML = '<i class="fa-solid fa-pause"></i>';
    audioCtx?.resume?.().catch(() => {});
  }
}
"""
            marker = "\n// ============================================\n// SLIDE NAVIGATION"
            if marker in app_js:
                app_js = app_js.replace(marker, f"{toggle_pause}\n{marker}", 1)
            else:
                app_js = f"{app_js.rstrip()}\n\n{toggle_pause}\n"
        if "function handleClick(e) {\n  if (e.target.closest('.side-controls')) return;\n  if (isPaused) return;" not in app_js:
            app_js = app_js.replace(
                "function handleClick(e) {\n  initAudio();\n  if (!bgMusicGain && !isMuted) startBackgroundMusic();\n  if (e.target.closest('.side-controls')) return;",
                "function handleClick(e) {\n  if (e.target.closest('.side-controls')) return;\n  if (isPaused) return;\n  initAudio();\n  if (!bgMusicGain && !isMuted) startBackgroundMusic();",
                1,
            )
            app_js = app_js.replace(
                "function handleClick(e) {\n  if (e.target.closest('.side-controls')) return;\n  initAudio();",
                "function handleClick(e) {\n  if (e.target.closest('.side-controls')) return;\n  if (isPaused) return;\n  initAudio();",
                1,
            )
        if "if (!isMuted && !isPaused) startBackgroundMusic();" not in app_js:
            app_js = app_js.replace("if (!isMuted) startBackgroundMusic();", "if (!isMuted && !isPaused) startBackgroundMusic();")
        if app_js != original:
            app_path.write_text(app_js, encoding="utf-8")

    if style_path.exists():
        style_css = style_path.read_text(encoding="utf-8")
        if ".side-btn.is-active" not in style_css:
            style_css = f"{style_css.rstrip()}\n\n.side-btn.is-active {{\n  color: var(--accent);\n  border-color: rgba(255, 171, 64, .5);\n  box-shadow: 0 0 18px rgba(255, 171, 64, .24);\n}}\n"
            style_path.write_text(style_css, encoding="utf-8")


def update_project_media_cues(project_dir: Path, incoming: object, scripts: list[str]) -> list[dict]:
    existing = {(int(cue["slide"]), int(cue["cue"])): cue for cue in load_media_cues(project_dir)}
    if not isinstance(incoming, list):
        cues = sorted(existing.values(), key=lambda item: (int(item["slide"]), int(item["cue"])))
        apply_media_cues_to_index(project_dir, cues)
        return cues

    sentence_counts = [len(split_script_for_cues(line)) for line in scripts]
    for item in incoming:
        if not isinstance(item, dict):
            continue
        try:
            slide = int(item.get("slide"))
            cue = int(item.get("cue"))
        except (TypeError, ValueError):
            continue
        if slide < 0 or slide >= len(sentence_counts) or cue < 0 or cue >= max(sentence_counts[slide], 1):
            continue
        key = (slide, cue)
        layout = clean_choice(item.get("layout"), {"smart", "wide", "square", "portrait", "cinematic"}, "smart")
        fit = clean_choice(item.get("fit"), {"cover", "contain"}, "cover")
        clear = bool(item.get("clear"))

        if clear:
            old = existing.pop(key, None)
            if old:
                old_path = (project_dir / old.get("src", "")).resolve()
                try:
                    old_path.relative_to(project_dir.resolve())
                    if old_path.is_file():
                        old_path.unlink()
                except Exception:
                    pass
            continue

        file_payload = item.get("file") if isinstance(item.get("file"), dict) else None
        if file_payload:
            old = existing.get(key)
            if old:
                old_path = (project_dir / old.get("src", "")).resolve()
                try:
                    old_path.relative_to(project_dir.resolve())
                    if old_path.is_file():
                        old_path.unlink()
                except Exception:
                    pass
            saved = decode_media_file_payload(file_payload, project_dir, slide, cue)
            existing[key] = {
                "id": f"s{slide}-c{cue}-{uuid.uuid4().hex[:8]}",
                "slide": slide,
                "cue": cue,
                "layout": layout,
                "fit": fit,
                "fit_user_set": True,
                "start": 0,
                **saved,
            }
        elif key in existing:
            existing[key]["layout"] = layout
            existing[key]["fit"] = fit
            existing[key]["fit_user_set"] = True

    cues = sorted(existing.values(), key=lambda item: (int(item["slide"]), int(item["cue"])))
    save_media_cues(project_dir, cues)
    apply_media_cues_to_index(project_dir, cues)
    return cues


def append_log(job_id: str, text: str) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job["logs"] = (job.get("logs", "") + text)[-MAX_LOG_CHARS:]
        job["updated_at"] = time.time()


def set_job_state(job_id: str, **updates: object) -> None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        if not job:
            return
        job.update(updates)
        job["updated_at"] = time.time()


def final_video_url(project: str) -> str:
    return f"/slide/{quote(project)}/output/final_video.mp4"


def run_job(job_id: str, cmd: list[str], project: str, project_dir: Path, env_updates: dict[str, str] | None = None) -> None:
    env = apply_runtime_env(os.environ.copy())
    env["PYTHONUNBUFFERED"] = "1"
    if env_updates:
        env.update(env_updates)
    pretty_cmd = " ".join(shlex.quote(part) for part in cmd)
    set_job_state(job_id, status="running", command=pretty_cmd, started_at=time.time())
    append_log(job_id, f"$ {pretty_cmd}\n\n")
    try:
        proc = subprocess.Popen(
            cmd,
            cwd=str(REPO_ROOT),
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
        )
    except Exception as exc:
        append_log(job_id, f"Failed to start render: {exc}\n")
        set_job_state(job_id, status="failed", returncode=-1, finished_at=time.time())
        return
    assert proc.stdout is not None
    for line in proc.stdout:
        append_log(job_id, line)
    returncode = proc.wait()
    video_path = project_dir / "output" / "final_video.mp4"
    if returncode == 0 and video_path.exists():
        append_log(job_id, f"\nDone: {video_path}\n")
        set_job_state(job_id, status="done", returncode=returncode, finished_at=time.time(), video_url=final_video_url(project))
    elif returncode == 0:
        append_log(job_id, "\nRender finished, but final_video.mp4 was not found.\n")
        set_job_state(job_id, status="failed", returncode=returncode, finished_at=time.time())
    else:
        append_log(job_id, f"\nRender failed with exit code {returncode}.\n")
        set_job_state(job_id, status="failed", returncode=returncode, finished_at=time.time())


def build_render_command(payload: dict) -> tuple[list[str], str, Path, dict[str, str]]:
    project = str(payload.get("project") or "").strip()
    project_dir = require_slide_project(project)
    ensure_pause_controls(project_dir)
    ensure_contextual_hero_logo(project_dir)
    media_cues = load_media_cues(project_dir)
    if media_cues:
        apply_media_cues_to_index(project_dir, media_cues)
    apply_layout_guardrails_to_index(project_dir)
    speed = coerce_speed(payload.get("speed", 1.1))
    engine = str(payload.get("engine") or "").strip().lower()

    if engine in {"elevenlabs", "elevenlab"}:
        audio_path = decode_audio_payload(payload.get("audio", {}), project_dir)
        return (
            [
                str(RENDER_PYTHON),
                "-u",
                str(REPO_ROOT / "render_elevenlabs.py"),
                str(project_dir),
                str(audio_path),
                "--speed",
                f"{speed:g}",
            ],
            "elevenlabs",
            project_dir,
            brand_env_updates(),
        )

    if engine in {"edgetts", "edtts", "edge_tts", "edge-tts"}:
        voice = str(payload.get("voice") or "vi-VN-HoaiMyNeural").strip()
        if not re.fullmatch(r"[A-Za-z0-9._-]+", voice):
            raise ValueError("Invalid Edge TTS voice name.")
        cmd = [
            str(RENDER_PYTHON),
            "-u",
            str(REPO_ROOT / "render_edgetts.py"),
            str(project_dir),
            "--speed",
            f"{speed:g}",
            "--voice",
            voice,
        ]
        if bool(payload.get("force")):
            cmd.append("--force")
        return cmd, "edgetts", project_dir, brand_env_updates()

    if engine in {"lucylab", "lucy_lab", "lucy-lab"}:
        voice_id = clean_voice_id(str(payload.get("voice_id") or ""))
        cmd = [
            str(RENDER_PYTHON),
            "-u",
            str(REPO_ROOT / "render_lucylab.py"),
            str(project_dir),
            "--speed",
            f"{speed:g}",
            "--voice-id",
            voice_id,
        ]
        if bool(payload.get("force")):
            cmd.append("--force")
        env_updates = brand_env_updates()
        env_updates.update(
            {
                "LUCYLAB_API_KEY": lucylab_api_key(),
                "LUCYLAB_BASE_URL": lucylab_base_url(),
            }
        )
        return (
            cmd,
            "lucylab",
            project_dir,
            env_updates,
        )

    raise ValueError("Engine must be elevenlabs, edgetts, or lucylab.")


def get_project_config(project: str) -> dict:
    project_dir = require_slide_project(project)
    ensure_pause_controls(project_dir)
    ensure_contextual_hero_logo(project_dir)
    media_cues = load_media_cues(project_dir)
    if media_cues:
        apply_media_cues_to_index(project_dir, media_cues)
    apply_layout_guardrails_to_index(project_dir)
    
    app_js = (project_dir / "app.js").read_text(encoding="utf-8")
    script_txt_path = project_dir / "script-90s.txt"
    script_txt = script_txt_path.read_text(encoding="utf-8") if script_txt_path.exists() else ""
    
    m_transitions = re.search(r"const slideTransitions = \[([^\]]+)\];", app_js)
    transitions = [x.strip().strip("'\" \n") for x in m_transitions.group(1).split(",")] if m_transitions else []
    
    m_reveals = re.search(r"const slideReveals = \[([^\]]+)\];", app_js)
    reveals = [x.strip().strip("'\" \n") for x in m_reveals.group(1).split(",")] if m_reveals else []
    
    index_html = (project_dir / "index.html").read_text(encoding="utf-8")
    m_bgm = re.search(r'<option value="([^"]+)" selected', index_html)
    bgm = m_bgm.group(1) if m_bgm else "ambient"
    
    scripts = [line for line in script_txt.splitlines() if line.strip()]
    
    style_css = (project_dir / "style.css").read_text(encoding="utf-8")
    m_primary = re.search(r"--primary:\s*([^;]+);", style_css)
    primary = m_primary.group(1).strip() if m_primary else "#00e676"
    
    m_accent = re.search(r"--accent:\s*([^;]+);", style_css)
    accent = m_accent.group(1).strip() if m_accent else "#ffab40"
    
    m_bg_dark = re.search(r"--bg-dark:\s*([^;]+);", style_css)
    bg_dark = m_bg_dark.group(1).strip() if m_bg_dark else "#030807"
    
    return {
        "project": project,
        "bgm": bgm,
        "transitions": transitions,
        "reveals": reveals,
        "scripts": scripts,
        "media_cues": media_cues,
        "primary": primary,
        "accent": accent,
        "bg_dark": bg_dark
    }


def save_project_config(payload: dict) -> dict:
    project = str(payload.get("project") or "").strip()
    project_dir = require_slide_project(project)
    
    bgm = str(payload.get("bgm") or "ambient")
    transitions = payload.get("transitions") or []
    reveals = payload.get("reveals") or []
    scripts = payload.get("scripts") or []
    primary = str(payload.get("primary") or "#00e676")
    accent = str(payload.get("accent") or "#ffab40")
    bg_dark = str(payload.get("bg_dark") or "#030807")
    
    index_html_path = project_dir / "index.html"
    if index_html_path.exists():
        index_html = index_html_path.read_text(encoding="utf-8")
        index_html = re.sub(r'(<select id="bgmSelect"[^>]*>.*?)(<option[^>]+) selected([^>]*>)', r'\1\2\3', index_html, flags=re.DOTALL)
        index_html = re.sub(f'(<option value="{bgm}")', r'\1 selected', index_html)
        index_html_path.write_text(index_html, encoding="utf-8")
    
    app_js_path = project_dir / "app.js"
    if app_js_path.exists():
        app_js = app_js_path.read_text(encoding="utf-8")
        
        t_str = ", ".join(f"'{t}'" for t in transitions)
        app_js = re.sub(r"const slideTransitions = \[([^\]]*)\];", f"const slideTransitions = [{t_str}];", app_js)
        
        r_str = ", ".join(f"'{r}'" for r in reveals)
        app_js = re.sub(r"const slideReveals = \[([^\]]*)\];", f"const slideReveals = [{r_str}];", app_js)
        
        s_str = ",\n  ".join(json.dumps(s, ensure_ascii=False) for s in scripts)
        app_js = re.sub(r"const slideScripts = \[.*?\];", f"const slideScripts = [\n  {s_str}\n];", app_js, flags=re.DOTALL)
        
        app_js_path.write_text(app_js, encoding="utf-8")
    
    script_txt_path = project_dir / "script-90s.txt"
    script_txt_path.write_text("\n".join(scripts) + "\n", encoding="utf-8")
    
    style_css_path = project_dir / "style.css"
    if style_css_path.exists():
        style_css = style_css_path.read_text(encoding="utf-8")
        style_css = re.sub(r"--primary:\s*([^;]+);", f"--primary: {primary};", style_css)
        style_css = re.sub(r"--accent:\s*([^;]+);", f"--accent: {accent};", style_css)
        style_css = re.sub(r"--bg-dark:\s*([^;]+);", f"--bg-dark: {bg_dark};", style_css)
        style_css_path.write_text(style_css, encoding="utf-8")

    media_cues = update_project_media_cues(project_dir, payload.get("media_cues"), scripts)
    
    return {"ok": True, "media_cues": media_cues}


def has_running_job(project: str) -> bool:
    with JOBS_LOCK:
        return any(job.get("project") == project and job.get("status") in {"queued", "running"} for job in JOBS.values())


def create_job(payload: dict) -> dict:
    project = str(payload.get("project") or "").strip()
    require_slide_project(project)
    if has_running_job(project):
        raise RuntimeError(f"Project '{project}' already has a running render job.")
    cmd, engine, project_dir, env_updates = build_render_command(payload)
    job_id = uuid.uuid4().hex[:12]
    now = time.time()
    job = {
        "id": job_id,
        "project": project,
        "engine": engine,
        "status": "queued",
        "logs": "",
        "created_at": now,
        "updated_at": now,
        "video_url": None,
        "project_path": str(project_dir),
    }
    with JOBS_LOCK:
        JOBS[job_id] = job
    thread = threading.Thread(target=run_job, args=(job_id, cmd, project, project_dir, env_updates), daemon=True)
    thread.start()
    return job


def get_job(job_id: str) -> dict | None:
    with JOBS_LOCK:
        job = JOBS.get(job_id)
        return dict(job) if job else None


def delete_project_output(payload: dict) -> dict:
    project = str(payload.get("project") or "").strip()
    if not bool(payload.get("confirm")):
        raise ValueError("Missing delete confirmation.")
    if has_running_job(project):
        raise RuntimeError(f"Project '{project}' has a running render job.")
    project_dir = require_slide_project(project)
    output_dir = (project_dir / "output").resolve()
    try:
        output_dir.relative_to(project_dir.resolve())
    except ValueError as exc:
        raise ValueError("Invalid output path.") from exc
    existed = output_dir.exists()
    if existed:
        if not output_dir.is_dir():
            raise ValueError("Output path exists but is not a directory.")
        shutil.rmtree(output_dir)
    return {"ok": True, "project": project_dir.name, "deleted": existed, "output_url": final_video_url(project_dir.name)}


def render_slide_preview_html(project: str) -> bytes:
    project_dir = require_slide_project(project)
    ensure_pause_controls(project_dir)
    ensure_contextual_hero_logo(project_dir)
    media_cues = load_media_cues(project_dir)
    if media_cues:
        apply_media_cues_to_index(project_dir, media_cues)
    apply_layout_guardrails_to_index(project_dir)
    html_text = (project_dir / "index.html").read_text(encoding="utf-8")
    base_tag = f'<base href="/slide/{quote(project_dir.name)}/" />'
    preview_css = """
<style>
html, body { margin: 0 !important; padding: 0 !important; overflow: hidden !important; background: #000 !important; }
.side-controls, .script-panel, .audio-panel { display: none !important; }
.main-wrapper { display: block !important; margin: 0 !important; padding: 0 !important; }
.slide-container { transform: none !important; transform-origin: top left !important; margin: 0 !important; }
</style>
"""
    if "<head>" in html_text:
        html_text = html_text.replace("<head>", f"<head>\n{base_tag}", 1)
    else:
        html_text = f"{base_tag}\n{html_text}"
    if "</head>" in html_text:
        html_text = html_text.replace("</head>", f"{preview_css}\n{brand_injection_html()}\n</head>", 1)
    else:
        html_text = f"{preview_css}\n{brand_injection_html()}\n{html_text}"
    return html_text.encode("utf-8")


def short_html_path(path: str) -> str:
    raw = str(path or "")
    if len(raw) <= 64:
        return raw
    return "..." + raw[-61:]


def render_home_html(selected_project: str | None = None) -> bytes:
    projects = list_projects()
    settings = storage_settings()
    project_names = {project["name"] for project in projects}
    selected_project = selected_project if selected_project in project_names else (projects[0]["name"] if projects else "")
    lucylab_voice_options = "\n".join(
        f'<option value="{html.escape(voice["id"])}">{html.escape(voice["name"])} - {html.escape(voice["id"])}</option>'
        for voice in settings["lucylab_voices"]
    ) or '<option value="">Chưa có voice ID</option>'
    brand = settings["brand"]
    brand_name = html.escape(brand.get("name") or "")
    brand_handle = html.escape(brand.get("handle") or "")
    brand_logo_url = html.escape(brand.get("logo_url") or "/web/avrothix.ico")
    brand_logo_hidden = "" if brand.get("has_logo") else " hidden"

    rows = []
    for project in projects:
        name = html.escape(project["name"])
        href = html.escape(project["preview_url"])
        project_path = html.escape(project.get("path") or f"slide/{project['name']}")
        video_link = (
            f'<a class="small-link icon-btn" href="{html.escape(project["video_url"])}" target="_blank" rel="noreferrer" title="Mở video"><span class="btn-icon">▶</span><span>Mở</span></a>'
            if project["video_url"]
            else '<span class="icon-btn disabled" title="Chưa có video"><span class="btn-icon">▶</span><span>Mở</span></span>'
        )
        status = "Sẵn sàng" if project["has_script"] else "Thiếu script"
        status_class = "ok" if project["has_script"] else "bad"
        selected_class = " selected" if project["name"] == selected_project else ""
        rows.append(
            f"""
            <li class="project-row{selected_class}" data-project="{name}">
              <div class="project-main">
                <span class="project-name">{name}</span>
                <span class="project-path" title="{project_path}">{name} · {project["script_count"] or "?"} slide</span>
              </div>
              <span class="project-count">{project["script_count"] or "?"} slide</span>
              <span class="status-pill {status_class}">{status}</span>
              <div class="actions">
                <button class="select-btn icon-btn" type="button" data-project="{name}" title="Chọn project"><span class="btn-icon">✓</span><span>Chọn</span></button>
                <a class="small-link icon-btn" href="{href}" target="_blank" rel="noreferrer" title="Mở slide"><span class="btn-icon">↗</span><span>Xem</span></a>
                <span class="row-video-slot">{video_link}</span>
                <button class="delete-output-btn icon-btn" type="button" data-project="{name}" title="Xoá output"><span class="btn-icon">×</span><span>Xoá</span></button>
              </div>
            </li>
            """
        )
    body = "\n".join(rows) or '<li class="empty">Chưa có dự án slide nào.</li>'
    storage_title = html.escape(settings["storage_root"])
    return render_page_shell(
        title="Avrothix Studio",
        body=f"""
  <div class="app-frame">
    <header class="dashboard-header">
      <div class="brand-lockup">
        <img src="/web/avrothix.ico" alt="ShortViet" class="brand-mark" />
        <div>
          <h1>Avrothix Studio</h1>
          <p>Desktop render workspace</p>
        </div>
      </div>
      <div class="header-tools">
        <button class="refresh-btn icon-btn" id="refreshProjects" type="button" title="Làm mới danh sách"><span class="btn-icon">↻</span><span>Làm mới</span></button>
        <div class="header-stat"><strong>{len(projects)}</strong><span>dự án</span></div>
      </div>
    </header>

    <main class="dashboard-shell">
      <aside class="slide-list panel">
        <div class="panel-head">
          <div>
            <p class="kicker">Library</p>
            <h2>Project slide</h2>
          </div>
        </div>
        <section class="storage-card" aria-label="Nơi lưu trữ">
          <div class="storage-copy">
            <span>Nơi lưu project</span>
            <strong id="storagePath" title="{storage_title}">{storage_title}</strong>
            <small>Các file bắt buộc và output đều nằm trong thư mục này.</small>
          </div>
          <div class="storage-actions">
            <button class="icon-btn" id="chooseStorage" type="button"><span class="btn-icon">…</span><span>Nơi Lưu Trữ</span></button>
            <button class="icon-btn" id="defaultStorage" type="button" data-path="{html.escape(settings["default_storage_root"])}"><span class="btn-icon">↩</span><span>Mặc định</span></button>
          </div>
        </section>
        <ol class="project-list" id="projectList">{body}</ol>
      </aside>
      <div class="layout-resizer" role="separator" aria-orientation="vertical" aria-label="Kéo để đổi kích thước Library" tabindex="0" data-layout-resizer="library" title="Kéo để đổi kích thước Library, double-click để reset"></div>

      <section class="preview-panel panel">
        <div class="preview-head">
          <div>
            <p class="kicker">Preview</p>
            <h2 id="previewTitle">Chưa chọn dự án</h2>
            <span id="previewMeta">slide/...</span>
          </div>
          <div class="preview-controls">
            <div class="preview-tabs" aria-label="Chọn kiểu preview">
              <button class="preview-tab active" type="button" data-preview-mode="slide">Slide</button>
              <button class="preview-tab" type="button" data-preview-mode="video">Video</button>
            </div>
            <div class="preview-actions">
              <a class="small-link icon-btn" id="previewLink" href="#" target="_blank" rel="noreferrer"><span class="btn-icon">↗</span><span>Mở slide</span></a>
              <a class="small-link icon-btn" id="existingVideoLink" href="#" target="_blank" rel="noreferrer" hidden><span class="btn-icon">▶</span><span>Mở video</span></a>
              <button class="icon-btn" id="pausePreviewAudio" type="button"><span class="btn-icon"><i class="fa-solid fa-pause"></i></span><span>Dừng slide</span></button>
              <button class="delete-output-btn icon-btn" id="deleteSelectedOutput" type="button"><span class="btn-icon">×</span><span>Xoá output</span></button>
            </div>
          </div>
        </div>
        <div class="preview-stage" id="previewStage">
          <div class="phone-frame">
            <iframe id="slidePreview" title="Slide preview" loading="lazy"></iframe>
            <video id="videoPreview" controls playsinline hidden></video>
            <div class="preview-empty" id="previewEmpty" hidden>
              <strong>Chưa có final_video.mp4</strong>
              <span>Render xong video sẽ hiện trong khung này.</span>
            </div>
          </div>
        </div>
      </section>
      <div class="layout-resizer" role="separator" aria-orientation="vertical" aria-label="Kéo để đổi kích thước Preview" tabindex="0" data-layout-resizer="preview" title="Kéo để đổi kích thước Preview, double-click để reset"></div>

      <section class="render-machine panel">
        <div class="workspace-tabs" aria-label="Khu vực thao tác">
          <button class="workspace-tab active" type="button" data-workspace-pane="render">Render</button>
          <button class="workspace-tab" type="button" data-workspace-pane="customize">Customize</button>
          <button class="workspace-tab" type="button" data-workspace-pane="create">Create</button>
          <button class="workspace-tab" type="button" data-workspace-pane="brand">Brand</button>
        </div>

        <div class="workspace-pane render-pane" data-pane-name="render">
          <div class="render-heading">
            <p class="kicker">Render local</p>
            <h2>Bộ máy render</h2>
          </div>
          <div class="selected-box">
            <div>
              <strong id="selectedName">Chưa chọn dự án</strong>
              <span id="selectedPath">slide/...</span>
            </div>
            <span class="status-pill ok" id="selectedBadge">0 slide</span>
          </div>
          <div class="status warn" id="renderStatus" hidden></div>

          <div class="tabs">
            <button class="tab active" data-engine="elevenlabs" type="button">ElevenLabs</button>
            <button class="tab" data-engine="edgetts" type="button">Edge TTS</button>
            <button class="tab" data-engine="lucylab" type="button">LucyLab</button>
          </div>

          <div class="engine-pane-stack">
            <div data-pane="elevenlabs">
              <label class="field">
                <span>File voiceover đầy đủ</span>
                <input id="elevenFile" type="file" accept="audio/*,.mp3,.wav,.m4a,.aac,.ogg" />
              </label>
            </div>
            <div data-pane="edgetts" hidden>
              <label class="field">
                <span>Giọng Edge TTS</span>
                <input id="edgeVoice" type="text" value="vi-VN-HoaiMyNeural" />
              </label>
              <label class="check"><input id="edgeForce" type="checkbox" />Tạo lại audio cache</label>
            </div>
            <div data-pane="lucylab" hidden>
              <label class="field">
                <span>LucyLab API key</span>
                <div class="key-row">
                  <input id="lucylabKey" type="password" placeholder="{"Đã lưu key" if settings["has_lucylab_key"] else "Dán LUCYLAB_API_KEY"}" autocomplete="off" />
                  <button class="icon-btn" id="saveLucylabSettings" type="button"><span class="btn-icon">✓</span><span>Lưu</span></button>
                </div>
              </label>
              <label class="field">
                <span>Voice LucyLab</span>
                <select id="lucylabVoiceSelect">{lucylab_voice_options}</select>
              </label>
              <div class="voice-manager">
                <input id="lucylabVoiceName" type="text" placeholder="Tên voice" />
                <input id="lucylabVoiceId" type="text" placeholder="Voice ID" />
                <button class="icon-btn" id="addLucylabVoice" type="button" title="Thêm voice"><span class="btn-icon">+</span><span>Thêm</span></button>
                <button class="delete-output-btn icon-btn" id="deleteLucylabVoice" type="button" title="Xoá voice đang chọn"><span class="btn-icon">×</span><span>Xoá</span></button>
              </div>
              <label class="check"><input id="lucylabForce" type="checkbox" />Tạo lại audio cache</label>
            </div>
          </div>

          <div class="audio-speed-block">
            <label class="field">
              <span>Tốc độ audio</span>
              <input id="renderSpeed" type="number" min="0.5" max="2" step="0.05" value="1.1" />
            </label>
            <div class="speed-presets" aria-label="Chọn nhanh tốc độ audio">
              <button class="speed-preset active" type="button" data-speed="1.1">1.1</button>
              <button class="speed-preset" type="button" data-speed="1.15">1.15</button>
              <button class="speed-preset" type="button" data-speed="1.2">1.2</button>
              <button class="speed-preset" type="button" data-speed="1.25">1.25</button>
            </div>
          </div>

          <div class="form-actions">
            <button class="start" id="startRender" type="button" {"disabled" if not projects else ""}>Bắt đầu render</button>
            <a class="action-button action-video" id="videoLink" href="#" target="_blank" rel="noreferrer" hidden><span class="btn-icon">▶</span><span>Mở video cuối</span></a>
          </div>

          <div class="render-state" id="renderState" hidden>
            <div class="state-head"><span class="state-dot"></span><strong id="stateTitle">Trạng thái render</strong></div>
            <ol class="state-list" id="stateList"></ol>
          </div>
        </div>

        <div class="workspace-pane customize-pane" data-pane-name="customize" hidden>
          <div class="customizer-box" style="padding: 24px;">
            <div class="render-heading">
              <p class="kicker">Slide Customizer</p>
              <h2>Tuỳ Chỉnh Slide</h2>
            </div>
            
            <div class="status warn" id="customizeStatus">Đang tải cấu hình...</div>
            
            <div id="customizeForm" hidden>
              <!-- Global Settings -->
              <div class="settings-group" style="margin-bottom: 24px;">
                <h3 style="margin-bottom: 12px; font-size: 15px; color: var(--accent);">Global Settings</h3>
                <label class="field" style="margin-bottom: 12px;">
                  <span>Nhạc nền (BGM)</span>
                  <select id="custBgm">
                    <option value="ambient">Ambient</option>
                    <option value="cinematic">Cinematic</option>
                    <option value="lofi">Lo-fi</option>
                    <option value="piano">Piano</option>
                    <option value="dark">Dark</option>
                    <option value="none">Tắt</option>
                  </select>
                </label>
                <div class="color-row" style="display: flex; gap: 12px; margin-bottom: 12px;">
                  <label class="field" style="flex: 1;">
                    <span>Màu Primary</span>
                    <div style="display: flex; align-items: center; gap: 8px;">
                      <input type="color" id="custPrimary" value="#00e676" style="width: 32px; height: 32px; padding: 0; border: none; border-radius: 4px; background: transparent; cursor: pointer;" />
                      <input type="text" id="custPrimaryText" style="flex: 1;" />
                    </div>
                  </label>
                  <label class="field" style="flex: 1;">
                    <span>Màu Accent</span>
                    <div style="display: flex; align-items: center; gap: 8px;">
                      <input type="color" id="custAccent" value="#ffab40" style="width: 32px; height: 32px; padding: 0; border: none; border-radius: 4px; background: transparent; cursor: pointer;" />
                      <input type="text" id="custAccentText" style="flex: 1;" />
                    </div>
                  </label>
                  <label class="field" style="flex: 1;">
                    <span>Màu Nền (Dark)</span>
                    <div style="display: flex; align-items: center; gap: 8px;">
                      <input type="color" id="custBgDark" value="#030807" style="width: 32px; height: 32px; padding: 0; border: none; border-radius: 4px; background: transparent; cursor: pointer;" />
                      <input type="text" id="custBgDarkText" style="flex: 1;" />
                    </div>
                  </label>
                </div>
              </div>

              <!-- Slides List Settings -->
              <div class="settings-group">
                <h3 style="margin-bottom: 12px; font-size: 15px; color: var(--accent);">Slides Content & Effects</h3>
                <div id="custSlidesList" style="display: flex; flex-direction: column; gap: 16px;"></div>
              </div>

              <div class="form-actions" style="margin-top: 24px;">
                <button class="start" id="saveCustomizeBtn" type="button">Lưu cấu hình</button>
                <button class="action-button action-secondary" id="renderAfterCustomizeBtn" type="button"><span class="btn-icon">↳</span><span>Lưu & chuyển sang Render</span></button>
              </div>
            </div>
          </div>
        </div>

        <div class="workspace-pane create-pane" data-pane-name="create" hidden>
          <div class="create-box">
            <div class="render-heading">
              <p class="kicker">Create Video</p>
              <h2>Tạo project bằng AI</h2>
            </div>
            <label class="field">
              <span>Gemini API key</span>
              <div class="key-row">
                <input id="geminiKey" type="password" placeholder="{"Đã lưu key" if settings["has_gemini_key"] else "Dán GEMINI_API_KEY"}" autocomplete="off" />
                <button class="icon-btn" id="saveGeminiKey" type="button"><span class="btn-icon">✓</span><span>Lưu</span></button>
              </div>
            </label>
            <label class="field"><span>Ý tưởng / chủ đề</span><textarea id="ideaInput" rows="5" placeholder="Ví dụ: Vì sao AI agent sẽ thay đổi cách doanh nghiệp vận hành trong 2026?"></textarea></label>
            <label class="field"><span>URL nguồn hoặc bài viết</span><input id="sourceUrlInput" type="url" placeholder="https://..." /></label>
            <label class="field"><span>Tên project</span><input id="projectNameInput" type="text" placeholder="tu-dong-neu-de-trong" /></label>
            <input id="visualTemplateInput" type="hidden" value="auto" />
            <div class="template-picker">
              <div class="template-picker-head">
                <span>Visual template</span>
                <small>Chọn style tổng thể cho video</small>
              </div>
              <div class="template-card-grid" id="visualTemplateCards">
                <button class="template-card active" type="button" data-visual-template="auto"><span class="template-swatch swatch-auto"></span><strong>Auto</strong><small>AI tự chọn</small></button>
                <button class="template-card" type="button" data-visual-template="editorial-paper"><span class="template-swatch swatch-editorial"></span><strong>Editorial</strong><small>Paper news</small></button>
                <button class="template-card" type="button" data-visual-template="market-ledger"><span class="template-swatch swatch-ledger"></span><strong>Ledger</strong><small>Business</small></button>
                <button class="template-card" type="button" data-visual-template="chalkboard-class"><span class="template-swatch swatch-chalk"></span><strong>Class</strong><small>Education</small></button>
                <button class="template-card" type="button" data-visual-template="broadcast-signal"><span class="template-swatch swatch-broadcast"></span><strong>Signal</strong><small>News</small></button>
                <button class="template-card" type="button" data-visual-template="pop-sticker"><span class="template-swatch swatch-pop"></span><strong>Sticker</strong><small>Social</small></button>
                <button class="template-card" type="button" data-visual-template="lab-glass"><span class="template-swatch swatch-lab"></span><strong>Lab</strong><small>AI/Science</small></button>
                <button class="template-card" type="button" data-visual-template="luxury-mono"><span class="template-swatch swatch-luxury"></span><strong>Luxury</strong><small>Premium</small></button>
              </div>
            </div>
            <div class="style-grid">
              <label class="field field-wide">
                <span>Workflow style</span>
                <select id="workflowPackInput">
                  <option value="auto">Tự động chọn theo chủ đề</option>
                  <option value="ai-news">AI News</option>
                  <option value="education">Education</option>
                  <option value="platform-social">Platform & Social</option>
                  <option value="brand-commerce">Brand & Commerce</option>
                  <option value="finance-market">Finance & Market</option>
                  <option value="science-health">Science & Health</option>
                  <option value="case-study">Case Study</option>
                  <option value="mythbuster">Mythbuster</option>
                </select>
              </label>
              <label class="field">
                <span>Bố cục thành phần</span>
                <select id="templatePackInput">
                  <option value="auto">Tự động theo nội dung</option>
                  <option value="cinematic">Cinematic</option>
                  <option value="casefile">Casefile</option>
                  <option value="commerce">Commerce</option>
                  <option value="newsroom">Newsroom</option>
                  <option value="blueprint">Blueprint</option>
                  <option value="mythbuster">Mythbuster</option>
                </select>
              </label>
              <label class="field">
                <span>Motion pack</span>
                <select id="motionPackInput">
                  <option value="auto">Tự động theo insight</option>
                  <option value="orbit">Orbit</option>
                  <option value="iceberg">Iceberg</option>
                  <option value="gravity">Gravity</option>
                  <option value="fracture">Fracture</option>
                  <option value="radar">Radar</option>
                  <option value="timeline">Timeline</option>
                </select>
              </label>
            </div>
            <button class="start create-start" id="generateProject" type="button">Render Slide</button>
            <div class="status warn" id="createStatus" hidden></div>
          </div>
        </div>

        <div class="workspace-pane brand-pane" data-pane-name="brand" hidden>
          <div class="brand-kit-box">
            <div class="render-heading">
              <p class="kicker">Brand Kit</p>
              <h2>Thương hiệu video</h2>
            </div>
            <div class="brand-preview-card">
              <div class="brand-preview-logo">
                <img id="brandLogoPreview" src="{brand_logo_url}" alt="Brand logo"{brand_logo_hidden} />
                <span id="brandLogoFallback" {"hidden" if brand.get("has_logo") else ""}>BR</span>
              </div>
              <div>
                <strong id="brandPreviewHandle">{brand_handle or "@brandcuaban"}</strong>
                <span id="brandPreviewName">{brand_name or "Brand khách hàng"}</span>
              </div>
            </div>
            <label class="field">
              <span>Handle hiển thị</span>
              <input id="brandHandleInput" type="text" value="{brand_handle}" placeholder="@brandcuaban" maxlength="80" />
            </label>
            <label class="field">
              <span>Tên brand</span>
              <input id="brandNameInput" type="text" value="{brand_name}" placeholder="Tên kênh hoặc công ty" maxlength="80" />
            </label>
            <label class="field">
              <span>Logo</span>
              <input id="brandLogoFile" type="file" accept="image/png,image/jpeg,image/webp,image/gif,image/x-icon,.ico" />
            </label>
            <button class="start brand-save" id="saveBrandKit" type="button">Lưu Brand Kit</button>
            <div class="status warn" id="brandStatus" hidden></div>
          </div>
        </div>
      </section>
    </main>
  </div>
""",
        extra_script=f"""
  <script>
    window.__PROJECTS__ = {json.dumps(projects, ensure_ascii=False)};
    window.__INITIAL_PROJECT__ = {json.dumps(selected_project, ensure_ascii=False)};
    window.__SETTINGS__ = {json.dumps(settings, ensure_ascii=False)};
  </script>
  <script src="/web/render_page.js?v=20260510-media-fit-pause"></script>
""",
    )


def render_page_shell(title: str, body: str, extra_style: str = "", extra_script: str = "") -> bytes:
    html_text = f"""<!DOCTYPE html>
<html lang="vi">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html.escape(title)}</title>
  <link rel="icon" href="/web/avrothix.ico?v=2" />
  <style>
    :root {{
      color-scheme: dark;
      --bg: #08100d;
      --panel: rgba(11, 22, 17, 0.82);
      --line: rgba(171, 255, 207, 0.18);
      --text: #f4fff8;
      --muted: rgba(244, 255, 248, 0.62);
      --accent: #69f0ae;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      min-height: 100vh;
      font-family: ui-sans-serif, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--text);
      background: #050807;
    }}
    a {{ color: inherit; }}
    .small-link {{ color: var(--text); background: rgba(255,255,255,0.09); }}
{extra_style}
  </style>
  <link rel="stylesheet" href="/web/desktop_ui.css?v=20260510-media-fit-pause" />
</head>
<body>
{body}
{extra_script}
</body>
</html>
"""
    return html_text.encode("utf-8")


class WebHandler(SimpleHTTPRequestHandler):
    server_version = "ShortVietStudio/0.2"

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(REPO_ROOT), **kwargs)

    def handle(self) -> None:
        try:
            super().handle()
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            return

    def log_message(self, format: str, *args: object) -> None:
        timestamp = time.strftime("%H:%M:%S")
        if format == '"%s" %s %s' and len(args) >= 3:
            request_line = str(args[0])
            parts = request_line.split()
            method = parts[0] if parts else self.command
            target = parts[1] if len(parts) > 1 else self.path
            status = str(args[1])
            print(f"{color_text(timestamp, 'dim')} {method} {target} {status}", file=sys.stderr)
            return
        print(f"{color_text(timestamp, 'dim')} {format % args}", file=sys.stderr)

    def end_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        if self.path.startswith("/web/"):
            self.send_header("Cache-Control", "no-store, max-age=0")
        super().end_headers()

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.end_headers()

    def send_json(self, status: int, payload: object) -> None:
        data = json_dumps(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_html(self, status: int, data: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_redirect(self, location: str) -> None:
        self.send_response(302)
        self.send_header("Location", location)
        self.end_headers()

    def send_local_file(self, path: Path, head_only: bool = False) -> None:
        file_size = path.stat().st_size
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        range_header = self.headers.get("Range")
        start = 0
        end = file_size - 1
        status = 200
        if range_header and range_header.startswith("bytes="):
            raw_range = range_header.split("=", 1)[1].split(",", 1)[0]
            raw_start, _, raw_end = raw_range.partition("-")
            try:
                if raw_start:
                    start = int(raw_start)
                if raw_end:
                    end = int(raw_end)
                if start > end or start < 0 or end >= file_size:
                    raise ValueError
                status = 206
            except ValueError:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{file_size}")
                self.end_headers()
                return
        length = max(0, end - start + 1)
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{file_size}")
        self.end_headers()
        if head_only:
            return
        with path.open("rb") as file:
            file.seek(start)
            remaining = length
            while remaining > 0:
                chunk = file.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                self.wfile.write(chunk)
                remaining -= len(chunk)

    def read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length") or "0")
        if length <= 0:
            raise ValueError("Missing request body.")
        if length > MAX_UPLOAD_BYTES * 2:
            raise ValueError("Request body is too large.")
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/":
            selected = (parse_qs(parsed.query).get("project") or [None])[0]
            self.send_html(200, render_home_html(selected))
            return
        if path == "/api/health":
            self.send_json(200, {"ok": True, "root": str(REPO_ROOT), "storage_root": str(configured_slide_root()), "projects": len(list_projects())})
            return
        if path == "/api/projects":
            self.send_json(200, {"projects": list_projects()})
            return
        if path == "/api/settings":
            self.send_json(200, storage_settings())
            return
        if path == "/api/project/config":
            project = (parse_qs(parsed.query).get("project") or [""])[0]
            if not project:
                self.send_json(400, {"error": "Missing project"})
                return
            self.send_json(200, get_project_config(project))
            return
        if path == "/brand/logo":
            logo_path = brand_logo_path()
            if not logo_path:
                self.send_json(404, {"error": "Brand logo not found."})
                return
            self.send_local_file(logo_path)
            return
        if path == "/render":
            self.send_redirect("/")
            return
        if path.startswith("/render/"):
            project = path.split("/render/", 1)[1].strip("/")
            self.send_redirect(f"/?project={quote(unquote(project))}")
            return
        if path.startswith("/preview/"):
            project = unquote(path.split("/preview/", 1)[1].strip("/"))
            try:
                self.send_html(200, render_slide_preview_html(project))
            except FileNotFoundError as exc:
                self.send_html(404, render_page_shell("Preview not found", f"<header><h1>Không tìm thấy preview</h1><p>{html.escape(str(exc))}</p></header>"))
            except Exception as exc:
                self.send_html(400, render_page_shell("Preview error", f"<header><h1>Không mở được preview</h1><p>{html.escape(str(exc))}</p></header>"))
            return
        if path == "/slide" or path.startswith("/slide/"):
            try:
                self.send_local_file(resolve_slide_asset(path))
            except FileNotFoundError as exc:
                self.send_json(404, {"error": str(exc)})
            except Exception as exc:
                self.send_json(400, {"error": str(exc)})
            return
        if path.startswith("/api/jobs/"):
            job_id = path.rsplit("/", 1)[-1]
            job = get_job(job_id)
            if not job:
                self.send_json(404, {"error": "Job not found."})
                return
            self.send_json(200, job)
            return
        super().do_GET()

    def do_HEAD(self) -> None:
        path = urlparse(self.path).path
        if path == "/slide" or path.startswith("/slide/"):
            try:
                self.send_local_file(resolve_slide_asset(path), head_only=True)
            except FileNotFoundError:
                self.send_response(404)
                self.end_headers()
            except Exception:
                self.send_response(400)
                self.end_headers()
            return
        super().do_HEAD()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            if path == "/api/settings/storage":
                self.send_json(200, update_storage_root(self.read_json_body()))
                return
            if path == "/api/project/config":
                self.send_json(200, save_project_config(self.read_json_body()))
                return
            if path == "/api/brand":
                self.send_json(200, save_brand_settings(self.read_json_body()))
                return
            if path == "/api/ai/key":
                self.send_json(200, save_gemini_key(self.read_json_body()))
                return
            if path == "/api/ai/generate":
                self.send_json(200, generate_ai_project(self.read_json_body()))
                return
            if path == "/api/tts/lucylab/settings":
                self.send_json(200, save_lucylab_settings(self.read_json_body()))
                return
            if path == "/api/tts/lucylab/voices":
                self.send_json(200, save_lucylab_voice(self.read_json_body()))
                return
            if path == "/api/tts/lucylab/voices/delete":
                self.send_json(200, delete_lucylab_voice(self.read_json_body()))
                return
            if path == "/api/output/delete":
                self.send_json(200, delete_project_output(self.read_json_body()))
                return
            if path == "/api/render":
                self.send_json(202, create_job(self.read_json_body()))
                return
        except RuntimeError as exc:
            self.send_json(409, {"error": str(exc)})
            return
        except Exception as exc:
            self.send_json(400, {"error": str(exc)})
            return
        self.send_json(404, {"error": "Unknown endpoint."})


def main() -> None:
    parser = argparse.ArgumentParser(description="Start the local Avrothix Studio web UI.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), WebHandler)
    url = f"http://{args.host}:{args.port}"
    print()
    print(color_text("Avrothix Studio render server", "bold", "green"))
    print(f"Dashboard: {url}")
    print(f"Workspace: {REPO_ROOT}")
    print(f"Storage: {configured_slide_root()}")
    print()
    sys.stdout.flush()
    if os.environ.get("SHORTVIET_DESKTOP") != "1":
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServer stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
