<div align="center">

<p>
  <a href="./README.md">English</a> ·
  <a href="./README.zh-CN.md">简体中文</a> ·
  <strong>日本語</strong> ·
  <a href="./README.ko.md">한국어</a>
</p>

# LangCore Live2D Studio（語核ちゃん）

<p>
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev"><img src="https://img.shields.io/badge/Live%20Demo-今すぐ試す-2557D6?style=for-the-badge&logo=cloudflare&logoColor=white" alt="Live Demo" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio/stargazers"><img src="https://img.shields.io/github/stars/Misakago/langcore-live2d-studio?style=for-the-badge&color=f59e0b" alt="GitHub Stars" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio/discussions"><img src="https://img.shields.io/badge/Discussions-参加する-6366f1?style=for-the-badge&logo=github&logoColor=white" alt="Discussions" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/Code-AGPL--3.0-10b981?style=for-the-badge" alt="AGPL-3.0 License" /></a>
  <a href="./ASSETS_LICENSE.md"><img src="https://img.shields.io/badge/Assets-CC%20BY--NC--ND%204.0-f59e0b?style=for-the-badge" alt="Assets CC BY-NC-ND 4.0" /></a>
  <a href="./.agents/skills/nb3-live2d-studio/SKILL.md"><img src="https://img.shields.io/badge/Agent%20Skill-同梱-7c3aed?style=for-the-badge" alt="Agent Skill" /></a>
  <a href="https://www.bilibili.com/video/BV1vgCez2Ekv/"><img src="https://img.shields.io/badge/Bilibili-デモ-00A1D6?style=for-the-badge&logo=bilibili&logoColor=white" alt="Bilibili Demo" /></a>
  <a href="https://x.com/misakagogogo/status/2130546112713179347"><img src="https://img.shields.io/badge/X-紹介-111827?style=for-the-badge&logo=x&logoColor=white" alt="X Showcase" /></a>
</p>

<p>
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev">
    <img src="./docs/hero-banner.jpg" alt="LangCore Live2D Studio" width="100%" />
  </a>
</p>

</div>

**Nano Banana 3** による高精度パーツ分けと、公式 SDK 不要の独自 **WebGL2** エンジンで構築されたブラウザ完結型 Live2D スタジオです。1 枚のキャラクター設定画から **47 枚のピクセル精度 RGBA レイヤー**へ分解し、Physics3 多段振り子物理とローカル ARKit 52 リアルタイム顔認識を実現しています。

