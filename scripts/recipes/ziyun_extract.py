#!/usr/bin/env python3
"""
Commercial NB3 Live2D Rig Extractor v5 (Multi-Scale 4x Native HD Head + Zero-Split Body)
for Qwen-chan (千问酱 / ziyun).

Breakthrough optimization over the baseline single-sheet NB3 workflow:
  1. Zero-Split Continuous Body (body_inner = unbroken sheet4_inner_dress; arm_R/L = clean NB3 sheet5_cloak_arms).
  2. True 4x Native HD Hand-Drawn Facial Kit extracted directly from `hd_head_master.png` + `hd_head_pout_starry.png`
     (~4x native pixel density = 16x pixel area, uploaded with WebGL2 trilinear mipmapping!).
  3. Exact artist-matched 4x supersampled open-mouth kit (`mouth_cavity`, `mouth_teeth`, `mouth_tongue`, `mouth_lip_open`).
  4. Zero cyan/green hair fringe on lavender back/front hair.
  5. Beret locked to crown hair parallax (`hair_bangs_beret`).
"""
import json
import math
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from ziyun_facial_hq import make_open_mouth_kit_hq
from ziyun_hd_extract import extract_hd_brows_nose_mouth_blush, extract_hd_eye_pack

REPO_ROOT = Path(r"c:\Users\24109\OneDrive\gemini project\langcore-live2d-studio-main")
SRC_DIR = REPO_ROOT / "assets-src" / "ziyun"
OUT_DIR = REPO_ROOT / "public" / "characters" / "ziyun"
PARTS_DIR = OUT_DIR / "parts"
SCRATCH_DIR = Path(r"C:\Users\24109\.gemini\antigravity\brain\56a2fb63-062c-4f67-8cfe-86a0bec75ee9\scratch")

W, H = 864, 1152
ASSET_VER = "v5"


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


def keep_large_components(mask: np.ndarray, min_pixels: int = 25) -> np.ndarray:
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


