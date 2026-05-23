#!/usr/bin/env python3
"""Validate slide project: mapping + visual diversity enforcement."""
from __future__ import annotations

import argparse
import re
from html.parser import HTMLParser
from pathlib import Path


DEFAULT_EXPECTED_SLIDES = 7
HOOK_SLIDE_INDEX = 0

# ============================================
# BANNED CLASS NAMES (from old template)
# Validator will FAIL if any of these appear in index.html
# ============================================
BANNED_CLASSES = {
    "hero-orbit", "orbit-ring", "orbit-chip", "hero-core",
    "icon-badge", "icon-badge-large", "icon-badge-info", "icon-badge-accent",
    "icon-badge-danger", "icon-badge-purple", "icon-badge-success",
    "info-card", "card-icon", "card-warning", "card-info", "card-success",
    "terminal-card", "terminal-dot",
    "connector-board", "connector",
    "split-panel",
    "quote-box",
    "conclusion-box", "conclusion-text", "conclusion-sub",
    "flow-diagram", "flow-node", "flow-old", "flow-new", "flow-strike", "flow-glow", "flow-arrow",
    "mock-terminal", "terminal-bar", "terminal-body", "terminal-line",
    "t-prompt", "t-cmd", "t-output", "t-success", "typing-anim",
    "model-badge-card", "model-icon", "model-info", "model-name",
    "model-provider", "model-default-tag",
    "speed-gauge", "gauge-arc", "gauge-needle", "gauge-center",
    "perf-compare", "perf-row", "perf-bar", "perf-bar-track",
    "perf-slow", "perf-fast", "perf-label", "perf-time", "perf-caption",
    "cpu-chip", "chip-body", "chip-core", "chip-pins", "chip-label",
    "stream-visual", "stream-pipe", "stream-data", "stream-status", "stream-caption",
    "core-module-grid", "core-module", "module-ring", "module-icon", "module-info",
    "risk-cards-container", "risk-card", "risk-icon", "risk-text",
    "channel-messages", "c-message", "msg-avatar", "msg-bubble",
    "glowing-conclusion", "glowing-orb", "tech-divider", "tech-line",
    "title-shimmer", "title-glitch",
    "workflow-grid", "workflow-step",
    "premium-traffic-box", "traffic-housing", "traffic-content",
    "timeline-dot", "t-item",
    "hero-content", "eyebrow", "title-main", "hero-caption",
    "kinetic-grid",
}

# ============================================
# BANNED KEYFRAME NAMES (generic names that indicate no creativity)
# ============================================
BANNED_KEYFRAME_NAMES = {
    "pulse", "glow", "fade", "float", "slideup", "slidein", "slidedown",
    "slideleft", "slideright", "fadein", "fadeout", "scalein", "scaleup",
    "scaledown", "moveleft", "moveright", "moveup", "movedown",
    "bounce", "rotate", "spin", "blink",
}

# Keyframes that are part of engine.css (allowed but don't count as custom)
ENGINE_KEYFRAMES = {"gradient-flow", "gradient_flow", "gradientflow"}


class SlideHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.stack = []
        self.slides = []
        self.all_classes: set[str] = set()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {key: value or "" for key, value in attrs}
        classes = set(attr_map.get("class", "").split())
        self.all_classes.update(classes)
        node = {
            "tag": tag,
            "classes": classes,
            "mode": attr_map.get("data-mode") if "slide" in classes else None,
            "slide_elements": 1 if "slide-element" in classes else 0,
            "highlightables": 1 if "highlightable" in classes else 0,
            "lightables": 1 if "lightable" in classes else 0,
        }
        self.stack.append(node)

    def handle_endtag(self, tag: str) -> None:
        if not self.stack:
            return

        node = self.stack.pop()
        if self.stack:
            parent = self.stack[-1]
            parent["slide_elements"] += node["slide_elements"]
            parent["highlightables"] += node["highlightables"]
            parent["lightables"] += node["lightables"]

        if "slide" in node["classes"]:
            self.slides.append(
                {
                    "mode": node["mode"],
                    "slide_elements": int(node["slide_elements"]),
                    "highlightables": int(node["highlightables"]),
                    "lightables": int(node["lightables"]),
                }
            )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate slide/script mapping + visual diversity.")
    parser.add_argument("slide_dir", help="Slide project folder, relative to repo root or absolute")
    parser.add_argument("--expected-slides", type=int, default=DEFAULT_EXPECTED_SLIDES)
    parser.add_argument("--skip-diversity", action="store_true", help="Skip visual diversity checks")
    return parser.parse_args()


