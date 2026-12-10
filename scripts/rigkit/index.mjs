import fs from 'fs';
import path from 'path';
import { PNG } from 'pngjs';

export function clamp(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

export function smoothstep(e0, e1, x) {
  const t = clamp((x - e0) / (e1 - e0 || 1e-6), 0, 1);
  return t * t * (3 - 2 * t);
}

export function interpPiecewise(y, pts) {
  if (y <= pts[0][0]) return pts[0][1];
  for (let i = 1; i < pts.length; i++) {
    if (y <= pts[i][0]) {
      const t = (y - pts[i - 1][0]) / (pts[i][0] - pts[i - 1][0]);
      return pts[i - 1][1] + (pts[i][1] - pts[i - 1][1]) * t;
    }
  }
  return pts[pts.length - 1][1];
}

export function createEmpty(w, h) {
  const p = new PNG({ width: w, height: h });
  p.data.fill(0);
  return p;
}

export function loadRequiredPng(dir, filename, expectedW, expectedH) {
  const full = path.join(dir, filename);
  if (!fs.existsSync(full)) {
    throw new Error(`Missing required source sheet: ${full}`);
  }
  const png = PNG.sync.read(fs.readFileSync(full));
  if (expectedW && expectedH && (png.width !== expectedW || png.height !== expectedH)) {
    throw new Error(`Expected ${expectedW}x${expectedH} for ${filename}, got ${png.width}x${png.height}`);
  }
  return png;
}

/**
 * Validate all required source files BEFORE touching any output directory.
 * Guarantees idempotent, non-destructive runs (P0 fix: never delete published parts on missing input).
 */
export function assertSourcesExist(srcDir, requiredFiles) {
  const missing = requiredFiles.filter((f) => !fs.existsSync(path.join(srcDir, f)));
  if (missing.length > 0) {
    throw new Error(
      `Source directory "${srcDir}" is missing ${missing.length} required sheet(s): ${missing.join(', ')}. Existing published assets were NOT modified.`
    );
  }
}

/**
 * Pure Chroma-Green Key (#00FF00) with smooth anti-aliased alpha & 2-pass green despill.
 */
export function chromaKeyGreen(src) {
  const W = src.width;
  const H = src.height;
  const NPX = W * H;
  const out = createEmpty(W, H);
  const keyMask = new Uint8Array(NPX);

  for (let p = 0; p < NPX; p++) {
    const i = p * 4;
    let r = src.data[i];
    let g = src.data[i + 1];
    let b = src.data[i + 2];
    const maxRB = r > b ? r : b;
    const greenness = g - maxRB;
    if (greenness >= 58 && g >= 135) {
      keyMask[p] = 1;
      continue;
    }
    let a = 255;
    if (greenness > 14 && g > 70) {
      const k = smoothstep(14, 58, greenness);
      a = Math.round(255 * (1 - k));
      if (a <= 4) {
        keyMask[p] = 1;
        continue;
      }
      const limitG = Math.min(g, Math.round(maxRB * 0.98 + 4));
      g = Math.round(g * (1 - k * 0.92) + limitG * (k * 0.92));
      if (a < 235) {
        const af = a / 255;
        g = clamp(Math.round((g - 255 * (1 - af) * 0.55) / Math.max(0.25, af)), 0, maxRB + 6);
      }
    }
    out.data[i] = r;
    out.data[i + 1] = g;
    out.data[i + 2] = b;
    out.data[i + 3] = a;
  }

  for (let y = 1; y < H - 1; y++) {
    for (let x = 1; x < W - 1; x++) {
      const p = y * W + x;
      const i = p * 4;
      if (out.data[i + 3] === 0) continue;
      let touchesBg = false;
      for (let dy = -1; dy <= 1 && !touchesBg; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          if (keyMask[(y + dy) * W + (x + dx)]) {
            touchesBg = true;
            break;
          }
        }
      }
      if (touchesBg) {
        const r = out.data[i];
        const g = out.data[i + 1];
        const b = out.data[i + 2];
        const maxRB = r > b ? r : b;
        if (g > maxRB + 4) {
          out.data[i + 1] = Math.round(maxRB + (g - maxRB) * 0.25);
        }
      }
    }
  }
  return out;
}

/**
 * Atomic pack writer: stages parts, avatar, and schema:2 rig.json into a temporary directory,
 * verifies every referenced PNG exists, and swaps into targetDir atomically.
 */
