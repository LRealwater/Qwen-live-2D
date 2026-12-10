#!/usr/bin/env python3
"""
Commercial True-2K / 4x-HD Live2D Rig Extractor v6 for Qwen-chan (千问酱 / ziyun).

Breakthrough Multi-Scale Pipeline:
  1. 1:1 Native 2K (`1728x2304` -> mapped onto `864x1152` logical rig bounds = 4x pixel area!)
     directly from the artist's 2K front sheet (`ref_2k_front.jpg`, 1752x2336) with zero resampling blur!
  2. Seamless Cloakless Dress Backing (`ref_2k_cloakless.jpg`) tucked cleanly underneath `arm_R` & `arm_L`
     + continuous white inner shoulder sleeves intact on `body_inner` -> ZERO missing shoulders, ZERO clothes splitting!
  3. True 4x Native HD Hand-Drawn Facial Kit (`hd_head_master.png` + `hd_head_pout_starry.png`) rotated
     +7.5 deg CCW and pixel-locked onto `ref_2k_front.jpg`'s exact eye/brow/nose/mouth coordinates!
  4. Refined delicate closed-eye lashes (peaceful Sleepy + cheerful Wink) and soft pastel open-mouth kit.
"""
import json
import math
import shutil
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy.ndimage import binary_dilation, binary_erosion, binary_fill_holes, distance_transform_edt, gaussian_filter, label
from scipy.optimize import minimize

SCRIPT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(SCRIPT_DIR))
from ziyun_facial_hq import make_eye_closed_hq, make_open_mouth_kit_hq
from ziyun_hd_extract import extract_hd_brows_nose_mouth_blush, extract_hd_eye_pack

REPO_ROOT = Path(r"c:\Users\24109\OneDrive\gemini project\langcore-live2d-studio-main")
SRC_DIR = REPO_ROOT / "assets-src" / "ziyun"
OUT_DIR = REPO_ROOT / "public" / "characters" / "ziyun"
PARTS_DIR = OUT_DIR / "parts"
SCRATCH_DIR = Path(r"C:\Users\24109\.gemini\antigravity\brain\56a2fb63-062c-4f67-8cfe-86a0bec75ee9\scratch")

# Logical Live2D rig space (matches Studio viewport & physics)
W, H = 864, 1152
# 1:1 Native 2K Master Canvas (exact 2x logical!)
W2, H2 = W * 2, H * 2  # 1728 x 2304
X_OFF, Y_OFF = 36, 110
ASSET_VER = "v37"


def poly_mask(pts: list[tuple[float, float]], w: int = W2, h: int = H2) -> np.ndarray:
    im = Image.new("L", (w, h), 0)
    ImageDraw.Draw(im).polygon(pts, fill=255)
    return np.array(im) > 127


def keep_large_components(mask: np.ndarray, min_pixels: int = 40) -> np.ndarray:
    lab, n = label(mask)
    if n == 0:
        return np.zeros_like(mask, dtype=bool)
    counts = np.bincount(lab.ravel())
    keep = counts >= min_pixels
    keep[0] = False
    return keep[lab]


