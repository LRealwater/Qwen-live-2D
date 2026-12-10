#!/usr/bin/env python3
"""
4x Supersampled Studio-Grade Anime Facial Kit Generator for Qwen-chan (千问酱).
Produces razor-sharp anti-aliased RGBA textures (4x pixel density mapped onto exact
864x1152 canvas bounds) so every expression (Neutral, Happy, Focused, Wink, Sleepy,
Pout/Shy, Starry/Surprised, Smug, and AIUEO vowels) renders crisply even at 250% zoom.
"""
import math
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

# Internal 8x rendering downsampled to 4x via LANCZOS for silky vector-smooth anti-aliasing
SS = 8
OUT_SCALE = 4


def _cubic_bezier(p0, p1, p2, p3, steps=80):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = (mt**3) * p0[0] + 3 * (mt**2) * t * p1[0] + 3 * mt * (t**2) * p2[0] + (t**3) * p3[0]
        y = (mt**3) * p0[1] + 3 * (mt**2) * t * p1[1] + 3 * mt * (t**2) * p2[1] + (t**3) * p3[1]
        pts.append((x, y))
    return pts


def _downsample(img_8x: Image.Image) -> Image.Image:
    w4 = max(4, img_8x.width // 2)
    h4 = max(4, img_8x.height // 2)
    return img_8x.resize((w4, h4), Image.Resampling.LANCZOS)


def _draw_tapered_bezier(img: Image.Image, p0, p1, p2, p3, widths, color, steps=90):
    """Draw a smooth variable-width tapered stroke along a cubic Bezier curve."""
    draw = ImageDraw.Draw(img)
    pts = _cubic_bezier(p0, p1, p2, p3, steps=steps)
    n = len(pts)
    for i, (x, y) in enumerate(pts):
        t = i / max(1, n - 1)
        # Piecewise linear width interpolation across widths tuple
        if len(widths) == 3:
            if t < 0.5:
                r = widths[0] + (widths[1] - widths[0]) * (t * 2.0)
            else:
                r = widths[1] + (widths[2] - widths[1]) * ((t - 0.5) * 2.0)
        else:
            r = widths[0] * (1.0 - t) + widths[-1] * t
        if r > 0.25:
            draw.ellipse([x - r, y - r, x + r, y + r], fill=color)


def make_sclera_hq(w_c: float, h_c: float, is_left: bool) -> Image.Image:
    """Almond anime sclera with cool-lavender top eyelid shadow."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx / max(1, W - 1)) * 2.0 - 1.0  # [-1, 1]
    # Inner corner vs outer corner asymmetry
    u_sym = u if is_left else -u  # -1 = inner corner, +1 = outer corner

    # Upper lid curve (rounder cute anime dome matching Qwen-chan's gentle eyes!)
    y_top = H * (0.14 + 0.42 * (u_sym ** 2) - 0.04 * u_sym)
    # Lower lid curve (gently curved up at corners)
    y_bot = H * (0.88 - 0.18 * (u_sym ** 2) - 0.02 * u_sym)

    # Horizontal soft almond cutoff
    h_in = 1.0 - np.clip((np.abs(u) - 0.84) / 0.14, 0.0, 1.0)
    top_in = np.clip((yy - y_top) / (H * 0.06), 0.0, 1.0)
    bot_in = np.clip((y_bot - yy) / (H * 0.06), 0.0, 1.0)
    alpha = np.clip(h_in * top_in * bot_in, 0.0, 1.0)

    # Top eyelid cast shadow gradient inside sclera
    span = np.maximum(1.0, y_bot - y_top)
    t_v = np.clip((yy - y_top) / span, 0.0, 1.0)
    shadow = np.clip(1.0 - t_v / 0.44, 0.0, 1.0) ** 1.3

    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[:, :, 0] = np.clip(np.round(253.0 - shadow * 30.0), 0, 255).astype(np.uint8)
    arr[:, :, 1] = np.clip(np.round(251.0 - shadow * 26.0), 0, 255).astype(np.uint8)
    arr[:, :, 2] = np.clip(np.round(255.0 - shadow * 8.0), 0, 255).astype(np.uint8)
    arr[:, :, 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)
    return _downsample(Image.fromarray(arr, mode="RGBA"))


def make_iris_hq(real_iris_crop: np.ndarray, w_c: float, h_c: float) -> Image.Image:
    """
    Take Qwen-chan's authentic NB3 periwinkle-violet iris, upscale cleanly to 4x,
    enhance inner ring & crisp dark-violet limbal border so it looks ultra-sharp at 250% zoom!
    """
    W4, H4 = int(round(w_c * OUT_SCALE)), int(round(h_c * OUT_SCALE))
    base_im = Image.fromarray(real_iris_crop, mode="RGBA").resize((W4, H4), Image.Resampling.LANCZOS)
    # Mild unsharp mask on RGB only to restore crisp anime iris texture
    rgb = base_im.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.4, percent=135, threshold=2))
    a = base_im.split()[3]
    arr = np.array(rgb, dtype=np.float32)
    a_arr = np.array(a, dtype=np.float32) / 255.0

    yy, xx = np.mgrid[0:H4, 0:W4].astype(np.float32)
    cx, cy = (W4 - 1) * 0.5, (H4 - 1) * 0.5
    rx, ry = W4 * 0.37, H4 * 0.39
    d = np.hypot((xx - cx) / max(1.0, rx), (yy - cy) / max(1.0, ry))

    # Crisp soft-indigo outer limbal ring + subtle deep violet pupil center (preserving bright luminous periwinkle tone!)
    limbal = np.exp(-((d - 0.90) / 0.12) ** 2) * 0.24
    pupil = np.exp(-(d / 0.32) ** 2) * 0.18
    # Upper eyelid iris shade -> luminous lavender-white lower half matching master_front!
    t_y = np.clip((yy - (cy - ry)) / max(1.0, 2.0 * ry), 0.0, 1.0)
    top_shade = np.clip(1.0 - t_y / 0.35, 0.0, 1.0) * 0.16
    bot_glow = np.clip((t_y - 0.48) / 0.52, 0.0, 1.0) * 0.34

    darken = np.clip(limbal + pupil + top_shade, 0.0, 0.42)
    arr[:, :, 0] = arr[:, :, 0] * (1.0 - darken) + 74.0 * darken + bot_glow * 56.0
    arr[:, :, 1] = arr[:, :, 1] * (1.0 - darken) + 64.0 * darken + bot_glow * 62.0
    arr[:, :, 2] = arr[:, :, 2] * (1.0 - darken) + 158.0 * darken + bot_glow * 70.0

    # Clean smooth elliptical alpha mask (eliminates jagged bitmap edges!)
    ell_a = 1.0 - np.clip((d - 0.92) / 0.10, 0.0, 1.0)
    final_a = np.minimum(a_arr, ell_a)
    # Fill tiny gaps inside d < 0.85 so iris is solid
    final_a = np.where(d < 0.82, np.maximum(final_a, 0.98), final_a)

    out = np.zeros((H4, W4, 4), dtype=np.uint8)
    out[:, :, :3] = np.clip(np.round(arr), 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(np.round(final_a * 255.0), 0, 255).astype(np.uint8)
    return Image.fromarray(out, mode="RGBA")


def make_highlights_hq(w_c: float, h_c: float, is_left: bool) -> tuple[Image.Image, Image.Image]:
    """Crisp anime glossy eye main highlight + luminous lower sub-highlight crescent."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    # Main highlight: glossy white upper-left oval + small pinpoint spark
    hl_main = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d1 = ImageDraw.Draw(hl_main)
    cx, cy = W * 0.5, H * 0.5
    # Large glossy catchlight upper-left (both eyes share same light direction!)
    d1.ellipse([cx - W * 0.28, cy - H * 0.28, cx - W * 0.04, cy - H * 0.05], fill=(255, 255, 255, 248))
    # Secondary small crisp spark right-middle
    d1.ellipse([cx + W * 0.11, cy + H * 0.06, cx + W * 0.22, cy + H * 0.17], fill=(255, 252, 255, 225))
    # Tiny micro catchlight upper-right
    d1.ellipse([cx + W * 0.12, cy - H * 0.20, cx + W * 0.19, cy - H * 0.13], fill=(255, 255, 255, 190))

    # Sub highlight: soft luminous lavender-white crescent in lower iris
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    dx = (xx - cx) / (W * 0.28)
    dy = (yy - (cy + H * 0.20)) / (H * 0.15)
    d_c = np.hypot(dx, dy)
    sub_a = np.clip(1.0 - d_c, 0.0, 1.0) ** 1.35 * 0.72
    hl_sub = np.zeros((H, W, 4), dtype=np.uint8)
    hl_sub[:, :, 0] = 228
    hl_sub[:, :, 1] = 226
    hl_sub[:, :, 2] = 255
    hl_sub[:, :, 3] = np.clip(np.round(sub_a * 255.0), 0, 255).astype(np.uint8)

    return _downsample(hl_main), _downsample(Image.fromarray(hl_sub, mode="RGBA"))


def make_starry_hq(w_c: float, h_c: float) -> Image.Image:
    """
    Razor-sharp 4-point glowing lavender-gold anime star (like LangCore's starry eye)
    sized cleanly to ~58% of iris so the rich violet iris stays clearly visible around it!
    """
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W * 0.5, H * 0.52
    rx, ry = W * 0.30, H * 0.34
    nx = np.abs(xx - cx) / max(1.0, rx)
    ny = np.abs(yy - cy) / max(1.0, ry)

    # Classic concave 4-point astroid star: nx^0.55 + ny^0.55 <= 1
    star_d = (nx ** 0.55) + (ny ** 0.55)
    core = np.clip(1.0 - (star_d - 0.65) / 0.22, 0.0, 1.0)
    glow = np.exp(-((star_d / 1.05) ** 2.2)) * 0.78

    # Tiny companion sparkle top-right
    sx = np.abs(xx - (cx + W * 0.20)) / max(1.0, W * 0.09)
    sy = np.abs(yy - (cy - H * 0.18)) / max(1.0, H * 0.10)
    sd2 = (sx ** 0.6) + (sy ** 0.6)
    spark2 = np.clip(1.0 - (sd2 - 0.6) / 0.35, 0.0, 1.0) * 0.9

    a = np.clip(np.maximum(np.maximum(core, glow), spark2), 0.0, 1.0)
    # Golden-lavender glow edge -> pure bright white core
    white_w = np.clip(core * 1.15 + spark2, 0.0, 1.0)
    r = 248.0 * white_w + 225.0 * (1.0 - white_w)
    g = 246.0 * white_w + 200.0 * (1.0 - white_w)
    b = 255.0 * white_w + 255.0 * (1.0 - white_w)

    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[:, :, 0] = np.clip(np.round(r), 0, 255).astype(np.uint8)
    arr[:, :, 1] = np.clip(np.round(g), 0, 255).astype(np.uint8)
    arr[:, :, 2] = np.clip(np.round(b), 0, 255).astype(np.uint8)
    arr[:, :, 3] = np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)
    return _downsample(Image.fromarray(arr, mode="RGBA"))


def make_lashes_upper_hq(w_c: float, h_c: float, is_left: bool) -> Image.Image:
    """Plush curved deep-indigo anime upper eyelash arch matching Qwen-chan's gentle doe eyes."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # Steeper graceful arch curving down over upper eye corners
    p0 = (W * 0.06, H * 0.84)
    p1 = (W * 0.24, H * 0.14)
    p2 = (W * 0.74, H * 0.12)
    p3 = (W * 0.92, H * 0.72)
    _draw_tapered_bezier(img, p0, p1, p2, p3, (W * 0.018, W * 0.070, W * 0.044), (42, 30, 64, 255))
    # Soft warm-plum highlight sheen inside upper lash band
    _draw_tapered_bezier(img, (W * 0.18, H * 0.62), (W * 0.36, H * 0.22), (W * 0.68, H * 0.22), (W * 0.84, H * 0.54),
                         (W * 0.008, W * 0.022, W * 0.012), (96, 74, 134, 185))
    # Cute outer wing flick
    _draw_tapered_bezier(img, (W * 0.78, H * 0.44), (W * 0.87, H * 0.46), (W * 0.94, H * 0.40), (W * 0.98, H * 0.34),
                         (W * 0.028, W * 0.016, W * 0.004), (44, 32, 68, 245))
    if not is_left:
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return _downsample(img)


def make_lashes_lower_hq(w_c: float, h_c: float, is_left: bool) -> Image.Image:
    """Whisper-soft thin anime lower lash accent."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    p0 = (W * 0.24, H * 0.48)
    p1 = (W * 0.44, H * 0.66)
    p2 = (W * 0.66, H * 0.64)
    p3 = (W * 0.84, H * 0.44)
    _draw_tapered_bezier(img, p0, p1, p2, p3, (W * 0.006, W * 0.012, W * 0.007), (108, 86, 126, 135))
    if not is_left:
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return _downsample(img)


def make_crease_hq(w_c: float, h_c: float, is_left: bool) -> Image.Image:
    """Whisper-fine delicate double-eyelid fold line matching master_front."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    p0 = (W * 0.16, H * 0.72)
    p1 = (W * 0.38, H * 0.34)
    p2 = (W * 0.66, H * 0.32)
    p3 = (W * 0.84, H * 0.56)
    _draw_tapered_bezier(img, p0, p1, p2, p3, (W * 0.004, W * 0.009, W * 0.004), (146, 114, 134, 135))
    if not is_left:
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return _downsample(img)


def make_eye_closed_hq(w_c: float, h_c: float, is_left: bool) -> Image.Image:
    """
    Delicate sleek anime closed-eyelash arc (only gently arched at baseline!) so:
    - Sleepy (eyeSmile ~ 0.12): webglRenderer pushes center gently DOWN -> peaceful sleepy lashes
    - Wink / Happy (eyeSmile ~ 1.00): webglRenderer lifts center UP -> cheerful smiling curve
    Matches Qwen-chan's fine tapered pastel-plum lash art style without heavy thick black bars.
    """
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    # Gentle, refined low-arch closed lash centered vertically at H*0.54
    p0 = (W * 0.10, H * 0.60)
    p1 = (W * 0.34, H * 0.44)
    p2 = (W * 0.68, H * 0.44)
    p3 = (W * 0.90, H * 0.58)
    _draw_tapered_bezier(img, p0, p1, p2, p3, (W * 0.012, W * 0.036, W * 0.024), (56, 38, 68, 250))
    # Subtle soft warm-plum upper edge sheen
    _draw_tapered_bezier(img, (W * 0.22, H * 0.53), (W * 0.42, H * 0.44), (W * 0.64, H * 0.44), (W * 0.82, H * 0.52),
                         (W * 0.006, W * 0.014, W * 0.008), (110, 82, 134, 150))
    # Delicate outer eyelash wing flick
    _draw_tapered_bezier(img, (W * 0.82, H * 0.54), (W * 0.90, H * 0.54), (W * 0.95, H * 0.49), (W * 0.98, H * 0.44),
                         (W * 0.018, W * 0.010, W * 0.003), (58, 40, 72, 230))
    # Whisper-fine double-eyelid crease just above closed lash
    _draw_tapered_bezier(img, (W * 0.24, H * 0.33), (W * 0.44, H * 0.25), (W * 0.64, H * 0.25), (W * 0.78, H * 0.32),
                         (W * 0.004, W * 0.007, W * 0.004), (156, 122, 138, 115))
    if not is_left:
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return _downsample(img)


def make_brow_hq(w_c: float, h_c: float, is_left: bool) -> Image.Image:
    """Delicate slender soft-lavender-plum anime eyebrow matching Qwen-chan's gentle art style."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    p0 = (W * 0.08, H * 0.62)
    p1 = (W * 0.34, H * 0.38)
    p2 = (W * 0.66, H * 0.38)
    p3 = (W * 0.92, H * 0.66)
    _draw_tapered_bezier(img, p0, p1, p2, p3, (W * 0.014, W * 0.019, W * 0.009), (98, 80, 128, 215))
    if not is_left:
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return _downsample(img)


def make_open_mouth_kit_hq(w_c: float, h_c: float) -> dict[str, Image.Image]:
    """
    Soft pastel hand-drawn-style 4-layer AIUEO open mouth kit tailored to Qwen-chan's delicate art:
    - Gently rounded anime smile opening (no harsh geometric D-box corners!)
    - Warm rose-berry interior shading (not harsh dark burgundy)
    - Soft pearly upper tooth arc + warm peach-pink rounded tongue
    - Fine tapered rose-brown upper lip line with whisper-soft lower lip blush
    """
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx / max(1, W - 1)) * 2.0 - 1.0  # [-1, 1]

    # Soft cute anime open-smile contour:
    # Gentle curved upper lip (subtle Cupid's bow dip at center, softly lifted corners)
    y_top = H * (0.25 + 0.04 * (u ** 2) + 0.025 * np.exp(-((u / 0.22) ** 2)))
    # Smoothly rounded petal-like lower bowl (softer, rounder than a boxy D!)
    u_clamped = np.clip(np.abs(u) / 0.78, 0.0, 1.0)
    y_bot = H * (0.27 + 0.56 * np.sqrt(np.maximum(0.0, 1.0 - (u_clamped ** 1.90))))

    in_x = np.clip((0.79 - np.abs(u)) / 0.055, 0.0, 1.0)
    in_top = np.clip((yy - y_top) / (H * 0.045), 0.0, 1.0)
    in_bot = np.clip((y_bot - yy) / (H * 0.045), 0.0, 1.0)
    cav_a = np.clip(in_x * in_top * in_bot, 0.0, 1.0)

    # 1. Warm pastel rose-berry oral cavity with soft depth gradient
    t_v = np.clip((yy - y_top) / np.maximum(1.0, y_bot - y_top), 0.0, 1.0)
    cav = np.zeros((H, W, 4), dtype=np.uint8)
    cav[:, :, 0] = np.clip(np.round(168.0 + t_v * 42.0), 0, 255).astype(np.uint8)
    cav[:, :, 1] = np.clip(np.round(78.0 + t_v * 32.0), 0, 255).astype(np.uint8)
    cav[:, :, 2] = np.clip(np.round(92.0 + t_v * 34.0), 0, 255).astype(np.uint8)
    cav[:, :, 3] = np.clip(np.round(cav_a * 255.0), 0, 255).astype(np.uint8)

    # 2. Delicate pearly upper teeth highlight (slim soft curved band, never boxy)
    y_teeth_bot = y_top + H * (0.14 - 0.03 * (u ** 2))
    teeth_a = cav_a * np.clip((y_teeth_bot - yy) / (H * 0.045), 0.0, 1.0)
    teeth = np.zeros((H, W, 4), dtype=np.uint8)
    t_t = np.clip((yy - y_top) / max(1.0, H * 0.14), 0.0, 1.0)
    teeth[:, :, 0] = np.clip(np.round(248.0 + t_t * 7.0), 0, 255).astype(np.uint8)
    teeth[:, :, 1] = np.clip(np.round(244.0 + t_t * 10.0), 0, 255).astype(np.uint8)
    teeth[:, :, 2] = np.clip(np.round(248.0 + t_t * 7.0), 0, 255).astype(np.uint8)
    teeth[:, :, 3] = np.clip(np.round(teeth_a * 238.0), 0, 255).astype(np.uint8)

    # 3. Soft warm coral-peach tongue dome
    tx = (xx - W * 0.5) / (W * 0.34)
    ty = (yy - H * 0.74) / (H * 0.32)
    d_t = np.hypot(tx, ty)
    tongue_a = cav_a * np.clip((1.0 - d_t) / 0.16, 0.0, 1.0)
    t_grad = np.clip(1.0 - d_t, 0.0, 1.0)
    tongue = np.zeros((H, W, 4), dtype=np.uint8)
    tongue[:, :, 0] = np.clip(np.round(242.0 + t_grad * 12.0), 0, 255).astype(np.uint8)
    tongue[:, :, 1] = np.clip(np.round(154.0 + t_grad * 26.0), 0, 255).astype(np.uint8)
    tongue[:, :, 2] = np.clip(np.round(162.0 + t_grad * 24.0), 0, 255).astype(np.uint8)
    tongue[:, :, 3] = np.clip(np.round(tongue_a * 245.0), 0, 255).astype(np.uint8)

    # 4. Fine tapered anime open-lip contour (delicate rose-brown upper arc + soft pink lower lip shadow!)
    lip_im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    _draw_tapered_bezier(
        lip_im,
        (W * 0.11, H * 0.29),
        (W * 0.34, H * 0.24),
        (W * 0.66, H * 0.24),
        (W * 0.89, H * 0.29),
        (W * 0.012, W * 0.020, W * 0.012),
        (124, 72, 84, 238),
    )
    _draw_tapered_bezier(
        lip_im,
        (W * 0.12, H * 0.30),
        (W * 0.20, H * 0.84),
        (W * 0.80, H * 0.84),
        (W * 0.88, H * 0.30),
        (W * 0.010, W * 0.011, W * 0.010),
        (158, 98, 110, 165),
    )
    # Tiny soft warm lower-lip sheen tint just below lower edge
    _draw_tapered_bezier(
        lip_im,
        (W * 0.34, H * 0.89),
        (W * 0.45, H * 0.92),
        (W * 0.55, H * 0.92),
        (W * 0.66, H * 0.89),
        (W * 0.008, W * 0.014, W * 0.008),
        (244, 178, 184, 95),
    )

    return {
        "cavity": _downsample(Image.fromarray(cav, mode="RGBA")),
        "teeth": _downsample(Image.fromarray(teeth, mode="RGBA")),
        "tongue": _downsample(Image.fromarray(tongue, mode="RGBA")),
        "lip_open": _downsample(lip_im),
    }


