#!/usr/bin/env python3
"""
Data99 Visual Renderer — Blog Editorial Cover (1200x630) + 5-Slide Carousel (1080x1350 PNG + LinkedIn PDF).
Pure Python + Pillow + NumPy. Identical output on Windows and Ubuntu Linux (GitHub Actions).
"""

import argparse
import hashlib
import json
import os
import re
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

# Brand Palette (Official Data99 Dark Tech)
BG = (7, 8, 10)
CARD_BG = (16, 20, 28)
CARD_ALT = (22, 27, 38)
GOLD = (245, 194, 23)
GOLD_SOFT = (255, 216, 77)
EMERALD = (52, 211, 153)
RED_SOFT = (248, 113, 113)
WHITE = (248, 250, 252)
PURE_WHITE = (255, 255, 255)
MUTED = (156, 163, 175)
BODY = (209, 213, 219)

SCRIPT_DIR = Path(__file__).resolve().parent


def find_font(candidates: List[str]) -> str:
    for path in candidates:
        if path and os.path.isfile(path) and os.path.getsize(path) > 10000:
            return path
    raise FileNotFoundError(f"Nenhuma fonte encontrada entre: {candidates}")


def get_fonts() -> Tuple[str, str, str]:
    font_dir = SCRIPT_DIR / "fonts"
    bold = find_font([
        str(font_dir / "SpaceGrotesk-Bold.ttf"),
        str(font_dir / "PlusJakartaSans-Bold.ttf"),
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ])
    regular = find_font([
        str(font_dir / "PlusJakartaSans-Regular.ttf"),
        str(font_dir / "PlusJakartaSans-Medium.ttf"),
        r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ])
    mono = find_font([
        str(font_dir / "JetBrainsMono-Bold.ttf"),
        r"C:\Windows\Fonts\consolab.ttf",
        r"C:\Windows\Fonts\segoeuib.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf",
    ])
    return bold, regular, mono


FONT_BOLD, FONT_REG, FONT_MONO = get_fonts()


def load_font(path: str, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(path, size)


def make_grid_and_glow(w: int, h: int, grid_step: int, glows: list) -> Image.Image:
    arr = np.zeros((h, w, 3), dtype=np.float32)
    arr[:, :, 0] = BG[0]
    arr[:, :, 1] = BG[1]
    arr[:, :, 2] = BG[2]

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    for (cx, cy, rx, ry, color, alpha) in glows:
        dist2 = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        falloff = np.exp(-dist2 * 1.85) * alpha
        for c in range(3):
            arr[:, :, c] += (color[c] - BG[c]) * falloff

    grid_alpha = 0.032
    arr[::grid_step, :, :] = arr[::grid_step, :, :] * (1 - grid_alpha) + 255.0 * grid_alpha
    arr[1::grid_step, :, :] = arr[1::grid_step, :, :] * (1 - grid_alpha) + 255.0 * grid_alpha
    arr[:, ::grid_step, :] = arr[:, ::grid_step, :] * (1 - grid_alpha) + 255.0 * grid_alpha
    arr[:, 1::grid_step, :] = arr[:, 1::grid_step, :] * (1 - grid_alpha) + 255.0 * grid_alpha

    return Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), mode="RGB").convert("RGBA")


def composite_layer(base_img: Image.Image, draw_fn) -> Image.Image:
    overlay = Image.new("RGBA", base_img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay, "RGBA")
    draw_fn(d)
    return Image.alpha_composite(base_img, overlay)


def draw_thick_polyline(draw: ImageDraw.ImageDraw, pts: list, color: tuple, width: int):
    if len(pts) < 2:
        return
    draw.line(pts, fill=color, width=width, joint="curve")
    r = width / 2.0
    for (x, y) in pts:
        draw.ellipse((x - r, y - r, x + r, y + r), fill=color)


def draw_data99_logo_compact(base_img: Image.Image, right_x: int, top_y: int, scale: float = 1.0) -> Image.Image:
    """Draw compact vector-style DATA 99 wordmark + mini chart aligned to right_x."""
    def draw_fn(d):
        f_logo = load_font(FONT_BOLD, int(round(36 * scale)))
        w_data = d.textbbox((0, 0), "DATA", font=f_logo)[2]
        w_99 = d.textbbox((0, 0), "99", font=f_logo)[2]
        gap = int(round(7 * scale))
        total_w = w_data + gap + w_99
        x0 = right_x - total_w

        # Mini rising trend chart above wordmark
        cw = total_w
        cy0 = top_y
        pts_w = [
            (x0 + cw * 0.04, cy0 + 18 * scale),
            (x0 + cw * 0.34, cy0 + 10 * scale),
            (x0 + cw * 0.64, cy0 + 14 * scale),
            (x0 + cw * 0.96, cy0 + 5 * scale),
        ]
        pts_g = [
            (x0 + cw * 0.04, cy0 + 22 * scale),
            (x0 + cw * 0.36, cy0 + 25 * scale),
            (x0 + cw * 0.68, cy0 + 15 * scale),
            (x0 + cw * 0.96, cy0 + 2 * scale),
        ]
        draw_thick_polyline(d, pts_w, (255, 255, 255, 200), max(2, int(round(2.5 * scale))))
        draw_thick_polyline(d, pts_g, GOLD + (255,), max(2, int(round(3.0 * scale))))
        r_end = 3.8 * scale
        ex, ey = pts_g[-1]
        d.ellipse((ex - r_end, ey - r_end, ex + r_end, ey + r_end), fill=GOLD + (255,))

        wy = top_y + int(round(24 * scale))
        d.text((x0, wy), "DATA", font=f_logo, fill=PURE_WHITE + (255,))
        d.text((x0 + w_data + gap, wy), "99", font=f_logo, fill=GOLD + (255,))

    return composite_layer(base_img, draw_fn)


