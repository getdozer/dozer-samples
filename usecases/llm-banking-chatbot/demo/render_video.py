"""Render the scripted demo transcript to a terminal-style video.

Reads ``demo/transcript.txt`` (produced by ``demo/run_demo.sh``), draws
it page by page onto 1280x720 terminal frames with Pillow, and encodes
them to ``demo/demo.mp4`` with ffmpeg.

Usage (from the sample directory):
    python demo/render_video.py
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap

from PIL import Image, ImageDraw, ImageFont

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "..")
DEMO_DIR = os.path.join(SAMPLE_DIR, "demo")
WIDTH, HEIGHT = 1280, 720
BG = (12, 12, 20)
FG = (220, 220, 220)
ACCENT = (110, 231, 183)
PROMPT_COLOR = (120, 200, 255)
FONT_SIZE = 20
LINE_HEIGHT = 28
MARGIN = 36
SECONDS_PER_PAGE = 6
TITLE_SECONDS = 5

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
    "/usr/share/fonts/TTF/DejaVuSansMono.ttf",
]


def load_font(size, bold=False):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def wrap_lines(text, width_chars):
    lines = []
    for raw in text.splitlines():
        if not raw.strip():
            lines.append("")
        else:
            lines.extend(textwrap.wrap(raw, width=width_chars) or [""])
    return lines


def draw_page(lines, title=False):
    image = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(image)
    font = load_font(FONT_SIZE, bold=title)
    y = MARGIN
    for line in lines:
        color = FG
        if line.startswith("$") or line.startswith("You:"):
            color = PROMPT_COLOR
        elif line.startswith("Hi ") or line.startswith("Top pick:"):
            color = ACCENT
        draw.text((MARGIN, y), line, font=font, fill=color)
        y += LINE_HEIGHT
    return image


def main():
    transcript_path = os.path.join(DEMO_DIR, "transcript.txt")
    if not os.path.exists(transcript_path):
        print(f"Run ./demo/run_demo.sh first ({transcript_path} not found).")
        return 1
    with open(transcript_path, encoding="utf-8") as handle:
        transcript = handle.read()

    font = load_font(FONT_SIZE)
    # Characters per line at this font size on a 1280px frame.
    probe = Image.new("RGB", (WIDTH, HEIGHT), BG)
    probe_draw = ImageDraw.Draw(probe)
    char_width = probe_draw.textlength("x" * 10, font=font) / 10.0
    width_chars = int((WIDTH - 2 * MARGIN) / char_width)
    lines_per_page = (HEIGHT - 2 * MARGIN) // LINE_HEIGHT

    pages = []
    pages.append(
        [
            "",
            "",
            "  LLM BANKING CHATBOT",
            "",
            "  Dozer + LLM + Vector DB + LangChain",
            "",
            "  Offline mode: no API key needed.",
            "  --openai uses ChatOpenAI.",
        ]
    )
    wrapped = wrap_lines(transcript, width_chars)
    for start in range(0, len(wrapped), lines_per_page):
        pages.append(wrapped[start : start + lines_per_page])
    pages.append(
        [
            "",
            "",
            "  Dozer serves the APIs. LangChain answers.",
            "  The chatbot only recommends cards the customer",
            "  is eligible for.",
            "",
            "  getdozer/dozer-samples",
            "  usecases/llm-banking-chatbot",
        ]
    )

    frames_dir = os.path.join(DEMO_DIR, ".frames")
    os.makedirs(frames_dir, exist_ok=True)
    frame_index = 0
    for page_index, page in enumerate(pages):
        image = draw_page(page, title=(page_index in (0, len(pages) - 1)))
        duration = TITLE_SECONDS if page_index in (0, len(pages) - 1) else SECONDS_PER_PAGE
        frames = max(1, int(duration * 10))  # 10 fps
        for _ in range(frames):
            image.save(os.path.join(frames_dir, f"frame_{frame_index:04d}.png"))
            frame_index += 1
    print(f"Rendered {frame_index} frames from {len(pages)} pages.")

    output = os.path.join(DEMO_DIR, "demo.mp4")
    subprocess.run(
        [
            "ffmpeg", "-y", "-v", "error",
            "-framerate", "10",
            "-i", os.path.join(frames_dir, "frame_%04d.png"),
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            output,
        ],
        check=True,
    )
    for name in os.listdir(frames_dir):
        os.remove(os.path.join(frames_dir, name))
    os.rmdir(frames_dir)
    print(f"Wrote {output} ({os.path.getsize(output)} bytes).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
