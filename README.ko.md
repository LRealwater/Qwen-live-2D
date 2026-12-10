<div align="center">

<p>
  <a href="./README.md">English</a> ·
  <a href="./README.zh-CN.md">简体中文</a> ·
  <a href="./README.ja.md">日本語</a> ·
  <strong>한국어</strong>
</p>

# LangCore Live2D Studio

<p>
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev"><img src="https://img.shields.io/badge/Live%20Demo-바로%20체험하기-2557D6?style=for-the-badge&logo=cloudflare&logoColor=white" alt="Live Demo" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio/stargazers"><img src="https://img.shields.io/github/stars/Misakago/langcore-live2d-studio?style=for-the-badge&color=f59e0b" alt="GitHub Stars" /></a>
  <a href="https://github.com/Misakago/langcore-live2d-studio/discussions"><img src="https://img.shields.io/badge/Discussions-참여하기-6366f1?style=for-the-badge&logo=github&logoColor=white" alt="Discussions" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/badge/Code-AGPL--3.0-10b981?style=for-the-badge" alt="AGPL-3.0 License" /></a>
  <a href="./ASSETS_LICENSE.md"><img src="https://img.shields.io/badge/Assets-CC%20BY--NC--ND%204.0-f59e0b?style=for-the-badge" alt="Assets CC BY-NC-ND 4.0" /></a>
  <a href="./.agents/skills/nb3-live2d-studio/SKILL.md"><img src="https://img.shields.io/badge/Agent%20Skill-포함-7c3aed?style=for-the-badge" alt="Agent Skill" /></a>
  <a href="https://www.bilibili.com/video/BV1vgCez2Ekv/"><img src="https://img.shields.io/badge/Bilibili-데모-00A1D6?style=for-the-badge&logo=bilibili&logoColor=white" alt="Bilibili Demo" /></a>
  <a href="https://x.com/misakagogogo/status/2130546112713179347"><img src="https://img.shields.io/badge/X-소개-111827?style=for-the-badge&logo=x&logoColor=white" alt="X Showcase" /></a>
</p>

<p>
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev">
    <img src="./docs/hero-banner.jpg" alt="LangCore Live2D Studio" width="100%" />
  </a>
</p>

</div>

**Nano Banana 3** 기반 정밀 레이어 분해와 공식 SDK 없는 자체 **WebGL2** 엔진으로 구현된 브라우저 네이티브 Live2D 스튜디오입니다. 단 한 장의 캐릭터 시트를 **47개의 픽셀 정렬 RGBA 파츠**로 분해하고, Physics3 다단 진자 물리 및 로컬 MediaPipe ARKit 52 실시간 페이스트래킹을 제공합니다.