def draw_data99_chart_full(base_img: Image.Image, x0: float, y0: float, scale: float) -> Image.Image:
    def draw_grid(d):
        for gy in (14, 30, 46, 62):
            y = y0 + gy * scale
            d.line(
                [(x0 + 28 * scale, y), (x0 + 332 * scale, y)],
                fill=(255, 255, 255, 42),
                width=max(1, int(round(1.5 * scale))),
            )

    base_img = composite_layer(base_img, draw_grid)

    def draw_lines(d):
        line1 = [(42, 46), (112, 30), (182, 38), (252, 20), (316, 18)]
        line2 = [(42, 66), (112, 48), (182, 22), (252, 32), (316, 28)]
        gold_line = [(42, 54), (112, 62), (182, 44), (252, 50), (316, 10)]

        def tx(pts):
            return [(x0 + px * scale, y0 + py * scale) for (px, py) in pts]

        p1, p2, pg = tx(line1), tx(line2), tx(gold_line)
        draw_thick_polyline(d, p1, PURE_WHITE + (255,), max(2, int(round(4.0 * scale))))
        draw_thick_polyline(d, p2, PURE_WHITE + (255,), max(2, int(round(4.0 * scale))))
        draw_thick_polyline(d, pg, GOLD + (255,), max(2, int(round(4.8 * scale))))
        r_w = 5.0 * scale
        for (x, y) in p1 + p2:
            d.ellipse((x - r_w, y - r_w, x + r_w, y + r_w), fill=PURE_WHITE + (255,))
        for idx, (x, y) in enumerate(pg):
            r_g = (6.5 if idx == len(pg) - 1 else 5.4) * scale
            d.ellipse((x - r_g, y - r_g, x + r_g, y + r_g), fill=GOLD + (255,))

    return composite_layer(base_img, draw_lines)


def wrap_plain_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_width: int) -> List[str]:
    words = text.split()
    lines: List[str] = []
    current = ""
    for w in words:
        trial = f"{current} {w}".strip()
        if draw.textbbox((0, 0), trial, font=font)[2] <= max_width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = w
    if current:
        lines.append(current)
    return lines