def chroma_key_green(rgb: np.ndarray, strong_despill: bool = False, hair_mode: bool = False) -> np.ndarray:
    r = rgb[:, :, 0].astype(np.float32)
    g = rgb[:, :, 1].astype(np.float32)
    b = rgb[:, :, 2].astype(np.float32)
    max_rb = np.maximum(r, b)
    greenness = g - max_rb

    bg = (greenness >= 48.0) & (g >= 118.0)
    a = np.full((H, W), 255.0, dtype=np.float32)
    a[bg] = 0.0

    semi = (~bg) & (greenness > 8.0) & (g > 55.0)
    k = smoothstep(8.0, 48.0, greenness[semi])
    a_semi = np.round(255.0 * (1.0 - k))
    drop = a_semi <= 10.0
    a_semi[drop] = 0.0
    a[semi] = a_semi

    g_semi = g[semi]
    m_semi = max_rb[semi]
    limit_g = np.minimum(g_semi, m_semi * 0.94)
    g_semi = g_semi * (1.0 - k * 0.96) + limit_g * (k * 0.96)
    low_a = (a_semi > 10.0) & (a_semi < 238.0)
    if np.any(low_a):
        af = a_semi[low_a] / 255.0
        g_semi[low_a] = np.clip((g_semi[low_a] - 255.0 * (1.0 - af) * 0.68) / np.maximum(0.28, af), 0.0, m_semi[low_a])
    g[semi] = g_semi

    key_mask = (a == 0.0)
    touches_bg = dilate_mask(key_mask, 3) & (~key_mask)
    despill_mask = touches_bg & (g > max_rb)
    g[despill_mask] = max_rb[despill_mask] * 0.94

    if strong_despill:
        any_green = (a > 0) & (g > max_rb)
        g[any_green] = max_rb[any_green] * 0.95

    if hair_mode:
        edge_ring = dilate_mask(key_mask, 4) & (~key_mask)
        cyan_fringe = edge_ring & (g > r + 4.0)
        g[cyan_fringe] = np.minimum(g[cyan_fringe], r[cyan_fringe] * 0.92 + b[cyan_fringe] * 0.08)
        a[edge_ring & (a < 42.0)] = 0.0

    out = np.zeros((H, W, 4), dtype=np.uint8)
    out[:, :, 0] = np.clip(np.round(r), 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(np.round(g), 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(np.round(b), 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(np.round(a), 0, 255).astype(np.uint8)
    return out


def alpha_over(dst: np.ndarray, src: np.ndarray, opacity: float = 1.0) -> np.ndarray:
    sa = (src[:, :, 3:4].astype(np.float32) / 255.0) * opacity
    da = dst[:, :, 3:4].astype(np.float32) / 255.0
    oa = sa + da * (1.0 - sa)
    out = np.zeros_like(dst, dtype=np.float32)
    safe_oa = np.maximum(oa, 1e-5)
    out[:, :, :3] = (src[:, :, :3].astype(np.float32) * sa + dst[:, :, :3].astype(np.float32) * da * (1.0 - sa)) / safe_oa
    out[:, :, 3:4] = oa * 255.0
    out[oa[:, :, 0] <= 1e-4] = 0.0
    return np.clip(np.round(out), 0, 255).astype(np.uint8)


def load_keyed(name: str, strong_despill: bool = False, hair_mode: bool = False) -> np.ndarray:
    rgb = np.array(Image.open(SRC_DIR / name).convert("RGB"))
    assert rgb.shape == (H, W, 3), f"Expected {(H, W, 3)}, got {rgb.shape} for {name}"
    return chroma_key_green(rgb, strong_despill=strong_despill, hair_mode=hair_mode)


def build_neck_shadow(body_inner: np.ndarray, ncx: float = 439.0, ncy: float = 207.0,
                      nrx: float = 22.0, nry: float = 15.0) -> np.ndarray:
    out = np.zeros((H, W, 4), dtype=np.uint8)
    for y in range(int(ncy - nry - 2), int(ncy + nry + 3)):
        for x in range(int(ncx - nrx - 2), int(ncx + nrx + 3)):
            if not (0 <= x < W and 0 <= y < H):
                continue
            if body_inner[y, x, 3] < 100 or body_inner[y, x, 0] < 150:
                continue
            d = math.hypot((x - ncx) / nrx, (y - ncy) / nry)
            if d < 1.0:
                falloff = (1.0 - d) ** 1.45
                out[y, x] = [138, 102, 134, int(round(falloff * 145.0))]
    return out


def save_canvas_part(png: np.ndarray, out_path: Path, pad: int = 4, upscale2x: bool = False) -> dict:
    ys, xs = np.where(png[:, :, 3] > 6)
    if len(ys) == 0:
        x0, y0, cw, ch = W // 2 - 2, H // 4 - 2, 4, 4
    else:
        x0 = max(0, int(xs.min()) - pad)
        y0 = max(0, int(ys.min()) - pad)
        x1 = min(W - 1, int(xs.max()) + pad)
        y1 = min(H - 1, int(ys.max()) + pad)
        cw = max(2, x1 - x0 + 1)
        ch = max(2, y1 - y0 + 1)
    cropped = png[y0:y0 + ch, x0:x0 + cw]
    im = Image.fromarray(cropped, mode="RGBA")
    if upscale2x:
        im2 = im.resize((cw * 2, ch * 2), Image.Resampling.LANCZOS)
        rgb2 = im2.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.1, percent=95, threshold=3))
        im = Image.merge("RGBA", (*rgb2.split(), im2.split()[3]))
    im.save(out_path)
    return {"x": x0, "y": y0, "w": cw, "h": ch}


def composite_hq_on_sanity(sanity: np.ndarray, im_hq: Image.Image, bounds: dict, opacity: float = 1.0) -> np.ndarray:
    x, y, bw, bh = bounds["x"], bounds["y"], bounds["w"], bounds["h"]
    res = np.array(im_hq.resize((bw, bh), Image.Resampling.LANCZOS), dtype=np.uint8)
    layer = np.zeros((H, W, 4), dtype=np.uint8)
    x1, y1 = min(W, x + bw), min(H, y + bh)
    layer[y:y1, x:x1] = res[:y1 - y, :x1 - x]
    return alpha_over(sanity, layer, opacity)


def main():
    print("Loading full-body NB3 sheets + 4x Native HD Head Master & Starry/O-Mouth sheets...")
    master = load_keyed("master_front.png", strong_despill=False)
    sheet1 = load_keyed("sheet1_clean_face_body.png", strong_despill=False)
    sheet2 = load_keyed("sheet2_back_hair.png", strong_despill=True, hair_mode=True)
    sheet3 = load_keyed("sheet3_front_hair_hat.png", strong_despill=True, hair_mode=True)
    sheet4 = load_keyed("sheet4_inner_dress.png", strong_despill=True)
    sheet5 = load_keyed("sheet5_cloak_arms.png", strong_despill=False)
    hd_master = np.array(Image.open(SRC_DIR / "hd_head_master.png").convert("RGB"))
    hd_starry = np.array(Image.open(SRC_DIR / "hd_head_pout_starry.png").convert("RGB"))

    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    for f in PARTS_DIR.glob("*.png"):
        f.unlink()

    yy, xx = np.mgrid[0:H, 0:W]

    # =========================================================================
    # 1. ZERO-SPLIT CONTINUOUS BODY + RAZOR-CLEAN CLOAK ARMS
    # =========================================================================
    body_inner = sheet4.copy()
    neck_shadow = build_neck_shadow(body_inner, ncx=439.0, ncy=207.0, nrx=22.0, nry=15.0)

    s5_fg = sheet5[:, :, 3] > 14
    arm_R_mask = keep_large_components(s5_fg & (xx < 430), min_pixels=120)
    arm_L_mask = keep_large_components(s5_fg & (xx >= 430), min_pixels=120)
    arm_R = np.zeros((H, W, 4), dtype=np.uint8)
    arm_R[arm_R_mask] = sheet5[arm_R_mask]
    arm_L = np.zeros((H, W, 4), dtype=np.uint8)
    arm_L[arm_L_mask] = sheet5[arm_L_mask]

    # =========================================================================
    # 2. CLEAN EARLESS FACE BASE, EARS + EARRINGS
    # =========================================================================
    face_base = np.zeros((H, W, 4), dtype=np.uint8)
    ear_L = np.zeros((H, W, 4), dtype=np.uint8)
    ear_R = np.zeros((H, W, 4), dtype=np.uint8)

    head_roi = (yy >= 62) & (yy <= 207) & (xx >= 376) & (xx <= 504) & (sheet1[:, :, 3] > 10)
    jaw_limit_y = np.maximum(205.5 - 0.0175 * ((xx - 439.5) ** 2), 175.0)
    ear_cut_x = 491.0 - (yy - 136.0) * (11.0 / 38.0)
    is_left_ear_bump = (yy >= 138) & (yy <= 174) & (xx > ear_cut_x) & head_roi

    face_mask = head_roi & (yy <= jaw_limit_y + 1.0) & (~is_left_ear_bump) & (yy <= 206)
    face_base[face_mask] = sheet1[face_mask]
    fb_m = face_base[:, :, 3] > 0
    fb_max = np.maximum(face_base[:, :, 0], face_base[:, :, 2])
    face_base[fb_m & (face_base[:, :, 1] > fb_max), 1] = fb_max[fb_m & (face_base[:, :, 1] > fb_max)]

    # Subtle natural warm cheek blush baked softly into face_base
    for (bcx, bcy, brx, bry) in [(408.0, 169.0, 15.0, 9.5), (468.0, 167.0, 15.0, 9.5)]:
        d_b = np.hypot((xx - bcx) / brx, (yy - bcy) / bry)
        w_b = (np.clip(1.0 - d_b, 0.0, 1.0) ** 1.6) * 0.22
        m2 = (face_base[:, :, 3] > 180) & (w_b > 0.002)
        face_base[m2, 0] = np.clip(np.round(face_base[m2, 0] * (1 - w_b[m2]) + 255.0 * w_b[m2]), 0, 255).astype(np.uint8)
        face_base[m2, 1] = np.clip(np.round(face_base[m2, 1] * (1 - w_b[m2]) + 178.0 * w_b[m2]), 0, 255).astype(np.uint8)
        face_base[m2, 2] = np.clip(np.round(face_base[m2, 2] * (1 - w_b[m2]) + 186.0 * w_b[m2]), 0, 255).astype(np.uint8)

    s3_fg = sheet3[:, :, 3] > 15
    s3_r, s3_g, s3_b = sheet3[:, :, 0].astype(np.float32), sheet3[:, :, 1].astype(np.float32), sheet3[:, :, 2].astype(np.float32)
    s3_purple = s3_b - s3_r
    earring_L_mask = keep_large_components(s3_fg & (xx >= 482) & (xx <= 502) & (yy >= 166) & (yy <= 218) & (s3_purple < 24.0), 18)
    earring_R_mask = keep_large_components(s3_fg & (xx >= 387) & (xx <= 406) & (yy >= 172) & (yy <= 226) & (s3_purple < 24.0), 18)

    ear_L_skin = dilate_mask(is_left_ear_bump, 2) & head_roi & (yy >= 140) & (sheet3[:, :, 3] < 40)
    ear_L[ear_L_skin] = master[ear_L_skin]
    ear_L_er = np.zeros((H, W, 4), dtype=np.uint8)
    ear_L_er[earring_L_mask] = sheet3[earring_L_mask]
    ear_L = alpha_over(ear_L, ear_L_er)
    ear_R[earring_R_mask] = sheet3[earring_R_mask]

    # =========================================================================
    # 3. FRONT HAIR, SIDE LOCKS + CHEST BRAID, BERET HAT
    # =========================================================================
    s3_no_er = s3_fg & (~dilate_mask(earring_L_mask | earring_R_mask, 1))
    beret_line_y = 148.0 - (xx - 368.0) * (103.0 / 88.0)
    s3_lum = 0.299 * s3_r + 0.587 * s3_g + 0.114 * s3_b
    s3_sat = np.maximum(s3_r, np.maximum(s3_g, s3_b)) - np.minimum(s3_r, np.minimum(s3_g, s3_b))
    is_beret_core = s3_no_er & (
        (yy < beret_line_y - 5.0) |
        ((xx < 368) & (yy < 208)) |
        ((yy < beret_line_y + 10.0) & (yy >= beret_line_y - 5.0) & ((s3_lum > 208) | (s3_lum < 95) | (s3_sat < 30)))
    )
    beret_mask = keep_large_components(is_beret_core, min_pixels=120)
    s3_hair_only = s3_no_er & (~beret_mask)

    headdress_beret = np.zeros((H, W, 4), dtype=np.uint8)
    headdress_beret[beret_mask] = sheet3[beret_mask]

    hair_bangs = np.zeros((H, W, 4), dtype=np.uint8)
    hair_side_R = np.zeros((H, W, 4), dtype=np.uint8)
    hair_side_L = np.zeros((H, W, 4), dtype=np.uint8)

    sideR_w = smoothstep(134.0, 152.0, yy.astype(np.float32)) * (1.0 - smoothstep(400.0, 412.0, xx.astype(np.float32)))
    sideL_upper = smoothstep(126.0, 146.0, yy.astype(np.float32)) * smoothstep(452.0, 468.0, xx.astype(np.float32))
    sideL_braid = smoothstep(154.0, 168.0, yy.astype(np.float32)) * smoothstep(430.0, 444.0, xx.astype(np.float32))
    sideL_w = np.maximum(sideL_upper, sideL_braid)
    bangs_w = np.clip(1.0 - np.maximum(sideR_w * 0.85, sideL_w * 0.85), 0.0, 1.0)
    bangs_w *= (1.0 - smoothstep(154.0, 172.0, yy.astype(np.float32)))

    for out_arr, w_map in [(hair_bangs, bangs_w), (hair_side_R, sideR_w), (hair_side_L, sideL_w)]:
        m = s3_hair_only & (w_map > 0.02)
        if out_arr is hair_side_R:
            m = keep_large_components(m, min_pixels=80)
        out_arr[:, :, :3] = np.where(m[:, :, None], sheet3[:, :, :3], 0)
        out_arr[:, :, 3] = np.where(m, np.clip(np.round(sheet3[:, :, 3].astype(np.float32) * w_map), 0, 255), 0).astype(np.uint8)

    # =========================================================================
    # 4. TRUE 4x NATIVE HD HAND-DRAWN FACIAL KIT (mapped onto exact full-body landmarks!)
    # =========================================================================
    eR_cx, eR_cy = 411.5, 153.0
    eL_cx, eL_cy = 466.5, 151.0
    m_cx, m_cy = 439.0, 184.5

    eye_pack = extract_hd_eye_pack(hd_master, hd_starry)
    face_pack = extract_hd_brows_nose_mouth_blush(hd_master, hd_starry)

    # Exact scale factor from 4x HD portrait (inter-ocular 216px) -> full-body canvas (inter-ocular 55px)
    S_EYE = 55.0 / 216.0  # ~0.2546 -> every eye part PNG has ~4x native linear resolution!

    hq_parts = {}

    def map_eye_part(im, rel_hd, ecx, ecy, scale=S_EYE, dy_extra=0.0):
        dx_hd, dy_hd, w_hd, h_hd = rel_hd
        x = int(round(ecx + dx_hd * scale))
        y = int(round(ecy + dy_hd * scale + dy_extra))
        w = max(2, int(round(w_hd * scale)))
        h = max(2, int(round(h_hd * scale)))
        return im, {"x": x, "y": y, "w": w, "h": h}

    # Register ALL 18 true 4x Native HD hand-drawn eye layers (R & L)
    for side, (ecx, ecy) in [("R", (eR_cx, eR_cy)), ("L", (eL_cx, eL_cy))]:
        ep = eye_pack[side]
        hq_parts[f"eye_{side}_sclera"] = map_eye_part(*ep["sclera"], ecx, ecy)
        hq_parts[f"eye_{side}_iris"] = map_eye_part(*ep["iris"], ecx, ecy)
        hq_parts[f"eye_{side}_highlight_sub"] = map_eye_part(*ep["hl_sub"], ecx, ecy)
        hq_parts[f"eye_{side}_highlight_main"] = map_eye_part(*ep["hl_main"], ecx, ecy)
        hq_parts[f"eye_{side}_starry"] = map_eye_part(*ep["starry"], ecx, ecy)
        hq_parts[f"eye_{side}_lashes_lower"] = map_eye_part(*ep["lashes_l"], ecx, ecy)
        hq_parts[f"eye_{side}_lashes_upper"] = map_eye_part(*ep["lashes_u"], ecx, ecy)
        hq_parts[f"eye_{side}_crease"] = map_eye_part(*ep["crease"], ecx, ecy)
        hq_parts[f"eye_{side}_closed"] = map_eye_part(*ep["closed"], ecx, ecy, dy_extra=1.0)

    def _box(cx, cy, w, h):
        return {"x": int(round(cx - w * 0.5)), "y": int(round(cy - h * 0.5)), "w": max(2, int(round(w))), "h": max(2, int(round(h)))}

    # Brows R & L (real 4x HD hand-drawn brows!)
    bL_im, (_, _, bL_w, bL_h) = face_pack["brow_L"]
    bR_im, _ = face_pack["brow_R"]
    hq_parts["brow_L"] = (bL_im, _box(eL_cx + 1.0, eL_cy - 22.5, bL_w * S_EYE, bL_h * S_EYE))
    hq_parts["brow_R"] = (bR_im, _box(eR_cx - 1.0, eR_cy - 21.5, bL_w * S_EYE, bL_h * S_EYE))

    # Blush R & L (real 4x HD hand-drawn anime hatch blush!)
    blL_im, (_, _, bl_w, bl_h) = face_pack["blush_L"]
    blR_im, _ = face_pack["blush_R"]
    hq_parts["blush_L"] = (blL_im, _box(469.0, 166.5, bl_w * S_EYE, bl_h * S_EYE))
    hq_parts["blush_R"] = (blR_im, _box(408.0, 168.5, bl_w * S_EYE, bl_h * S_EYE))

    # Nose (real 4x HD hand-drawn nose dot + highlight!)
    nose_im, (_, _, n_w, n_h) = face_pack["nose"]
    hq_parts["nose"] = (nose_im, _box(439.0, 168.0, n_w * S_EYE * 1.05, n_h * S_EYE * 1.05))

    # Closed gentle smile (real 4x HD hand-drawn smile from hd_head_master!)
    mc_im, (_, _, mc_w, mc_h) = face_pack["mouth_closed"]
    hq_parts["mouth_closed"] = (mc_im, _box(m_cx, m_cy, mc_w * S_EYE * 0.96, mc_h * S_EYE * 0.96))

    # Glossy adorable anime O-mouth (real 4x HD hand-drawn O-mouth from hd_head_pout_starry!)
    mp_im, (_, _, mp_w, mp_h) = face_pack["mouth_pout"]
    hq_parts["mouth_pout"] = (mp_im, _box(m_cx, m_cy + 1.0, mp_w * S_EYE * 0.92, mp_h * S_EYE * 0.92))

    # Open cheerful AIUEO mouth kit (color-matched 4x supersampled studio kit!)
    om_w, om_h = 21.0, 14.5
    om_kit = make_open_mouth_kit_hq(om_w, om_h)
    om_box = _box(m_cx, m_cy + 1.0, om_w, om_h)
    hq_parts["mouth_cavity"] = (om_kit["cavity"], om_box)
    hq_parts["mouth_tongue"] = (om_kit["tongue"], om_box)
    hq_parts["mouth_teeth"] = (om_kit["teeth"], om_box)
    hq_parts["mouth_lip_open"] = (om_kit["lip_open"], om_box)

    # =========================================================================
    # 5. REGISTER ALL 41 CLEAN ZERO-SPLIT PARTS (schema:2)
    # =========================================================================
    parts_spec = [
        ("back_hair", "Back Hair (Wavy Lavender)", "波浪紫发后发", "hair", "canvas", sheet2, [439, 110], 16, 14, None, 1.0, True, True),
        ("body_inner", "Continuous Mandarin Gown & Skirt", "新中式完整长裙与绣鞋", "body", "canvas", body_inner, [439, 224], 16, 36, None, 1.0, True, True),
        ("neck_shadow", "Dynamic Chin Shadow", "动态下颌颈影", "body", "canvas", neck_shadow, [439, 206], 6, 4, "body_inner", 1.0, True, False),
        ("arm_R", "Right Cloak Sleeve & Folding Fan", "右披风袖与紫花折扇", "body", "canvas", arm_R, [345, 290], 12, 16, None, 1.0, True, True),
        ("arm_L", "Left Cloak Sleeve & Clasp Handbag", "左披风袖与绣花手包", "body", "canvas", arm_L, [522, 315], 12, 16, None, 1.0, True, True),
        ("ear_R", "Right Earring", "右耳饰", "head", "canvas", ear_R, [395, 165], 4, 4, None, 1.0, True, True),
        ("ear_L", "Left Ear & Earring", "左耳与耳饰", "head", "canvas", ear_L, [488, 156], 4, 4, None, 1.0, True, True),
        ("face_base", "Clean Earless Face", "无耳纯底脸", "head", "canvas", face_base, [439, 198], 14, 14, None, 1.0, True, True),
        ("blush_R", "Right Cheek Blush (HD)", "右颊手绘红晕", "face", "hq", "blush_R", [408, 168], 4, 4, None, 0.90, True, False),
        ("blush_L", "Left Cheek Blush (HD)", "左颊手绘红晕", "face", "hq", "blush_L", [468, 166], 4, 4, None, 0.90, True, False),
        ("nose", "Nose Tip (HD)", "鼻尖高光", "face", "hq", "nose", [439, 168], 2, 2, None, 1.0, True, False),
        ("eye_R_sclera", "Right Eye Sclera (HD)", "右眼白（遮罩）", "face", "hq", "eye_R_sclera", [eR_cx, eR_cy], 8, 4, None, 1.0, True, False),
        ("eye_L_sclera", "Left Eye Sclera (HD)", "左眼白（遮罩）", "face", "hq", "eye_L_sclera", [eL_cx, eL_cy], 8, 4, None, 1.0, True, False),
        ("eye_R_iris", "Right Iris (4x HD)", "右紫罗兰虹膜", "face", "hq", "eye_R_iris", [eR_cx, eR_cy], 6, 6, "eye_R_sclera", 1.0, True, False),
        ("eye_L_iris", "Left Iris (4x HD)", "左紫罗兰虹膜", "face", "hq", "eye_L_iris", [eL_cx, eL_cy], 6, 6, "eye_L_sclera", 1.0, True, False),
        ("eye_R_highlight_sub", "Right Eye Sub-Highlight (HD)", "右眼下反光", "face", "hq", "eye_R_highlight_sub", [eR_cx, eR_cy], 4, 4, "eye_R_sclera", 1.0, True, False),
        ("eye_L_highlight_sub", "Left Eye Sub-Highlight (HD)", "左眼下反光", "face", "hq", "eye_L_highlight_sub", [eL_cx, eL_cy], 4, 4, "eye_L_sclera", 1.0, True, False),
        ("eye_R_highlight_main", "Right Eye Main Highlight (HD)", "右眼主高光", "face", "hq", "eye_R_highlight_main", [eR_cx, eR_cy], 4, 4, "eye_R_sclera", 1.0, True, False),
        ("eye_L_highlight_main", "Left Eye Main Highlight (HD)", "左眼主高光", "face", "hq", "eye_L_highlight_main", [eL_cx, eL_cy], 4, 4, "eye_L_sclera", 1.0, True, False),
        ("eye_R_starry", "Right Starry Overlay (4x HD)", "右四芒星星星眼", "face", "hq", "eye_R_starry", [eR_cx, eR_cy], 4, 4, "eye_R_sclera", 0.0, True, False),
        ("eye_L_starry", "Left Starry Overlay (4x HD)", "左四芒星星星眼", "face", "hq", "eye_L_starry", [eL_cx, eL_cy], 4, 4, "eye_L_sclera", 0.0, True, False),
        ("eye_R_lashes_lower", "Right Lower Lashes (HD)", "右下睫毛", "face", "hq", "eye_R_lashes_lower", [eR_cx, eR_cy + 8], 6, 2, None, 1.0, True, False),
        ("eye_L_lashes_lower", "Left Lower Lashes (HD)", "左下睫毛", "face", "hq", "eye_L_lashes_lower", [eL_cx, eL_cy + 8], 6, 2, None, 1.0, True, False),
        ("eye_R_lashes_upper", "Right Upper Lashes (4x HD)", "右上睫毛", "face", "hq", "eye_R_lashes_upper", [eR_cx, eR_cy - 5], 8, 4, None, 1.0, True, False),
        ("eye_L_lashes_upper", "Left Upper Lashes (4x HD)", "左上睫毛", "face", "hq", "eye_L_lashes_upper", [eL_cx, eL_cy - 5], 8, 4, None, 1.0, True, False),
        ("eye_R_crease", "Right Eyelid Crease (HD)", "右双眼皮褶", "face", "hq", "eye_R_crease", [eR_cx, eR_cy - 11], 6, 2, None, 1.0, True, False),
        ("eye_L_crease", "Left Eyelid Crease (HD)", "左双眼皮褶", "face", "hq", "eye_L_crease", [eL_cx, eL_cy - 11], 6, 2, None, 1.0, True, False),
        ("eye_R_closed", "Right Closed Smile Eye (HD)", "右笑眼闭眼线", "face", "hq", "eye_R_closed", [eR_cx, eR_cy], 8, 4, None, 0.0, True, False),
        ("eye_L_closed", "Left Closed Smile Eye (HD)", "左笑眼闭眼线", "face", "hq", "eye_L_closed", [eL_cx, eL_cy], 8, 4, None, 0.0, True, False),
        ("mouth_cavity", "Mouth Cavity (Mask)", "口腔内壁（遮罩）", "face", "hq", "mouth_cavity", [m_cx, m_cy + 1], 8, 6, None, 1.0, True, False),
        ("mouth_tongue", "Mouth Tongue", "舌头", "face", "hq", "mouth_tongue", [m_cx, m_cy + 3], 6, 4, "mouth_cavity", 1.0, True, False),
        ("mouth_teeth", "Upper Teeth", "上排牙齿", "face", "hq", "mouth_teeth", [m_cx, m_cy - 3], 6, 2, "mouth_cavity", 1.0, True, False),
        ("mouth_lip_open", "Open Mouth Lip Line", "张口唇线", "face", "hq", "mouth_lip_open", [m_cx, m_cy + 1], 8, 6, None, 1.0, True, False),
        ("mouth_pout", "Pout O/U Mouth (4x HD)", "嘟嘴 O/U 口型", "face", "hq", "mouth_pout", [m_cx, m_cy + 1], 8, 4, None, 1.0, True, False),
        ("mouth_closed", "Closed Gentle Smile (4x HD)", "闭合微笑唇线", "face", "hq", "mouth_closed", [m_cx, m_cy], 8, 4, None, 1.0, True, False),
        ("brow_R", "Right Eyebrow (4x HD)", "右眉（支持透眉）", "face", "hq", "brow_R", [eR_cx, eR_cy - 22], 8, 2, None, 1.0, True, False),
        ("brow_L", "Left Eyebrow (4x HD)", "左眉（支持透眉）", "face", "hq", "brow_L", [eL_cx, eL_cy - 23], 8, 2, None, 1.0, True, False),
        ("hair_side_R", "Right Side Hair Lock", "右鬓角侧发", "hair", "canvas", hair_side_R, [382, 145], 10, 14, None, 1.0, True, True),
        ("hair_side_L", "Left Side Hair & Chest Braid", "左鬓角与胸前麻花辫", "hair", "canvas", hair_side_L, [494, 142], 10, 16, None, 1.0, True, True),
        ("hair_bangs", "Front Bangs & Crown", "前发刘海与头顶", "hair", "canvas", hair_bangs, [439, 82], 14, 12, None, 1.0, True, True),
        ("hair_bangs_beret", "Embroidered Beret & Tassel", "紫罗兰贝雷帽与流苏", "accessory", "canvas", headdress_beret, [388, 86], 8, 8, None, 1.0, True, True),
    ]

    manifest_parts = []
    sanity = np.full((H, W, 4), [240, 244, 255, 255], dtype=np.uint8)
    hidden_in_neutral = {
        "eye_R_closed", "eye_L_closed", "eye_R_starry", "eye_L_starry",
        "mouth_cavity", "mouth_tongue", "mouth_teeth", "mouth_lip_open", "mouth_pout",
    }

    for z, (pid, name, name_zh, group, kind, data, pivot, cols, rows, clip_by, opacity, visible, up2x) in enumerate(parts_spec):
        out_png = PARTS_DIR / f"{pid}.png"
        if kind == "canvas":
            bounds = save_canvas_part(data, out_png, pad=4, upscale2x=up2x)
            if pid not in hidden_in_neutral and opacity > 0:
                sanity = alpha_over(sanity, data, opacity)
        else:
            im_hq, bounds = hq_parts[data]
            im_hq.save(out_png)
            if pid not in hidden_in_neutral and opacity > 0:
                sanity = composite_hq_on_sanity(sanity, im_hq, bounds, opacity if pid not in ("blush_R", "blush_L") else 0.45)

        meta = {
            "id": pid,
            "name": name,
            "nameZh": name_zh,
            "group": group,
            "zIndex": z,
            "pivot": [round(float(pivot[0]), 2), round(float(pivot[1]), 2)],
            "meshCols": cols,
            "meshRows": rows,
            "src": f"./characters/ziyun/parts/{pid}.png?{ASSET_VER}",
            "bounds": bounds,
            "visible": visible,
            "opacity": opacity,
        }
        if clip_by:
            meta["clipBy"] = clip_by
        manifest_parts.append(meta)

    # 4x HD Portrait Avatar straight from hd_head_master!!
    hd_av_keyed = chroma_key_green(hd_master, strong_despill=True, hair_mode=True)
    av_bg = np.full((H, W, 4), [244, 240, 255, 255], dtype=np.uint8)
    av_comp = alpha_over(av_bg, hd_av_keyed)
    Image.fromarray(av_comp[40:880, 12:852, :3]).resize((256, 256), Image.Resampling.LANCZOS).save(OUT_DIR / "avatar.png")

    rig = {
        "schema": 2,
        "modelName": "千问酱 Qwen-chan · 4x Native HD Live2D v5",
        "version": "5.0.0-nb3-hd",
        "canvasWidth": W,
        "canvasHeight": H,
        "headPivot": [439.0, 198.0],
        "neckPivot": [439.0, 224.0],
        "eyeLCenter": [round(eL_cx, 2), round(eL_cy, 2)],
        "eyeRCenter": [round(eR_cx, 2), round(eR_cy, 2)],
        "mouthCenter": [round(m_cx, 2), round(m_cy, 2)],
        "parts": manifest_parts,
    }
    with open(OUT_DIR / "rig.json", "w", encoding="utf-8") as f:
        json.dump(rig, f, ensure_ascii=False, indent=2)

    # Face sanity comparison (master vs v5 4x Native HD!)
    ref_bg = alpha_over(np.full((H, W, 4), [240, 244, 255, 255], dtype=np.uint8), master)
    face_comp = np.concatenate([ref_bg[15:370, 315:565, :3], sanity[15:370, 315:565, :3]], axis=1)
    Image.fromarray(face_comp).save(SCRATCH_DIR / "ziyun_v5_face_sanity.png")

    print(f"SUCCESS v5! Emitted {len(manifest_parts)} Multi-Scale 4x Native HD parts into {OUT_DIR}")


if __name__ == "__main__":
    main()