def resolve_slide_dir(raw_path: str) -> Path:
    repo_root = Path(__file__).resolve().parent
    slide_dir = Path(raw_path)
    if not slide_dir.is_absolute():
        slide_dir = repo_root / slide_dir
    return slide_dir.resolve()


def split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text.strip()) if part.strip()]


def is_allowed_hook_mapping(index: int, unit_count: int) -> bool:
    return index == HOOK_SLIDE_INDEX and unit_count >= 1


def read_script_lines(script_path: Path) -> list[str]:
    return script_path.read_text(encoding="utf-8").splitlines()


def extract_js_array_body(js: str, variable_name: str) -> str:
    match = re.search(rf"\bconst\s+{re.escape(variable_name)}\s*=\s*\[", js)
    if not match:
        raise ValueError(f"Cannot find const {variable_name} = [...] in app.js")

    start = js.find("[", match.start())
    depth = 0
    quote = ""
    escaped = False
    body_start = start + 1

    for index in range(start, len(js)):
        char = js[index]
        if quote:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == quote:
                quote = ""
            continue

        if char in {"'", '"', "`"}:
            quote = char
            continue
        if char == "[":
            depth += 1
            continue
        if char == "]":
            depth -= 1
            if depth == 0:
                return js[body_start:index]

    raise ValueError(f"Cannot find closing ] for {variable_name} in app.js")


def extract_js_strings(array_body: str) -> list[str]:
    strings = []
    index = 0

    while index < len(array_body):
        char = array_body[index]
        if char not in {"'", '"', "`"}:
            index += 1
            continue

        quote = char
        index += 1
        value = []
        escaped = False

        while index < len(array_body):
            char = array_body[index]
            index += 1

            if escaped:
                if char == "n":
                    value.append("\n")
                elif char == "t":
                    value.append("\t")
                else:
                    value.append(char)
                escaped = False
                continue

            if char == "\\":
                escaped = True
                continue
            if char == quote:
                break
            value.append(char)

        strings.append("".join(value))

    return strings


def read_slide_scripts(app_path: Path) -> list[str]:
    app = app_path.read_text(encoding="utf-8")
    return extract_js_strings(extract_js_array_body(app, "slideScripts"))


def read_html_slides(index_path: Path) -> tuple[list[dict], set[str]]:
    parser = SlideHTMLParser()
    parser.feed(index_path.read_text(encoding="utf-8"))
    return parser.slides, parser.all_classes


def reveal_units(slide: dict) -> int:
    count = slide["slide_elements"]
    if slide["mode"] == "highlight":
        count += slide["highlightables"]
    if slide["mode"] == "traffic-light":
        count += slide["lightables"]
    return count


# ============================================
# VISUAL DIVERSITY CHECKS
# ============================================
def check_banned_classes(html_classes: set[str]) -> list[str]:
    """Check if any banned class names from the old template are used."""
    found = html_classes & BANNED_CLASSES
    if found:
        return [f"BANNED CLASS used: '{cls}' (from old template — must invent new class names)" for cls in sorted(found)]
    return []


def check_style_css_link(index_path: Path) -> list[str]:
    """Check that index.html does NOT link style.css."""
    html = index_path.read_text(encoding="utf-8")
    if re.search(r'href=["\']style\.css["\']', html):
        return ["index.html links 'style.css' — must use 'engine.css' + 'visual.css' instead"]
    return []


def check_visual_css_exists(slide_dir: Path) -> list[str]:
    """Check that visual.css exists."""
    visual_path = slide_dir / "visual.css"
    if not visual_path.is_file():
        return ["Missing 'visual.css' — must create this file with all visual styles"]
    return []