def parse_highlight_tokens(text: str) -> List[Tuple[str, bool]]:
    """Parse **highlighted** words into (word, is_gold) tokens without detaching punctuation."""
    tokens: List[Tuple[str, bool]] = []
    parts = re.split(r"(\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        is_gold = part.startswith("**") and part.endswith("**")
        clean = part[2:-2] if is_gold else part
        for w in clean.split():
            if tokens and re.match(r"^[?!.,;:]+$", w):
                prev_w, prev_gold = tokens[-1]
                tokens[-1] = (prev_w + w, prev_gold)
            else:
                tokens.append((w, is_gold))
    return tokens


def wrap_rich_lines(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
) -> List[List[Tuple[str, bool]]]:
    tokens = parse_highlight_tokens(text)
    space_w = draw.textbbox((0, 0), " ", font=font)[2]
    lines: List[List[Tuple[str, bool]]] = []
    cur_line: List[Tuple[str, bool]] = []
    cur_w = 0
    for word, is_gold in tokens:
        ww = draw.textbbox((0, 0), word, font=font)[2]
        add_w = ww if not cur_line else space_w + ww
        if cur_w + add_w <= max_width or not cur_line:
            cur_line.append((word, is_gold))
            cur_w += add_w
        else:
            lines.append(cur_line)
            cur_line = [(word, is_gold)]
            cur_w = ww
    if cur_line:
        lines.append(cur_line)
    return lines


def draw_rich_text(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    line_height: int,
    default_color: tuple = PURE_WHITE + (255,),
    gold_color: tuple = GOLD + (255,),
    align: str = "left",
) -> int:
    lines = wrap_rich_lines(draw, text, font, max_width)
    space_w = draw.textbbox((0, 0), " ", font=font)[2]
    cur_y = y
    for line in lines:
        line_w = sum(draw.textbbox((0, 0), w, font=font)[2] for w, _ in line) + space_w * max(0, len(line) - 1)
        cur_x = x if align == "left" else x + (max_width - line_w) // 2
        for idx, (word, is_gold) in enumerate(line):
            draw.text((cur_x, cur_y), word, font=font, fill=gold_color if is_gold else default_color)
            cur_x += draw.textbbox((0, 0), word, font=font)[2] + space_w
        cur_y += line_height
    return cur_y


def draw_header_and_footer(
    img: Image.Image,
    tag_text: str,
    slide_index: int,
    total_slides: int,
    footer_left: str,
    S: int = 2,
) -> Image.Image:
    W, H = img.size
    margin_x = 84 * S
    top_y = 128 * S  # Safe top margin (fits 4:5 AND 1:1 grid crop!)
    bottom_y = H - 142 * S  # Safe bottom margin

    # Top pill tag
    def draw_top_pill(d):
        f_tag = load_font(FONT_MONO, 21 * S)
        tb = d.textbbox((0, 0), tag_text, font=f_tag)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        pw, ph = tw + 36 * S, 46 * S
        d.rounded_rectangle(
            (margin_x, top_y + 12 * S, margin_x + pw, top_y + 12 * S + ph),
            radius=23 * S,
            fill=(245, 194, 23, 28),
            outline=GOLD + (140,),
            width=2 * S,
        )
        d.text(
            (margin_x + 18 * S, top_y + 12 * S + (ph - th) // 2 - 2 * S),
            tag_text,
            font=f_tag,
            fill=GOLD + (255,),
        )

    img = composite_layer(img, draw_top_pill)
    img = draw_data99_logo_compact(img, W - margin_x, top_y, scale=1.0 * S)

    # Bottom bar: subtle divider + text + progress dots
    def draw_footer(d):
        d.line(
            [(margin_x, bottom_y - 24 * S), (W - margin_x, bottom_y - 24 * S)],
            fill=(255, 255, 255, 36),
            width=2 * S,
        )
        f_foot = load_font(FONT_REG, 22 * S)
        d.text((margin_x, bottom_y), footer_left, font=f_foot, fill=MUTED + (235,))

        # Progress dots aligned right
        dot_r = 6 * S
        dot_gap = 24 * S
        dots_total_w = (total_slides - 1) * dot_gap + 28 * S
        dx_start = W - margin_x - dots_total_w
        dy_center = bottom_y + 14 * S
        cx = dx_start
        for i in range(total_slides):
            if i == slide_index:
                d.rounded_rectangle(
                    (cx, dy_center - dot_r, cx + 28 * S, dy_center + dot_r),
                    radius=dot_r,
                    fill=GOLD + (255,),
                )
                cx += 28 * S + (dot_gap - 12 * S)
            else:
                d.ellipse(
                    (cx, dy_center - dot_r, cx + dot_r * 2, dy_center + dot_r),
                    fill=(255, 255, 255, 72),
                )
                cx += dot_gap

    img = composite_layer(img, draw_footer)
    return img


def render_blog_cover(
    output_path: str,
    raw_photo_path: Optional[str] = None,
    category: str = "IA NA GESTÃO",
    headline: str = "",
    slug: str = "",
) -> str:
    """
    Create a 1200x630 credibility-focused editorial cover for data99.com.br/blog.
    If raw_photo_path is provided (Gemini, Pexels, or Openverse), applies clean editorial
    color-grading + subtle dark vignette + discreet DATA 99 watermark (NO noisy text overlay).
    Otherwise renders one of 6 distinct Dark Tech editorial visual compositions seeded by slug.
    """
    W, H = 1200, 630

    if raw_photo_path and os.path.isfile(raw_photo_path):
        src = Image.open(raw_photo_path).convert("RGB")
        # Center-crop to 1200:630 aspect ratio
        target_ratio = W / H
        sw, sh = src.size
        src_ratio = sw / sh
        if src_ratio > target_ratio:
            new_w = int(sh * target_ratio)
            left = (sw - new_w) // 2
            src = src.crop((left, 0, left + new_w, sh))
        else:
            new_h = int(sw / target_ratio)
            top = (sh - new_h) // 2
            src = src.crop((0, top, sw, top + new_h))
        src = src.resize((W, H), Image.LANCZOS)
        # Subtle executive editorial grading
        src = ImageEnhance.Contrast(src).enhance(1.07)
        src = ImageEnhance.Color(src).enhance(0.92)
        src = ImageEnhance.Brightness(src).enhance(0.94)
        img = src.convert("RGBA")

        # Soft editorial edge vignette & bottom gradient for subtle brand integration
        arr = np.zeros((H, W, 4), dtype=np.uint8)
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        bottom_fade = np.clip((yy - H * 0.62) / (H * 0.38), 0.0, 1.0) ** 1.35
        nx = (xx - W / 2.0) / (W / 2.0)
        ny = (yy - H / 2.0) / (H / 2.0)
        vignette = np.clip((nx * nx + ny * ny - 0.50) * 0.48, 0.0, 0.46)
        alpha = np.clip(np.maximum(bottom_fade * 0.66, vignette), 0.0, 0.74)
        arr[:, :, 0] = BG[0]
        arr[:, :, 1] = BG[1]
        arr[:, :, 2] = BG[2]
        arr[:, :, 3] = (alpha * 255).astype(np.uint8)
        img = Image.alpha_composite(img, Image.fromarray(arr, mode="RGBA"))

        # Discreet gold hairline along bottom + subtle DATA 99 watermark bottom-right
        def draw_editorial_mark(d):
            d.rectangle((0, H - 4, W, H), fill=GOLD + (215,))
            d.rounded_rectangle(
                (W - 196, H - 72, W - 26, H - 20),
                radius=12,
                fill=(7, 8, 10, 180),
                outline=(255, 255, 255, 45),
                width=1,
            )
            f_wm = load_font(FONT_BOLD, 24)
            d.text((W - 172, H - 60), "DATA", font=f_wm, fill=PURE_WHITE + (235,))
            wd = d.textbbox((0, 0), "DATA", font=f_wm)[2]
            d.text((W - 172 + wd + 6, H - 60), "99", font=f_wm, fill=GOLD + (245,))

        img = composite_layer(img, draw_editorial_mark)
    else:
        # 6 distinct Dark Tech editorial fallback compositions seeded by slug/headline
        seed_src = (slug or headline or "data99").encode("utf-8")
        digest = hashlib.sha256(seed_src).digest()
        variant = digest[0] % 6
        S = 2

        glow_presets = [
            [(W * S * 0.76, H * S * 0.30, W * S * 0.34, H * S * 0.56, GOLD, 0.16), (W * S * 0.18, H * S * 0.78, W * S * 0.30, H * S * 0.50, (30, 64, 175), 0.12)],
            [(W * S * 0.78, H * S * 0.70, W * S * 0.36, H * S * 0.54, EMERALD, 0.14), (W * S * 0.25, H * S * 0.25, W * S * 0.30, H * S * 0.45, GOLD, 0.11)],
            [(W * S * 0.72, H * S * 0.45, W * S * 0.36, H * S * 0.52, (56, 189, 248), 0.14), (W * S * 0.15, H * S * 0.75, W * S * 0.30, H * S * 0.48, GOLD, 0.12)],
            [(W * S * 0.76, H * S * 0.28, W * S * 0.34, H * S * 0.54, GOLD, 0.17), (W * S * 0.78, H * S * 0.80, W * S * 0.26, H * S * 0.40, EMERALD, 0.11)],
            [(W * S * 0.74, H * S * 0.50, W * S * 0.38, H * S * 0.56, (129, 140, 248), 0.14), (W * S * 0.20, H * S * 0.22, W * S * 0.28, H * S * 0.46, GOLD, 0.11)],
            [(W * S * 0.78, H * S * 0.32, W * S * 0.34, H * S * 0.56, EMERALD, 0.13), (W * S * 0.22, H * S * 0.80, W * S * 0.32, H * S * 0.52, GOLD, 0.13)],
        ]
        img = make_grid_and_glow(W * S, H * S, grid_step=64 * S, glows=glow_presets[variant])

        def draw_editorial_fallback(d):
            d.rectangle((0, H * S - 8 * S, W * S, H * S), fill=GOLD + (220,))
            rx1, ry1, rx2, ry2 = 700 * S, 78 * S, 1124 * S, 552 * S
            d.rounded_rectangle(
                (rx1, ry1, rx2, ry2),
                radius=24 * S,
                fill=(15, 19, 28, 228),
                outline=(255, 255, 255, 55),
                width=2 * S,
            )

            if variant == 0:
                # Rising trend area chart
                for frac in (0.24, 0.44, 0.64, 0.84):
                    gy = ry1 + int((ry2 - ry1) * frac)
                    d.line([(rx1 + 36 * S, gy), (rx2 - 36 * S, gy)], fill=(255, 255, 255, 30), width=2 * S)
                pts_base = [(rx1 + 44 * S, ry2 - 90 * S), (rx1 + 135 * S, ry2 - 124 * S), (rx1 + 225 * S, ry2 - 148 * S), (rx1 + 315 * S, ry2 - 182 * S), (rx2 - 44 * S, ry2 - 208 * S)]
                pts_gold = [(rx1 + 44 * S, ry2 - 70 * S), (rx1 + 125 * S, ry2 - 135 * S), (rx1 + 210 * S, ry2 - 175 * S), (rx1 + 295 * S, ry2 - 260 * S), (rx2 - 44 * S, ry1 + 78 * S)]
                d.polygon(pts_gold + [(rx2 - 44 * S, ry2 - 44 * S), (rx1 + 44 * S, ry2 - 44 * S)], fill=(245, 194, 23, 42))
                draw_thick_polyline(d, pts_base, (255, 255, 255, 170), 3 * S)
                draw_thick_polyline(d, pts_gold, GOLD + (255,), 6 * S)
                for idx, (px, py) in enumerate(pts_gold):
                    r = (9 if idx == len(pts_gold) - 1 else 6) * S
                    d.ellipse((px - r, py - r, px + r, py + r), fill=GOLD + (255,))
            elif variant == 1:
                # Grouped bar comparison (manual vs automated)
                for frac in (0.25, 0.50, 0.75):
                    gy = ry1 + int((ry2 - ry1) * frac)
                    d.line([(rx1 + 34 * S, gy), (rx2 - 34 * S, gy)], fill=(255, 255, 255, 26), width=2 * S)
                heights = [(110, 195), (145, 245), (125, 290), (160, 345)]
                bw = 30 * S
                bx = rx1 + 50 * S
                for h_m, h_a in heights:
                    d.rounded_rectangle((bx, ry2 - 48 * S - h_m * S, bx + bw, ry2 - 48 * S), radius=8 * S, fill=(255, 255, 255, 75))
                    d.rounded_rectangle((bx + bw + 10 * S, ry2 - 48 * S - h_a * S, bx + bw * 2 + 10 * S, ry2 - 48 * S), radius=8 * S, fill=GOLD + (235,))
                    bx += 88 * S
            elif variant == 2:
                # Connected AI workflow nodes (ERP -> IA -> BI)
                nodes = [(rx1 + 92 * S, ry1 + 120 * S, "ERP"), (rx2 - 92 * S, ry1 + 120 * S, "CRM"), (rx1 + 212 * S, ry1 + 245 * S, "IA"), (rx1 + 105 * S, ry2 - 96 * S, "BI"), (rx2 - 105 * S, ry2 - 96 * S, "AUTO")]
                cx_m, cy_m, _ = nodes[2]
                for nx_p, ny_p, _ in nodes:
                    if (nx_p, ny_p) != (cx_m, cy_m):
                        d.line([(nx_p, ny_p), (cx_m, cy_m)], fill=GOLD + (140,), width=4 * S)
                f_nd = load_font(FONT_MONO, 20 * S)
                for idx, (nx_p, ny_p, lbl) in enumerate(nodes):
                    r = (48 if idx == 2 else 38) * S
                    fill_c = GOLD + (245,) if idx == 2 else (24, 30, 44, 245)
                    txt_c = BG + (255,) if idx == 2 else PURE_WHITE + (245,)
                    d.ellipse((nx_p - r, ny_p - r, nx_p + r, ny_p + r), fill=fill_c, outline=GOLD + (185,), width=3 * S)
                    tb = d.textbbox((0, 0), lbl, font=f_nd)
                    d.text((nx_p - (tb[2] - tb[0]) // 2, ny_p - (tb[3] - tb[1]) // 2 - 2 * S), lbl, font=f_nd, fill=txt_c)
            elif variant == 3:
                # Executive KPI Bento Matrix (4 glass tiles)
                f_k1 = load_font(FONT_MONO, 16 * S)
                f_k2 = load_font(FONT_BOLD, 34 * S)
                tiles = [
                    ("EFICIÊNCIA", "+38%", GOLD),
                    ("TEMPO REAL", "100%", EMERALD),
                    ("INTEGRAÇÃO", "ERP+IA", PURE_WHITE),
                    ("DECISÃO", "3x", GOLD),
                ]
                tw = (rx2 - rx1 - 76 * S) // 2
                th = (ry2 - ry1 - 76 * S) // 2
                for i, (k_lbl, k_val, k_col) in enumerate(tiles):
                    tx1 = rx1 + 28 * S + (i % 2) * (tw + 20 * S)
                    ty1 = ry1 + 28 * S + (i // 2) * (th + 20 * S)
                    d.rounded_rectangle((tx1, ty1, tx1 + tw, ty1 + th), radius=16 * S, fill=(22, 27, 39, 240), outline=(255, 255, 255, 48), width=2 * S)
                    d.text((tx1 + 22 * S, ty1 + 28 * S), k_lbl, font=f_k1, fill=MUTED + (255,))
                    d.text((tx1 + 22 * S, ty1 + 78 * S), k_val, font=f_k2, fill=k_col + (255,))
            elif variant == 4:
                # Radial score / maturity ring
                cx_r, cy_r = (rx1 + rx2) // 2, (ry1 + ry2) // 2
                rad = 148 * S
                d.ellipse((cx_r - rad, cy_r - rad, cx_r + rad, cy_r + rad), outline=(255, 255, 255, 40), width=22 * S)
                d.arc((cx_r - rad, cy_r - rad, cx_r + rad, cy_r + rad), start=-90, end=195, fill=GOLD + (245,), width=22 * S)
                rad2 = 104 * S
                d.arc((cx_r - rad2, cy_r - rad2, cx_r + rad2, cy_r + rad2), start=-90, end=130, fill=EMERALD + (220,), width=10 * S)
                f_big = load_font(FONT_BOLD, 54 * S)
                f_sm = load_font(FONT_MONO, 18 * S)
                v_txt, s_txt = "IA+BI", "GESTÃO DATA99"
                vb = d.textbbox((0, 0), v_txt, font=f_big)
                sb = d.textbbox((0, 0), s_txt, font=f_sm)
                d.text((cx_r - (vb[2] - vb[0]) // 2, cy_r - 40 * S), v_txt, font=f_big, fill=PURE_WHITE + (255,))
                d.text((cx_r - (sb[2] - sb[0]) // 2, cy_r + 24 * S), s_txt, font=f_sm, fill=GOLD + (255,))
            else:
                # Layered governance / architecture stack
                layers = [("CAMADA DE DECISÃO • BI & ALERTAS", GOLD, 245), ("INTELIGÊNCIA ARTIFICIAL APLICADA", EMERALD, 225), ("AUTOMAÇÃO DE PROCESSOS & APIs", (56, 189, 248), 215), ("DADOS CONFIÁVEIS • ERP & SISTEMAS", PURE_WHITE, 190)]
                f_ly = load_font(FONT_MONO, 17 * S)
                ly = ry1 + 48 * S
                for lbl, col, a in layers:
                    d.rounded_rectangle((rx1 + 32 * S, ly, rx2 - 32 * S, ly + 74 * S), radius=14 * S, fill=(22, 27, 39, 242), outline=col + (160,), width=2 * S)
                    d.rounded_rectangle((rx1 + 32 * S, ly, rx1 + 44 * S, ly + 74 * S), radius=6 * S, fill=col + (a,))
                    d.text((rx1 + 62 * S, ly + 26 * S), lbl, font=f_ly, fill=PURE_WHITE + (245,))
                    ly += 98 * S

            # Left clean editorial label & headline
            lx = 84 * S
            f_cat = load_font(FONT_MONO, 20 * S)
            cat_str = f"DATA99 INSIGHTS  •  {category.upper()}"
            cb = d.textbbox((0, 0), cat_str, font=f_cat)
            cw = cb[2] - cb[0]
            d.rounded_rectangle(
                (lx, 102 * S, lx + cw + 36 * S, 148 * S),
                radius=23 * S,
                fill=(245, 194, 23, 26),
                outline=GOLD + (140,),
                width=2 * S,
            )
            d.text((lx + 18 * S, 113 * S), cat_str, font=f_cat, fill=GOLD + (255,))

            display_title = headline.strip() if headline.strip() else "Inteligência Artificial na Gestão Empresarial"
            f_title = load_font(FONT_BOLD, 48 * S)
            lines = wrap_plain_text(d, display_title, f_title, 560 * S)[:4]
            ty = 192 * S
            for ln in lines:
                d.text((lx, ty), ln, font=f_title, fill=PURE_WHITE + (255,))
                ty += 62 * S

            f_url = load_font(FONT_MONO, 22 * S)
            d.text((lx, 520 * S), "data99.com.br/blog", font=f_url, fill=MUTED + (230,))

        img = composite_layer(img, draw_editorial_fallback)
        img = img.resize((W, H), Image.LANCZOS)

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    if output_path.lower().endswith(".png"):
        img.convert("RGB").save(output_path, "PNG", optimize=True)
    else:
        img.convert("RGB").save(output_path, "JPEG", quality=90, optimize=True)
    return output_path


def render_slide_1(data: dict, cover_photo: Optional[str], S: int = 2) -> Image.Image:
    """Slide 1: High-impact Cover Hook."""
    W, H = 1080 * S, 1350 * S
    img = make_grid_and_glow(
        W, H, grid_step=76 * S,
        glows=[
            (W * 0.78, H * 0.22, W * 0.48, H * 0.34, GOLD, 0.17),
            (W * 0.20, H * 0.76, W * 0.44, H * 0.34, (30, 64, 175), 0.12),
        ],
    )
    img = draw_header_and_footer(
        img,
        tag_text=data.get("kicker", "IA NA GESTÃO • RADAR SEMANAL"),
        slide_index=0,
        total_slides=5,
        footer_left="Deslize para ver o impacto na sua empresa  →",
        S=S,
    )

    margin_x = 84 * S
    content_w = W - 2 * margin_x

    def draw_body(d):
        # Accent gold vertical pill bar
        d.rounded_rectangle(
            (margin_x, 260 * S, margin_x + 84 * S, 268 * S),
            radius=4 * S,
            fill=GOLD + (255,),
        )

        # Headline (auto-scale slightly if long)
        headline = data["headline"]
        h_size = 76 if len(headline.replace("**", "")) <= 68 else 66
        f_h1 = load_font(FONT_BOLD, h_size * S)
        next_y = draw_rich_text(
            d,
            x=margin_x,
            y=302 * S,
            text=headline,
            font=f_h1,
            max_width=content_w,
            line_height=int((h_size + 14) * S),
        )

        # Subhook
        sub = data.get("subheadline", "")
        if sub:
            f_sub = load_font(FONT_REG, 32 * S)
            lines = wrap_plain_text(d, sub, f_sub, content_w)[:3]
            sy = next_y + 28 * S
            for ln in lines:
                d.text((margin_x, sy), ln, font=f_sub, fill=BODY + (245,))
                sy += 44 * S
            next_y = sy

        # Bottom editorial preview card
        card_y1 = max(next_y + 52 * S, 895 * S)
        card_y2 = 1125 * S
        if card_y2 - card_y1 >= 150 * S:
            d.rounded_rectangle(
                (margin_x, card_y1, W - margin_x, card_y2),
                radius=24 * S,
                fill=CARD_BG + (235,),
                outline=GOLD + (125,),
                width=2 * S,
            )
            badge = data.get("badge", "TENDÊNCIA DA SEMANA")
            stat = data.get("highlight_note", "O que gestores precisam ajustar agora")
            f_b = load_font(FONT_MONO, 20 * S)
            f_st = load_font(FONT_BOLD, 30 * S)
            # Crisp vector dot instead of font glyph
            d.ellipse((margin_x + 36 * S, card_y1 + 40 * S, margin_x + 50 * S, card_y1 + 54 * S), fill=GOLD + (255,))
            d.text((margin_x + 64 * S, card_y1 + 36 * S), badge, font=f_b, fill=GOLD + (255,))
            st_lines = wrap_plain_text(d, stat, f_st, content_w - 72 * S)[:2]
            ty = card_y1 + 88 * S
            for ln in st_lines:
                d.text((margin_x + 36 * S, ty), ln, font=f_st, fill=PURE_WHITE + (255,))
                ty += 42 * S

    img = composite_layer(img, draw_body)

    # Optional subtle editorial photo strip blended cleanly if cover_photo exists
    if cover_photo and os.path.isfile(cover_photo):
        try:
            ph = Image.open(cover_photo).convert("RGB")
            pw, ph_h = int(content_w * 0.34), 190 * S
            # Keep clean without overwriting text; skip if space tight
        except Exception:
            pass

    return img


def render_slide_2(data: dict, S: int = 2) -> Image.Image:
    """Slide 2: O Fato / A Notícia + Highlight Metric Card."""
    W, H = 1080 * S, 1350 * S
    img = make_grid_and_glow(
        W, H, grid_step=76 * S,
        glows=[
            (W * 0.25, H * 0.28, W * 0.46, H * 0.36, GOLD, 0.13),
            (W * 0.78, H * 0.75, W * 0.40, H * 0.32, (30, 64, 175), 0.10),
        ],
    )
    img = draw_header_and_footer(
        img, tag_text="01 / O QUE ACONTECEU", slide_index=1, total_slides=5, footer_left="data99.com.br", S=S
    )

    margin_x = 84 * S
    content_w = W - 2 * margin_x

    def draw_body(d):
        f_title = load_font(FONT_BOLD, 56 * S)
        ny = draw_rich_text(d, margin_x, 250 * S, data["title"], f_title, content_w, 68 * S)

        f_body = load_font(FONT_REG, 31 * S)
        by = ny + 26 * S
        for para in data.get("paragraphs", [])[:2]:
            for ln in wrap_plain_text(d, para, f_body, content_w):
                d.text((margin_x, by), ln, font=f_body, fill=BODY + (245,))
                by += 44 * S
            by += 18 * S

        # Gold Highlight Metric / Fact Card
        cy1 = max(by + 16 * S, 760 * S)
        cy2 = 1130 * S
        d.rounded_rectangle(
            (margin_x, cy1, W - margin_x, cy2),
            radius=26 * S,
            fill=(30, 26, 14, 235),
            outline=GOLD + (175,),
            width=3 * S,
        )
        f_lbl = load_font(FONT_MONO, 21 * S)
        f_big = load_font(FONT_BOLD, 64 * S)
        f_cap = load_font(FONT_REG, 29 * S)

        d.text(
            (margin_x + 40 * S, cy1 + 34 * S),
            data.get("metric_label", "DESTAQUE DA NOTÍCIA").upper(),
            font=f_lbl,
            fill=GOLD + (255,),
        )
        metric_val = data.get("metric_value", "IA na Gestão")
        if d.textbbox((0, 0), metric_val, font=f_big)[2] > content_w - 80 * S:
            f_big = load_font(FONT_BOLD, 46 * S)
        d.text((margin_x + 40 * S, cy1 + 78 * S), metric_val, font=f_big, fill=PURE_WHITE + (255,))

        cap_lines = wrap_plain_text(d, data.get("metric_caption", ""), f_cap, content_w - 80 * S)[:3]
        cap_y = cy1 + 174 * S
        for ln in cap_lines:
            d.text((margin_x + 40 * S, cap_y), ln, font=f_cap, fill=BODY + (245,))
            cap_y += 40 * S

    return composite_layer(img, draw_body)


def render_slide_3(data: dict, S: int = 2) -> Image.Image:
    """Slide 3: 3 Practical Impacts on Business Management."""
    W, H = 1080 * S, 1350 * S
    img = make_grid_and_glow(
        W, H, grid_step=76 * S,
        glows=[
            (W * 0.78, H * 0.35, W * 0.45, H * 0.36, GOLD, 0.14),
            (W * 0.22, H * 0.80, W * 0.40, H * 0.30, (30, 64, 175), 0.10),
        ],
    )
    img = draw_header_and_footer(
        img, tag_text="02 / IMPACTO NA GESTÃO", slide_index=2, total_slides=5, footer_left="data99.com.br", S=S
    )

    margin_x = 84 * S
    content_w = W - 2 * margin_x

    def draw_body(d):
        f_title = load_font(FONT_BOLD, 54 * S)
        ny = draw_rich_text(d, margin_x, 244 * S, data["title"], f_title, content_w, 66 * S)

        items = data.get("items", [])[:3]
        top_start = max(ny + 36 * S, 420 * S)
        card_gap = 24 * S
        avail_h = (1140 * S) - top_start - card_gap * (len(items) - 1)
        card_h = min(224 * S, avail_h // max(1, len(items)))

        f_num = load_font(FONT_MONO, 28 * S)
        f_h3 = load_font(FONT_BOLD, 32 * S)
        f_p = load_font(FONT_REG, 26 * S)

        cy = top_start
        for idx, item in enumerate(items, start=1):
            d.rounded_rectangle(
                (margin_x, cy, W - margin_x, cy + card_h),
                radius=22 * S,
                fill=CARD_BG + (242,),
                outline=(255, 255, 255, 52),
                width=2 * S,
            )
            # Number badge
            bx1, by1 = margin_x + 30 * S, cy + 32 * S
            bw, bh = 66 * S, 66 * S
            d.rounded_rectangle((bx1, by1, bx1 + bw, by1 + bh), radius=16 * S, fill=GOLD + (255,))
            num_txt = f"0{idx}"
            nb = d.textbbox((0, 0), num_txt, font=f_num)
            d.text(
                (bx1 + (bw - (nb[2] - nb[0])) // 2, by1 + (bh - (nb[3] - nb[1])) // 2 - 3 * S),
                num_txt,
                font=f_num,
                fill=BG + (255,),
            )

            tx = bx1 + bw + 28 * S
            tw = (W - margin_x - 30 * S) - tx
            d.text((tx, cy + 28 * S), item.get("heading", ""), font=f_h3, fill=PURE_WHITE + (255,))

            p_lines = wrap_plain_text(d, item.get("text", ""), f_p, tw)[:3]
            py = cy + 78 * S
            for ln in p_lines:
                d.text((tx, py), ln, font=f_p, fill=BODY + (240,))
                py += 36 * S

            cy += card_h + card_gap

    return composite_layer(img, draw_body)


def render_slide_4(data: dict, S: int = 2) -> Image.Image:
    """Slide 4: Before vs. After (Gestão Tradicional vs. Gestão com Dados + IA)."""
    W, H = 1080 * S, 1350 * S
    img = make_grid_and_glow(
        W, H, grid_step=76 * S,
        glows=[
            (W * 0.72, H * 0.62, W * 0.46, H * 0.36, GOLD, 0.16),
            (W * 0.25, H * 0.30, W * 0.40, H * 0.30, (30, 64, 175), 0.10),
        ],
    )
    img = draw_header_and_footer(
        img, tag_text="03 / COMO APLICAR AGORA", slide_index=3, total_slides=5, footer_left="data99.com.br", S=S
    )

    margin_x = 84 * S
    content_w = W - 2 * margin_x

    def draw_body(d):
        f_title = load_font(FONT_BOLD, 54 * S)
        ny = draw_rich_text(d, margin_x, 244 * S, data["title"], f_title, content_w, 66 * S)

        top_y = max(ny + 36 * S, 420 * S)
        col_gap = 26 * S
        col_w = (content_w - col_gap) // 2
        card_y2 = 1135 * S

        # Left column: Gestão Tradicional
        lx1, lx2 = margin_x, margin_x + col_w
        d.rounded_rectangle(
            (lx1, top_y, lx2, card_y2),
            radius=24 * S,
            fill=(18, 21, 29, 238),
            outline=(255, 255, 255, 48),
            width=2 * S,
        )
        # Right column: Gestão com Dados + IA
        rx1, rx2 = lx2 + col_gap, W - margin_x
        d.rounded_rectangle(
            (rx1, top_y, rx2, card_y2),
            radius=24 * S,
            fill=(28, 25, 15, 242),
            outline=GOLD + (170,),
            width=3 * S,
        )

        f_col_tag = load_font(FONT_MONO, 19 * S)
        f_col_h = load_font(FONT_BOLD, 32 * S)
        f_item = load_font(FONT_REG, 25 * S)
        f_icon = load_font(FONT_BOLD, 25 * S)

        # Left header
        d.text((lx1 + 28 * S, top_y + 30 * S), "MODELO ANTIGO", font=f_col_tag, fill=MUTED + (255,))
        d.text((lx1 + 28 * S, top_y + 66 * S), data.get("left_title", "Sem Dados + IA"), font=f_col_h, fill=PURE_WHITE + (245,))
        d.line([(lx1 + 28 * S, top_y + 124 * S), (lx2 - 28 * S, top_y + 124 * S)], fill=(255, 255, 255, 35), width=2 * S)

        iy = top_y + 154 * S
        for pt in data.get("left_points", [])[:4]:
            # Crisp vector X badge (never depends on Unicode font glyphs)
            cx_i, cy_i = lx1 + 38 * S, iy + 16 * S
            r_i = 13 * S
            d.ellipse((cx_i - r_i, cy_i - r_i, cx_i + r_i, cy_i + r_i), fill=(248, 113, 113, 36), outline=RED_SOFT + (180,), width=2 * S)
            o = 5 * S
            d.line([(cx_i - o, cy_i - o), (cx_i + o, cy_i + o)], fill=RED_SOFT + (255,), width=3 * S)
            d.line([(cx_i + o, cy_i - o), (cx_i - o, cy_i + o)], fill=RED_SOFT + (255,), width=3 * S)
            lines = wrap_plain_text(d, pt, f_item, col_w - 96 * S)[:3]
            for ln in lines:
                d.text((lx1 + 68 * S, iy), ln, font=f_item, fill=MUTED + (245,))
                iy += 35 * S
            iy += 24 * S

        # Right header
        d.text((rx1 + 28 * S, top_y + 30 * S), "COM A DATA99", font=f_col_tag, fill=GOLD + (255,))
        d.text((rx1 + 28 * S, top_y + 66 * S), data.get("right_title", "Com Dados + IA"), font=f_col_h, fill=GOLD + (255,))
        d.line([(rx1 + 28 * S, top_y + 124 * S), (rx2 - 28 * S, top_y + 124 * S)], fill=GOLD + (85,), width=2 * S)

        iy = top_y + 154 * S
        for pt in data.get("right_points", [])[:4]:
            # Crisp vector checkmark badge (never depends on Unicode font glyphs)
            cx_i, cy_i = rx1 + 38 * S, iy + 16 * S
            r_i = 13 * S
            d.ellipse((cx_i - r_i, cy_i - r_i, cx_i + r_i, cy_i + r_i), fill=(52, 211, 153, 38), outline=EMERALD + (200,), width=2 * S)
            d.line(
                [(cx_i - 6 * S, cy_i + 1 * S), (cx_i - 1 * S, cy_i + 6 * S), (cx_i + 7 * S, cy_i - 5 * S)],
                fill=EMERALD + (255,),
                width=3 * S,
                joint="curve",
            )
            lines = wrap_plain_text(d, pt, f_item, col_w - 96 * S)[:3]
            for ln in lines:
                d.text((rx1 + 68 * S, iy), ln, font=f_item, fill=PURE_WHITE + (248,))
                iy += 35 * S
            iy += 24 * S

    return composite_layer(img, draw_body)


def render_slide_5(data: dict, S: int = 2) -> Image.Image:
    """Slide 5: Engagement Question + Blog CTA + Official Data99 Branding."""
    W, H = 1080 * S, 1350 * S
    img = make_grid_and_glow(
        W, H, grid_step=76 * S,
        glows=[
            (W * 0.50, H * 0.36, W * 0.52, H * 0.36, GOLD, 0.16),
            (W * 0.50, H * 0.78, W * 0.45, H * 0.28, (30, 64, 175), 0.11),
        ],
    )
    img = draw_header_and_footer(
        img, tag_text="04 / PRÓXIMO PASSO", slide_index=4, total_slides=5, footer_left="Salve  •  Comente  •  Compartilhe", S=S
    )

    margin_x = 84 * S
    content_w = W - 2 * margin_x

    def draw_body(d):
        # Engagement Question
        f_q = load_font(FONT_BOLD, 56 * S)
        ny = draw_rich_text(
            d,
            x=margin_x,
            y=264 * S,
            text=data["question"],
            font=f_q,
            max_width=content_w,
            line_height=70 * S,
            align="center",
        )

        # CTA subtext
        f_sub = load_font(FONT_REG, 30 * S)
        sub_lines = wrap_plain_text(d, data.get("cta_subtext", ""), f_sub, content_w - 40 * S)[:3]
        sy = ny + 26 * S
        for ln in sub_lines:
            lw = d.textbbox((0, 0), ln, font=f_sub)[2]
            d.text(((W - lw) // 2, sy), ln, font=f_sub, fill=BODY + (245,))
            sy += 42 * S

        # Blog & WhatsApp CTA card
        cy1 = max(sy + 38 * S, 640 * S)
        cy2 = cy1 + 215 * S
        d.rounded_rectangle(
            (margin_x, cy1, W - margin_x, cy2),
            radius=26 * S,
            fill=CARD_BG + (240,),
            outline=GOLD + (155,),
            width=3 * S,
        )
        f_clbl = load_font(FONT_MONO, 21 * S)
        lbl = "ANÁLISE COMPLETA NO BLOG DATA99"
        lw = d.textbbox((0, 0), lbl, font=f_clbl)[2]
        d.text(((W - lw) // 2, cy1 + 34 * S), lbl, font=f_clbl, fill=GOLD + (255,))

        # Gold pill with data99.com.br/blog
        pill_w, pill_h = 520 * S, 76 * S
        px1 = (W - pill_w) // 2
        py1 = cy1 + 88 * S
        d.rounded_rectangle((px1, py1, px1 + pill_w, py1 + pill_h), radius=38 * S, fill=GOLD + (255,))
        f_pill = load_font(FONT_BOLD, 32 * S)
        ptxt = "data99.com.br/blog"
        pb = d.textbbox((0, 0), ptxt, font=f_pill)
        d.text(
            (px1 + (pill_w - (pb[2] - pb[0])) // 2, py1 + (pill_h - (pb[3] - pb[1])) // 2 - 4 * S),
            ptxt,
            font=f_pill,
            fill=BG + (255,),
        )

    img = composite_layer(img, draw_body)

    # Large clean official DATA 99 brand mark near bottom
    chart_scale = 0.78 * S
    chart_w = 360 * chart_scale
    img = draw_data99_chart_full(img, (W - chart_w) / 2.0, 938 * S, chart_scale)

    def draw_wm(d):
        f_wm = load_font(FONT_BOLD, 66 * S)
        w1 = d.textbbox((0, 0), "DATA", font=f_wm)[2]
        w2 = d.textbbox((0, 0), "99", font=f_wm)[2]
        gap = 12 * S
        sx = (W - (w1 + gap + w2)) // 2
        d.text((sx, 1004 * S), "DATA", font=f_wm, fill=PURE_WHITE + (255,))
        d.text((sx + w1 + gap, 1004 * S), "99", font=f_wm, fill=GOLD + (255,))
        f_tag = load_font(FONT_REG, 24 * S)
        tag = "Dados. Insights. Decisões."
        tw = d.textbbox((0, 0), tag, font=f_tag)[2]
        d.text(((W - tw) // 2, 1090 * S), tag, font=f_tag, fill=MUTED + (235,))

    return composite_layer(img, draw_wm)


def render_carousel(
    carousel_data: dict,
    out_dir: str,
    cover_photo: Optional[str] = None,
) -> Tuple[List[str], str]:
    """Render 5 Instagram PNG slides (1080x1350) + 1 LinkedIn 5-page PDF carousel."""
    os.makedirs(out_dir, exist_ok=True)
    S = 2

    raw_slides = [
        render_slide_1(carousel_data["slide1"], cover_photo, S=S),
        render_slide_2(carousel_data["slide2"], S=S),
        render_slide_3(carousel_data["slide3"], S=S),
        render_slide_4(carousel_data["slide4"], S=S),
        render_slide_5(carousel_data["slide5"], S=S),
    ]

    jpg_paths: List[str] = []
    rgb_slides: List[Image.Image] = []
    for i, slide in enumerate(raw_slides, start=1):
        final_img = slide.convert("RGB").resize((1080, 1350), Image.LANCZOS)
        # Instagram Graph API strictly requires JPEG (.jpg) for carousel containers
        p = os.path.join(out_dir, f"slide-{i}.jpg")
        final_img.save(p, "JPEG", quality=94, subsampling=0, optimize=True)
        jpg_paths.append(p)
        rgb_slides.append(final_img)

    pdf_path = os.path.join(out_dir, "carrossel-linkedin.pdf")
    rgb_slides[0].save(
        pdf_path,
        "PDF",
        resolution=150.0,
        save_all=True,
        append_images=rgb_slides[1:],
    )
    return jpg_paths, pdf_path


DEMO_CAROUSEL = {
    "slide1": {
        "kicker": "IA NA GESTÃO • RADAR SEMANAL",
        "headline": "Empresas que usam **IA no financeiro** fecham o mês **3x mais rápido**",
        "subheadline": "O novo padrão de gestão para PMEs não é ter mais planilhas — é ter alertas e decisões em tempo real.",
        "badge": "ANÁLISE EXECUTIVA DATA99",
        "highlight_note": "Veja o que mudou esta semana e como aplicar sem trocar seu ERP",
    },
    "slide2": {
        "title": "O que mudou na **gestão com IA** esta semana",
        "paragraphs": [
            "Novos estudos globais de gestão corporativa mostram que PMEs deixaram de usar IA apenas para textos e passaram a conectá-la diretamente aos dados do ERP e fluxo de caixa.",
            "Em vez de esperar o fechamento contábil, gestores já recebem resumos automáticos de margem, custos fora da curva e previsão de caixa.",
        ],
        "metric_label": "GANHO MÉDIO REPORTADO",
        "metric_value": "-68% de tempo manual",
        "metric_caption": "Redução nas horas gastas consolidando planilhas financeiras e relatórios gerenciais toda semana.",
    },
    "slide3": {
        "title": "3 impactos diretos na **rotina do gestor**",
        "items": [
            {
                "heading": "Alertas antes do prejuízo",
                "text": "Desvios de custo ou queda de margem por projeto aparecem no meio do mês, não depois que já passou.",
            },
            {
                "heading": "Fim do retrabalho entre sistemas",
                "text": "ERP, planilhas, comercial e operação conversam automaticamente, eliminando digitação duplicada.",
            },
            {
                "heading": "Reuniões focadas em ação",
                "text": "A diretoria para de discutir qual planilha está certa e passa a decidir com base no mesmo indicador.",
            },
        ],
    },
    "slide4": {
        "title": "Na prática: **onde está a diferença**",
        "left_title": "Gestão Reativa",
        "left_points": [
            "Exportar relatórios do ERP toda sexta-feira manualmente",
            "Descobrir queda de margem só 15 dias após fechar o mês",
            "Equipe presa em planilhas copiando e colando dados",
            "Decisões tomadas no feeling por falta de visão unificada",
        ],
        "right_title": "Dados + IA",
        "right_points": [
            "Dashboards atualizados automaticamente direto do ERP",
            "Alertas rápidos quando custos ou caixa saem do orçado",
            "Automações conectando financeiro, vendas e operação",
            "Diretoria decidindo em minutos com dados confiáveis",
        ],
    },
    "slide5": {
        "question": "Na sua empresa, a IA já ajuda a **ler os números** ou ainda depende de **planilhas**?",
        "cta_subtext": "Comente abaixo qual relatório mais consome tempo do seu time hoje e leia a análise completa no nosso blog.",
    },
}


def main():
    parser = argparse.ArgumentParser(description="Render Data99 blog cover and 5-slide carousel.")
    parser.add_argument("--demo", action="store_true", help="Generate a demo blog cover + 5-slide carousel.")
    parser.add_argument("--json", help="Path to carousel JSON file.")
    parser.add_argument("--out-dir", required=True, help="Output directory for slides and PDF.")
    parser.add_argument("--blog-cover", help="Output path for 1200x630 blog cover.")
    parser.add_argument("--raw-photo", help="Optional raw photo generated by Gemini for blog cover.")
    args = parser.parse_args()

    if args.demo:
        data = DEMO_CAROUSEL
    elif args.json:
        with open(args.json, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        raise SystemExit("Informe --demo ou --json <arquivo.json>")

    if args.blog_cover:
        render_blog_cover(
            output_path=args.blog_cover,
            raw_photo_path=args.raw_photo,
            category="IA na Gestão",
            headline="Empresas que usam IA no financeiro fecham o mês 3x mais rápido",
        )
        print("Blog cover:", args.blog_cover)

    pngs, pdf = render_carousel(data, args.out_dir, cover_photo=args.raw_photo)
    print("Slides:", pngs)
    print("LinkedIn PDF:", pdf)


if __name__ == "__main__":
    main()