- **ライブデモ（PC / モバイル対応）**：https://langcore-live2d-studio.togetherconsider.workers.dev
- **Bilibili デモ動画**：https://www.bilibili.com/video/BV1vgCez2Ekv/
- **X（Twitter）紹介ポスト**：https://x.com/misakagogogo/status/2130546112713179347
- **LangCore Tech（語核科技）/ Noumi について**：本作のキャラクターは **語核科技（LangCore Tech）** のマスコット「語核ちゃん」をもとに制作されています。AI エコシステムの詳細は [langcore.cn](https://langcore.cn/?s=misaka)（中国向け）または [noumi.ai](https://noumi.ai/?s=misaka)（グローバル向け）をご覧ください。

---

## デモ

<p align="center">
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev">
    <img src="./docs/demo-preview.gif" alt="LangCore Live2D Studio デモ — Physics3 と ARKit 52 顔認識" width="100%" />
  </a>
</p>

---

## 主な特徴

- **Nano Banana 3 による 47 レイヤー精密パーツ分け**：片目 7 層のぷるぷる瞳構造（白目ステンシルマスク・虹彩・二重ハイライト・星目・上下まつ毛・二重線・笑顔閉じ目）、6 層 AIUEO＋VBridger 口構造、耳なし顔ベース＋逆視差の耳＋高視差の鼻、多層ヘア、発光サイバー猫耳、独立した両腕、プリーツスカート、揺れるリボン。
- **ゼロ SDK の WebGL2 2.5D エンジン**（`src/engine/`）：クローズドな Cubism SDK を使わず、4×4 三次ベジェ曲面変形（FFD）、1D ベジェパス変形、統一された `Body → Neck → Head` 順運動学（首ズレ防止）、そしてアニメ特有の**透け眉・透けまつ毛・前髪ダイナミック影**を実装。
- **Physics3 連結多段振り子物理**（`src/engine/physics.ts`）：前髪、3 段横髪・後髪、アホ毛、猫耳、瞳ハイライトの 2D 揺れ、目尻まつ毛、スカート、リボンを 10 系統の連成振り子で自然に制御。
- **完全ローカル＆プライバシー配慮の顔認識**（`src/engine/faceTracker.ts`）：MediaPipe Face Landmarker（ARKit 52）をローカル同梱＋One-Euro 適応フィルタ＋音声リップシンク＋カメラ映像を隠して点群のみ表示する**プライバシーモード**搭載。
- **PC / モバイル完全対応＆ 5 言語 UI**：Material Design 3 ＋ Apple HIG のすりガラス UI、**简体中文 / 繁體中文 / English / 日本語 / 한국어** 切替、ライト/ダークテーマ、マルチタッチ操作に対応。
- **再利用可能な Agent Skill 同梱**：制作パイプライン全体を [`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md) にパッケージ化しています。

---

## 再利用可能な Agent Skill（`nb3-live2d-studio`）

本リポジトリには、実戦検証済みの **Agent Skill**（[`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md)）を同梱しています。Antigravity・Claude Code・Cursor などの AI エージェントに読み込ませることで、**任意のキャラクター設定画 1 枚**から同じ品質の Web Live2D Studio を再現できます。

- **メイン手順**：[`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md) — 6 段階の制作パイプラインと品質ゲート。
- **リファレンス資料**：
  - [`nb3-part-decomposition.md`](./.agents/skills/nb3-live2d-studio/references/nb3-part-decomposition.md) — 47 パーツ階層設計・Nano Banana 3 拆層プロンプト・`pngjs` 抽出。
  - [`webgl2-rig-physics-anime.md`](./.agents/skills/nb3-live2d-studio/references/webgl2-rig-physics-anime.md) — ゼロ SDK WebGL2 ベジェ変形・ステンシルマスク・首ズレ／目の歪み防止・透け眉／透けまつ毛。
  - [`studio-ui-tracking-mobile.md`](./.agents/skills/nb3-live2d-studio/references/studio-ui-tracking-mobile.md) — MD3 + Apple HIG UI・ローカル ARKit 52 顔認識・プライバシーモード・モバイル最適化。
  - [`packaging-qa-cloudflare.md`](./.agents/skills/nb3-live2d-studio/references/packaging-qa-cloudflare.md) — 完全オフラインビルド・Playwright WebGL 視覚 QA・Cloudflare Workers デプロイ。

**使い方**：`.agents/skills/nb3-live2d-studio/` を自分のプロジェクトの `.agents/skills/`（または `~/.gemini/config/skills/`）にコピーし、キャラクター設定画を渡して `nb3-live2d-studio` に沿って制作するよう指示してください。

---

## クイックスタート

```bash
npm install
npm run dev
```

外部 CDN 依存ゼロの静的バンドルをビルド：

```bash
npm run build
```

Cloudflare Workers Static Assets へデプロイ：

```bash
npx wrangler deploy
```

GitHub **Release** 公開時も `.github/workflows/deploy.yml` が自動デプロイする。Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`。

---

## 関連リンク

- **語核科技（LangCore Tech）公式サイト**：https://langcore.cn/?s=misaka
- **Noumi（グローバル）**：https://noumi.ai/?s=misaka
- **オンラインデモ**：https://langcore-live2d-studio.togetherconsider.workers.dev
- **Discussions**：https://github.com/Misakago/langcore-live2d-studio/discussions
- **Bilibili**：https://www.bilibili.com/video/BV1vgCez2Ekv/
- **X（Twitter）**：https://x.com/misakagogogo/status/2130546112713179347

---

## Studio UI — 偶然ではない

このリポジトリの Studio の情報設計・操作・文言は LangCore のオリジナルです。正規 UI：[デモ](https://langcore-live2d-studio.togetherconsider.workers.dev)。英文コピーは `Double-click slider to reset`。

<table>
<tr>
<th>本プロジェクト</th>
<th><a href="https://github.com/lobehub/lobehub-live2d-studio">LobeHub</a></th>
</tr>
<tr>
<td><img src="./docs/studio-desktop.png" alt="LangCore Live2D Studio 原版 UI" /></td>
<td><img src="./docs/compare-studio-lobehub.jpg" alt="lobehub/lobehub-live2d-studio" /></td>
</tr>
<tr>
<th>PixTV（商用）</th>
<th>Mixel（商用）</th>
</tr>
<tr>
<td><img src="./docs/compare-studio-pixtv.jpg" alt="PixTV 商用ページ" /></td>
<td><img src="./docs/compare-studio-mixel.jpg" alt="Mixel 商用ページ" /></td>
</tr>
</table>

[lobehub/lobehub-live2d-studio](https://github.com/lobehub/lobehub-live2d-studio) が暗色三欄（パラメータ / レイヤー / 物理、双击滑块可重置）。README / `NOTICE.md` は本リポジトリを「ライセンスファイルがないのでコードはコピーしていない」と書いている。誤りである。コードは [AGPL-3.0](./LICENSE)、アセットは [CC BY-NC-ND 4.0](./ASSETS_LICENSE.md)。その一文を直してほしい（[issue #1](https://github.com/lobehub/lobehub-live2d-studio/issues/1)）。

[PixTV — AI Live 2D](https://www.pixtv.ai/ai-live-2d) は **Pricing** 付き商用。三欄レイアウト、表情チップ、Parameters / Layers / Physics、**「Double-click a slider to reset it」**、smoothing **0.35** / gain **1.15**。

[Mixel Live2D Studio](https://mixel.games/tools/live2d) も商用（**Mixel Credits / AI Credits**）。Follow / Demo / Track / Manual を **Auto Show · Cursor · Face Track · Manual** にし、**60 FPS / レイヤー数** を載せている。MIT バッジを貼っても別 Studio ではない。

これは UI / UX / コピーの話である。このコードをネットワーク提供するなら [AGPL-3.0](./LICENSE)。キャラクター絵は [CC BY-NC-ND 4.0](./ASSETS_LICENSE.md) で商用 SaaS 不可。この Studio をラベルだけ変えて出すな。