def check_engine_css_link(index_path: Path) -> list[str]:
    """Check that index.html links engine.css."""
    html = index_path.read_text(encoding="utf-8")
    if not re.search(r'href=["\']engine\.css["\']', html):
        return ["index.html does NOT link 'engine.css' — must link both engine.css and visual.css"]
    return []


def check_visual_css_link(index_path: Path) -> list[str]:
    """Check that index.html links visual.css."""
    html = index_path.read_text(encoding="utf-8")
    if not re.search(r'href=["\']visual\.css["\']', html):
        return ["index.html does NOT link 'visual.css' — must link both engine.css and visual.css"]
    return []


def extract_keyframes(css_text: str) -> list[str]:
    """Extract all @keyframes names from CSS."""
    return re.findall(r"@keyframes\s+([\w-]+)", css_text)


def check_custom_keyframes(slide_dir: Path) -> tuple[list[str], list[str]]:
    """Check that visual.css has at least 8 custom keyframes with concept-driven names."""
    visual_path = slide_dir / "visual.css"
    if not visual_path.is_file():
        return ["Cannot check keyframes: visual.css not found"], []

    css = visual_path.read_text(encoding="utf-8")
    keyframes = extract_keyframes(css)
    errors = []
    warnings = []

    # Filter out engine keyframes
    custom_keyframes = [kf for kf in keyframes if kf.lower().replace("-", "").replace("_", "") not in ENGINE_KEYFRAMES]

    if len(custom_keyframes) < 8:
        errors.append(f"visual.css has {len(custom_keyframes)} custom @keyframes, minimum is 8")

    # Check for banned generic names
    for kf in custom_keyframes:
        kf_lower = kf.lower().replace("-", "").replace("_", "")
        if kf_lower in BANNED_KEYFRAME_NAMES:
            errors.append(f"BANNED keyframe name: '@keyframes {kf}' — use concept-driven names (e.g. 'vortexSpin', 'icebergRise')")

    return errors, custom_keyframes


def check_root_override(slide_dir: Path) -> list[str]:
    """Check that visual.css has a :root block with color overrides."""
    visual_path = slide_dir / "visual.css"
    if not visual_path.is_file():
        return []

    css = visual_path.read_text(encoding="utf-8")
    if not re.search(r":root\s*\{", css):
        return ["visual.css missing ':root { }' block — must override --primary, --accent, --bg-dark colors"]

    # Check for at least --primary override
    root_match = re.search(r":root\s*\{([^}]+)\}", css)
    if root_match:
        root_body = root_match.group(1)
        if "--primary" not in root_body:
            return ["visual.css :root block missing '--primary' color override"]

    return []


def check_slide_bg_definitions(slide_dir: Path) -> list[str]:
    """Check that visual.css defines backgrounds for the default 7-slide shell."""
    visual_path = slide_dir / "visual.css"
    if not visual_path.is_file():
        return []

    css = visual_path.read_text(encoding="utf-8")
    missing = []
    for i in range(1, 8):
        if f".slide-bg-{i}" not in css:
            missing.append(f"visual.css missing '.slide-bg-{i}' background definition")
    return missing


def check_workflow_css_rules(style_path: Path) -> list[str]:
    css = style_path.read_text(encoding="utf-8")
    errors = []

    slide_content = re.search(r"\.slide-content\s*\{([^}]+)\}", css, flags=re.DOTALL)
    if not slide_content:
        return ["style.css missing .slide-content rule required by workflow"]
    slide_body = re.sub(r"\s+", " ", slide_content.group(1))
    if "padding: 130px 50px 190px 40px" not in slide_body:
        errors.append("style.css .slide-content must use TikTok safe-zone padding: 130px 50px 190px 40px")
    if "justify-content: center" not in slide_body:
        errors.append("style.css .slide-content must use justify-content: center")

    forbidden = re.findall(r"(?m)^\s*\.visual-template-[^{]+\{[^}]*font-family\s*:", css)
    if forbidden:
        errors.append("style.css visual templates must not override font-family; font must follow the workflow/template")
    return errors


