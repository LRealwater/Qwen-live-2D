> **开源来源与修改声明（AGPL-3.0）**
>
> 本仓库（[`LRealwater/Qwen-live-2D`](https://github.com/LRealwater/Qwen-live-2D)）基于 **Misakago / 语核科技（LangCore）** 开源的 [**LangCore Live2D Studio**](https://github.com/Misakago/langcore-live2d-studio) 进行二次开发与修改（修改年份：**2026**）。
>
> - **主要新增与修改内容**：
>   - 新增 **千问酱（Qwen-chan / `ziyun`）** 真 2K / 4× HD 社区二创 Live2D 角色包及定制拆件脚本（`public/characters/ziyun/`、`src/characters/ziyun/`、`scripts/recipes/ziyun_2k_extract.py`）。
>   - 优化 WebGL2 渲染与物理引擎（`src/engine/webglRenderer.ts`、`src/engine/physics.ts`、`src/App.tsx`）：连体服饰无割裂架构、折扇/手包/耳坠/贝雷帽/发丝 6 部位精细物理、可配置默认头部倾角校准（`render.headRestRollDeg`）、8 套表情与口型精调，以及 5 部位点击交互反应。
> - **开源协议与美术资产边界说明**：
>   - 全部源代码及本次全部修改内容均严格遵循原仓库的 **GNU AGPL-3.0** 协议继续开源（详见 [`./LICENSE`](./LICENSE)）。
>   - 原仓库自带的语核酱 / 大飞鱼等角色立绘、拆件、演示媒体与品牌标识版权仍归原作者 **Misakago / 语核科技** 所有，保持未修改状态并严格遵循原 [`./ASSETS_LICENSE.md`](./ASSETS_LICENSE.md)（**CC BY-NC-ND 4.0**）。
>   - 本仓库新增的 **千问酱（`ziyun`）** 角色包为非商业社区二创形象，仅供个人学习与技术展示，与阿里云 / 通义千问官方无隶属或背书关系。

---

<div align="center">

<p>
  <a href="./README.md">English</a> ·
  <strong>简体中文</strong> ·
  <a href="./README.ja.md">日本語</a> ·
  <a href="./README.ko.md">한국어</a>
</p>

# 语核酱 Live2D Studio

**一张人设图 → 47 层 Live2D 拆件（Nano Banana 3）· 零 SDK WebGL2 · 本地 ARKit 52 隐私面捕**

<p>
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev"><img src="https://img.shields.io/badge/在线体验-立即试玩-2557D6?style=for-the-badge&logo=cloudflare&logoColor=white" alt="在线体验" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio/stargazers"><img src="https://img.shields.io/github/stars/Misakago/langcore-live2d-studio?style=for-the-badge&color=f59e0b" alt="GitHub Stars" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio/discussions"><img src="https://img.shields.io/badge/讨论区-欢迎参与-6366f1?style=for-the-badge&logo=github&logoColor=white" alt="讨论区" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/Code-AGPL--3.0-10b981?style=for-the-badge" alt="AGPL-3.0 License" /></a>
  <a href="./ASSETS_LICENSE.md"><img src="https://img.shields.io/badge/Assets-CC%20BY--NC--ND%204.0-f59e0b?style=for-the-badge" alt="Assets CC BY-NC-ND 4.0" /></a>
  <a href="./.agents/skills/nb3-live2d-studio/SKILL.md"><img src="https://img.shields.io/badge/Agent%20Skill-已内置-7c3aed?style=for-the-badge" alt="Agent Skill" /></a>
  <a href="https://www.bilibili.com/video/BV1vgCez2Ekv/"><img src="https://img.shields.io/badge/Bilibili-演示视频-00A1D6?style=for-the-badge&logo=bilibili&logoColor=white" alt="Bilibili 演示" /></a>
  <a href="https://x.com/misakagogogo/status/2130546112713179347"><img src="https://img.shields.io/badge/X-展示推文-111827?style=for-the-badge&logo=x&logoColor=white" alt="X Showcase" /></a>
</p>

<p>
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev">
    <img src="./docs/hero-banner.jpg" alt="语核酱 Live2D Studio — 一张图 47 层 Live2D" width="100%" />
  </a>
</p>

</div>

基于 **Nano Banana 3** 精细拆件与零官方 SDK 自研 **WebGL2** 引擎打造的纯浏览器端 Live2D 互动工作台，将一张角色设定图拆解为 **47 组像素级对齐的 RGBA 图层**，支持多段耦合摆锤物理与纯本地 ARKit 52 实时面捕。

- **在线体验（桌面 & 移动端）**：https://langcore-live2d-studio.togetherconsider.workers.dev
- **Bilibili 演示视频**：https://www.bilibili.com/video/BV1vgCez2Ekv/
- **X（Twitter）展示推文**：https://x.com/misakagogogo/status/2130546112713179347
- **关于语核科技 / Noumi**：角色形象基于**语核科技（LangCore）**品牌形象「语核酱」创作，欢迎访问 [语核科技官网 (langcore.cn)](https://langcore.cn/?s=misaka) 或海外站 [Noumi (noumi.ai)](https://noumi.ai/?s=misaka) 了解背后的 AI 产品生态。

---

## 演示

<p align="center">
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev">
    <img src="./docs/demo-preview.gif" alt="语核酱 Live2D Studio 演示 — Physics3 与 ARKit 52 面捕" width="100%" />
  </a>
</p>

---

## 实机预览（桌面端 & 移动端）

<table>
  <tr>
    <td width="72%" align="center">
      <img src="./docs/studio-desktop.png" alt="桌面端 Live2D Studio" width="100%" /><br/>
      <sub><strong>桌面端工作台</strong> — 47 拆件图层放大检视、Physics3 物理与本地 ARKit 52 面捕</sub>
    </td>
    <td width="28%" align="center">
      <img src="./docs/studio-mobile.png" alt="移动端 Live2D Studio" width="100%" /><br/>
      <sub><strong>移动端工作台</strong> — 多点触控手势与非阻塞悬浮抽屉</sub>
    </td>
  </tr>
</table>

---

## 核心特性

- **Nano Banana 3 47 层精细拆件**：每眼 7 层果冻眼结构（眼白 Stencil 蒙版、虹膜、双层高光、星星眼、上下睫毛、双眼皮、微笑闭眼）、6 层 AIUEO + VBridger 口腔、无耳脸模 + 反视差双耳 + 高视差鼻尖、分层刘海/侧发/后发/呆毛、发光机械猫耳、独立双臂、百褶裙摆与垂坠飘带。
- **零 SDK 自研 WebGL2 2.5D 引擎**（`src/engine/`）：不依赖闭源 Cubism SDK；实现 4×4 三次贝塞尔曲面变形（FFD）、1D 贝塞尔路径变形、`Body → Neck → Head` 统一前向运动学（大幅转头零头颈错位），以及地道二次元渲染约定（**透眉、透眼、动态刘海额头投影**）。
- **Physics3 耦合多段摆锤物理**（`src/engine/physics.ts`）：10 组耦合摆锤实时驱动刘海、三段侧发/后发、高弹呆毛、机械猫耳、2D 果冻眼高光晃动、外眼角睫毛微颤、百褶裙摆与机能飘带。
- **纯本地隐私面捕**（`src/engine/faceTracker.ts`）：离线打包 MediaPipe Face Landmarker（ARKit 52）+ 逐通道 One-Euro 自适应滤波 + 麦克风音频口型 + **隐私模式**（隐藏摄像头画面，仅渲染暗色面部捕捉点云）。
- **单图层独立放大预览**：点击任意拆件缩略图即可在灯箱中 `50%–500%` 缩放平移、切换亮暗透明棋盘格底色，并支持单层 PNG 下载。
- **全端适配与 5 语言切换**：遵循 Material Design 3 + Apple HIG 毛玻璃设计规范，内置 **简体中文 / 繁體中文 / English / 日本語 / 한국어** 一键切换、明暗双主题、移动端多点触控捏合缩放与非阻塞半高抽屉。

---

## 附带可复用 Agent Skill（`nb3-live2d-studio`）

本仓库内置了一套完整封装、经过实战验证的 **Agent Skill**：[`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md)。任何支持 Skill 的 AI Coding Agent（如 Antigravity、Claude Code、Cursor 等）都可以直接读取它，将**任意一张角色设定图**端到端复现为商用级 Web Live2D Studio：

- **主流程入口**：[`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md) — 6 阶段端到端执行编排与 6 项硬性质量门禁。
- **4 份模块化技术参考（按需渐进式加载）**：
  - [`nb3-part-decomposition.md`](./.agents/skills/nb3-live2d-studio/references/nb3-part-decomposition.md) — 商用 47 层拆件 `zIndex` 规范、Nano Banana 3 提示词策略与 `pngjs` 像素对齐提取。
  - [`webgl2-rig-physics-anime.md`](./.agents/skills/nb3-live2d-studio/references/webgl2-rig-physics-anime.md) — 零 SDK WebGL2 贝塞尔曲面变形、硬件 Stencil 蒙版、`Body → Neck → Head` 防头颈错位、防斜眼畸变与二次元透眉/透眼/刘海投影。
  - [`studio-ui-tracking-mobile.md`](./.agents/skills/nb3-live2d-studio/references/studio-ui-tracking-mobile.md) — MD3 + Apple HIG 桌面/移动端双工作台、纯本地 MediaPipe ARKit 52 + One-Euro 滤波、隐私点云模式与多点触控交互。
  - [`packaging-qa-cloudflare.md`](./.agents/skills/nb3-live2d-studio/references/packaging-qa-cloudflare.md) — 零外部 CDN 静态打包、Playwright WebGL 视觉验收、演示录屏与 Cloudflare Workers Static Assets 部署。

**复用方式**：将 `.agents/skills/nb3-live2d-studio/` 复制到你的项目 `.agents/skills/`（或全局 `~/.gemini/config/skills/`）目录，发给 Agent 一张人设图并让它按 `nb3-live2d-studio` 执行即可。

---

## 快速开始

```bash
npm install
npm run dev
```

构建 100% 离线自包含静态产物（`base: './'`，零外部 CDN 依赖）：

```bash
npm run build
```

一键部署至 Cloudflare Workers Static Assets：

```bash
npx wrangler deploy
```

正式发版会走 GitHub Actions：发布 **Release** 即自动部署（`.github/workflows/deploy.yml`）。仓库 Secrets 需配置 `CLOUDFLARE_API_TOKEN`（Workers Scripts Edit）和 `CLOUDFLARE_ACCOUNT_ID`，然后 `gh release create`。也可在 **Actions → Deploy Cloudflare Workers → Run workflow** 手动跑。

---

## 相关链接

- **语核科技官网**：https://langcore.cn/?s=misaka
- **Noumi（海外站）**：https://noumi.ai/?s=misaka
- **在线体验**：https://langcore-live2d-studio.togetherconsider.workers.dev
- **讨论区**：https://github.com/Misakago/langcore-live2d-studio/discussions
- **Bilibili**：https://www.bilibili.com/video/BV1vgCez2Ekv/
- **X（Twitter）**：https://x.com/misakagogogo/status/2130546112713179347

如果这个项目或 Agent Skill 对你有启发，欢迎点个 **Star** ⭐ 支持一下！

---

## 开源协议

本项目采用 **代码 + 美术资产双协议拆分**：

- **源代码（`src/`、`scripts/`、`.agents/` 与工程配置）**：采用 **[GNU AGPL-3.0](./LICENSE)**。任何基于本项目改造并对外提供托管 SaaS 服务的行为，均须开源对应修改代码；如需闭源商业集成或私有 SaaS 授权，请联系维护者获取商业授权。
- **角色立绘、拆分层模型与演示素材（`public/model/`、`docs/` 演示图及后续 `presets/`）**：独立采用 **[CC BY-NC-ND 4.0](./ASSETS_LICENSE.md)**（仅限个人学习与非商业演示，未经书面许可禁止用于任何商业产品、收费 SaaS 或二次分发）。
- **第三方依赖资产（`public/mediapipe/`）**：沿用上游 Apache-2.0 协议。

---

## 关于 Studio 界面被仿制

本仓库 Studio 的信息架构、交互和文案是语核原创，不是行业套件。权威界面：[在线体验](https://langcore-live2d-studio.togetherconsider.workers.dev)。中文原文案是「双击滑块重置单项」，英文是 `Double-click slider to reset`（`src/i18n/translations.tsx`）。

<table>
<tr>
<th>本项目</th>
<th><a href="https://github.com/lobehub/lobehub-live2d-studio">LobeHub</a></th>
</tr>
<tr>
<td><img src="./docs/studio-desktop.png" alt="语核 Live2D Studio 原版界面" /></td>
<td><img src="./docs/compare-studio-lobehub.jpg" alt="lobehub/lobehub-live2d-studio 复用同一套 Studio 界面" /></td>
</tr>
<tr>
<th>PixTV（商用）</th>
<th>Mixel（商用）</th>
</tr>
<tr>
<td><img src="./docs/compare-studio-pixtv.jpg" alt="PixTV 商用页复用同一套 Studio 界面" /></td>
<td><img src="./docs/compare-studio-mixel.jpg" alt="Mixel 商用页复用同一套 Studio 界面" /></td>
</tr>
</table>

[lobehub/lobehub-live2d-studio](https://github.com/lobehub/lobehub-live2d-studio)（[live2d.lobehub.com](https://live2d.lobehub.com/)）是暗色三栏那套：表情 / 动作芯片、参数 / 图层 / 物理、**「双击滑块可重置」**、60 FPS。他们 README / `NOTICE.md` 仍写本项目「没有 license 文件，所以**没有拷贝任何代码**」。这与事实不符：代码是 [AGPL-3.0](./LICENSE)，立绘是 [CC BY-NC-ND 4.0](./ASSETS_LICENSE.md)。请改掉这句（[issue #1](https://github.com/lobehub/lobehub-live2d-studio/issues/1)）。

[PixTV — AI Live 2D](https://www.pixtv.ai/ai-live-2d) 带 **Pricing**，卖的是同一套三栏 Studio：表情芯片、视口工具条、Parameters / Layers / Physics、Head / Eyes / Brows 滑条，以及几乎逐字的 **「Double-click a slider to reset it」**。默认值也搬走了：smoothing **0.35**、head gain **1.15**、expression gain **1.15**。

[Mixel Live2D Studio](https://mixel.games/tools/live2d) 同样是商用（**Mixel Credits / Sign in for AI Credits**）。导播栏就是本仓库的 Follow / Demo / Track / Manual：**Auto Show · Cursor · Face Track · Manual**，再加上 **60 FPS / 层数** HUD 和表情芯片。打 **Open Core MIT** 再卖点数，不等于原创。

这里说的是 **UI / UX / 文案**，不是法庭对 `src/` 逐行抄袭的判决。若实际拿本仓库代码做托管服务，[AGPL-3.0](./LICENSE) 要求公开对应源码。角色立绘是 [CC BY-NC-ND 4.0](./ASSETS_LICENSE.md)，**禁止**商业 SaaS。

自己做引擎可以。把这套界面和文案搬过去再假装原创，不行。
