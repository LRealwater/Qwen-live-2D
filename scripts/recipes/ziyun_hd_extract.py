#!/usr/bin/env python3
"""
True 4x Native HD Hand-Drawn Facial Extractor for Qwen-chan (千问酱).
Extracts genuine artist-drawn 140px eyes, lashes, irises, highlights, starry sparkles,
brows, closed smile, glossy anime O-mouth, nose, and anime hatch blush directly from
`hd_head_master.png` and `hd_head_pout_starry.png` (3.93x true native resolution!),
with zero geometric/vector stiffness!
"""
import math
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC_DIR = Path(r"c:\Users\24109\OneDrive\gemini project\langcore-live2d-studio-main\assets-src\ziyun")
SCRATCH_DIR = Path(r"C:\Users\24109\.gemini\antigravity\brain\56a2fb63-062c-4f67-8cfe-86a0bec75ee9\scratch")

# Uniform pure skin reference sampled directly from hd_head_master.png
SKIN_RGB = np.array([255.0, 237.5, 230.0], dtype=np.float32)


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def dilate_mask(mask: np.ndarray, radius: int = 1) -> np.ndarray:
    out = mask.copy()
    for _ in range(radius):
        p = np.pad(out, 1, mode="constant", constant_values=False)
        out = (
            p[:-2, :-2] | p[:-2, 1:-1] | p[:-2, 2:] |
            p[1:-1, :-2] | p[1:-1, 1:-1] | p[1:-1, 2:] |
            p[2:, :-2] | p[2:, 1:-1] | p[2:, 2:]
        )
    return out


def keep_large_components(mask: np.ndarray, min_pixels: int = 30) -> np.ndarray:
    h, w = mask.shape
    out = np.zeros((h, w), dtype=bool)
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return out
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    sub = mask[y0:y1 + 1, x0:x1 + 1]
    sh, sw = sub.shape
    vis = np.zeros((sh, sw), dtype=np.uint8)
    kept = np.zeros((sh, sw), dtype=bool)
    for sy in range(sh):
        for sx in range(sw):
            if sub[sy, sx] and not vis[sy, sx]:
                stack = [(sy, sx)]
                vis[sy, sx] = 1
                comp = []
                while stack:
                    cy, cx = stack.pop()
                    comp.append((cy, cx))
                    for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < sh and 0 <= nx < sw and sub[ny, nx] and not vis[ny, nx]:
                            vis[ny, nx] = 1
                            stack.append((ny, nx))
                if len(comp) >= min_pixels:
                    for cy, cx in comp:
                        kept[cy, cx] = True
    out[y0:y1 + 1, x0:x1 + 1] = kept
    return out