def make_mouth_pout_hq(w_c: float, h_c: float) -> Image.Image:
    """
    Studio-grade glossy anime O/U mouth (modeled directly on LangCore's crisp mouth_pout!):
    Rich dark burgundy upper cavity, soft warm-pink lower tongue, tiny white specular lip dot,
    and razor-clean dark rose-brown lip outline — zero blurry flesh smudge!
    """
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    cx, cy = W * 0.5, H * 0.52
    rx, ry = W * 0.34, H * 0.36

    # Cute slightly pear/egg-shaped anime O-mouth (slightly narrower at top, soft rounded bottom)
    dy_norm = (yy - cy) / ry
    rx_local = rx * (1.0 + 0.10 * np.clip(dy_norm, -1.0, 1.0))
    d = np.hypot((xx - cx) / rx_local, dy_norm)

    inside = np.clip((1.0 - d) / 0.09, 0.0, 1.0)
    # Crisp thin dark-rose rim right around d in [0.88, 1.06]
    rim = np.exp(-((d - 0.96) / 0.095) ** 2)

    # Interior coloring: deep warm burgundy upper -> soft coral-pink tongue lower
    t_y = np.clip((yy - (cy - ry)) / (2.0 * ry), 0.0, 1.0)
    # Tongue dome in lower half
    d_tong = np.hypot((xx - cx) / (rx * 0.88), (yy - (cy + ry * 0.52)) / (ry * 0.62))
    tong_w = np.clip((1.0 - d_tong) / 0.18, 0.0, 1.0)

    r_in = 148.0 * (1.0 - tong_w) + 236.0 * tong_w
    g_in = 60.0 * (1.0 - tong_w) + 142.0 * tong_w
    b_in = 76.0 * (1.0 - tong_w) + 154.0 * tong_w

    # Tiny upper-teeth glint at very top of O-mouth
    d_tooth = np.hypot((xx - cx) / (rx * 0.55), (yy - (cy - ry * 0.72)) / (ry * 0.22))
    tooth_w = np.clip((1.0 - d_tooth) / 0.25, 0.0, 1.0) * 0.85
    r_in = r_in * (1.0 - tooth_w) + 252.0 * tooth_w
    g_in = g_in * (1.0 - tooth_w) + 248.0 * tooth_w
    b_in = b_in * (1.0 - tooth_w) + 252.0 * tooth_w

    # Blend rim outline (#6E3544) over interior
    rim_w = np.clip(rim * 0.92, 0.0, 1.0)
    r = r_in * (1.0 - rim_w) + 108.0 * rim_w
    g = g_in * (1.0 - rim_w) + 52.0 * rim_w
    b = b_in * (1.0 - rim_w) + 66.0 * rim_w

    # Subtle glossy lower-lip highlight dot
    d_gloss = np.hypot((xx - (cx + rx * 0.16)) / (rx * 0.24), (yy - (cy + ry * 0.82)) / (ry * 0.15))
    gloss_w = np.clip((1.0 - d_gloss) / 0.35, 0.0, 1.0) * 0.55
    r = r * (1.0 - gloss_w) + 255.0 * gloss_w
    g = g * (1.0 - gloss_w) + 245.0 * gloss_w
    b = b * (1.0 - gloss_w) + 248.0 * gloss_w

    a = np.clip(np.maximum(inside, rim * 0.92), 0.0, 1.0)
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    arr[:, :, 0] = np.clip(np.round(r), 0, 255).astype(np.uint8)
    arr[:, :, 1] = np.clip(np.round(g), 0, 255).astype(np.uint8)
    arr[:, :, 2] = np.clip(np.round(b), 0, 255).astype(np.uint8)
    arr[:, :, 3] = np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)
    return _downsample(Image.fromarray(arr, mode="RGBA"))


def make_mouth_closed_hq(w_c: float, h_c: float) -> Image.Image:
    """Delicate fine warm-rose gentle anime smile line matching Qwen-chan's original smile."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    p0 = (W * 0.12, H * 0.42)
    p1 = (W * 0.35, H * 0.68)
    p2 = (W * 0.65, H * 0.68)
    p3 = (W * 0.88, H * 0.42)
    _draw_tapered_bezier(img, p0, p1, p2, p3, (W * 0.016, W * 0.011, W * 0.016), (122, 74, 86, 225))
    return _downsample(img)


def make_nose_hq(w_c: float, h_c: float) -> Image.Image:
    """Tiny whisper-delicate anime nose shadow dot."""
    W, H = int(round(w_c * SS)), int(round(h_c * SS))
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx, cy = W * 0.5, H * 0.52
    draw.ellipse([cx - W * 0.09, cy - H * 0.12, cx + W * 0.08, cy + H * 0.12], fill=(162, 122, 130, 155))
    return _downsample(img)