def smoothstep(e0: float, e1: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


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


def chroma_key_green_any(rgb: np.ndarray, hair_mode: bool = False) -> np.ndarray:
    h, w = rgb.shape[:2]
    r, g, b = rgb[:, :, 0].astype(np.float32), rgb[:, :, 1].astype(np.float32), rgb[:, :, 2].astype(np.float32)
    max_rb = np.maximum(r, b)
    greenness = g - max_rb
    bg = (greenness >= 48.0) & (g >= 118.0)
    a = np.full((h, w), 255.0, dtype=np.float32)
    a[bg] = 0.0
    semi = (~bg) & (greenness > 8.0) & (g > 55.0)
    k = smoothstep(8.0, 48.0, greenness[semi])
    a_semi = np.round(255.0 * (1.0 - k))
    a_semi[a_semi <= 10.0] = 0.0
    a[semi] = a_semi
    g_semi = g[semi]
    m_semi = max_rb[semi]
    g[semi] = g_semi * (1.0 - k * 0.96) + np.minimum(g_semi, m_semi * 0.94) * (k * 0.96)
    key_m = a == 0.0
    if hair_mode:
        ring = binary_dilation(key_m, iterations=3) & (~key_m)
        cyan = ring & (g > r + 4.0)
        g[cyan] = np.minimum(g[cyan], r[cyan] * 0.92 + b[cyan] * 0.08)
        a[ring & (a < 42.0)] = 0.0
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:, :, 0] = np.clip(np.round(r), 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(np.round(g), 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(np.round(b), 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(np.round(a), 0, 255).astype(np.uint8)
    return out


def load_2k_front_and_cloakless() -> tuple[np.ndarray, np.ndarray]:
    """Load 1:1 Native 2K front sheet (d1_rgba) and aligned cloakless dress sheet (d3_rgba) onto 1728x2304."""
    ref1 = SRC_DIR / "ref_2k_front.jpg"
    ref3 = SRC_DIR / "ref_2k_cloakless.jpg"
    if not ref1.exists():
        shutil.copy2(r"C:\Users\24109\Desktop\1.jpg", ref1)
    if not ref3.exists():
        shutil.copy2(r"C:\Users\24109\Desktop\3.jpg", ref3)

    d1_raw = np.array(Image.open(ref1).convert("RGB"))
    d1 = np.full((H2, W2, 3), [248, 247, 243], dtype=np.uint8)
    cw = min(W2, d1_raw.shape[1] - X_OFF)
    ch = min(H2, d1_raw.shape[0] - Y_OFF)
    d1[:ch, :cw] = d1_raw[Y_OFF:Y_OFF + ch, X_OFF:X_OFF + cw]

    # Wipe header, left ruler, right spec box, and bottom ground line outside shoes
    d1[:75, :] = [248, 247, 243]
    d1[:, :175] = [248, 247, 243]
    d1[:400, 1260:] = [248, 247, 243]
    d1[2134:2170, :685] = [248, 247, 243]
    d1[2134:2170, 995:] = [248, 247, 243]
    d1[2154:, :] = [248, 247, 243]

    f1 = d1.astype(np.float32)
    bg_col = np.array([248.0, 247.0, 243.0], dtype=np.float32)
    diff_bg = np.sqrt(np.sum((f1 - bg_col) ** 2, axis=2))
    lum1 = 0.299 * f1[:, :, 0] + 0.587 * f1[:, :, 1] + 0.114 * f1[:, :, 2]
    sat1 = f1.max(axis=2) - f1.min(axis=2)

    # Border-connected ivory paper + thin horizontal gray spec lines
    bg_cand = (diff_bg < 20.0) | ((lum1 > 186.0) & (sat1 < 11.0))
    labeled, _ = label(bg_cand)
    border_labels = set(np.unique(np.concatenate([
        labeled[0, :], labeled[-1, :], labeled[:, 0], labeled[:, -1]
    ]))) - {0}
    is_bg = np.isin(labeled, list(border_labels))

    # ONLY punch true enclosed background holes (hair curl gaps, handbag chain loop, between shoes, cloak-skirt outer gap)
    # Strictly protect white dress bodice, white front skirt, hands, face, beret frill, handbag body!
    encl_cand = (diff_bg < 10.0) & (~is_bg)
    elab, n_e = label(encl_cand)
    protected_poly = (
        poly_mask([(650, 445), (1055, 445), (1120, 1980), (490, 1980)]) |  # entire dress + sleeves + skirt!
        poly_mask([(740, 140), (990, 140), (990, 460), (740, 460)]) |      # head + face + ears
        poly_mask([(610, 75), (940, 75), (750, 420), (610, 420)]) |        # beret white frill & ribbon
        poly_mask([(460, 560), (630, 560), (630, 740), (460, 740)]) |      # right hand & wrist cuff
        poly_mask([(1100, 820), (1320, 820), (1320, 1020), (1100, 1020)]) | # left hand & wrist cuff
        poly_mask([(1105, 1095), (1395, 1095), (1395, 1410), (1105, 1410)]) # white clasp handbag body
    )
    extra_bg = np.zeros_like(is_bg)
    for lid in range(1, n_e + 1):
        m_c = (elab == lid)
        cnt = int(m_c.sum())
        if cnt < 30:
            continue
        ys_c, xs_c = np.where(m_c)
        cy, cx = float(ys_c.mean()), float(xs_c.mean())
        in_chain_hole = (1195 <= cx <= 1305) and (995 <= cy <= 1120)
        in_shoe_gap = (755 <= cx <= 915) and (1985 <= cy <= 2150)
        if in_chain_hole or in_shoe_gap or (not protected_poly[int(cy), int(cx)]):
            mr = float(f1[m_c, 0].mean())
            mb = float(f1[m_c, 2].mean())
            if (mr - mb) >= 1.2 and float(diff_bg[m_c].mean()) < 8.5:
                extra_bg |= m_c

    is_bg_full = is_bg | extra_bg

    # Smooth 2px anti-aliased edge + un-premultiply off ivory paper (zero white fringe on dark bg!)
    edge_band = binary_dilation(is_bg_full, iterations=2) & (~is_bg_full)
    alpha = np.where(is_bg_full, 0.0, 1.0).astype(np.float32)
    edge_a = np.clip((diff_bg - 7.5) / 36.0, 0.0, 1.0)
    alpha = np.where(edge_band, np.minimum(alpha, edge_a), alpha)

    semi = (alpha > 0.04) & (alpha < 0.96)
    safe_a = np.maximum(alpha, 0.25)[:, :, None]
    unb = (f1 - bg_col[None, None, :] * (1.0 - alpha[:, :, None])) / safe_a
    rgb_out = np.where(semi[:, :, None], np.clip(unb, 0.0, 255.0), f1)

    d1_rgba = np.zeros((H2, W2, 4), dtype=np.uint8)
    d1_rgba[:, :, :3] = np.clip(np.round(rgb_out), 0, 255).astype(np.uint8)
    d1_rgba[:, :, 3] = np.clip(np.round(alpha * 255.0), 0, 255).astype(np.uint8)

    # Align cloakless 3.jpg front view onto 1728x2304 (pre-fitted params verified in diag_3jpg_vs_1jpg!)
    d3_all = np.array(Image.open(ref3).convert("RGB"))
    d3_front = d3_all[:, 80:1040]
    d3_im = Image.fromarray(d3_front)
    sx3, sy3, tx3, ty3 = 0.72356, 0.71968, -140.65, -36.46
    d3_rgb = np.array(d3_im.transform(
        (W2, H2), Image.Transform.AFFINE, (sx3, 0.0, tx3, 0.0, sy3, ty3), resample=Image.Resampling.BICUBIC
    ))
    f3 = d3_rgb.astype(np.float32)
    diff3 = np.sqrt(np.sum((f3 - 255.0) ** 2, axis=2))
    lum3 = 0.299 * f3[:, :, 0] + 0.587 * f3[:, :, 1] + 0.114 * f3[:, :, 2]
    sat3 = f3.max(axis=2) - f3.min(axis=2)
    bg3_cand = (diff3 < 20.0) | ((lum3 > 192.0) & (sat3 < 10.0))
    l3, _ = label(bg3_cand)
    b3 = set(np.unique(np.concatenate([l3[0, :], l3[-1, :], l3[:, 0], l3[:, -1]]))) - {0}
    is_bg3 = np.isin(l3, list(b3))
    d3_rgba = np.zeros((H2, W2, 4), dtype=np.uint8)
    d3_rgba[:, :, :3] = d3_rgb
    d3_rgba[:, :, 3] = np.where(is_bg3, 0, 255).astype(np.uint8)

    return d1_rgba, d3_rgba


def save_2k_part(arr_2k: np.ndarray, out_path: Path, pad_logical: int = 2) -> dict:
    """
    Save a native 2K (1728x2304) RGBA layer cropped tightly at 2x resolution,
    returning exact logical bounds in 864x1152 space!
    """
    ys, xs = np.where(arr_2k[:, :, 3] > 6)
    if len(ys) == 0:
        x0, y0, cw, ch = W // 2 - 2, H // 4 - 2, 4, 4
        Image.new("RGBA", (cw * 2, ch * 2), (0, 0, 0, 0)).save(out_path)
        return {"x": x0, "y": y0, "w": cw, "h": ch}

    # Snap crop box to even 2K coordinates so 2x pixel grid maps 1:1 to logical integer bounds!
    x0_l = max(0, (int(xs.min()) // 2) - pad_logical)
    y0_l = max(0, (int(ys.min()) // 2) - pad_logical)
    x1_l = min(W - 1, (int(xs.max()) // 2) + 1 + pad_logical)
    y1_l = min(H - 1, (int(ys.max()) // 2) + 1 + pad_logical)
    cw_l = max(2, x1_l - x0_l + 1)
    ch_l = max(2, y1_l - y0_l + 1)

    crop = arr_2k[y0_l * 2:(y0_l + ch_l) * 2, x0_l * 2:(x0_l + cw_l) * 2]
    Image.fromarray(crop, mode="RGBA").save(out_path)
    return {"x": x0_l, "y": y0_l, "w": cw_l, "h": ch_l}


def rotate_hq_part(im: Image.Image, angle_deg: float) -> Image.Image:
    """Rotate a 4x HD RGBA sprite cleanly with BICUBIC resampling (angle_deg > 0 = CCW)."""
    if abs(angle_deg) < 0.1:
        return im
    return im.rotate(angle_deg, resample=Image.Resampling.BICUBIC, expand=True)


def build_neck_shadow_2k(body_2k: np.ndarray, ncx: float = 864.0, ncy: float = 446.0,
                         nrx: float = 42.0, nry: float = 28.0) -> np.ndarray:
    out = np.zeros((H2, W2, 4), dtype=np.uint8)
    y0, y1 = max(0, int(ncy - nry - 4)), min(H2, int(ncy + nry + 5))
    x0, x1 = max(0, int(ncx - nrx - 4)), min(W2, int(ncx + nrx + 5))
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    d = np.hypot((xx - ncx) / nrx, (yy - ncy) / nry)
    valid = (d < 1.0) & (body_2k[y0:y1, x0:x1, 3] > 100) & (body_2k[y0:y1, x0:x1, 0] > 165)
    falloff = np.where(valid, (np.clip(1.0 - d, 0.0, 1.0) ** 1.45), 0.0)
    out[y0:y1, x0:x1, 0] = 148
    out[y0:y1, x0:x1, 1] = 108
    out[y0:y1, x0:x1, 2] = 138
    out[y0:y1, x0:x1, 3] = np.clip(np.round(falloff * 135.0), 0, 255).astype(np.uint8)
    return out


def main():
    print("Loading 1:1 Native 2K front sheet + aligned cloakless dress + 4x Native HD Head sheets...")
    d1, d3 = load_2k_front_and_cloakless()
    hd_master = np.array(Image.open(SRC_DIR / "hd_head_master.png").convert("RGB"))
    hd_starry = np.array(Image.open(SRC_DIR / "hd_head_pout_starry.png").convert("RGB"))
    # Aligned sheet2 back hair (upscaled smoothly only for hidden backing behind torso/head!)
    s2_raw = chroma_key_green_any(np.array(Image.open(SRC_DIR / "sheet2_back_hair.png").convert("RGB")), hair_mode=True)
    s2_2k = np.array(Image.fromarray(s2_raw).resize((W2, H2), Image.Resampling.LANCZOS))

    PARTS_DIR.mkdir(parents=True, exist_ok=True)
    SCRATCH_DIR.mkdir(parents=True, exist_ok=True)
    for f in PARTS_DIR.glob("*.png"):
        f.unlink()

    yy, xx = np.mgrid[0:H2, 0:W2]
    fg = d1[:, :, 3] > 14
    r, g, b = d1[:, :, 0].astype(np.float32), d1[:, :, 1].astype(np.float32), d1[:, :, 2].astype(np.float32)
    lum = 0.299 * r + 0.587 * g + 0.114 * b
    sat = np.maximum(r, np.maximum(g, b)) - np.minimum(r, np.minimum(g, b))
    lav_score = b - r  # positive for lavender hair & violet/indigo fabrics, negative for warm skin/gold!

    # Define pixel-tight fan_poly FIRST along the EXACT scalloped gold rim of the folding fan
    # so ZERO white shoulder, ZERO lavender hair, ZERO beret tassel, and ZERO dark cloak ever leaks into fan/arm_R!
    fan_poly = poly_mask([
        (340, 445), (448, 395), (490, 386), (532, 386), (566, 391), (602, 405),
        (646, 427), (665, 452), (683, 463), (690, 480), (707, 498), (712, 518),
        (729, 540), (729, 566), (740, 588), (733, 616), (736, 642), (724, 672),
        (718, 690), (700, 712), (689, 731), (681, 734), (542, 646), (460, 628),
    ])

    # =========================================================================
    # 1. CLEAN 2K HEAD, BERET, EARRINGS, FRONT HAIR, SIDE LOCKS + CHEST BRAID
    # =========================================================================
    # 1A. Tilted Navy Beret + White Ruffle + Gold Qwen Emblem + Hanging Blue Tassel
    # Strictly exclude fan_poly so the folding fan top rim NEVER attaches to beret!
    beret_poly = poly_mask([
        (930, 82), (885, 132), (835, 174), (784, 226), (740, 272),
        (722, 326), (708, 392), (700, 446), (648, 446), (648, 345),
        (605, 345), (605, 75), (930, 75),
    ])
    # Along the lower-right seam where white ruffle meets lavender bangs, drop lavender hair pixels
    beret_seam_band = poly_mask([
        (890, 125), (840, 170), (785, 224), (740, 272), (722, 325),
        (750, 325), (810, 250), (885, 175), (915, 135),
    ])
    is_lav_hair = (lav_score > 16.0) & (lum > 95.0) & (lum < 228.0) & (b > 135.0)
    beret_mask = keep_large_components(fg & beret_poly & (~fan_poly) & (~(beret_seam_band & is_lav_hair)), min_pixels=200)
    # Include the hanging blue beret tassel & gold knot strictly outside fan_poly
    tassel_beret = fg & (xx >= 648) & (xx <= 704) & (yy >= 342) & (yy <= 448) & (~fan_poly)
    beret_mask |= keep_large_components(tassel_beret, min_pixels=80)

    hair_bangs_beret = np.zeros((H2, W2, 4), dtype=np.uint8)
    hair_bangs_beret[beret_mask] = d1[beret_mask]

    # 1B. Left Ear + Left Gold Knot Earring (ear_L) & Right Gold Knot Earring (ear_R)
    # Left ear skin at x=936..978, y=312..382
    ear_L_skin_poly = poly_mask([(945, 316), (976, 312), (982, 355), (958, 384), (942, 378)])
    ear_L_er_poly = poly_mask([(934, 368), (968, 368), (968, 456), (934, 456)])
    is_warm_or_gold = (r >= b - 4.0) | ((lum < 95.0) & (lav_score < 16.0))
    ear_L_skin = fg & ear_L_skin_poly & (r >= b - 8.0)
    ear_L_er = keep_large_components(fg & ear_L_er_poly & is_warm_or_gold, min_pixels=60)
    ear_L_mask = ear_L_skin | ear_L_er

    ear_R_er_poly = poly_mask([(768, 398), (802, 398), (802, 478), (768, 478)])
    ear_R_mask = keep_large_components(fg & ear_R_er_poly & is_warm_or_gold, min_pixels=60)

    ear_L = np.zeros((H2, W2, 4), dtype=np.uint8)
    ear_L[ear_L_mask] = d1[ear_L_mask]
    ear_R = np.zeros((H2, W2, 4), dtype=np.uint8)
    ear_R[ear_R_mask] = d1[ear_R_mask]

    # 1C. Clean 2K Porcelain Face Base (`face_base`) — preserves 1.jpg's EXACT razor-sharp chin & jawline!
    # Smooth exact face oval strictly inside 1.jpg's jawline (NO rectangular corners!)
    face_exact_poly = poly_mask([
        (762, 235), (792, 180), (855, 166), (924, 192), (948, 258),
        (945, 326), (938, 366), (922, 398), (894, 424), (866, 441),
        (834, 428), (802, 405), (776, 372), (762, 330), (756, 282),
    ])
    # Detect true warm porcelain skin pixels inside face_exact_poly
    is_face_skin = (r > 205.0) & (g > 180.0) & (b > 175.0) & (r >= b - 4.0)
    # Inner face interior polygon (strictly inside chin curve!) to fill painted eyes/brows/mouth without bleeding outside jawline!
    face_interior_poly = poly_mask([
        (772, 250), (938, 250), (936, 345), (920, 392), (866, 434), (808, 398), (776, 350),
    ])
    not_outer_hair = ~(is_lav_hair & ((xx < 782) | (xx > 934) | (yy > 436)))
    face_seed = face_exact_poly & (~beret_mask) & (~ear_L_mask) & (is_face_skin | face_interior_poly)
    face_core = keep_large_components(face_seed & not_outer_hair, min_pixels=3000)
    # Extend cleanly under forehead bangs (dome strictly inside hair crown)
    d_forehead = np.hypot((xx - 852.0) / 84.0, (yy - 270.0) / 96.0)
    face_full_mask = (face_core | ((d_forehead < 1.0) & (yy < 325) & (~beret_mask))) & face_exact_poly
    # Clean jawline ink ring strictly along the bottom cheek/chin contour (y >= 344)
    face_jaw_ring = (binary_dilation(face_core, iterations=3) & (~binary_erosion(face_core, iterations=4)) &
                     (yy >= 344) & (yy <= 446) & (~ear_L_mask) & face_exact_poly)

    # Build silky clean 2K porcelain face_base matching 1.jpg's exact warm porcelain skin!
    face_base = np.zeros((H2, W2, 4), dtype=np.uint8)
    t_fy = np.clip((yy - 200.0) / 245.0, 0.0, 1.0)
    skin_r = np.full((H2, W2), 255.0, dtype=np.float32)
    skin_g = 242.5 + 3.0 * (1.0 - np.abs(t_fy - 0.55) * 1.4)
    skin_b = 238.5 + 3.5 * (1.0 - np.abs(t_fy - 0.55) * 1.4)
    # Soft natural warm blush + authentic diagonal anime hatch blush (////) sampled directly from 1.jpg's cheeks!
    for (bcx, bcy, brx, bry) in [(808.0, 368.0, 34.0, 20.0), (915.0, 354.0, 34.0, 20.0)]:
        d_b = np.hypot((xx - bcx) / brx, (yy - bcy) / bry)
        w_b = (np.clip(1.0 - d_b, 0.0, 1.0) ** 1.55) * 0.22
        skin_r = skin_r * (1.0 - w_b) + 255.0 * w_b
        skin_g = skin_g * (1.0 - w_b) + 186.0 * w_b
        skin_b = skin_b * (1.0 - w_b) + 188.0 * w_b
        # Blend 1.jpg's delicate pink diagonal hatch strokes directly onto face_base for authentic default blush!
        # Strictly inside cheek skin (exclude dark eye lashes or lavender side hair!)
        w_hatch = (np.clip(1.0 - np.hypot((xx - bcx) / (brx * 0.92), (yy - bcy) / (bry * 0.85)), 0.0, 1.0) ** 1.0)
        valid_cheek = (w_hatch > 0.02) & (r > 205.0) & (g > 158.0) & (b > 158.0) & (r > b)
        skin_r = np.where(valid_cheek, skin_r * (1.0 - w_hatch * 0.95) + r * (w_hatch * 0.95), skin_r)
        skin_g = np.where(valid_cheek, skin_g * (1.0 - w_hatch * 0.95) + g * (w_hatch * 0.95), skin_g)
        skin_b = np.where(valid_cheek, skin_b * (1.0 - w_hatch * 0.95) + b * (w_hatch * 0.95), skin_b)

    # Soft hairline cast shadow near top of forehead
    fh_sh = np.clip((265.0 - yy) / 90.0, 0.0, 1.0) * 0.06
    skin_r = skin_r * (1.0 - fh_sh) + 220.0 * fh_sh
    skin_g = skin_g * (1.0 - fh_sh) + 200.0 * fh_sh
    skin_b = skin_b * (1.0 - fh_sh) + 225.0 * fh_sh

    face_a = gaussian_filter(face_full_mask.astype(np.float32), sigma=0.8)
    face_a = np.clip((face_a - 0.15) / 0.70, 0.0, 1.0)
    face_base[:, :, 0] = np.clip(np.round(skin_r), 0, 255).astype(np.uint8)
    face_base[:, :, 1] = np.clip(np.round(skin_g), 0, 255).astype(np.uint8)
    face_base[:, :, 2] = np.clip(np.round(skin_b), 0, 255).astype(np.uint8)
    face_base[:, :, 3] = np.clip(np.round(face_a * 255.0), 0, 255).astype(np.uint8)

    # Preserve 1.jpg's EXACT razor-sharp dark-plum 2K chin & jawline ink right along face_jaw_ring!
    jaw_ink_w = np.where(face_jaw_ring & (lum < 215.0) & (~is_lav_hair), np.clip((218.0 - lum) / 110.0, 0.0, 1.0), 0.0)
    for c in range(3):
        fb_c = face_base[:, :, c].astype(np.float32)
        d1_c = d1[:, :, c].astype(np.float32)
        face_base[:, :, c] = np.clip(np.round(fb_c * (1.0 - jaw_ink_w) + d1_c * jaw_ink_w), 0, 255).astype(np.uint8)
    face_base[:, :, 3] = np.maximum(face_base[:, :, 3], np.clip(np.round(jaw_ink_w * 255.0), 0, 255).astype(np.uint8))

    # 1D. Front Bangs (`hair_bangs`), Right Side Lock (`hair_side_R`), Left Side Lock + Chest Braid (`hair_side_L`)
    # Color-matte translucent forehead bang tips cleanly off 1.jpg's porcelain skin [255, 245, 241]!
    face_skin_ref = np.array([255.0, 245.0, 241.0], dtype=np.float32)
    diff_skin = np.sqrt(np.sum((d1[:, :, :3].astype(np.float32) - face_skin_ref) ** 2, axis=2))
    # Tight exclusion ONLY for actual painted eyes & narrow bare-forehead right brow (NEVER clipping bangs strands!)
    eye_exclude_bangs = (
        (np.hypot((xx - 813.0) / 50.0, (yy - 344.0) / 30.0) < 1.0) |
        (np.hypot((xx - 908.0) / 50.0, (yy - 330.0) / 30.0) < 1.0) |
        ((xx >= 889) & (xx <= 924) & (yy >= 274) & (yy <= 292))
    )
    # In the forehead bangs zone, ANY cool-lavender or outlined hair pixel differing from warm skin is true bangs!
    is_hair_px = fg & (~beret_mask) & (~ear_L_mask) & (~ear_R_mask) & (~fan_poly) & (
        ((b - r) > 8.0) | ((lum < 125.0) & (b >= r - 2.0))
    )
    is_translucent_bang = fg & (~beret_mask) & (~eye_exclude_bangs) & (
        (diff_skin > 16.0) & ((b - r) > -4.0) & (lum < 236.0)
    )

    # Enclosing bangs polygon covering the ENTIRE forehead arch (no forehead carve-out!) so color/skin matting
    # preserves 100.00% of 1.jpg's exact curved hairline arch & feathery bang tips automatically!
    bangs_poly = poly_mask([
        (715, 128), (885, 118), (962, 145), (998, 255), (985, 318),
        (946, 320), (886, 344), (842, 356), (798, 344), (758, 338),
        (722, 312), (705, 255),
    ])
    # Pixel-exact foreground right side lock: razor-sharp cheek curl + iconic twin-tip strand over her white shoulder
    # (768, 564) & (786, 538), with ZERO flat stub on the right & ZERO blurry/shoulder-arch chunk on the left!
    sideR_poly = poly_mask([
        (736, 265), (788, 305), (812, 378), (804, 404), (790, 408),
        (784, 424), (784, 456), (777, 488), (779, 518), (787, 540),
        (772, 568), (756, 566), (753, 520), (756, 474), (762, 422),
        (756, 360),
    ])
    # Pixel-exact chest braid bottom contour: ends cleanly along the rounded braid tip (874, 696)->(904, 708)->(918, 697)->(928, 682)
    # strictly excluding the purple waist bow corner (x>=920, y>=692) so ZERO bow shard detaches when the braid swings!
    sideL_poly = poly_mask([
        (930, 195), (1008, 255), (1016, 338), (995, 455), (968, 560),
        (938, 650), (928, 684), (918, 697), (904, 708), (886, 705),
        (872, 694), (874, 635), (888, 535),
        (912, 445), (936, 372), (938, 285),
    ])
    cheek_curl_R = poly_mask([(740, 345), (812, 375), (805, 405), (745, 395)])
    sideR_poly |= cheek_curl_R

    # Exclude skin inside face_core from sideR/sideL, while letting hair_bangs keep full feathery translucent bangs tips!
    strong_hair = is_hair_px & ((~face_core) | ((b - r) > 12.0)) & (~eye_exclude_bangs)
    braid_strict = np.where(yy > 445, ((b - r) > 18.0) | ((lum < 92.0) & (b > r + 6.0)), True)

    bangs_raw = (strong_hair | (is_translucent_bang & (yy >= 205) & (yy <= 355) & (xx >= 742) & (xx <= 952))) & bangs_poly
    bangs_m = keep_large_components(bangs_raw, min_pixels=80)
    sideR_m = keep_large_components(strong_hair & sideR_poly & braid_strict, min_pixels=120)
    # Smoothly trim ONLY pixels overlapping face_core or stray sliver above y=390 left of ear_L (ZERO flat horizontal notch!)
    ear_sliver_trim = (binary_dilation(face_core, iterations=2) & (yy >= 310) & (yy <= 425)) | (
        (xx < 944) & (yy >= 310) & (yy <= 388)
    )
    sideL_m = keep_large_components(strong_hair & sideL_poly & braid_strict & (~ear_sliver_trim), min_pixels=200)

    hair_bangs = np.zeros((H2, W2, 4), dtype=np.uint8)
    hair_side_R = np.zeros((H2, W2, 4), dtype=np.uint8)
    hair_side_L = np.zeros((H2, W2, 4), dtype=np.uint8)
    hair_bangs[bangs_m] = d1[bangs_m]
    # Soft feather alpha on very light translucent bang tips over bare forehead so they blend invisibly over skin!
    tip_zone = bangs_m & face_core & (yy >= 245) & (diff_skin < 46.0)
    if np.any(tip_zone):
        tip_a = np.clip((diff_skin[tip_zone] - 7.0) / 30.0, 0.0, 1.0)
        hair_bangs[tip_zone, 3] = np.clip(np.round(tip_a * 255.0), 0, 255).astype(np.uint8)
    hair_side_R[sideR_m] = d1[sideR_m]
    hair_side_L[sideL_m] = d1[sideL_m]
    # Smoothly fill ONLY the tiny gold-earring cutout strictly inside the braid body (`x >= 944`) so zero blocky patch protrudes left!
    sideL_er_hole = ear_L_mask & (yy >= 372) & (yy <= 456) & (xx >= 944) & (xx <= 975) & binary_dilation(sideL_m, iterations=8)
    sideL_er_hole &= binary_fill_holes(sideL_m | sideL_er_hole) & (~sideL_m)
    sideL_er_fill_area = binary_dilation(sideL_er_hole, iterations=2) & (sideL_m | sideL_er_hole) & (xx >= 944)
    bright_lav_sideL = sideL_m & (~binary_dilation(ear_L_mask, iterations=4)) & (lum > 108.0) & ((b - r) > 18.0)
    if np.any(sideL_er_fill_area) and np.any(bright_lav_sideL):
        _, idx_sl = distance_transform_edt(~bright_lav_sideL, return_indices=True)
        tmp_sl = np.where(hair_side_L[:, :, 3:4] > 128, hair_side_L[:, :, :3].astype(np.float32), 148.0)
        tmp_sl[sideL_er_fill_area] = d1[idx_sl[0][sideL_er_fill_area], idx_sl[1][sideL_er_fill_area], :3].astype(np.float32)
        for c in range(3):
            sm_sl = gaussian_filter(tmp_sl[:, :, c], sigma=2.0)
            hair_side_L[sideL_er_fill_area, c] = np.clip(np.round(sm_sl[sideL_er_fill_area]), 0, 255).astype(np.uint8)
        hair_side_L[sideL_er_fill_area, 3] = 255

    # =========================================================================
    # 2. CONTINUOUS ZERO-SEAM 2K GOWN + FULL CLOAK + BOTH WRIST CUFFS (`body_inner`)
    #    + PIXEL-TIGHT FOREGROUND PROPS (`arm_R` = Fan+Hand, `arm_L` = Swinging Handbag)
    # =========================================================================
    # Commercial Live2D architecture:
    # - Connected garments (mandarin bodice, BOTH unbroken white shoulders, waist bow & tassels,
    #   diagonal gold cloak drape, gold Chinese knot, BOTH left & right outer dark-indigo cloak wings,
    #   BOTH white wrist cuffs + left hand holding handbag chains, pleated floral skirt, petticoat, shoes)
    #   stay 100% UNIFIED on ONE continuous 24x40 mesh (`body_inner`) with smooth outer-hem physics sway!
    # - `arm_R`: ONLY Folding Fan + Right Hand (stopping cleanly at wrist joint inside white cuff) + Fan Cord & Tassel.
    # - `arm_L`: ONLY Gold Chains + Rounded White Clasp Handbag + Purple Bow & Tassel (pivoted cleanly at left fingertips!).

    is_bright_lav_curl = (lav_score > 14.0) & (lum > 90.0) & (b > 126.0)
    is_dark_cloak_bg = (lum < 88.0) & ((b - r) > 4.0) & ((r - b) < 8.0)

    # 2A. `arm_R`: Pixel-tight Folding Fan + Right Hand (above white wristband) + Fan Gold Cord & Pearl Tassel ONLY!
    # Stop hand cleanly right along the top rim of the white wristband `(516, 702) -> (552, 676)` so the white wrist cuff
    # stays 100% continuous with her cloak sleeve on `body_inner`!
    right_hand_only_poly = poly_mask([
        (460, 558), (554, 558), (566, 650), (553, 678), (517, 704),
        (480, 672), (460, 634),
    ])
    fan_cord_poly = poly_mask([(502, 622), (526, 622), (528, 812), (502, 812)])
    fan_tassel_poly = poly_mask([(496, 808), (546, 808), (552, 984), (496, 984)])
    right_hand_clean = fg & right_hand_only_poly & (~is_dark_cloak_bg)
    # Narrow gold cord & round pearl (y < 812), strictly excluding wavy back hair beside the cord
    is_fan_pearl = np.hypot((xx - 515.0) / 15.0, (yy - 786.0) / 18.0) < 1.0
    fan_cord_clean = fg & fan_cord_poly & (~is_dark_cloak_bg) & (~((~is_fan_pearl) & is_bright_lav_curl))
    # Razor-clean bright lavender fan tassel silhouette (y >= 808), ZERO dark cloak rectangle around it!
    fan_tassel_seed = fg & fan_tassel_poly & ((((lum > 96.0) & ((b - r) > 8.0)) | (((r - b) > 12.0) & (lum > 72.0))))
    fan_tassel_clean = fan_cord_clean | (binary_dilation(fan_tassel_seed, iterations=2) & fg & fan_tassel_poly)

    arm_R_raw = (fg & fan_poly & (~beret_mask) & (~sideR_m)) | right_hand_clean | fan_tassel_clean
    arm_R_mask = keep_large_components(arm_R_raw, min_pixels=200)
    arm_R = np.zeros((H2, W2, 4), dtype=np.uint8)
    arm_R[arm_R_mask] = d1[arm_R_mask]

    # 2B. `arm_L`: Pixel-tight Gold Chains + White Clasp Handbag + Purple Bow & Tassel ONLY!
    # Left wrist cuff & left hand stay 100% unbroken on `body_inner` -> ZERO wrist seam & ZERO finger gap!
    left_chain_L_poly = poly_mask([
        (1200, 988), (1220, 988), (1202, 1138), (1180, 1138),
    ])
    # Tight right-chain ribbon strictly avoiding the cloak's gold floral embroidery at x=1285..1312!
    left_chain_R_poly = poly_mask([
        (1247, 988), (1265, 988), (1278, 1052), (1293, 1138),
        (1273, 1138), (1257, 1052),
    ])
    left_chains_poly = left_chain_L_poly | left_chain_R_poly
    is_finger_skin = (yy < 1008) & (r > 220.0) & (g > 180.0) & (b > 170.0) & ((r - b) < 42.0)
    # Warm gold chain links + crisp 2px ink outline (excludes dark indigo cloak between links & fingertip skin!)
    gold_link_seed = fg & left_chains_poly & (~is_finger_skin) & (((r - b) > 14.0) & (lum > 72.0))
    left_chains_clean = binary_dilation(gold_link_seed, iterations=2) & fg & left_chains_poly & (~is_finger_skin)

    # Pixel-exact rounded contour of the gold clasp crown + white clasp handbag (from grid_bag_exact.png!)
    # Ends cleanly at x=1368 on the right so ZERO indigo cloak sleeve edge ever leaks onto the handbag!
    left_bag_poly = poly_mask([
        (1235, 1098), (1264, 1118), (1286, 1132), (1312, 1152), (1314, 1168),
        (1338, 1200), (1356, 1245), (1368, 1295), (1366, 1326), (1354, 1346), (1338, 1353),
        (1142, 1353), (1124, 1346), (1114, 1326), (1112, 1295), (1122, 1245), (1140, 1200),
        (1162, 1168), (1164, 1152), (1190, 1132), (1212, 1118),
    ])
    # Strictly inside the rounded dome, exclude dark indigo cloak sneaking into clasp arches, then fill interior holes
    # so the blue Qwen emblem inside the handbag is 100.00% solid (ZERO center specks left on body_inner!)
    is_indigo_cloak = (lum < 105.0) & ((b - r) > 14.0)
    bag_seed = fg & left_bag_poly & (~is_indigo_cloak)
    left_bag_solid = binary_fill_holes(keep_large_components(binary_dilation(bag_seed, iterations=2) & fg & left_bag_poly, min_pixels=500))
    # Keep true indigo arch cutouts strictly inside the top gold filigree (y < 1156)
    clasp_cutouts = (yy < 1156) & is_indigo_cloak
    left_bag_clean = left_bag_solid & (~clasp_cutouts)

    # Pixel-exact trapezoid for the purple handbag tassel (excludes dark indigo cloak on left & right!)
    left_bag_tassel_poly = poly_mask([
        (1234, 1344), (1260, 1344), (1278, 1516), (1220, 1516),
    ])
    tassel_seed = fg & left_bag_tassel_poly & ((lum > 98.0) & ((b - r) > 10.0))
    left_bag_tassel_clean = keep_large_components(binary_dilation(tassel_seed, iterations=2) & fg & left_bag_tassel_poly, min_pixels=120)

    arm_L_raw = left_chains_clean | left_bag_clean | left_bag_tassel_clean
    arm_L_mask = keep_large_components(arm_L_raw, min_pixels=200)
    arm_L = np.zeros((H2, W2, 4), dtype=np.uint8)
    arm_L[arm_L_mask] = d1[arm_L_mask]

    # 2C. Continuous Unbroken 2K `body_inner` (ENTIRE Gown + Shoulders + Wrist Cuffs + Left Hand + Full Cloak + Skirt + Shoes!)
    # Pixel-exact hair-vs-cloak boundaries from grid_hair_left_edge.png & grid_hair_right_edge.png:
    # ZERO cloak-sleeve highlight folds or white wrist-cuff shading can EVER leak into `back_hair`!
    back_hair_left_poly = poly_mask([
        (375, 700), (528, 700), (536, 720), (522, 756), (502, 804),
        (484, 855), (470, 910), (456, 965), (440, 988), (375, 988),
    ])
    back_hair_left_curls = back_hair_left_poly & is_bright_lav_curl
    back_hair_left_curls = binary_dilation(back_hair_left_curls, iterations=2) & back_hair_left_poly & (~is_dark_cloak_bg) & (~arm_R_mask)
    # Upper-left hair strands between beret & white right shoulder (strictly outside fan_poly!)
    back_hair_left_curls |= (xx >= 640) & (xx <= 740) & (yy >= 400) & (yy <= 505) & (~fan_poly) & is_bright_lav_curl

    # Right wavy back-hair curls sit STRICTLY above & outside the left cloak sleeve diagonal contour (ends by y=896!)
    back_hair_right_poly = poly_mask([
        (1000, 440), (1340, 440), (1340, 896), (1260, 896), (1232, 868),
        (1196, 832), (1162, 800), (1146, 778), (1126, 742), (1094, 712),
        (1072, 682), (1064, 646), (1072, 608), (1054, 560), (1020, 495),
    ])
    is_dark_cloak_or_gold = (lum < 94.0) | ((r - b) > 5.0)
    back_hair_right_curls = back_hair_right_poly & is_bright_lav_curl & (~is_dark_cloak_or_gold) & (~arm_L_mask)
    back_hair_right_curls = binary_dilation(back_hair_right_curls, iterations=2) & back_hair_right_poly & (~is_dark_cloak_or_gold) & (~arm_L_mask)

    # Exclude ALL lavender back-hair sitting beside her neck strictly ABOVE her white mandarin collar & shoulders
    # (protecting the entire mandarin collar, gold beads & blue collar gem at x=812..918, y>=450 -> ZERO pinholes!)
    neck_collar_protect = poly_mask([
        (848, 425), (911, 425), (911, 431), (921, 440), (918, 468),
        (940, 525), (805, 525), (812, 468), (836, 442), (848, 433),
    ])
    neck_side_hair_clean = (
        (yy >= 420) & (yy <= 488) & (xx >= 715) & (xx <= 1015) &
        (~neck_collar_protect) &
        ((lav_score > 14.0) & (b > 130.0) & (lum < 218.0))
    )
    neck_side_hair_clean = binary_dilation(neck_side_hair_clean, iterations=2) & (~neck_collar_protect) & (yy <= 490) & ((b - r) > 6.0)

    # Also remove 100% of the leftover ragged lavender hair patch + stray fan-corner horn sitting above her white
    # right shoulder & gold necklace (strictly ABOVE her real white shoulder arch & gold collar chain!)
    right_sh_above_hair = (
        poly_mask([
            (680, 420), (840, 420), (834, 442), (819, 462), (812, 488),
            (788, 484), (758, 478), (736, 490), (719, 515), (680, 515),
        ]) & (~((r - b) > 10.0))
    )

    is_outer_back_hair = (
        back_hair_left_curls |
        back_hair_right_curls |
        neck_side_hair_clean |
        right_sh_above_hair |
        (is_lav_hair & (yy < 540) & (xx < 720) & (~fan_poly)) |
        (is_lav_hair & (yy < 495) & ((xx < 765) | (xx > 965)))
    )
    body_d1_mask = (
        fg & (yy >= 425) &
        (~arm_R_mask) & (~arm_L_mask) &
        (~sideL_m) & (~sideR_m) & (~bangs_m) & (~beret_mask) & (~ear_L_mask) & (~ear_R_mask) &
        (~face_core) & (~is_outer_back_hair)
    )
    body_d1_mask = keep_large_components(body_d1_mask, min_pixels=800)
    body_inner = np.zeros((H2, W2, 4), dtype=np.uint8)
    body_inner[body_d1_mask] = d1[body_d1_mask]

    # CLEAN INPAINTING BEHIND FOREGROUND PROPS (`arm_R` fan/cord & `arm_L` chains/handbag/tassel):
    # 1) Behind tiny right edge of folding fan overlapping white right shoulder:
    #    Extend 1.jpg's OWN clean warm-white shoulder fabric strictly within 12px of her real shoulder contour
    #    (NEVER creating a white spike poking out into empty air!)
    shoulder_fan_overlap = (
        binary_dilation(arm_R_mask, iterations=2) & (~body_d1_mask) &
        binary_dilation(body_d1_mask & (yy >= 490) & (yy <= 665) & (xx >= 718), iterations=12) &
        poly_mask([(715, 505), (748, 505), (748, 665), (715, 665)])
    )
    clean_white_sh_sample = body_d1_mask & (yy >= 485) & (yy <= 690) & (xx >= 725) & (xx <= 815) & (lum > 195.0) & (sat < 38.0)
    if np.any(clean_white_sh_sample) and np.any(shoulder_fan_overlap):
        _, idx_sh = distance_transform_edt(~clean_white_sh_sample, return_indices=True)
        sy, sx = idx_sh[0][shoulder_fan_overlap], idx_sh[1][shoulder_fan_overlap]
        tmp_sh = body_inner[:, :, :3].astype(np.float32).copy()
        tmp_sh[shoulder_fan_overlap] = d1[sy, sx, :3].astype(np.float32) * 0.98
        for c in range(3):
            sm_sh = gaussian_filter(tmp_sh[:, :, c], sigma=2.2)
            body_inner[shoulder_fan_overlap, c] = np.clip(np.round(sm_sh[shoulder_fan_overlap]), 0, 255).astype(np.uint8)
        body_inner[shoulder_fan_overlap, 3] = 255

    # 1A-2) Seamless warm-white right shoulder fill behind `hair_side_R`'s foreground twin-tip lock (x=754..812, y=478..564)
    # strictly above the diagonal embroidered V-collar lapel -> ZERO vertical slit, ZERO baked hair tip, continuous inked rim!
    sh_behind_sideR_zone = poly_mask([
        (754, 478), (788, 484), (812, 488), (812, 512), (766, 563), (752, 563),
    ])
    sh_sideR_hole = sh_behind_sideR_zone & (binary_dilation(sideR_m, iterations=2) | (~body_d1_mask) | ((b - r) > 12.0))
    clean_white_sh_strict = body_d1_mask & (yy >= 486) & (yy <= 575) & (xx >= 728) & (xx <= 812) & (lum > 212.0) & (sat < 26.0) & (~sh_sideR_hole)
    if np.any(clean_white_sh_strict) and np.any(sh_sideR_hole):
        _, idx_sr = distance_transform_edt(~clean_white_sh_strict, return_indices=True)
        tmp_sr = body_inner[:, :, :3].astype(np.float32).copy()
        tmp_sr[sh_sideR_hole] = d1[idx_sr[0][sh_sideR_hole], idx_sr[1][sh_sideR_hole], :3].astype(np.float32)
        for c in range(3):
            sm_sr = gaussian_filter(tmp_sr[:, :, c], sigma=2.2)
            body_inner[sh_sideR_hole, c] = np.clip(np.round(sm_sr[sh_sideR_hole]), 0, 255).astype(np.uint8)
        body_inner[sh_sideR_hole, 3] = 255
        # Softly ink the top shoulder rim along (755, 478)->(788, 484)->(812, 488) matching 1.jpg's dark-plum shoulder contour
        rim_im = Image.new("L", (W2, H2), 0)
        ImageDraw.Draw(rim_im).line([(754, 479), (788, 485), (812, 489)], fill=255, width=3)
        rim_m = (np.array(rim_im) > 127) & (body_inner[:, :, 3] > 200)
        body_inner[rim_m, :3] = np.clip(np.round(body_inner[rim_m, :3].astype(np.float32) * 0.35 + np.array([45.0, 28.0, 48.0]) * 0.65), 0, 255).astype(np.uint8)

    # 1B) Seamless 8px wrist-skin tuck inside her right white wrist cuff so `arm_R` NEVER exposes a gap at the wrist!
    wrist_tuck = (
        arm_R_mask & (~body_d1_mask) &
        poly_mask([(508, 672), (558, 662), (558, 706), (512, 708)])
    )
    body_inner[wrist_tuck] = d1[wrist_tuck]

    # 2) Behind swinging handbag (`arm_L`) AND right fan cord/tassel (`arm_R`) where they sit IN FRONT OF the dark-indigo cloak:
    #    Dilate by 6px around `arm_L_mask` (overwriting even the outer 1px black handbag outline on `body_inner`!)
    #    and sample ONLY genuine mid-dark royal-indigo cloak cloth (lum in [40, 98], b - r >= 20, strictly >= 7px away from props)!
    cloak_interior_L = poly_mask([
        (1170, 988), (1276, 988), (1375, 1280), (1370, 1362),
        (1286, 1362), (1286, 1524), (1214, 1524), (1214, 1362),
        (1106, 1362), (1106, 1280),
    ]) & fg & binary_dilation(arm_L_mask, iterations=5)
    # Never overwrite the cloak's real gold embroidery/knot on the left/right outside the handbag dome
    cloak_interior_L &= ~((xx < 1106) | ((yy < 1140) & (xx > 1286)) | ((yy > 1358) & (xx > 1282)) | ((yy > 1358) & (xx < 1216)))
    cloak_interior_R = poly_mask([
        (495, 725), (555, 725), (555, 990), (492, 990),
    ]) & fg & binary_dilation(arm_R_mask, iterations=4) & (~shoulder_fan_overlap) & (~wrist_tuck)
    # Smooth curved cloak continuation strictly within 12px of real cloak behind fan bottom tip (NO square step!)
    cloak_behind_fan_tip = (
        poly_mask([(655, 655), (736, 655), (728, 735), (655, 735)]) &
        binary_dilation(arm_R_mask, iterations=2) & (~body_d1_mask) & (~shoulder_fan_overlap) &
        binary_dilation(body_d1_mask & (yy >= 655) & (yy <= 740), iterations=12)
    )

    prop_avoid = binary_dilation(arm_L_mask | arm_R_mask, iterations=8)
    true_indigo_cloth = (
        body_d1_mask & (~prop_avoid) &
        (lum >= 42.0) & (lum <= 98.0) & ((b - r) >= 20.0)
    )
    prop_cloak_holes = cloak_interior_L | cloak_interior_R | cloak_behind_fan_tip
    if np.any(true_indigo_cloth) and np.any(prop_cloak_holes):
        _, idx_c = distance_transform_edt(~true_indigo_cloth, return_indices=True)
        cy, cx = idx_c[0][prop_cloak_holes], idx_c[1][prop_cloak_holes]
        med_indigo = np.median(d1[true_indigo_cloth & (yy >= 950) & (yy <= 1520) & (xx >= 1060), :3], axis=0)
        tmp_c = body_inner[:, :, :3].astype(np.float32).copy()
        tmp_c[prop_cloak_holes] = d1[cy, cx, :3].astype(np.float32) * 0.72 + med_indigo.astype(np.float32) * 0.28
        for c in range(3):
            sm_c = gaussian_filter(tmp_c[:, :, c], sigma=7.5)
            body_inner[prop_cloak_holes, c] = np.clip(np.round(sm_c[prop_cloak_holes]), 0, 255).astype(np.uint8)
        body_inner[prop_cloak_holes, 3] = 255

    # FILL 100% ARTIST-GRADE CLEAN MANDARIN BODICE BEHIND CHEST BRAID (`sideL_m`)
    # Uses pixel-aligned (dx=0, dy=0, L1=2.76!) 2K inpainted `chest_crop_clean.png` restoring the exact
    # symmetrical V-collar flap, pale-lavender scroll embroidery, gold beaded collar chain, anime princess seam,
    # soft cel-shaded bust folds, and shoulder contour — while keeping 1.jpg's waist badge, purple bow & cloak 100% untouched!
    chest_clean_path = SRC_DIR / "chest_crop_clean.png"
    braid_bodice_bounds = poly_mask([
        (856, 456), (924, 466), (998, 488), (1016, 520), (1006, 738), (856, 738),
    ])
    # Strictly protect 1.jpg's circular Qwen waist badge, purple waist bow, gold cloak cuff, and central frog buttons
    qwen_badge_protect = np.hypot(xx - 888.0, yy - 742.0) < 46.0
    real_cloak_bow_protect = body_d1_mask & (
        qwen_badge_protect |
        ((yy >= 685) & (xx >= 920) & ((b - r) > 12.0)) |
        ((yy >= 580) & (xx >= 955) & (((r - b) > 16.0) | ((lum < 155.0) & ((b - r) > 12.0))))
    )
    # Include the entire braid area + 8px cast-shadow margin on her right chest bodice (strictly inside clean bodice!)
    braid_hole = (
        (binary_dilation(sideL_m, iterations=2) & braid_bodice_bounds & (~body_d1_mask)) |
        (binary_dilation(sideL_m, iterations=8) & braid_bodice_bounds & (~real_cloak_bow_protect))
    )
    braid_hole = binary_fill_holes(braid_hole) & braid_bodice_bounds & (~real_cloak_bow_protect)
    if chest_clean_path.exists() and np.any(braid_hole):
        cc_360 = np.array(Image.open(chest_clean_path).convert("RGB").resize((360, 360), Image.Resampling.LANCZOS), dtype=np.float32)
        cc_full = np.zeros((H2, W2, 3), dtype=np.float32)
        cc_full[440:800, 710:1070] = cc_360
        # Exclude any purple back-hair background above the shoulder contour in chest_crop_clean (`y < 515` where blue > red + 22)
        cc_r, cc_g, cc_b = cc_full[:, :, 0], cc_full[:, :, 1], cc_full[:, :, 2]
        cc_is_bg_hair = (yy < 525) & ((cc_b - cc_r) > 22.0) & (cc_r < 200.0)
        braid_hole &= ~cc_is_bg_hair
        # Feather softly over existing body_d1_mask pixels (3px transition), 100% opaque solid inside the hole!
        w_in = gaussian_filter(braid_hole.astype(np.float32), sigma=1.8)
        w_in = np.where(braid_hole & (~body_d1_mask), 1.0, np.where(braid_hole, np.clip(w_in * 1.25, 0.0, 1.0), 0.0))
        dst_rgb = np.where(body_inner[:, :, 3:4] > 128, body_inner[:, :, :3].astype(np.float32), cc_full)
        blended = dst_rgb * (1.0 - w_in[:, :, None]) + cc_full * w_in[:, :, None]
        body_inner[braid_hole, :3] = np.clip(np.round(blended[braid_hole]), 0, 255).astype(np.uint8)
        body_inner[braid_hole, 3] = 255

    # SEAMLESS COLUMN-WISE NECK CONTINUATION behind chin (exact 0.0px alignment at y=425 -> y=392):
    # Row y=435 across x=848..911 is 100% pure shaded neck skin + real left ink (848..850) + real right ink (909..911)
    # with ZERO chin cutout holes and ZERO collar overlap!
    src_y = 435
    src_x0, src_x1 = 848, 912  # inclusive..exclusive (64px: exact left ink 848..850, skin 851..908, right ink 909..911)
    src_strip = body_inner[src_y, src_x0:src_x1, :3].astype(np.float32)
    src_len = src_strip.shape[0]
    for row_y in range(392, 425):
        t_up = (425.0 - row_y) / 33.0  # 0.0 at y=425 -> 1.0 at y=392
        xL = 848.0 - 2.0 * t_up        # exact match to real left ink (848..850) at y=425!
        xR = 911.0 - 1.0 * t_up        # exact match to real right ink (909..911) at y=425!
        ix0 = int(math.floor(xL))
        ix1 = int(math.ceil(xR))
        for col_x in range(ix0, ix1 + 1):
            u = (col_x - xL) / max(1e-5, (xR - xL)) * (src_len - 1)
            if 0.0 <= u <= (src_len - 1):
                i0 = int(math.floor(u))
                i1 = min(src_len - 1, i0 + 1)
                frac = u - i0
                rgb = src_strip[i0] * (1.0 - frac) + src_strip[i1] * frac
                body_inner[row_y, col_x, :3] = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
                body_inner[row_y, col_x, 3] = 255
    # Fill the face_core chin cutout triangle & wipe baked dark chin-V outline on body_inner (y=425..434, x=851..908)
    # so the neck surface is 100% solid and seamless even under wide head tilt/nod!
    for row_y in range(425, 435):
        for col_x in range(851, 909):
            a_val = int(body_inner[row_y, col_x, 3])
            px_rgb = body_inner[row_y, col_x, :3].astype(np.float32)
            ref_rgb = body_inner[src_y, col_x, :3].astype(np.float32)
            if a_val < 250:
                body_inner[row_y, col_x, :3] = np.clip(np.round(ref_rgb), 0, 255).astype(np.uint8)
                body_inner[row_y, col_x, 3] = 255
            elif col_x <= 893 and px_rgb.mean() < 208.0:
                w_wipe = np.clip((208.0 - px_rgb.mean()) / 38.0, 0.0, 1.0)
                body_inner[row_y, col_x, :3] = np.clip(np.round(px_rgb * (1.0 - w_wipe) + ref_rgb * w_wipe), 0, 255).astype(np.uint8)
    # Trim any stray hair pixels outside the exact left/right neck ink lines strictly above the gold collar (y=425..431)
    body_inner[425:432, 912:920, :] = 0
    body_inner[425:433, 834:848, :] = 0

    neck_shadow = build_neck_shadow_2k(body_inner, ncx=864.0, ncy=448.0, nrx=42.0, nry=26.0)

    # 2D. 100% CONTINUOUS UNBROKEN 2K Wavy Lavender Back Hair (`back_hair`)
    # Use the COMPLETE hand-drawn wavy hair sheet (`sheet2_back_hair.png`), scaled & aligned cleanly to 1.jpg's
    # exact crown (855, 136) and full curl span (x=385..1325, y=136..1065), color-matched to 1.jpg's lavender hue,
    # with ZERO crop cuts and ZERO `hair_tuck` barcode dilation! Even under +-30 deg extreme head sway,
    # real unbroken feathery wavy hair curls emerge smoothly behind the folding fan, shoulders, and cloak!
    s2_im = Image.fromarray(s2_raw, mode="RGBA")
    # Raw s2 fg bbox: x=184..668 (cx=426, w=484), y=50..609 (h=559).
    # Scale to match 1.jpg's exact 2K hair width (~930px -> sx=1.92) & height (~920px -> sy=1.65), anchored at crown (858, 136)!
    s2_scaled_w = int(round(s2_im.width * 1.92))
    s2_scaled_h = int(round(s2_im.height * 1.65))
    s2_res = s2_im.resize((s2_scaled_w, s2_scaled_h), Image.Resampling.LANCZOS)
    # Lightly sharpen RGB channels for crisp 2K linework
    s2_rgb_sharp = s2_res.convert("RGB").filter(ImageFilter.UnsharpMask(radius=1.2, percent=80, threshold=3))
    s2_a_ch = s2_res.split()[3]
    s2_res = Image.merge("RGBA", (*s2_rgb_sharp.split(), s2_a_ch))

    back_hair_base = Image.new("RGBA", (W2, H2), (0, 0, 0, 0))
    # Place raw crown (426, 50) tucked cleanly at (848, 152) so the upper dome sits 100% INSIDE 1.jpg's head contour!
    paste_x = int(round(848 - 426 * 1.92))
    paste_y = int(round(152 - 50 * 1.65))
    back_hair_base.paste(s2_res, (paste_x, paste_y))
    back_hair = np.array(back_hair_base, dtype=np.uint8)

    # Strictly tuck the upper crown of back_hair (y < 365) inside 1.jpg's real head outline so ZERO double crown dome
    # ever peeks out above/outside her real bangs & braided temple, while keeping 100% full flowing waves below y >= 340!
    head_crown_keep = binary_erosion(fg | (yy >= 375), iterations=3)
    upper_taper = np.clip((yy.astype(np.float32) - 315.0) / 70.0, 0.0, 1.0)
    crown_mask = np.where(head_crown_keep, 1.0, upper_taper)
    crown_mask = gaussian_filter(crown_mask, sigma=2.0)
    back_hair[:, :, 3] = np.clip(np.round(back_hair[:, :, 3].astype(np.float32) * crown_mask), 0, 255).astype(np.uint8)

    # Gently color-match s2's lavender tone to 1.jpg's exact hair palette (preserves highlights & dark ink lines!)
    d1_hair_ref = fg & (lav_score > 16.0) & (lum > 95.0) & (lum < 210.0) & (yy >= 160) & (yy <= 520)
    s2_hair_ref = (back_hair[:, :, 3] > 200) & ((back_hair[:, :, 2].astype(np.float32) - back_hair[:, :, 0].astype(np.float32)) > 16.0)
    if np.any(d1_hair_ref) and np.any(s2_hair_ref):
        bh_f = back_hair[:, :, :3].astype(np.float32)
        for c in range(3):
            m_src = float(bh_f[s2_hair_ref, c].mean())
            m_dst = float(d1[d1_hair_ref, c].mean())
            bh_f[:, :, c] = np.clip(bh_f[:, :, c] + (m_dst - m_src) * 0.55, 0.0, 255.0)
        back_hair[:, :, :3] = np.round(bh_f).astype(np.uint8)

    # Keep small solid neck-behind-hair fill strictly behind head/neck so zero background peeks under chin
    neck_hair_fill = (
        (yy >= 200) & (yy <= 520) & (xx >= 740) & (xx <= 980) & (back_hair[:, :, 3] < 200) &
        (np.hypot((xx - 860.0) / 118.0, (yy - 360.0) / 155.0) < 1.0)
    )
    back_hair[neck_hair_fill] = [132, 128, 212, 255]

    # =========================================================================
    # 3. TRUE 4x NATIVE HD FACIAL KIT PIXEL-LOCKED TO 1.jpg's EXACT LANDMARKS!
    # =========================================================================
    eR_cx, eR_cy = 407.0, 170.0
    eL_cx, eL_cy = 454.0, 163.5
    # Along the -7.2 deg tilted facial midline from eye-midpoint (430.5, 166.75) toward chin tip (433.5, 220),
    # nose sits right at (431.5, 180.5) (matching 1.jpg cleanly midway between eyes & mouth!) and mouth at (434.0, 197.5).
    m_cx, m_cy = 434.0, 197.5
    HEAD_TILT_CCW = 7.2

    eye_pack = extract_hd_eye_pack(hd_master, hd_starry)
    face_pack = extract_hd_brows_nose_mouth_blush(hd_master, hd_starry)

    S_EYE_X = 0.236
    S_EYE_Y = 0.244

    hq_parts = {}

    def map_eye_part_tilted(im, rel_hd, ecx, ecy, sx=S_EYE_X, sy=S_EYE_Y, tilt_deg=HEAD_TILT_CCW):
        dx_hd, dy_hd, w_hd, h_hd = rel_hd
        # Center of this sub-part relative to iris center in logical coords (before head tilt)
        cx_rel = (dx_hd + w_hd * 0.5) * sx
        cy_rel = (dy_hd + h_hd * 0.5) * sy
        # Rotate offset around iris center by -tilt_deg in screen coords (Y-down -> CCW is -angle)
        rad = math.radians(-tilt_deg)
        rx = cx_rel * math.cos(rad) - cy_rel * math.sin(rad)
        ry = cx_rel * math.sin(rad) + cy_rel * math.cos(rad)
        # Rotate the 4x HD texture itself cleanly!
        im_rot = rotate_hq_part(im, tilt_deg)
        # Compute logical size proportional to rotated image's expansion ratio
        scale_w = (im_rot.width / max(1, im.width)) * w_hd * sx
        scale_h = (im_rot.height / max(1, im.height)) * h_hd * sy
        w_l = max(2, int(round(scale_w)))
        h_l = max(2, int(round(scale_h)))
        x_l = int(round(ecx + rx - scale_w * 0.5))
        y_l = int(round(ecy + ry - scale_h * 0.5))
        return im_rot, {"x": x_l, "y": y_l, "w": w_l, "h": h_l}

    for side, (ecx, ecy) in [("R", (eR_cx, eR_cy)), ("L", (eL_cx, eL_cy))]:
        ep = eye_pack[side]
        hq_parts[f"eye_{side}_sclera"] = map_eye_part_tilted(*ep["sclera"], ecx, ecy)
        hq_parts[f"eye_{side}_iris"] = map_eye_part_tilted(*ep["iris"], ecx, ecy)
        hq_parts[f"eye_{side}_highlight_sub"] = map_eye_part_tilted(*ep["hl_sub"], ecx, ecy)
        hq_parts[f"eye_{side}_highlight_main"] = map_eye_part_tilted(*ep["hl_main"], ecx, ecy)
        hq_parts[f"eye_{side}_starry"] = map_eye_part_tilted(*ep["starry"], ecx, ecy)
        hq_parts[f"eye_{side}_lashes_lower"] = map_eye_part_tilted(*ep["lashes_l"], ecx, ecy)
        hq_parts[f"eye_{side}_lashes_upper"] = map_eye_part_tilted(*ep["lashes_u"], ecx, ecy)
        hq_parts[f"eye_{side}_crease"] = map_eye_part_tilted(*ep["crease"], ecx, ecy)
        # Refined delicate closed-eye lashes (gentle baseline arch -> peaceful Sleepy + cheerful Wink!)
        cl_w, cl_h = 26.0, 14.0
        cl_im = rotate_hq_part(make_eye_closed_hq(cl_w, cl_h, is_left=(side == "L")), HEAD_TILT_CCW)
        cw_eff = cl_w * (cl_im.width / max(1.0, cl_w * 4.0))
        ch_eff = cl_h * (cl_im.height / max(1.0, cl_h * 4.0))
        hq_parts[f"eye_{side}_closed"] = (
            cl_im,
            {"x": int(round(ecx - cw_eff * 0.5)), "y": int(round(ecy - ch_eff * 0.5 + 1.0)),
             "w": max(2, int(round(cw_eff))), "h": max(2, int(round(ch_eff)))}
        )

    def _tilted_box(im, cx, cy, base_w, base_h, tilt_deg=HEAD_TILT_CCW):
        im_r = rotate_hq_part(im, tilt_deg)
        ew = base_w * (im_r.width / max(1, im.width))
        eh = base_h * (im_r.height / max(1, im.height))
        return im_r, {
            "x": int(round(cx - ew * 0.5)),
            "y": int(round(cy - eh * 0.5)),
            "w": max(2, int(round(ew))),
            "h": max(2, int(round(eh))),
        }

    # Brows (real 4x HD hand-drawn brows tilted +7.2 deg, pixel-locked onto 1.jpg's exact brow positions!)
    bL_im, (_, _, bL_w, bL_h) = face_pack["brow_L"]
    bR_im, _ = face_pack["brow_R"]
    hq_parts["brow_L"] = _tilted_box(bL_im, 452.5, 142.0, bL_w * S_EYE_X * 0.96, bL_h * S_EYE_Y * 0.96)
    hq_parts["brow_R"] = _tilted_box(bR_im, 402.5, 149.0, bL_w * S_EYE_X * 0.96, bL_h * S_EYE_Y * 0.96)

    # Blush (real 4x HD anime diagonal hatch blush!)
    blL_im, (_, _, bl_w, bl_h) = face_pack["blush_L"]
    blR_im, _ = face_pack["blush_R"]
    hq_parts["blush_L"] = _tilted_box(blL_im, 458.5, 178.0, bl_w * S_EYE_X * 0.95, bl_h * S_EYE_Y * 0.95)
    hq_parts["blush_R"] = _tilted_box(blR_im, 404.0, 185.0, bl_w * S_EYE_X * 0.95, bl_h * S_EYE_Y * 0.95)

    # Nose (real 4x HD nose dot raised cleanly to y=180.5 matching 1.jpg's exact nose-to-mouth spacing!)
    nose_im, (_, _, n_w, n_h) = face_pack["nose"]
    hq_parts["nose"] = _tilted_box(nose_im, 431.5, 180.5, n_w * S_EYE_X * 1.05, n_h * S_EYE_Y * 1.05, tilt_deg=0.0)

    # Closed gentle smile (real 4x HD hand-drawn smile matched to 1.jpg's exact ~20px logical smile!)
    mc_im, (_, _, mc_w, mc_h) = face_pack["mouth_closed"]
    hq_parts["mouth_closed"] = _tilted_box(mc_im, m_cx, m_cy, mc_w * S_EYE_X * 1.08, mc_h * S_EYE_Y * 1.08, tilt_deg=6.0)

    # Glossy adorable anime O-mouth (real 4x HD from hd_head_pout_starry!)
    mp_im, (_, _, mp_w, mp_h) = face_pack["mouth_pout"]
    hq_parts["mouth_pout"] = _tilted_box(mp_im, m_cx, m_cy + 0.5, mp_w * S_EYE_X * 0.90, mp_h * S_EYE_Y * 0.90, tilt_deg=5.0)

    # Soft pastel hand-drawn-style open-mouth kit (tilted +6 deg!)
    om_w, om_h = 19.0, 12.5
    om_kit = make_open_mouth_kit_hq(om_w, om_h)
    for k_src, k_dst in [("cavity", "mouth_cavity"), ("tongue", "mouth_tongue"), ("teeth", "mouth_teeth"), ("lip_open", "mouth_lip_open")]:
        hq_parts[k_dst] = _tilted_box(om_kit[k_src], m_cx, m_cy + 1.0, om_w, om_h, tilt_deg=6.0)

    # =========================================================================
    # 4. EMIT ALL 41 TRUE-2K / 4x-HD PARTS + RIG.JSON (schema:2, ?v6)
    # =========================================================================
    parts_spec = [
        ("back_hair", "Back Hair (2K Wavy Lavender)", "2K 波浪紫发后发", "hair", "2k", back_hair, [432, 125], 16, 14, None, 1.0, True),
        ("body_inner", "Continuous 2K Gown & Cloak (Zero-Seam Mesh)", "2K 完整新中式长裙与连体披风", "body", "2k", body_inner, [432, 232], 24, 40, None, 1.0, True),
        ("neck_shadow", "Dynamic Chin Shadow", "动态下颌颈影", "body", "2k", neck_shadow, [432, 224], 6, 4, "body_inner", 1.0, True),
        ("arm_R", "Right Hand & Floral Folding Fan (2K)", "2K 右手与紫花折扇", "body", "2k", arm_R, [266, 344], 10, 14, None, 1.0, True),
        ("arm_L", "Swinging Clasp Handbag & Gold Chains (2K)", "2K 绣花手包与金链", "body", "2k", arm_L, [619, 492], 10, 14, None, 1.0, True),
        ("ear_R", "Right 2K Earring", "2K 右耳饰", "head", "2k", ear_R, [395, 200], 4, 4, None, 1.0, True),
        ("face_base", "Clean 2K Porcelain Face", "2K 无耳纯底脸", "head", "2k", face_base, [432, 215], 14, 14, None, 1.0, True),
        ("blush_R", "Right Cheek Blush (4x HD)", "右颊手绘红晕", "face", "hq", "blush_R", [404, 185], 4, 4, None, 0.88, True),
        ("blush_L", "Left Cheek Blush (4x HD)", "左颊手绘红晕", "face", "hq", "blush_L", [459, 178], 4, 4, None, 0.88, True),
        ("nose", "Nose Tip (4x HD)", "鼻尖高光", "face", "hq", "nose", [431.5, 180.5], 2, 2, None, 1.0, True),
        ("eye_R_sclera", "Right Eye Sclera (4x HD)", "右眼白（遮罩）", "face", "hq", "eye_R_sclera", [eR_cx, eR_cy], 8, 4, None, 1.0, True),
        ("eye_L_sclera", "Left Eye Sclera (4x HD)", "左眼白（遮罩）", "face", "hq", "eye_L_sclera", [eL_cx, eL_cy], 8, 4, None, 1.0, True),
        ("eye_R_iris", "Right Iris (4x HD)", "右紫罗兰虹膜", "face", "hq", "eye_R_iris", [eR_cx, eR_cy], 6, 6, "eye_R_sclera", 1.0, True),
        ("eye_L_iris", "Left Iris (4x HD)", "左紫罗兰虹膜", "face", "hq", "eye_L_iris", [eL_cx, eL_cy], 6, 6, "eye_L_sclera", 1.0, True),
        ("eye_R_highlight_sub", "Right Eye Sub-Highlight (4x HD)", "右眼下反光", "face", "hq", "eye_R_highlight_sub", [eR_cx, eR_cy], 4, 4, "eye_R_sclera", 1.0, True),
        ("eye_L_highlight_sub", "Left Eye Sub-Highlight (4x HD)", "左眼下反光", "face", "hq", "eye_L_highlight_sub", [eL_cx, eL_cy], 4, 4, "eye_L_sclera", 1.0, True),
        ("eye_R_highlight_main", "Right Eye Main Catchlight (4x HD)", "右眼主高光", "face", "hq", "eye_R_highlight_main", [eR_cx, eR_cy], 4, 4, "eye_R_sclera", 1.0, True),
        ("eye_L_highlight_main", "Left Eye Main Catchlight (4x HD)", "左眼主高光", "face", "hq", "eye_L_highlight_main", [eL_cx, eL_cy], 4, 4, "eye_L_sclera", 1.0, True),
        ("eye_R_starry", "Right Starry Eye Overlay (4x HD)", "右星星眼叠层", "face", "hq", "eye_R_starry", [eR_cx, eR_cy], 4, 4, "eye_R_sclera", 1.0, True),
        ("eye_L_starry", "Left Starry Eye Overlay (4x HD)", "左星星眼叠层", "face", "hq", "eye_L_starry", [eL_cx, eL_cy], 4, 4, "eye_L_sclera", 1.0, True),
        ("eye_R_lashes_lower", "Right Lower Eyelash (4x HD)", "右下睫毛", "face", "hq", "eye_R_lashes_lower", [eR_cx, eR_cy], 6, 2, None, 1.0, True),
        ("eye_L_lashes_lower", "Left Lower Eyelash (4x HD)", "左下睫毛", "face", "hq", "eye_L_lashes_lower", [eL_cx, eL_cy], 6, 2, None, 1.0, True),
        ("eye_R_lashes_upper", "Right Upper Eyelash (4x HD)", "右上睫毛", "face", "hq", "eye_R_lashes_upper", [eR_cx, eR_cy], 8, 4, None, 1.0, True),
        ("eye_L_lashes_upper", "Left Upper Eyelash (4x HD)", "左上睫毛", "face", "hq", "eye_L_lashes_upper", [eL_cx, eL_cy], 8, 4, None, 1.0, True),
        ("eye_R_crease", "Right Eyelid Crease (4x HD)", "右双眼皮褶", "face", "hq", "eye_R_crease", [eR_cx, eR_cy], 6, 2, None, 1.0, True),
        ("eye_L_crease", "Left Eyelid Crease (4x HD)", "左双眼皮褶", "face", "hq", "eye_L_crease", [eL_cx, eL_cy], 6, 2, None, 1.0, True),
        ("eye_R_closed", "Right Closed Eye (4x HD)", "右闭眼睫毛", "face", "hq", "eye_R_closed", [eR_cx, eR_cy], 8, 4, None, 1.0, True),
        ("eye_L_closed", "Left Closed Eye (4x HD)", "左闭眼睫毛", "face", "hq", "eye_L_closed", [eL_cx, eL_cy], 8, 4, None, 1.0, True),
        ("mouth_closed", "Closed Gentle Smile (4x HD)", "闭嘴微笑线", "face", "hq", "mouth_closed", [m_cx, m_cy], 8, 3, None, 1.0, True),
        ("mouth_pout", "Glossy Anime O-Mouth (4x HD)", "嘟嘴O型嘴", "face", "hq", "mouth_pout", [m_cx, m_cy + 0.5], 6, 4, None, 1.0, True),
        ("mouth_cavity", "Open Mouth Cavity (4x HD)", "张嘴口腔（遮罩）", "face", "hq", "mouth_cavity", [m_cx, m_cy + 1.0], 8, 6, None, 1.0, True),
        ("mouth_tongue", "Tongue (4x HD)", "粉嫩舌头", "face", "hq", "mouth_tongue", [m_cx, m_cy + 1.0], 6, 4, "mouth_cavity", 1.0, True),
        ("mouth_teeth", "Upper Teeth (4x HD)", "珍珠上排牙", "face", "hq", "mouth_teeth", [m_cx, m_cy + 1.0], 6, 3, "mouth_cavity", 1.0, True),
        ("mouth_lip_open", "Open Lip Contour (4x HD)", "张嘴唇线", "face", "hq", "mouth_lip_open", [m_cx, m_cy + 1.0], 8, 6, None, 1.0, True),
        ("brow_R", "Right Eyebrow (4x HD)", "右眉毛", "face", "hq", "brow_R", [402, 147], 6, 2, None, 1.0, True),
        ("brow_L", "Left Eyebrow (4x HD)", "左眉毛", "face", "hq", "brow_L", [452, 140], 6, 2, None, 1.0, True),
        ("hair_side_R", "Right Side Hair Lock (2K)", "2K 右鬓碎发", "hair", "2k", hair_side_R, [388, 165], 8, 14, None, 1.0, True),
        ("hair_side_L", "Left Side Hair & Chest Braid (2K)", "2K 左鬓与胸前麻花辫", "hair", "2k", hair_side_L, [486, 155], 10, 20, None, 1.0, True),
        ("ear_L", "Left 2K Ear & Earring", "2K 左耳与耳饰", "head", "2k", ear_L, [478, 178], 4, 4, None, 1.0, True),
        ("hair_bangs", "Front Bangs (2K)", "2K 前额刘海", "hair", "2k", hair_bangs, [430, 125], 12, 10, None, 1.0, True),
        ("hair_bangs_beret", "Tilted Qwen Emblem Beret (2K)", "2K 千问徽章贝雷帽", "hair", "2k", hair_bangs_beret, [380, 108], 10, 10, None, 1.0, True),
    ]

    rig_parts = []
    sanity_2k = np.full((H2, W2, 4), [245, 248, 255, 255], dtype=np.uint8)
    skip_neutral = {"eye_R_closed", "eye_L_closed", "eye_R_starry", "eye_L_starry",
                    "mouth_pout", "mouth_cavity", "mouth_tongue", "mouth_teeth", "mouth_lip_open"}

    for idx, (pid, name_en, name_zh, group, kind, src_obj, pivot, gx, gy, clip_to, opacity, vis) in enumerate(parts_spec):
        out_png = PARTS_DIR / f"{pid}.png"
        if kind == "2k":
            bounds = save_2k_part(src_obj, out_png)
            if pid not in skip_neutral:
                sanity_2k = alpha_over(sanity_2k, src_obj, opacity)
        else:
            im_hq, bounds = hq_parts[src_obj]
            im_hq.save(out_png)
            if pid not in skip_neutral:
                x2, y2, w2, h2 = bounds["x"] * 2, bounds["y"] * 2, bounds["w"] * 2, bounds["h"] * 2
                res = np.array(im_hq.resize((w2, h2), Image.Resampling.LANCZOS), dtype=np.uint8)
                layer = np.zeros((H2, W2, 4), dtype=np.uint8)
                x2e, y2e = min(W2, x2 + w2), min(H2, y2 + h2)
                layer[y2:y2e, x2:x2e] = res[:y2e - y2, :x2e - x2]
                sanity_2k = alpha_over(sanity_2k, layer, opacity)

        part_meta = {
            "id": pid,
            "name": name_en,
            "nameZh": name_zh,
            "group": group,
            "zIndex": idx,
            "pivot": [round(float(pivot[0]), 2), round(float(pivot[1]), 2)],
            "meshCols": gx,
            "meshRows": gy,
            "src": f"./characters/ziyun/parts/{pid}.png?{ASSET_VER}",
            "bounds": bounds,
            "visible": vis,
            "opacity": opacity,
        }
        if clip_to:
            part_meta["clipBy"] = clip_to
        rig_parts.append(part_meta)

    rig_manifest = {
        "schema": 2,
        "modelName": "千问酱 Qwen-chan · True-2K + 4x Native HD Live2D v6",
        "version": "6.0.0-2k-hd",
        "canvasWidth": W,
        "canvasHeight": H,
        "headPivot": [432.0, 215.0],
        "neckPivot": [432.0, 232.0],
        "eyeLCenter": [round(eL_cx, 2), round(eL_cy, 2)],
        "eyeRCenter": [round(eR_cx, 2), round(eR_cy, 2)],
        "mouthCenter": [round(m_cx, 2), round(m_cy, 2)],
        "parts": rig_parts,
    }
    (OUT_DIR / "rig.json").write_text(json.dumps(rig_manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Crisp 2K square avatar crop centered on her head & beret!
    av_crop = Image.fromarray(sanity_2k[70:610, 594:1134, :3]).resize((256, 256), Image.Resampling.LANCZOS)
    av_crop.save(OUT_DIR / "avatar.png")

    # =========================================================================
    # 5. GENERATE COMPREHENSIVE VISUAL AUDIT SHEETS (PARTS + FACE COMPARISON!)
    # =========================================================================
    # 5A. Structural Split Audit (back_hair, body_inner, arm_R, arm_L, front_hair+beret, face_base)
    bg_chk = np.full((H2, W2, 4), [235, 240, 250, 255], dtype=np.uint8)
    front_hair_all = alpha_over(alpha_over(alpha_over(alpha_over(bg_chk, hair_side_R), hair_side_L), hair_bangs), hair_bangs_beret)
    tiles = [
        ("back_hair", alpha_over(bg_chk, back_hair)),
        ("body_inner", alpha_over(bg_chk, body_inner)),
        ("arm_R", alpha_over(bg_chk, arm_R)),
        ("arm_L", alpha_over(bg_chk, arm_L)),
        ("front_hair+beret", front_hair_all),
        ("v6_full_comp", sanity_2k),
    ]
    tw, th = 432, 576
    sheet = Image.new("RGB", (tw * 3, th * 2), (240, 244, 252))
    dr = ImageDraw.Draw(sheet)
    for i, (lbl, arr) in enumerate(tiles):
        im_t = Image.fromarray(arr[:, :, :3]).resize((tw, th), Image.Resampling.LANCZOS)
        ox, oy = (i % 3) * tw, (i // 3) * th
        sheet.paste(im_t, (ox, oy))
        dr.rectangle([ox + 8, oy + 8, ox + 170, oy + 32], fill=(20, 24, 42))
        dr.text((ox + 14, oy + 14), lbl, fill=(255, 255, 255))
    sheet.save(SCRATCH_DIR / "v6_parts_audit.png")

    # 5B. Close-up 2K Face & Shoulders Comparison: Original 1.jpg vs v6 Neutral Composite!
    box = (580, 80, 1140, 740)  # 560 x 660 at 1:1 native 2K!
    c_orig = Image.fromarray(alpha_over(bg_chk, d1)[box[1]:box[3], box[0]:box[2], :3])
    c_v6 = Image.fromarray(sanity_2k[box[1]:box[3], box[0]:box[2], :3])
    # Also render 50/50 overlay to check sub-pixel alignment!
    ov_arr = ((np.array(c_orig, dtype=np.float32) * 0.5 + np.array(c_v6, dtype=np.float32) * 0.5)).astype(np.uint8)
    face_cmp = Image.new("RGB", (560 * 3, 660))
    face_cmp.paste(c_orig, (0, 0))
    face_cmp.paste(c_v6, (560, 0))
    face_cmp.paste(Image.fromarray(ov_arr), (560 * 2, 0))
    face_cmp.save(SCRATCH_DIR / "v6_face_vs_1jpg.png")

    print(f"Emitted {len(rig_parts)} True-2K / 4x-HD parts ({ASSET_VER}) to {OUT_DIR}")
    print("Saved v6_parts_audit.png and v6_face_vs_1jpg.png!")


if __name__ == "__main__":
    main()