def unblend_from_skin(rgb: np.ndarray, skin: np.ndarray, thresh_lo: float, thresh_hi: float) -> np.ndarray:
    """
    Color-matting alpha extraction off uniform anime skin background:
    Computes smooth alpha from color distance to skin AND un-premultiplies anti-aliased edge
    colors cleanly so there is zero pale skin halo when composited!
    """
    f = rgb.astype(np.float32)
    diff = np.sqrt(np.sum((f - skin[None, None, :]) ** 2, axis=2))
    a = smoothstep(thresh_lo, thresh_hi, diff)
    # Soft un-blend edge RGB against skin to prevent milky fringe on dark lashes/lips
    safe_a = np.maximum(a, 0.25)[:, :, None]
    unblended = (f - skin[None, None, :] * (1.0 - a[:, :, None])) / safe_a
    # Only apply unblend in semi-transparent transition zone (0.05 < a < 0.92)
    semi = ((a > 0.04) & (a < 0.92))[:, :, None]
    final_rgb = np.where(semi, np.clip(unblended, 0.0, 255.0), f)
    out = np.zeros((rgb.shape[0], rgb.shape[1], 4), dtype=np.uint8)
    out[:, :, :3] = np.clip(np.round(final_rgb), 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(np.round(a * 255.0), 0, 255).astype(np.uint8)
    return out


def extract_hd_eye_pack(hd_master: np.ndarray, hd_starry: np.ndarray) -> dict:
    """
    Extract Qwen-chan's 100% unobstructed left eye (viewer's right, x=480..640, y=515..640)
    directly at 4x native hand-drawn resolution, then mirror cleanly for exact right-eye
    artistic symmetry (while keeping catchlight direction identical on both eyes!).
    """
    x0, x1, y0, y1 = 480, 640, 515, 640
    sub = hd_master[y0:y1, x0:x1].astype(np.float32)
    sub_s = hd_starry[y0:y1, x0:x1].astype(np.float32)
    sh, sw = sub.shape[:2]

    r, g, b = sub[:, :, 0], sub[:, :, 1], sub[:, :, 2]
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = np.maximum(r, np.maximum(g, b)) - np.minimum(r, np.minimum(g, b))
    # Local skin average sampled right below and above the eye box
    local_skin = np.array([255.0, 237.5, 230.0], dtype=np.float32)
    skin_diff = np.sqrt(np.sum((sub - local_skin[None, None, :]) ** 2, axis=2))

    # 1. Locate crystalline violet iris center & radii strictly inside true iris box (x=508..585, y=545..622)
    yy, xx = np.mgrid[0:sh, 0:sw].astype(np.float32)
    gx_arr, gy_arr = xx + x0, yy + y0
    # Exclude far-right lavender side-hair strand descending at x > 602, y < 565 (and x > 618 anywhere)
    side_hair_mask = ((gx_arr > 602) & (gy_arr < 564)) | ((gx_arr > 614) & (gy_arr < 576)) | (gx_arr > 630)

    purple = b - g
    iris_roi = (gx_arr >= 508) & (gx_arr <= 584) & (gy_arr >= 546) & (gy_arr <= 622)
    iris_seed = keep_large_components(iris_roi & (purple > 18.0) & (b > 110.0) & (lum > 45.0) & (lum < 225.0), min_pixels=300)
    iy, ix = np.where(iris_seed)
    icx = float(ix.mean())
    icy = float(iy.mean())
    irx = max(31.0, min(37.0, float(ix.max() - ix.min()) * 0.50))
    iry = max(32.0, min(38.0, float(iy.max() - iy.min()) * 0.50))
    print(f"HD Eye L iris center local=({icx:.1f},{icy:.1f}) global=({icx+x0:.1f},{icy+y0:.1f}), r=({irx:.1f},{iry:.1f})")

    d_iris = np.hypot((xx - icx) / (irx * 1.03), (yy - icy) / (iry * 1.03))

    # 2. Extract REAL HAND-DRAWN upper eyelashes (strictly excluding side_hair_mask and lower iris ring!)
    raw_lash_u = (
        (~side_hair_mask) &
        (yy >= icy - iry * 1.48) & (yy <= icy + iry * 0.25) &
        (xx >= icx - irx * 1.65) & (xx <= icx + irx * 2.45) &
        (
            ((lum < 92.0) & (purple < 40.0) & (yy < icy - iry * 0.35)) |
            ((d_iris > 1.04) & (lum < 135.0) & (purple < 32.0) & (skin_diff > 40.0)) |
            ((yy < icy - iry * 0.62) & (lum < 155.0) & (purple < 32.0) & (skin_diff > 35.0))
        )
    )
    lash_u_core = keep_large_components(raw_lash_u, min_pixels=180)
    lash_u_zone = dilate_mask(lash_u_core, 2) & (~side_hair_mask)
    lash_u_unb = unblend_from_skin(sub.astype(np.uint8), local_skin, 18.0, 62.0)
    lash_u = np.zeros((sh, sw, 4), dtype=np.uint8)
    is_sclera_like = (lum > 210.0) & (b > 200.0) & (d_iris > 0.90) & (yy > icy - iry * 0.65)
    lu_keep = lash_u_zone & (~is_sclera_like) & (lash_u_unb[:, :, 3] > 8)
    lu_keep &= ~((d_iris < 0.96) & (yy > icy - iry * 0.56))
    lash_u[lu_keep] = lash_u_unb[lu_keep]

    lash_mid_y = np.full(sw, int(round(icy - iry * 0.72)), dtype=np.int32)
    lash_has = np.zeros(sw, dtype=bool)
    for lx in range(sw):
        ys_l = np.where(lash_u_core[:, lx])[0]
        if len(ys_l) > 0:
            lash_mid_y[lx] = int(round(float(ys_l.mean())))
            lash_has[lx] = True
    valid_cols = np.where(lash_has)[0]
    col_min, col_max = int(valid_cols.min()), int(valid_cols.max())

    # 3. Extract REAL HAND-DRAWN double-eyelid crease (x=496..585, y=522..546 — cleanly above lash_u!)
    raw_crease = (
        (~side_hair_mask) & (~dilate_mask(lash_u_core, 3)) &
        (gx_arr >= 496) & (gx_arr <= 586) & (gy_arr >= 520) & (gy_arr <= 548) &
        (skin_diff > 14.0) & (lum < 232.0) & (purple < 24.0)
    )
    crease_core = keep_large_components(raw_crease, min_pixels=30)
    crease_zone = dilate_mask(crease_core, 2)
    crease_unb = unblend_from_skin(sub.astype(np.uint8), local_skin, 10.0, 42.0)
    crease = np.zeros((sh, sw, 4), dtype=np.uint8)
    crease[crease_zone] = crease_unb[crease_zone]

    # 4. Extract REAL HAND-DRAWN lower eyelashes (y=604..632, x=505..606!)
    raw_lash_l = (
        (~side_hair_mask) & (~dilate_mask(lash_u_core, 3)) &
        (gx_arr >= 505) & (gx_arr <= 606) & (gy_arr >= 604) & (gy_arr <= 634) &
        (skin_diff > 20.0) & (lum < 215.0) & (purple < 26.0)
    )
    lash_l_core = keep_large_components(raw_lash_l, min_pixels=10)
    lash_l_zone = dilate_mask(lash_l_core, 2)
    lash_l_unb = unblend_from_skin(sub.astype(np.uint8), local_skin, 12.0, 46.0)
    lash_l = np.zeros((sh, sw, 4), dtype=np.uint8)
    ll_keep = lash_l_zone & (~((lum > 218.0) & (b > 212.0))) & (d_iris > 0.96)
    lash_l[ll_keep] = lash_l_unb[ll_keep]

    # 5. Build REAL-FITTING 4x HD Sclera strictly inside real eye opening [x=496..606]!
    real_white = (
        (~side_hair_mask) & (lum > 215.0) & ((b - r) > -10.0) &
        (gx_arr >= 496) & (gx_arr <= 606) &
        (yy >= icy - iry * 0.85) & (yy <= icy + iry * 1.12)
    )
    eye_open_seed = keep_large_components((real_white | iris_seed) & (~lash_u_core), min_pixels=400)
    sclera = np.zeros((sh, sw, 4), dtype=np.uint8)
    for lx in range(max(col_min + 2, 496 - x0), min(col_max - 2, 608 - x0)):
        ys_o = np.where(eye_open_seed[:, lx])[0]
        if len(ys_o) < 4:
            continue
        top_y = max(0, min(int(ys_o.min()) - 2, lash_mid_y[lx] - 2 if lash_has[lx] else int(ys_o.min())))
        bot_y = min(sh - 1, int(ys_o.max()) + 2)
        span = max(1, bot_y - top_y)
        for ly in range(top_y, bot_y + 1):
            t = (ly - top_y) / span
            shadow = max(0.0, 1.0 - t / 0.36) ** 1.35
            a_val = 215 if ly in (top_y, bot_y) else 255
            sclera[ly, lx] = [
                int(round(253 - shadow * 32)),
                int(round(251 - shadow * 28)),
                int(round(255 - shadow * 10)),
                a_val,
            ]
    # Smooth horizontal ends of sclera gently
    sclera_im = Image.fromarray(sclera, mode="RGBA")

    # 6. Extract REAL HAND-DRAWN 110px Crystalline Violet Iris + Main/Sub Highlights!
    iris = np.zeros((sh, sw, 4), dtype=np.uint8)
    hl_main = np.zeros((sh, sw, 4), dtype=np.uint8)
    hl_sub = np.zeros((sh, sw, 4), dtype=np.uint8)

    for ly in range(sh):
        for lx in range(sw):
            d = d_iris[ly, lx]
            if d > 1.02:
                continue
            # Exclude dark upper lash overlapping top of iris? Keep solid violet iris fill up behind upper lash
            # so when looking DOWN, no empty gap ever appears at the top of the iris!
            edge_a = 1.0 if d < 0.90 else max(0.0, (1.02 - d) / 0.12)
            ia = int(round(edge_a * 255.0))
            pr, pg, pb = float(r[ly, lx]), float(g[ly, lx]), float(b[ly, lx])
            pl = lum[ly, lx]
            ps = sat[ly, lx]

            # Under upper lash (top 18% of iris): reconstruct deep violet iris top smoothly if lash covered it
            if lash_u_core[ly, lx] or (lash_has[lx] and ly < lash_mid_y[lx]):
                iris[ly, lx] = [66, 54, 134, ia]
                continue

            # Main glossy white catchlights (upper-left crisp bright oval + tiny dots)
            is_main_hl = (d < 0.88) and (pl > 224.0) and (ps < 48.0) and (ly < icy + iry * 0.25)
            # Luminous lower lavender-white crescent shimmer
            is_sub_hl = (d < 0.86) and (ly >= icy + iry * 0.28) and (pl > 192.0) and (pb > 215.0)

            t_y = max(0.0, min(1.0, (ly - (icy - iry)) / (2.0 * iry)))
            fill_r = int(round(78 + t_y * 74))
            fill_g = int(round(68 + t_y * 78))
            fill_b = int(round(166 + t_y * 70))

            if is_main_hl:
                hl_main[ly, lx] = [int(pr), int(pg), int(pb), ia]
                iris[ly, lx] = [fill_r, fill_g, fill_b, ia]
            elif is_sub_hl:
                hl_sub[ly, lx] = [int(pr), int(pg), int(pb), int(round(ia * 0.72))]
                iris[ly, lx] = [
                    int(round(pr * 0.72 + fill_r * 0.28)),
                    int(round(pg * 0.72 + fill_g * 0.28)),
                    int(round(pb * 0.82 + fill_b * 0.18)),
                    ia,
                ]
            else:
                iris[ly, lx] = [int(pr), int(pg), int(pb), ia]

    # 7. Extract REAL HAND-DRAWN 4-Point Starry Eye Overlay directly from hd_starry - hd_master!!
    starry = np.zeros((sh, sw, 4), dtype=np.uint8)
    s_lum = 0.299 * sub_s[:, :, 0] + 0.587 * sub_s[:, :, 1] + 0.114 * sub_s[:, :, 2]
    bright_gain = s_lum - lum
    star_mask = (d_iris < 0.92) & (bright_gain > 16.0) & (s_lum > 155.0) & (~lash_u_core)
    star_a = smoothstep(14.0, 72.0, bright_gain) * star_mask.astype(np.float32)
    starry[:, :, :3] = np.clip(np.round(sub_s), 0, 255).astype(np.uint8)
    starry[:, :, 3] = np.clip(np.round(star_a * 255.0), 0, 255).astype(np.uint8)

    # 8. Build sleek REAL-BRUSH Closed Smiling Eye directly from her hand-drawn upper lashes!
    # Trim the two downward inner-iris lash tails (keep main sweeping arch + outer flicks!) and gently compact vertically
    lash_closed_arr = lash_u.copy()
    # Keep only the upper sweeping lash arch (trim hanging vertical inner curve below icy - iry*0.20 inside iris width)
    inner_hang = (yy > icy - iry * 0.32) & (xx > icx - irx * 1.05) & (xx < icx + irx * 1.05)
    lash_closed_arr[inner_hang, 3] = 0
    closed_im = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    lu_im = Image.fromarray(lash_closed_arr, mode="RGBA")
    cr_im = Image.fromarray(crease, mode="RGBA")
    closed_im.alpha_composite(lu_im, dest=(0, 16))
    closed_im.alpha_composite(cr_im, dest=(0, 14))
    eye_closed = np.array(closed_im)

    # Crop all eye parts cleanly to the same compact eye-centered frame (width=156, height=120 around icx, icy)
    fw, fh = 156, 120
    fx0 = max(0, min(sw - fw, int(round(icx - fw * 0.46))))  # slight room on outer right for wing flick
    fy0 = max(0, min(sh - fh, int(round(icy - fh * 0.54))))

    def crop_part(arr, pad=2):
        # Crop strictly to tight alpha bbox inside [fx0:fx0+fw, fy0:fy0+fh] and also return relative offset from (icx, icy)
        ys, xs = np.where(arr[:, :, 3] > 8)
        if len(ys) == 0:
            return Image.new("RGBA", (8, 8), (0, 0, 0, 0)), (0.0, 0.0, 8.0, 8.0)
        bx0 = max(0, int(xs.min()) - pad)
        by0 = max(0, int(ys.min()) - pad)
        bx1 = min(sw - 1, int(xs.max()) + pad)
        by1 = min(sh - 1, int(ys.max()) + pad)
        im = Image.fromarray(arr[by0:by1 + 1, bx0:bx1 + 1], mode="RGBA")
        # Return image + normalized offset (dx, dy, w, h) relative to iris center (icx, icy) in HD pixels
        return im, (bx0 - icx, by0 - icy, float(bx1 - bx0 + 1), float(by1 - by0 + 1))

    # For sclera, iris, highlights, starry: use the exact same tight eye bounding boxes
    parts_L = {
        "sclera": crop_part(sclera, pad=2),
        "iris": crop_part(iris, pad=2),
        "hl_main": crop_part(hl_main, pad=2),
        "hl_sub": crop_part(hl_sub, pad=2),
        "starry": crop_part(starry, pad=2),
        "lashes_u": crop_part(lash_u, pad=2),
        "lashes_l": crop_part(lash_l, pad=2),
        "crease": crop_part(crease, pad=2),
        "closed": crop_part(eye_closed, pad=2),
    }

    # Mirror cleanly for Right Eye (viewer's left), flipping horizontal offset -(dx + w)
    # Note: keep hl_main light direction consistent by NOT flipping hl_main horizontally (or flipping offset symmetrically around center)
    parts_R = {}
    for k, (im, (dx, dy, pw, ph)) in parts_L.items():
        if k == "hl_main":
            # Same light direction on both eyes! Keep image unflipped and place at same relative (dx, dy)
            parts_R[k] = (im.copy(), (dx, dy, pw, ph))
        else:
            parts_R[k] = (im.transpose(Image.Transpose.FLIP_LEFT_RIGHT), (-(dx + pw), dy, pw, ph))

    return {"L": parts_L, "R": parts_R, "hd_eye_dist": 216.0, "hd_icx": icx + x0, "hd_icy": icy + y0}


def extract_hd_brows_nose_mouth_blush(hd_master: np.ndarray, hd_starry: np.ndarray) -> dict:
    """Extract 100% real hand-drawn 4x HD brows, nose, closed smile, glossy O-mouth, and hatch blush."""
    skin = SKIN_RGB

    def extract_clean_box(img, x0, x1, y0, y1, lo, hi, min_px=25, dil=2, mask_fn=None):
        sub = img[y0:y1, x0:x1]
        unb = unblend_from_skin(sub, skin, lo, hi)
        if mask_fn is not None:
            m = mask_fn(sub, unb)
        else:
            m = unb[:, :, 3] > 28
        m = keep_large_components(m, min_pixels=min_px)
        m = dilate_mask(m, dil)
        unb[~m, 3] = 0
        ys, xs = np.where(unb[:, :, 3] > 6)
        if len(ys) == 0:
            return Image.new("RGBA", (8, 8), (0, 0, 0, 0)), (0.0, 0.0, 8.0, 8.0)
        bx0, bx1 = max(0, int(xs.min()) - 2), min(x1 - x0 - 1, int(xs.max()) + 2)
        by0, by1 = max(0, int(ys.min()) - 2), min(y1 - y0 - 1, int(ys.max()) + 2)
        im = Image.fromarray(unb[by0:by1 + 1, bx0:bx1 + 1], mode="RGBA")
        # Return global HD center and size
        gcx = x0 + (bx0 + bx1) * 0.5
        gcy = y0 + (by0 + by1) * 0.5
        return im, (gcx, gcy, float(bx1 - bx0 + 1), float(by1 - by0 + 1))

    # 1. Left Brow (100% unobstructed in hd_head_master strictly inside x=488..598, y=476..512!)
    # Use lo=26 so faint warm eyelid shadow under brow never leaks in!
    brow_L_im, brow_L_meta = extract_clean_box(hd_master, 488, 598, 476, 512, lo=28.0, hi=62.0, min_px=120, dil=1)
    brow_R_im = brow_L_im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    # 2. Nose dot (x=415..452, y=640..676)
    nose_im, nose_meta = extract_clean_box(hd_master, 415, 452, 640, 676, lo=12.0, hi=42.0, min_px=6, dil=2)

    # 3. Closed gentle smile (x=392..490, y=696..748) — includes delicate lip shadow & smile line!
    mouth_closed_im, mc_meta = extract_clean_box(hd_master, 392, 490, 696, 748, lo=12.0, hi=46.0, min_px=45, dil=3)

    # 4. Glossy adorable anime O-mouth directly from hd_head_pout_starry (x=398..484, y=690..764)!
    mouth_pout_im, mp_meta = extract_clean_box(hd_starry, 398, 484, 690, 764, lo=14.0, hi=44.0, min_px=180, dil=2)

    # 5. Hand-drawn anime cheek blush WITH diagonal hatch marks (left cheek x=512..608, y=624..688!)
    sub_b = hd_master[624:688, 512:608].astype(np.float32)
    # Pinkness delta relative to skin [255, 237.5, 230]
    pink_delta = (237.5 - sub_b[:, :, 1]) + (230.0 - sub_b[:, :, 2]) * 0.8
    # Soft radial fade so blush blends invisibly into face_base!
    bh, bw = sub_b.shape[:2]
    byy, bxx = np.mgrid[0:bh, 0:bw].astype(np.float32)
    bd = np.hypot((bxx - bw * 0.48) / (bw * 0.46), (byy - bh * 0.48) / (bh * 0.44))
    bfade = np.clip(1.0 - bd, 0.0, 1.0) ** 1.15
    ba = smoothstep(4.0, 34.0, pink_delta) * bfade
    # Also exclude any dark hair line entering far right corner
    blum = 0.299 * sub_b[:, :, 0] + 0.587 * sub_b[:, :, 1] + 0.114 * sub_b[:, :, 2]
    ba = np.where(blum < 165.0, 0.0, ba)
    blush_arr = np.zeros((bh, bw, 4), dtype=np.uint8)
    blush_arr[:, :, :3] = np.clip(np.round(sub_b), 0, 255).astype(np.uint8)
    blush_arr[:, :, 3] = np.clip(np.round(ba * 245.0), 0, 255).astype(np.uint8)
    blush_L_im = Image.fromarray(blush_arr, mode="RGBA")
    blush_R_im = blush_L_im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

    return {
        "brow_L": (brow_L_im, brow_L_meta),
        "brow_R": (brow_R_im, brow_L_meta),
        "nose": (nose_im, nose_meta),
        "mouth_closed": (mouth_closed_im, mc_meta),
        "mouth_pout": (mouth_pout_im, mp_meta),
        "blush_L": (blush_L_im, (560.0, 656.0, float(bw), float(bh))),
        "blush_R": (blush_R_im, (320.0, 656.0, float(bw), float(bh))),
    }


def main():
    hd_master = np.array(Image.open(SRC_DIR / "hd_head_master.png").convert("RGB"))
    hd_starry = np.array(Image.open(SRC_DIR / "hd_head_pout_starry.png").convert("RGB"))

    eye_pack = extract_hd_eye_pack(hd_master, hd_starry)
    face_pack = extract_hd_brows_nose_mouth_blush(hd_master, hd_starry)

    # Save visual audit contact sheet of ALL extracted 4x Native HD hand-drawn facial parts!
    items = [
        ("eye_L_sclera", eye_pack["L"]["sclera"][0]),
        ("eye_L_iris", eye_pack["L"]["iris"][0]),
        ("eye_L_hl_main", eye_pack["L"]["hl_main"][0]),
        ("eye_L_hl_sub", eye_pack["L"]["hl_sub"][0]),
        ("eye_L_starry", eye_pack["L"]["starry"][0]),
        ("eye_L_lash_u", eye_pack["L"]["lashes_u"][0]),
        ("eye_L_lash_l", eye_pack["L"]["lashes_l"][0]),
        ("eye_L_crease", eye_pack["L"]["crease"][0]),
        ("eye_L_closed", eye_pack["L"]["closed"][0]),
        ("brow_L", face_pack["brow_L"][0]),
        ("mouth_closed", face_pack["mouth_closed"][0]),
        ("mouth_pout", face_pack["mouth_pout"][0]),
        ("nose", face_pack["nose"][0]),
        ("blush_L", face_pack["blush_L"][0]),
    ]
    cell = 136
    cols = 7
    rows = math.ceil(len(items) / cols)
    sheet = Image.new("RGB", (cols * cell, rows * cell), (225, 228, 240))
    draw = ImageDraw.Draw(sheet)
    for idx, (label, im) in enumerate(items):
        ri, ci = divmod(idx, cols)
        ox, oy = ci * cell, ri * cell
        draw.rectangle([ox + 1, oy + 1, ox + cell - 2, oy + cell - 2], outline=(160, 166, 188))
        s = min((cell - 12) / max(1, im.width), (cell - 24) / max(1, im.height))
        im2 = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.Resampling.LANCZOS)
        sheet.paste(im2, (ox + (cell - im2.width) // 2, oy + 20 + (cell - 24 - im2.height) // 2), im2)
        draw.text((ox + 5, oy + 3), f"{label} ({im.width}x{im.height})", fill=(20, 25, 45))
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    sheet.save(SCRATCH_DIR / "hd_parts_audit.png")
    print("Saved hd_parts_audit.png!")


if __name__ == "__main__":
    main()
