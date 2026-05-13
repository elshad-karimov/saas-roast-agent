"""Render a shareable 1200x630 PNG score card from a review report.

Standard OG / Twitter / LinkedIn / Slack preview dimensions. Pure Pillow.
"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1200
HEIGHT = 630

BG = (14, 17, 22)              # #0e1116
PANEL = (22, 27, 34)            # #161b22
BORDER = (48, 54, 61)           # #30363d
TEXT = (230, 237, 243)          # #e6edf3
TEXT_DIM = (145, 152, 161)      # #9198a1
ACCENT = (247, 129, 102)        # #f78166

SCORE_BANDS = [
    (90, (63, 185, 80),   "Ready to Launch"),       # green
    (75, (149, 197, 64),  "Almost Ready"),          # green-yellow
    (60, (210, 153, 34),  "Risky Launch"),          # yellow
    (40, (247, 162, 99),  "Not Ready"),             # orange
    (0,  (248, 81,  73),  "Dangerous to Launch"),   # red
]

FONT_FALLBACKS_REGULAR = [
    ("/System/Library/Fonts/Helvetica.ttc", 0),
    ("/System/Library/Fonts/HelveticaNeue.ttc", 0),
    ("/Library/Fonts/Arial.ttf", None),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", None),
    ("/usr/share/fonts/dejavu/DejaVuSans.ttf", None),
    ("C:/Windows/Fonts/arial.ttf", None),
]

FONT_FALLBACKS_BOLD = [
    ("/System/Library/Fonts/Helvetica.ttc", 1),
    ("/System/Library/Fonts/HelveticaNeue.ttc", 1),
    ("/Library/Fonts/Arial Bold.ttf", None),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", None),
    ("/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", None),
    ("C:/Windows/Fonts/arialbd.ttf", None),
]

FONT_FALLBACKS_MONO = [
    ("/System/Library/Fonts/Menlo.ttc", 0),
    ("/System/Library/Fonts/Monaco.dfont", None),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", None),
    ("C:/Windows/Fonts/consola.ttf", None),
]


def _load_font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    if mono:
        candidates = FONT_FALLBACKS_MONO
    elif bold:
        candidates = FONT_FALLBACKS_BOLD
    else:
        candidates = FONT_FALLBACKS_REGULAR
    for path, index in candidates:
        if Path(path).exists():
            try:
                if index is not None:
                    return ImageFont.truetype(path, size, index=index)
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    # Fallback — pixelated but won't crash
    return ImageFont.load_default()


def _band_for_score(score: int) -> tuple[tuple[int, int, int], str]:
    for threshold, color, label in SCORE_BANDS:
        if score >= threshold:
            return color, label
    return SCORE_BANDS[-1][1], SCORE_BANDS[-1][2]


def _text_size(draw: ImageDraw.ImageDraw, text: str, font) -> tuple[int, int]:
    bbox = draw.textbbox((0, 0), text, font=font)
    return bbox[2] - bbox[0], bbox[3] - bbox[1]


def _truncate(text: str, max_len: int) -> str:
    if len(text) <= max_len:
        return text
    return text[: max_len - 1] + "…"


def render_score_card(
    project_name: str,
    score: int,
    launch_status: str,
    mode: str = "strict",
    critical_count: int = 0,
    multi_agent: bool = False,
) -> bytes:
    """Render the score card to PNG bytes."""
    img = Image.new("RGB", (WIDTH, HEIGHT), BG)
    draw = ImageDraw.Draw(img)

    band_color, _ = _band_for_score(score)

    pad = 60

    # Header label
    header_font = _load_font(22, bold=True)
    header_text = "SAAS LAUNCH READINESS"
    draw.text((pad, pad), header_text, font=header_font, fill=TEXT_DIM)

    # Accent underline
    header_w, header_h = _text_size(draw, header_text, header_font)
    draw.rectangle(
        (pad, pad + header_h + 8, pad + 60, pad + header_h + 12),
        fill=ACCENT,
    )

    # Score badge — left side
    badge_size = 320
    badge_x = pad
    badge_y = 180
    draw.rounded_rectangle(
        (badge_x, badge_y, badge_x + badge_size, badge_y + badge_size),
        radius=24,
        fill=PANEL,
        outline=band_color,
        width=4,
    )

    # Score number
    score_font = _load_font(180, bold=True)
    score_text = f"{score}"
    sw, sh = _text_size(draw, score_text, score_font)
    score_cx = badge_x + badge_size // 2
    score_cy = badge_y + badge_size // 2 - 30
    draw.text(
        (score_cx - sw // 2, score_cy - sh // 2),
        score_text,
        font=score_font,
        fill=band_color,
    )

    # "/100" under the score
    suffix_font = _load_font(28, bold=False)
    sx, _ = _text_size(draw, "/ 100", suffix_font)
    draw.text(
        (badge_x + badge_size // 2 - sx // 2, badge_y + badge_size - 80),
        "/ 100",
        font=suffix_font,
        fill=TEXT_DIM,
    )

    # Right side: project info
    info_x = badge_x + badge_size + 60
    info_y = badge_y + 30

    name_font = _load_font(56, bold=True)
    name_text = _truncate(project_name, 22)
    draw.text((info_x, info_y), name_text, font=name_font, fill=TEXT)
    nw, nh = _text_size(draw, name_text, name_font)

    # Status pill
    status_font = _load_font(32, bold=True)
    status_text = _truncate(launch_status, 26)
    stw, sth = _text_size(draw, status_text, status_font)
    pill_pad_x = 20
    pill_pad_y = 10
    pill_y = info_y + nh + 30
    draw.rounded_rectangle(
        (info_x, pill_y, info_x + stw + pill_pad_x * 2, pill_y + sth + pill_pad_y * 2),
        radius=12,
        fill=band_color,
    )
    draw.text(
        (info_x + pill_pad_x, pill_y + pill_pad_y - 2),
        status_text,
        font=status_font,
        fill=(14, 17, 22),
    )

    # Mode + issue count
    meta_font = _load_font(22, mono=True)
    mode_label = f"{mode}-multi" if multi_agent else mode
    meta_text = f"mode: {mode_label}    critical issues: {critical_count}"
    draw.text(
        (info_x, pill_y + sth + pill_pad_y * 2 + 30),
        meta_text,
        font=meta_font,
        fill=TEXT_DIM,
    )

    # Footer
    footer_font = _load_font(20, bold=False)
    footer_text = "saas-roast-agent — Roasted before customers do."
    fw, fh = _text_size(draw, footer_text, footer_font)
    draw.text(
        (WIDTH // 2 - fw // 2, HEIGHT - pad - fh),
        footer_text,
        font=footer_font,
        fill=TEXT_DIM,
    )

    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def render_card_from_report(report: dict, project_name: str, mode: str, multi_agent: bool = False) -> bytes:
    score = int(report.get("overall_score", 0))
    status = report.get("launch_status", "")
    issues = report.get("critical_issues", []) or []
    critical_count = sum(1 for i in issues if i.get("severity") == "Critical")
    return render_score_card(
        project_name=project_name,
        score=score,
        launch_status=status,
        mode=mode,
        critical_count=critical_count,
        multi_agent=multi_agent,
    )


def write_card(report: dict, project_name: str, mode: str, output_path: Path, multi_agent: bool = False) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(render_card_from_report(report, project_name, mode, multi_agent))
    return output_path