- **라이브 데모 (데스크톱 & 모바일)**: https://langcore-live2d-studio.togetherconsider.workers.dev
- **Bilibili 데모 영상**: https://www.bilibili.com/video/BV1vgCez2Ekv/
- **X (Twitter) 소개 게시물**: https://x.com/misakagogogo/status/2130546112713179347
- **LangCore Tech (어핵과기) / Noumi 소개**: **어핵과기(LangCore Tech)** 마스코트 캐릭터를 기반으로 제작되었습니다. AI 제품 생태계는 [langcore.cn](https://langcore.cn/?s=misaka) (중국) 또는 [noumi.ai](https://noumi.ai/?s=misaka) (글로벌)에서 확인하실 수 있습니다.

---

## 데모

<p align="center">
  <a href="https://langcore-live2d-studio.togetherconsider.workers.dev">
    <img src="./docs/demo-preview.gif" alt="LangCore Live2D Studio 데모 — Physics3 및 ARKit 52 페이스트래킹" width="100%" />
  </a>
</p>

---

## 주요 기능

- **Nano Banana 3 47파츠 정밀 분해**: 한쪽 눈당 7레이어 젤리 눈동자(스텐실 흰자 마스크, 홍채, 이중 하이라이트, 별빛 눈동자, 상/하 속눈썹, 쌍꺼풀, 미소 감은 눈), 6레이어 AIUEO + VBridger 입 구조, 귀 분리 얼굴 베이스 + 역/정 시차 귀·코, 다층 헤어, 발광 사이버 고양이 귀, 독립 양팔, 플리츠 스커트 및 리본.
- **Zero-SDK WebGL2 2.5D 엔진** (`src/engine/`): 비공개 Cubism SDK 없이 4×4 큐빅 베지어 서피스 FFD, 1D 베지어 패스 변형, 통합 `Body → Neck → Head` 순기구학(목 어긋남 방지), 그리고 애니메이션 특유의 **앞머리 투과 눈썹·속눈썹 및 동적 앞머리 그림자**를 구현했습니다.
- **Physics3 연동 다단 진자 물리** (`src/engine/physics.ts`): 앞머리, 3단 옆머리/뒷머리, 바보털, 고양이 귀, 2D 눈동자 젤리, 속눈썹 미세 떨림, 스커트 및 리본을 10개의 연동 진자 체인으로 자연스럽게 구동합니다.
- **100% 로컬 프라이버시 페이스트래킹** (`src/engine/faceTracker.ts`): 로컬 번들 MediaPipe Face Landmarker (ARKit 52) + 채널별 One-Euro 적응형 필터 + 마이크 음성 립싱크 + 원본 카메라 화면을 숨기고 랜드마크 포인트만 표시하는 **프라이버시 모드** 지원.
- **데스크톱 & 모바일 반응형 + 5개 언어 UI**: Material Design 3 + Apple HIG 글래스모피즘 UI, **简体中文 / 繁體中文 / English / 日本語 / 한국어** 전환, 라이트/다크 테마, 모바일 멀티터치 핀치 줌/팬/시선 추적 지원.
- **재사용 가능한 Agent Skill 포함**: 전체 제작 워크플로우가 [`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md)에 패키징되어 있어 AI 에이전트가 새 캐릭터에도 그대로 재현할 수 있습니다.

---

## 재사용 가능한 Agent Skill (`nb3-live2d-studio`)

이 저장소에는 실전 검증된 **Agent Skill**([`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md))이 함께 포함되어 있습니다. Antigravity, Claude Code, Cursor 등 AI 코딩 에이전트가 이 스킬을 로드하면 **원하는 캐릭터 시트 1장**만으로 동일한 Zero-SDK WebGL2 Live2D Studio 파이프라인을 그대로 재현할 수 있습니다.

- **메인 워크플로우**: [`.agents/skills/nb3-live2d-studio/SKILL.md`](./.agents/skills/nb3-live2d-studio/SKILL.md) — 6단계 제작 절차 및 품질 검증 기준.
- **세부 기술 레퍼런스**:
  - [`nb3-part-decomposition.md`](./.agents/skills/nb3-live2d-studio/references/nb3-part-decomposition.md) — 47파츠 계층 구조, Nano Banana 3 분해 프롬프트 및 `pngjs` 픽셀 정렬 추출.
  - [`webgl2-rig-physics-anime.md`](./.agents/skills/nb3-live2d-studio/references/webgl2-rig-physics-anime.md) — Zero-SDK WebGL2 베지어 FFD, 하드웨어 스텐실 마스크, 목 분리/눈 왜곡 방지 및 앞머리 투과 눈썹·속눈썹.
  - [`studio-ui-tracking-mobile.md`](./.agents/skills/nb3-live2d-studio/references/studio-ui-tracking-mobile.md) — MD3 + Apple HIG 데스크톱/모바일 UI, 로컬 MediaPipe ARKit 52 + One-Euro 필터 및 프라이버시 모드.
  - [`packaging-qa-cloudflare.md`](./.agents/skills/nb3-live2d-studio/references/packaging-qa-cloudflare.md) — Zero-CDN 정적 번들링, Playwright WebGL 시각 QA 및 Cloudflare Workers 배포.