def check_workflow_app_rules(app_path: Path) -> list[str]:
    app = app_path.read_text(encoding="utf-8")
    errors = []
    if not re.search(r"\bconst\s+totalSlides\s*=\s*7\s*;", app):
        errors.append("app.js must keep workflow runtime const totalSlides = 7")
    for required in ("function revealNextElement", "function goToSlide", "function resetElements"):
        if required not in app:
            errors.append(f"app.js missing workflow runtime hook: {required}")
    return errors


# ============================================
# MAIN VALIDATION
# ============================================
def validate(args: argparse.Namespace) -> int:
    slide_dir = resolve_slide_dir(args.slide_dir)
    script_path = slide_dir / "script-90s.txt"
    app_path = slide_dir / "app.js"
    index_path = slide_dir / "index.html"
    style_path = slide_dir / "style.css"
    errors = []

    args.skip_diversity = True  # Disabled as per user request to revert to monolithic style.css

    for path in (script_path, app_path, index_path, style_path):
        if not path.is_file():
            errors.append(f"Missing required file: {path.name}")

    if errors:
        print(f"Slide dir: {slide_dir}")
        print("\nFAIL")
        for error in errors:
            print(f"  - {error}")
        return 1

    try:
        script_lines = read_script_lines(script_path)
        slide_scripts = read_slide_scripts(app_path)
        html_slides, html_classes = read_html_slides(index_path)
    except Exception as exc:
        print(f"Slide dir: {slide_dir}")
        print("\nFAIL")
        print(f"  - {exc}")
        return 1

    errors.extend(check_workflow_css_rules(style_path))
    errors.extend(check_workflow_app_rules(app_path))

    # ---- MAPPING CHECKS ----
    if len(script_lines) != args.expected_slides:
        errors.append(f"script-90s.txt has {len(script_lines)} lines, expected {args.expected_slides}")
    if len(slide_scripts) != args.expected_slides:
        errors.append(f"slideScripts has {len(slide_scripts)} items, expected {args.expected_slides}")
    if len(html_slides) != args.expected_slides:
        errors.append(f"index.html has {len(html_slides)} .slide elements, expected {args.expected_slides}")

    for index, line in enumerate(script_lines):
        if not line.strip():
            errors.append(f"Slide {index + 1}: script line is empty")

    for index, (script_line, app_line) in enumerate(zip(script_lines, slide_scripts), start=1):
        if script_line != app_line:
            errors.append(f"Slide {index}: script-90s.txt and slideScripts text do not match")

    max_mapping = min(len(script_lines), len(html_slides))
    mapping_rows = []
    for index in range(max_mapping):
        sentence_count = len(split_sentences(script_lines[index]))
        unit_count = reveal_units(html_slides[index])
        mode = html_slides[index]["mode"] or "normal"
        mapping_rows.append((index, sentence_count, unit_count, mode))

        if sentence_count != unit_count and not is_allowed_hook_mapping(index, unit_count):
            errors.append(f"Slide {index + 1}: {sentence_count} script sentences != {unit_count} reveal units")

    if len(html_slides) >= 7:
        slide4 = html_slides[3]
        if slide4["mode"] != "highlight" or slide4["slide_elements"] != 1 or slide4["highlightables"] != 4:
            errors.append("Slide 4 must follow workflow: data-mode='highlight', 1 slide-element, 4 highlightable units")

        slide5 = html_slides[4]
        if slide5["mode"] != "traffic-light" or slide5["slide_elements"] != 1 or slide5["lightables"] != 3:
            errors.append("Slide 5 must follow workflow: data-mode='traffic-light', 1 slide-element, 3 lightable units")

        slide7 = html_slides[6]
        if (slide7["mode"] or "normal") != "normal" or slide7["slide_elements"] != 2:
            errors.append("Slide 7 must follow workflow: normal mode with exactly 2 slide-element reveal units")

    # ---- VISUAL DIVERSITY CHECKS ----
    diversity_errors = []
    custom_keyframes = []

    if not args.skip_diversity:
        diversity_errors.extend(check_banned_classes(html_classes))
        diversity_errors.extend(check_style_css_link(index_path))
        diversity_errors.extend(check_visual_css_exists(slide_dir))
        diversity_errors.extend(check_engine_css_link(index_path))
        diversity_errors.extend(check_visual_css_link(index_path))
        diversity_errors.extend(check_root_override(slide_dir))
        diversity_errors.extend(check_slide_bg_definitions(slide_dir))

        kf_errors, custom_keyframes = check_custom_keyframes(slide_dir)
        diversity_errors.extend(kf_errors)

    # ---- REPORT ----
    print("=" * 50)
    print("  SLIDE VALIDATION REPORT")
    print("=" * 50)
    print(f"\nSlide dir: {slide_dir}")
    print(f"script lines: {len(script_lines)}")
    print(f"slideScripts: {len(slide_scripts)}")
    print(f"HTML slides:  {len(html_slides)}")

    print(f"\n{'─' * 50}")
    print("  MAPPING CHECK")
    print(f"{'─' * 50}")
    for index, sentence_count, unit_count, mode in mapping_rows:
        hook_note = " hook visual" if sentence_count != unit_count and is_allowed_hook_mapping(index, unit_count) else ""
        status = "✅" if sentence_count == unit_count or is_allowed_hook_mapping(index, unit_count) else "❌"
        print(f"  Slide {index + 1}: {sentence_count} sentences / {unit_count} reveals (mode={mode}{hook_note}) {status}")

    if not args.skip_diversity:
        print(f"\n{'─' * 50}")
        print("  VISUAL DIVERSITY CHECK")
        print(f"{'─' * 50}")

        # Banned classes
        banned_found = html_classes & BANNED_CLASSES
        if banned_found:
            print(f"  ❌ Banned classes found: {len(banned_found)}")
            for cls in sorted(banned_found):
                print(f"     → {cls}")
        else:
            print(f"  ✅ No banned classes used")

        # CSS files
        visual_exists = (slide_dir / "visual.css").is_file()
        print(f"  {'✅' if visual_exists else '❌'} visual.css exists: {visual_exists}")

        style_linked = bool(re.search(r'href=["\']style\.css["\']', index_path.read_text(encoding="utf-8")))
        print(f"  {'✅' if not style_linked else '❌'} style.css NOT linked: {not style_linked}")

        engine_linked = bool(re.search(r'href=["\']engine\.css["\']', index_path.read_text(encoding="utf-8")))
        print(f"  {'✅' if engine_linked else '❌'} engine.css linked: {engine_linked}")

        visual_linked = bool(re.search(r'href=["\']visual\.css["\']', index_path.read_text(encoding="utf-8")))
        print(f"  {'✅' if visual_linked else '❌'} visual.css linked: {visual_linked}")

        # Keyframes
        if custom_keyframes:
            print(f"  {'✅' if len(custom_keyframes) >= 8 else '❌'} Custom keyframes: {len(custom_keyframes)}/8 minimum")
            for kf in custom_keyframes:
                kf_lower = kf.lower().replace("-", "").replace("_", "")
                status = "❌ BANNED" if kf_lower in BANNED_KEYFRAME_NAMES else "✅"
                print(f"     → @keyframes {kf} {status}")
        else:
            print(f"  ❌ Custom keyframes: 0/8 minimum")

        # Root override
        if visual_exists:
            css = (slide_dir / "visual.css").read_text(encoding="utf-8")
            has_root = bool(re.search(r":root\s*\{", css))
            print(f"  {'✅' if has_root else '❌'} :root color override: {has_root}")

        # Slide backgrounds
        bg_missing = check_slide_bg_definitions(slide_dir)
        if bg_missing:
            print(f"  ❌ Slide backgrounds: {7 - len(bg_missing)}/7 defined")
        else:
            print(f"  ✅ Slide backgrounds: 7/7 defined")

    # ---- FINAL RESULT ----
    all_errors = errors + diversity_errors
    print(f"\n{'=' * 50}")
    if all_errors:
        print(f"  ❌ FAIL ({len(all_errors)} errors)")
        print(f"{'=' * 50}")
        for error in all_errors:
            print(f"  - {error}")
        return 1

    print(f"  ✅ PASS: slide is ready for TTS/render.")
    print(f"{'=' * 50}")
    return 0


def main() -> int:
    return validate(parse_args())


if __name__ == "__main__":
    raise SystemExit(main())