export function createAtomicPackWriter(targetDir, packId, width, height) {
  const parentDir = path.dirname(targetDir);
  fs.mkdirSync(parentDir, { recursive: true });
  const stageDir = path.join(parentDir, `.${packId}.staging.${process.pid}.${Date.now()}`);
  const stagePartsDir = path.join(stageDir, 'parts');
  fs.mkdirSync(stagePartsDir, { recursive: true });

  const partsMeta = [];
  const compositePng = createEmpty(width, height);
  let nextZ = 0;

  function cropAndSave(png, id, pad = 2) {
    let minX = width, minY = height, maxX = -1, maxY = -1;
    for (let y = 0; y < height; y++) {
      for (let x = 0; x < width; x++) {
        if (png.data[(y * width + x) * 4 + 3] > 6) {
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
        }
      }
    }
    if (maxX < minX || maxY < minY) {
      minX = Math.floor(width / 2) - 1;
      minY = Math.floor(height / 4) - 1;
      maxX = minX + 3;
      maxY = minY + 3;
    }
    const x0 = Math.max(0, minX - pad);
    const y0 = Math.max(0, minY - pad);
    const x1 = Math.min(width - 1, maxX + pad);
    const y1 = Math.min(height - 1, maxY + pad);
    const cw = Math.max(2, x1 - x0 + 1);
    const ch = Math.max(2, y1 - y0 + 1);
    const cropped = new PNG({ width: cw, height: ch });
    for (let y = 0; y < ch; y++) {
      for (let x = 0; x < cw; x++) {
        const si = ((y0 + y) * width + (x0 + x)) * 4;
        const di = (y * cw + x) * 4;
        cropped.data[di] = png.data[si];
        cropped.data[di + 1] = png.data[si + 1];
        cropped.data[di + 2] = png.data[si + 2];
        cropped.data[di + 3] = png.data[si + 3];
      }
    }
    fs.writeFileSync(path.join(stagePartsDir, `${id}.png`), PNG.sync.write(cropped));
    return { x: x0, y: y0, w: cw, h: ch };
  }

  function registerPart({
    id, name, nameZh, group, png, pivotPx, meshCols = 8, meshRows = 8,
    clipBy, opacity = 1, visible = true, includeInSanity = true,
  }) {
    const bounds = cropAndSave(png, id, 2);
    const meta = {
      id,
      name,
      nameZh,
      group,
      zIndex: nextZ++,
      pivot: [Number(pivotPx[0].toFixed(2)), Number(pivotPx[1].toFixed(2))],
      meshCols,
      meshRows,
      src: `./characters/${packId}/parts/${id}.png`,
      bounds,
      visible,
      opacity,
    };
    if (clipBy) meta.clipBy = clipBy;
    partsMeta.push(meta);
    if (includeInSanity && visible && opacity > 0) {
      for (let i = 0; i < width * height * 4; i += 4) {
        const sa = (png.data[i + 3] / 255) * opacity;
        if (sa <= 0.001) continue;
        const da = compositePng.data[i + 3] / 255;
        const oa = sa + da * (1 - sa);
        compositePng.data[i] = Math.round((png.data[i] * sa + compositePng.data[i] * da * (1 - sa)) / oa);
        compositePng.data[i + 1] = Math.round((png.data[i + 1] * sa + compositePng.data[i + 1] * da * (1 - sa)) / oa);
        compositePng.data[i + 2] = Math.round((png.data[i + 2] * sa + compositePng.data[i + 2] * da * (1 - sa)) / oa);
        compositePng.data[i + 3] = Math.round(oa * 255);
      }
    }
  }

  function writeAvatar(avatarPng) {
    fs.writeFileSync(path.join(stageDir, 'avatar.png'), PNG.sync.write(avatarPng));
  }

  function commit(manifestHeader, sanityOutPath = null) {
    const sortedParts = [...partsMeta].sort((a, b) => a.zIndex - b.zIndex);
    const rig = {
      schema: 2,
      ...manifestHeader,
      canvasWidth: width,
      canvasHeight: height,
      parts: sortedParts,
    };
    fs.writeFileSync(path.join(stageDir, 'rig.json'), JSON.stringify(rig, null, 2));

    // Verify all parts exist before swapping
    for (const p of sortedParts) {
      const f = path.join(stagePartsDir, `${p.id}.png`);
      if (!fs.existsSync(f)) throw new Error(`Staging verification failed: missing ${f}`);
    }

    if (fs.existsSync(targetDir)) {
      const backupDir = path.join(parentDir, `.${packId}.backup.${process.pid}.${Date.now()}`);
      fs.renameSync(targetDir, backupDir);
      try {
        fs.renameSync(stageDir, targetDir);
      } catch (err) {
        fs.renameSync(backupDir, targetDir);
        throw err;
      }
      fs.rmSync(backupDir, { recursive: true, force: true });
    } else {
      fs.renameSync(stageDir, targetDir);
    }

    if (sanityOutPath) {
      fs.writeFileSync(sanityOutPath, PNG.sync.write(compositePng));
    }
    return rig;
  }

  function abort() {
    if (fs.existsSync(stageDir)) {
      fs.rmSync(stageDir, { recursive: true, force: true });
    }
  }

  return { registerPart, writeAvatar, commit, abort };
}