**사용 방법**: `.agents/skills/nb3-live2d-studio/` 폴더를 내 프로젝트의 `.agents/skills/`(또는 전역 `~/.gemini/config/skills/`)로 복사한 뒤, 에이전트에게 캐릭터 설정화를 전달하며 `nb3-live2d-studio` 스킬을 따라 제작해 달라고 요청하세요.

---

## 빠른 시작

```bash
npm install
npm run dev
```

외부 CDN 의존성 없는 완전 독립 정적 번들 빌드:

```bash
npm run build
```

Cloudflare Workers Static Assets 배포:

```bash
npx wrangler deploy
```

GitHub **Release** 게시 시 `.github/workflows/deploy.yml`이 자동 배포한다. Secrets: `CLOUDFLARE_API_TOKEN`, `CLOUDFLARE_ACCOUNT_ID`.

---

## 관련 링크

- **어핵과기 (LangCore Tech 공식 사이트)**: https://langcore.cn/?s=misaka
- **Noumi (글로벌)**: https://noumi.ai/?s=misaka
- **라이브 스튜디오**: https://langcore-live2d-studio.togetherconsider.workers.dev
- **Discussions**: https://github.com/Misakago/langcore-live2d-studio/discussions
- **Bilibili**: https://www.bilibili.com/video/BV1vgCez2Ekv/
- **X (Twitter)**: https://x.com/misakagogogo/status/2130546112713179347

---

## Studio UI — 우연이 아님

이 저장소 Studio의 정보 구조·인터랙션·카피는 LangCore 원작입니다. 기준 UI: [라이브 스튜디오](https://langcore-live2d-studio.togetherconsider.workers.dev). 영문 카피: `Double-click slider to reset`.

<table>
<tr>
<th>이 프로젝트</th>
<th><a href="https://github.com/lobehub/lobehub-live2d-studio">LobeHub</a></th>
</tr>
<tr>
<td><img src="./docs/studio-desktop.png" alt="LangCore Live2D Studio 원본 UI" /></td>
<td><img src="./docs/compare-studio-lobehub.jpg" alt="lobehub/lobehub-live2d-studio" /></td>
</tr>
<tr>
<th>PixTV (상용)</th>
<th>Mixel (상용)</th>
</tr>
<tr>
<td><img src="./docs/compare-studio-pixtv.jpg" alt="PixTV 상용 페이지" /></td>
<td><img src="./docs/compare-studio-mixel.jpg" alt="Mixel 상용 페이지" /></td>
</tr>
</table>

[lobehub/lobehub-live2d-studio](https://github.com/lobehub/lobehub-live2d-studio)가 어두운 3단(파라미터 / 레이어 / 물리, 双击滑块可重置). README / `NOTICE.md`는 이 저장소를 “라이선스 파일이 없으니 코드를 복사하지 않았다”고 적는다. 사실이 아니다. 코드는 [AGPL-3.0](./LICENSE), 에셋은 [CC BY-NC-ND 4.0](./ASSETS_LICENSE.md). 그 문장을 고쳐 달라([issue #1](https://github.com/lobehub/lobehub-live2d-studio/issues/1)).

[PixTV — AI Live 2D](https://www.pixtv.ai/ai-live-2d)는 **Pricing** 상용. 3단 레이아웃, 표정 칩, Parameters / Layers / Physics, **「Double-click a slider to reset it」**, smoothing **0.35** / gain **1.15**.

[Mixel Live2D Studio](https://mixel.games/tools/live2d)도 상용(**Mixel Credits / AI Credits**). Follow / Demo / Track / Manual을 **Auto Show · Cursor · Face Track · Manual**로 두고 **60 FPS / 레이어 수** HUD를 올렸다. MIT 뱃지를 붙여도 다른 Studio가 아니다.

이건 UI / UX / 카피 문제다. 이 코드를 네트워크로 제공하면 [AGPL-3.0](./LICENSE). 캐릭터 아트는 [CC BY-NC-ND 4.0](./ASSETS_LICENSE.md)이며 상업 SaaS 불가. 이 Studio를 라벨만 갈아끼워 내놓지 마라.
