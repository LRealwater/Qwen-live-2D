<div align="center">

<p>
  <strong>简体中文</strong> ·
  <a href="./README.en.md">English</a>
</p>

# Qwen-live-2D（千问酱 Live2D Studio）

**真 2K / 4× HD 像素级拆件 · 零官方 SDK 自研 WebGL2 · 6 部位柔顺物理 · 本地 ARKit 52 实时面捕**

<p>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/Code-AGPL--3.0-10b981?style=for-the-badge" alt="AGPL-3.0 License" /></a>
  <a href="./public/characters/ziyun/NOTICE.md"><img src="https://img.shields.io/badge/Character-Qwen--chan%20Fanart-7c3aed?style=for-the-badge" alt="Qwen-chan Fanart" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio"><img src="https://img.shields.io/badge/Based%20on-LangCore%20Live2D%20Studio-2557D6?style=for-the-badge" alt="Upstream Credit" /></a>
</p>

<p>
  <img src="./docs/qwen-preview-v37-open.png" alt="Qwen-live-2D Studio Preview" width="96%" />
</p>

</div>

> **开源来源与修改声明（AGPL-3.0）**
>
> 本项目（[`LRealwater/Qwen-live-2D`](https://github.com/LRealwater/Qwen-live-2D)）基于 **Misakago / 语核科技（LangCore）** 开源的 [**LangCore Live2D Studio**](https://github.com/Misakago/langcore-live2d-studio) 进行二次开发与深度定制（2026）。全部源代码及修改均严格遵循原仓库的 **GNU AGPL-3.0** 协议继续开源。

---

## ✨ 项目特色

### 1. 真 2K 身体 + 原生 4× HD 五官（41 层高精度拆件）
- 为 **千问酱（Qwen-chan / `ziyun`）** 量身打造的多尺度拆件管线（[`scripts/recipes/ziyun_2k_extract.py`](./scripts/recipes/ziyun_2k_extract.py)）：
  - **2K 零割裂连体衣裙（`body_inner`，`24×40` 网格）**：立领盘扣旗袍、双肩、双袖腕口、左手链环、腰结流苏、披风、百褶裙与鞋履一体化统一网格，大幅摆动 **0 撕裂、0 断层**。
  - **完整无裁切飘逸长发（`back_hair`）**：支持 ±28° 大幅摆动不露白边、不出现双头顶重影；胸前麻花辫背后采用像素级对齐补绘内衣，摆动自然不穿帮。
  - **原生 4× HD 手绘五官与 8 套精修表情**：覆盖 `默认 / 开心 / 专注 / 眨眼 / 困倦 / 害羞嘟嘴 / 惊讶 / 得意坏笑` 与 `A / I / U / E / O` 元音口型，支持高倍率特写依然锐利清晰。

<p align="center">
  <img src="./docs/qwen-expressions-v37.png" alt="Qwen-chan 8 Expressions Showcase" width="96%" />
</p>

### 2. 6 部位零割裂 2.5D 物理手感
- **刺绣手包重力钟摆**：`arm_L` 手包与底部流苏随身体惯性轻摆（限幅 ±8.3°，绝不拉裂手腕）。
- **折扇呼吸联动微摇**：`arm_R` 紫花折扇与吊坠随呼吸与情绪自然轻晃（限幅 ±5.6°）。
- **耳坠独立垂摆**：耳廓顶部锁定贴合脸颊，仅下方金色吊坠随转头惯性晃动。
- **分层发丝与贝雷帽视差**：前刘海、胸前麻花辫、大波浪后发分层阻尼 + 贝雷帽 2.5D 立体视差 + 眼瞳高光微弹。
- **优雅默认歪头角校准**：通过角色配置 `render.headRestRollDeg` 校准至约 `4.5°` 自然灵动倾角。

### 3. 5 部位点击互动 + 纯本地隐私面捕
- **5 部位精准点击反馈**：支持点击 **摸头（头顶/贝雷帽）**、**捏脸颊**、**轻点折扇**、**碰手包**、**点千问徽章**，触发柔和表情过渡、物理反应与气泡反馈。
- **零官方 SDK WebGL2 + MediaPipe ARKit 52**：纯浏览器端 60 FPS 渲染，摄像头面捕 100% 本地推理不上传任何数据，支持绿幕/透明背景与快捷键控制。

---

## 🚀 快速启动

需要 **Node.js 18+**（推荐 20+）：

```bash
git clone https://github.com/LRealwater/Qwen-live-2D.git
cd Qwen-live-2D
npm install
npm run dev
```

启动后在浏览器访问终端提示的本地地址（默认 `http://localhost:5173`）即可体验。

构建生产版本：

```bash
npm run build
```

---

## 🐾 Windows 桌面宠物版

项目已内置透明置顶桌面宠物外壳（[`desktop-pet/qwen_pet.py`](./desktop-pet/qwen_pet.py)）与 **AI 透明悬浮对话气泡**（[`desktop-pet/pet_chat.py`](./desktop-pet/pet_chat.py)），支持**无边框像素级透明悬浮**、**透明区域自动鼠标穿透**、**全屏幕眼神跟随**、**离线 60–75 FPS 摄像头面部跟踪**（PyQt6 Chromium 140+ / WASM SIMD，右键「动作模式 → 📷 摄像头面部跟踪」一键开启）、**外部 API 透明气泡对话**（极简透明输入条 + 半透明气泡流式回复，回复结束 2 秒后平滑淡出、悬停暂停淡出、支持一键回看与多轮记忆，兼容 DeepSeek / 通义千问 / OpenAI / 硅基流动 / Ollama 本地等任意 OpenAI 接口，自动联动表情与说话口型，API Key 仅保存在本机 `pet_config.json`）、**左键 5 部位点击互动**、**拖拽移动 / 滚轮缩放**与**系统托盘右键菜单**。

### 方式 A：绿色免安装版（推荐普通用户，零环境依赖）
1. 前往本仓库右侧 **[Releases](https://github.com/LRealwater/Qwen-live-2D/releases)** 下载最新版 **`Qwen-live-2D-DesktopPet-Win64.zip`**。
2. **完整解压**压缩包（请勿直接在压缩软件里双击运行）。
3. 双击解压目录里的 **`QwenPet.exe`** 即可把千问酱召唤到桌面右下角！无需安装 Python 或 Node.js。

### 方式 B：从源码运行 / 自行打包 `.exe`
1. 确保已执行过 `npm run build` 生成 `dist/`，并安装 Python 依赖（推荐 Python 3.9–3.12）：
   ```bash
   pip install -r desktop-pet/requirements.txt
   ```
2. 双击项目根目录下的 **`启动千问酱桌宠.vbs`**（无黑框静默启动）或 **`启动千问酱桌宠.bat`**。
3. 可选桌面快捷方式：`powershell -ExecutionPolicy Bypass -File desktop-pet/create_shortcut.ps1`
4. 自行打包绿色免安装 `.zip`（需 `pip install pyinstaller`）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File desktop-pet/build_pet_exe.ps1
   ```
   产物会输出到 `release/Qwen-live-2D-DesktopPet-Win64.zip`。

---

## 🎥 视频会议与 OBS 直播使用

- **OBS 透明背景源**：在 OBS 添加「浏览器」来源，填入：
  ```text
  http://127.0.0.1:5173/?obs=1&char=ziyun&zoom=1.25&panY=-0.18
  ```
- **腾讯会议 / Zoom / Teams / 飞书**：在 Studio 主界面开启本地面捕后，于 OBS 点击「启动虚拟摄像机」，再在会议软件里将摄像头切换为 **OBS Virtual Camera** 即可。

---

## 📁 核心定制文件一览

| 路径 | 说明 |
| --- | --- |
| `public/characters/ziyun/` | 千问酱 41 层真 2K / 4× HD 透明 PNG 拆件、`rig.json`、`avatar.png` 与声明文件 |
| `src/characters/ziyun/pack.json` | 角色配置清单（物理参数、默认头倾角校准、渲染配置） |
| `scripts/recipes/ziyun_2k_extract.py` | 真 2K + 4× HD 自动拆件、无接缝补全与 `rig.json` 导出脚本 |
| `src/engine/webglRenderer.ts` | WebGL2 4×4 Bézier FFD 网格变形、5 部位命中检测与像素级透明轮廓穿透图 |
| `src/engine/physics.ts` | 耦合摆锤物理（分层头发、折扇、手包、耳坠、贝雷帽） |
| `src/App.tsx` | 交互工作台 UI、OBS 透明模式与 `?pet=1` 桌面宠物桥接 |
| `desktop-pet/` & `启动千问酱桌宠.vbs` | Windows 透明置顶桌面宠物外壳、托盘菜单与无黑框启动器 |

---

## 📜 开源协议与致谢

- **致谢上游项目**：衷心感谢 **Misakago / 语核科技（LangCore）** 开源的 [**LangCore Live2D Studio**](https://github.com/Misakago/langcore-live2d-studio) 提供了出色的零 SDK WebGL2 引擎与拆件工作流！
- **源代码协议（AGPL-3.0）**：本仓库全部源代码与二次开发修改遵循 **GNU Affero General Public License v3.0**，详见 [`./LICENSE`](./LICENSE)。
- **美术资产边界**：
  - 本仓库新增的 **千问酱（`ziyun`）** 角色包为**非商业社区二创作品**，仅供个人学习、研究与展示，与阿里云 / 通义千问官方无隶属或背书关系（详见 [`./public/characters/ziyun/NOTICE.md`](./public/characters/ziyun/NOTICE.md)）。
  - 原仓库保留的语核酱 / 大飞鱼等上游角色资产与演示图未经修改，版权仍归 **Misakago / 语核科技** 所有，遵循原 [`./ASSETS_LICENSE.md`](./ASSETS_LICENSE.md)（**CC BY-NC-ND 4.0**）。
  - 内置离线推理组件 `public/mediapipe/**` 遵循 Google **Apache License 2.0**。
