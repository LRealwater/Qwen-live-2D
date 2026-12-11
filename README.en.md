<div align="center">

<p>
  <a href="./README.md">简体中文</a> ·
  <strong>English</strong>
</p>

# Qwen-live-2D (Qwen-chan Live2D Studio)

**True-2K / 4× HD 41-Part Live2D Rig · Zero-SDK WebGL2 · 6-Part Physics · Local ARKit 52 Face Tracking**

<p>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/Code-AGPL--3.0-10b981?style=for-the-badge" alt="AGPL-3.0 License" /></a>
  <a href="./public/characters/ziyun/NOTICE.md"><img src="https://img.shields.io/badge/Character-Qwen--chan%20Fanart-7c3aed?style=for-the-badge" alt="Qwen-chan Fanart" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio"><img src="https://img.shields.io/badge/Based%20on-LangCore%20Live2D%20Studio-2557D6?style=for-the-badge" alt="Upstream Credit" /></a>
</p>

<p>
  <img src="./docs/qwen-preview-v37-open.png" alt="Qwen-live-2D Studio Preview" width="96%" />
</p>

</div>

> **Upstream Attribution & Modification Notice (AGPL-3.0)**
>
> This repository ([`LRealwater/Qwen-live-2D`](https://github.com/LRealwater/Qwen-live-2D)) is a **modified derivative project** based on [**LangCore Live2D Studio**](https://github.com/Misakago/langcore-live2d-studio) by **Misakago / LangCore Tech** (modified in **2026**). All source code and modifications remain licensed under **GNU AGPL-3.0**.

---

## ✨ Highlights

- **True-2K Body + Native 4× HD Facial Kit (41 Parts)**: Custom extraction pipeline ([`scripts/recipes/ziyun_2k_extract.py`](./scripts/recipes/ziyun_2k_extract.py)) featuring a single unbroken `24×40` zero-seam garment & cloak mesh (`body_inner`), full continuous wavy lavender back hair (`back_hair`), pixel-locked artist-inpainted bodice behind the chest braid, and crisp 4× HD facial parts across 8 refined expressions + AIUEO vowels.
- **6-Part Zero-Tear 2.5D Physics**: Gravity-pendulum handbag sway (`arm_L`), breath-linked folding fan flutter (`arm_R`), top-locked dangling earrings, 2.5D beret parallax, layered hair damping, and luminous eye-catchlight bounce.
- **Resting Head-Roll Calibration & 5-Zone Click Interactions**: Configurable `render.headRestRollDeg` (~4.5° natural tilt) and interactive click reactions on headpat, cheek, folding fan, handbag, and emblem.
- **100% Local Browser Runtime**: Zero proprietary SDKs, WebGL2 hardware stencil masking & 4×4 Cubic Bézier FFD, plus offline MediaPipe ARKit 52 face tracking.

<p align="center">
  <img src="./docs/qwen-expressions-v37.png" alt="Qwen-chan 8 Expressions Showcase" width="96%" />
</p>

## 🚀 Quick Start

```bash
git clone https://github.com/LRealwater/Qwen-live-2D.git
cd Qwen-live-2D
npm install
npm run dev
```

## 🐾 Windows Desktop Pet Mode

Includes a transparent, frameless, always-on-top Windows desktop pet shell ([`desktop-pet/qwen_pet.py`](./desktop-pet/qwen_pet.py)) with dynamic per-pixel Win32 click-through, global desktop gaze tracking, **offline 30 FPS webcam face tracking** (with neutral pose calibration), 5-zone click interactions, drag/scroll-resize, and a System Tray menu:

- **Portable No-Install Build (Windows 10/11)**: Download **`Qwen-live-2D-DesktopPet-Win64.zip`** from **[GitHub Releases](https://github.com/LRealwater/Qwen-live-2D/releases)**, extract all files, and double-click **`QwenPet.exe`** (no Python or Node.js required).
- **Run from Source / Build Your Own `.exe`**:
  ```bash
  npm run build
  pip install -r desktop-pet/requirements.txt
  python desktop-pet/qwen_pet.py
  # Or build the standalone portable zip:
  powershell -ExecutionPolicy Bypass -File desktop-pet/build_pet_exe.ps1
  ```
  Or double-click **`启动千问酱桌宠.vbs`** for a silent, no-console launch.

## 🎥 Video Calls & OBS Streaming

Add a Browser Source in OBS pointing to `http://127.0.0.1:5173/?obs=1&char=ziyun&zoom=1.25&panY=-0.18` (native alpha transparent background), then start **OBS Virtual Camera** to use Qwen-chan in Zoom, Teams, or Tencent Meeting.

## 📜 Licenses & Credits

- **Upstream Engine**: Built upon [**Misakago/langcore-live2d-studio**](https://github.com/Misakago/langcore-live2d-studio) (**GNU AGPL-3.0**, see [`./LICENSE`](./LICENSE)).
- **Qwen-chan (`ziyun`) Pack**: Non-commercial community fan-art for personal learning & showcase only; not affiliated with Alibaba Cloud / Qwen (see [`./public/characters/ziyun/NOTICE.md`](./public/characters/ziyun/NOTICE.md)).
- **Upstream Assets**: Original LangCore / dafeiyu assets remain unmodified under their original **CC BY-NC-ND 4.0** license ([`./ASSETS_LICENSE.md`](./ASSETS_LICENSE.md)); MediaPipe binaries remain under **Apache-2.0**.
