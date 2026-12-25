import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Maximize2, ZoomIn, ZoomOut, Sparkles, Undo2, Redo2 } from 'lucide-react';
import {
  createDefaultParams,
  EXPRESSION_PRESETS,
  type CharacterId,
  type FaceTrackingConfig,
  type IPhoneBridgeStatus,
  type ParamId,
  type ParamValues,
  type PhysicsConfig,
  type RenderOptions,
  type RigCapabilities,
  type RigManifest,
  type SharedStudioControl,
  type TrackingMode,
  type TrackingSource,
  type TrackingTelemetry,
  type VowelPreset,
} from './types/live2d';
import {
  CHARACTER_PACKS,
  DEFAULT_CHARACTER_ID,
  findCharacterPack,
  getCharacterPack,
  getNextCharacterId,
  resolvePackCopy,
  resolvePropLabel,
} from './characters/registry';
import { parseRigManifest } from './characters/parseRig';
import { Live2DPhysicsEngine } from './engine/physics';
import { Live2DWebGLRenderer, type HitZone } from './engine/webglRenderer';
import { AudioLipSyncAnalyzer, WebcamFaceTracker } from './engine/faceTracker';
import { IPhoneVtsTracker } from './engine/iphoneTracker';
import { getSpeechEngine, type MouthShape } from './engine/speech';
import { TopToolbar } from './components/TopToolbar';
import { TrackingDock } from './components/TrackingDock';
import { InspectorPanel, type InspectorTab } from './components/InspectorPanel';
import { MobileStudioChrome, type MobileSheetId } from './components/MobileStudioChrome';
import { CommandPalette } from './components/CommandPalette';
import { ShortcutHelpModal } from './components/ShortcutHelpModal';
import { useStudioExtras } from './components/studioI18nExtras';
import { useI18n } from './i18n/translations';

const IDLE_TELEMETRY: TrackingTelemetry = {
  active: false,
  fps: 0,
  faceDetected: false,
  confidence: 0,
  headYaw: 0,
  headPitch: 0,
  headRoll: 0,
  jawOpen: 0,
  eyeBlinkL: 0,
  eyeBlinkR: 0,
};

const INITIAL_IPHONE_STATUS: IPhoneBridgeStatus = {
  connected: false,
  receiving: false,
  iphoneIp: '',
  iphonePort: 21412,
  listenPort: 11125,
  pps: 0,
  pcIps: [],
  lastError: null,
};

const EMPTY_CAPABILITIES: RigCapabilities = {
  ledGlow: false,
  whaleTail: false,
  headFins: false,
  catEars: false,
  starryEyes: false,
};

const DEFAULT_PHYSICS_CONFIG: PhysicsConfig = {
  enabled: true,
  hairStiffness: 1.0,
  hairDamping: 0.72,
  eyeJellyIntensity: 1.15,
  clothIntensity: 1.15,
  earBounce: 1.1,
  breathEnabled: true,
  breathSpeed: 1.0,
  breathAmp: 1.0,
  autoBlink: true,
  blinkInterval: 3.4,
  ledPulse: true,
};

const IPHONE_IP_STORAGE_KEY = 'live2d-studio-iphone-ip';
const TRACKING_SOURCE_STORAGE_KEY = 'live2d-studio-tracking-source';
const MAX_HISTORY = 30;

const speechEngine = getSpeechEngine();
const speechMouth: MouthShape = { open: 0, form: 0.25, funnel: 0, pucker: 0 };

interface HistorySnapshot {
  label: string;
  params: ParamValues;
  activeExpressionId: string;
  activeVowelId: VowelPreset['id'] | null;
  partStates: Record<string, { visible: boolean; opacity: number }>;
  physicsConfig: PhysicsConfig;
}

interface ToastState {
  id: number;
  message: string;
  canUndo?: boolean;
}

const UNINIT = Symbol('uninitialized');
function useLazyRef<T>(factory: () => T): React.MutableRefObject<T> {
  const ref = useRef<T | typeof UNINIT>(UNINIT);
  if (ref.current === UNINIT) {
    ref.current = factory();
  }
  return ref as React.MutableRefObject<T>;
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

function getIsMobileViewport(): boolean {
  if (typeof window === 'undefined') return false;
  return window.innerWidth < 1024;
}

function isLocalBridgeHost(): boolean {
  if (typeof window === 'undefined') return false;
  const host = window.location.hostname;
  return (
    host === 'localhost' ||
    host === '127.0.0.1' ||
    host === '::1' ||
    host.startsWith('192.168.') ||
    host.startsWith('10.') ||
    /^172\.(1[6-9]|2\d|3[01])\./.test(host)
  );
}

function clonePartStates(
  src: Record<string, { visible: boolean; opacity: number }>
): Record<string, { visible: boolean; opacity: number }> {
  const out: Record<string, { visible: boolean; opacity: number }> = {};
  for (const [k, v] of Object.entries(src)) {
    out[k] = { visible: v.visible, opacity: v.opacity };
  }
  return out;
}

function parseInitialQuery() {
  if (typeof window === 'undefined') {
    return {
      obsMode: false,
      petMode: false,
      charId: DEFAULT_CHARACTER_ID,
      mode: 'cursor' as TrackingMode,
      source: null as TrackingSource | null,
      zoom: null as number | null,
      panX: null as number | null,
      panY: null as number | null,
    };
  }
  const sp = new URLSearchParams(window.location.search);
  const obsMode = sp.get('obs') === '1' || sp.get('obs') === 'true';
  const petMode = sp.get('pet') === '1' || sp.get('pet') === 'true';
  const matchedPack = findCharacterPack(sp.get('char') ?? undefined);
  const charId = matchedPack ? matchedPack.id : DEFAULT_CHARACTER_ID;
  const modeRaw = sp.get('mode');
  const mode: TrackingMode =
    modeRaw === 'demo' || modeRaw === 'webcam' || modeRaw === 'manual' || modeRaw === 'cursor'
      ? modeRaw
      : obsMode
        ? 'webcam'
        : 'cursor';
  const sourceRaw = sp.get('source');
  const source: TrackingSource | null =
    sourceRaw === 'webcam' ? 'webcam' : sourceRaw === 'iphone' ? 'iphone' : null;
  const z = parseFloat(sp.get('zoom') ?? '');
  const px = parseFloat(sp.get('panX') ?? '');
  const py = parseFloat(sp.get('panY') ?? '');
  return {
    obsMode,
    petMode,
    charId,
    mode,
    source,
    zoom: Number.isFinite(z) ? Math.max(0.55, Math.min(2.6, z)) : null,
    panX: Number.isFinite(px) ? Math.max(-0.8, Math.min(0.8, px)) : null,
    panY: Number.isFinite(py) ? Math.max(-0.8, Math.min(0.8, py)) : null,
  };
}

export function App() {
  const { locale, t } = useI18n();
  const extras = useStudioExtras(locale);
  const initialQueryRef = useLazyRef(parseInitialQuery);
  const isObsMode = initialQueryRef.current.obsMode;
  const isPetMode = initialQueryRef.current.petMode;
  const isFrameless = isObsMode || isPetMode;

  // Session state machine: targetCharacterId is the requested pack; shownCharacterId tracks loaded rig
  const [targetCharacterId, setTargetCharacterId] = useState<CharacterId>(
    initialQueryRef.current.charId
  );
  const [shownCharacterId, setShownCharacterId] = useState<CharacterId | null>(null);
  const [contextRestoreTick, setContextRestoreTick] = useState(0);

  const [isMobile, setIsMobile] = useState<boolean>(getIsMobileViewport);
  const [mobileSheet, setMobileSheet] = useState<MobileSheetId>(null);
  const [inspectorOpen, setInspectorOpen] = useState<boolean>(true);
  const [inspectorTab, setInspectorTab] = useState<InspectorTab>('params');
  const [commandPaletteOpen, setCommandPaletteOpen] = useState<boolean>(false);
  const [shortcutsOpen, setShortcutsOpen] = useState<boolean>(false);
  const [theme, setTheme] = useState<'light' | 'dark'>('light');
  const [manifest, setManifest] = useState<RigManifest | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);

  const [trackingMode, setTrackingMode] = useState<TrackingMode>(initialQueryRef.current.mode);
  const [trackingSource, setTrackingSource] = useState<TrackingSource>(() => {
    if (initialQueryRef.current.source) return initialQueryRef.current.source;
    if (initialQueryRef.current.obsMode) return 'iphone';
    if (initialQueryRef.current.petMode) return 'webcam';
    try {
      const saved = window.localStorage.getItem(TRACKING_SOURCE_STORAGE_KEY);
      if (saved === 'webcam' || saved === 'iphone') return saved;
    } catch {
      // ignore storage errors
    }
    return 'webcam';
  });
  const [iphoneBridgeAvailable, setIphoneBridgeAvailable] = useState<boolean | null>(null);
  const [iphoneStatus, setIphoneStatus] = useState<IPhoneBridgeStatus>(INITIAL_IPHONE_STATUS);
  const [iphoneIpInput, setIphoneIpInput] = useState<string>(() => {
    try {
      return window.localStorage.getItem(IPHONE_IP_STORAGE_KEY) ?? '';
    } catch {
      return '';
    }
  });
  const [iphonePortInput, setIphonePortInput] = useState<string>('21412');
  const [iphoneConnecting, setIphoneConnecting] = useState<boolean>(false);
  const [activeExpressionId, setActiveExpressionId] = useState<string>('default');
  const [activeVowelId, setActiveVowelId] = useState<VowelPreset['id'] | null>('REST');
  const [renderOptions, setRenderOptions] = useState<RenderOptions>(() => ({
    showMeshWireframe: false,
    showPivots: false,
    showBounds: false,
    backgroundStyle:
      initialQueryRef.current.obsMode || initialQueryRef.current.petMode ? 'transparent' : 'studio',
    zoom:
      initialQueryRef.current.zoom ??
      (initialQueryRef.current.petMode ? 0.94 : getIsMobileViewport() ? 1.18 : 0.88),
    panX: initialQueryRef.current.panX ?? 0,
    panY:
      initialQueryRef.current.panY ??
      (initialQueryRef.current.petMode ? -0.02 : getIsMobileViewport() ? -0.02 : -0.06),
  }));

  const [physicsConfig, setPhysicsConfig] = useState<PhysicsConfig>(() => ({
    ...DEFAULT_PHYSICS_CONFIG,
  }));

  const [trackingConfig, setTrackingConfig] = useState<FaceTrackingConfig>({
    mode: 'cursor',
    mirror: true,
    privacyMode: false,
    smoothing: 0.35,
    headSensitivity: 1.15,
    eyeSensitivity: 1.15,
    mouthSensitivity: 1.15,
    showLandmarks: true,
    audioLipSync: false,
  });

  const [partStates, setPartStates] = useState<Record<string, { visible: boolean; opacity: number }>>({});
  const [uiParams, setUiParams] = useState<ParamValues>(() => createDefaultParams());
  const [cameraStarting, setCameraStarting] = useState(false);
  const [audioActive, setAudioActive] = useState(false);
  const [toast, setToast] = useState<ToastState | null>(null);
  const [historyMeta, setHistoryMeta] = useState({ canUndo: false, canRedo: false });
  const [telemetry, setTelemetry] = useState<TrackingTelemetry>(IDLE_TELEMETRY);
  const telemetryRef = useRef<TrackingTelemetry>(IDLE_TELEMETRY);
  const renderFpsRef = useRef<number>(60);

  const stageRef = useRef<HTMLElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const overlayCanvasRef = useRef<HTMLCanvasElement | null>(null);
  const desktopFpsSpanRef = useRef<HTMLSpanElement | null>(null);
  const mobileFpsSpanRef = useRef<HTMLSpanElement | null>(null);

  const rendererRef = useRef<Live2DWebGLRenderer | null>(null);
  const physicsRef = useLazyRef(() => new Live2DPhysicsEngine());
  const trackerRef = useLazyRef(() => new WebcamFaceTracker());
  const iphoneTrackerRef = useLazyRef(() => new IPhoneVtsTracker());
  const syncedControlRef = useRef<SharedStudioControl | null>(null);
  const lastAppliedCalibrateSeqRef = useRef<number>(0);
  const cameraStartRef = useRef<Promise<void> | null>(null);
  const audioRef = useLazyRef(() => new AudioLipSyncAnalyzer());

  const manualParamsRef = useLazyRef(createDefaultParams);
  const workingParamsRef = useLazyRef(createDefaultParams);
  const targetExprRef = useRef<Partial<ParamValues> | null>(null);
  const liveParamsRef = useLazyRef(createDefaultParams);
  const cursorTargetRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const cursorSmoothRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });
  const isDraggingRef = useRef(false);
  const dragStartRef = useRef({ x: 0, y: 0, panX: 0, panY: 0 });
  const interactionRef = useRef<{
    zone: HitZone;
    startedAt: number;
    duration: number;
    side: number;
  } | null>(null);
  const [interactionBubble, setInteractionBubble] = useState<{
    id: number;
    x: number;
    y: number;
    text: string;
  } | null>(null);
  const bubbleTimerRef = useRef<number | undefined>(undefined);
  const petTalkingRef = useRef<boolean>(false);
  const touchGestureRef = useRef<{
    mode: 'none' | 'single' | 'pinch';
    startX: number;
    startY: number;
    startPanX: number;
    startPanY: number;
    startDist: number;
    startZoom: number;
    lastTapTime: number;
  }>({
    mode: 'none',
    startX: 0,
    startY: 0,
    startPanX: 0,
    startPanY: 0,
    startDist: 1,
    startZoom: 1,
    lastTapTime: 0,
  });

  const sheetAutoOffsetRef = useRef({ panY: 0, zoomAdd: 0 });
  const mockTrackingRef = useRef<{
    enabled: boolean;
    params: Partial<ParamValues>;
    telemetry: TrackingTelemetry;
    landmarks: Array<{ x: number; y: number; z: number }>;
  } | null>(null);

  const undoStackRef = useRef<HistorySnapshot[]>([]);
  const redoStackRef = useRef<HistorySnapshot[]>([]);
  const toastTimerRef = useRef<number | undefined>(undefined);
  const toastIdRef = useRef(0);

  const isMobileRef = useRef(isMobile);
  isMobileRef.current = isMobile;
  const mobileSheetRef = useRef(mobileSheet);
  mobileSheetRef.current = mobileSheet;
  const trackingModeRef = useRef(trackingMode);
  trackingModeRef.current = trackingMode;
  const trackingSourceRef = useRef(trackingSource);
  trackingSourceRef.current = trackingSource;
  const iphoneStatusRef = useRef(iphoneStatus);
  iphoneStatusRef.current = iphoneStatus;
  const physicsConfigRef = useRef(physicsConfig);
  physicsConfigRef.current = physicsConfig;
  const trackingConfigRef = useRef(trackingConfig);
  trackingConfigRef.current = trackingConfig;
  const renderOptionsRef = useRef(renderOptions);
  renderOptionsRef.current = renderOptions;
  const audioActiveRef = useRef(audioActive);
  audioActiveRef.current = audioActive;
  const partStatesRef = useRef(partStates);
  partStatesRef.current = partStates;
  const activeExpressionRef = useRef(activeExpressionId);
  activeExpressionRef.current = activeExpressionId;
  const activeVowelRef = useRef(activeVowelId);
  activeVowelRef.current = activeVowelId;

  const activePack = useMemo(() => getCharacterPack(targetCharacterId), [targetCharacterId]);
  const activeCopy = useMemo(() => resolvePackCopy(activePack, locale), [activePack, locale]);
  const capabilities = manifest?.capabilities ?? EMPTY_CAPABILITIES;
  const isInitialLoading = shownCharacterId === null && loadError === null;
  const isSwitchingCharacter = shownCharacterId !== null && targetCharacterId !== shownCharacterId;

  const showToast = useCallback((message: string, opts?: { canUndo?: boolean }) => {
    window.clearTimeout(toastTimerRef.current);
    const id = ++toastIdRef.current;
    setToast({ id, message, canUndo: opts?.canUndo });
    toastTimerRef.current = window.setTimeout(() => {
      setToast((cur) => (cur?.id === id ? null : cur));
    }, opts?.canUndo ? 4200 : 2400);
  }, []);

  const syncHistoryMeta = useCallback(() => {
    setHistoryMeta({
      canUndo: undoStackRef.current.length > 0,
      canRedo: redoStackRef.current.length > 0,
    });
  }, []);

  const captureHistorySnapshot = useCallback((label: string): HistorySnapshot => {
    return {
      label,
      params: { ...manualParamsRef.current },
      activeExpressionId: activeExpressionRef.current,
      activeVowelId: activeVowelRef.current,
      partStates: clonePartStates(partStatesRef.current),
      physicsConfig: { ...physicsConfigRef.current },
    };
  }, [manualParamsRef]);

  const pushHistory = useCallback(
    (label: string) => {
      undoStackRef.current.push(captureHistorySnapshot(label));
      if (undoStackRef.current.length > MAX_HISTORY) {
        undoStackRef.current.shift();
      }
      redoStackRef.current = [];
      syncHistoryMeta();
    },
    [captureHistorySnapshot, syncHistoryMeta]
  );

  const applyHistorySnapshot = useCallback((snap: HistorySnapshot) => {
    targetExprRef.current = null;
    manualParamsRef.current = { ...snap.params };
    setUiParams({ ...snap.params });
    setActiveExpressionId(snap.activeExpressionId);
    setActiveVowelId(snap.activeVowelId);
    setPartStates(clonePartStates(snap.partStates));
    setPhysicsConfig({ ...snap.physicsConfig });
  }, [manualParamsRef]);

  const handleUndo = useCallback(() => {
    const prev = undoStackRef.current.pop();
    if (!prev) {
      showToast(t.nothingToUndo);
      return;
    }
    redoStackRef.current.push(captureHistorySnapshot(prev.label));
    applyHistorySnapshot(prev);
    syncHistoryMeta();
    showToast(`${t.toastUndone}: ${prev.label}`);
  }, [applyHistorySnapshot, captureHistorySnapshot, showToast, syncHistoryMeta, t.nothingToUndo, t.toastUndone]);

  const handleRedo = useCallback(() => {
    const next = redoStackRef.current.pop();
    if (!next) {
      showToast(t.nothingToRedo);
      return;
    }
    undoStackRef.current.push(captureHistorySnapshot(next.label));
    applyHistorySnapshot(next);
    syncHistoryMeta();
    showToast(`${t.toastRedone}: ${next.label}`);
  }, [applyHistorySnapshot, captureHistorySnapshot, showToast, syncHistoryMeta, t.nothingToRedo, t.toastRedone]);

  // Responsive breakpoint listener (switches cleanly between desktop >=1024px & mobile <1024px)
  useEffect(() => {
    const mq = window.matchMedia('(max-width: 1023px)');
    const onChange = (e: MediaQueryListEvent) => {
      setIsMobile(e.matches);
      setRenderOptions((p) => ({
        ...p,
        zoom: e.matches ? 1.18 : 0.88,
        panX: 0,
        panY: e.matches ? -0.02 : -0.06,
      }));
    };
    mq.addEventListener('change', onChange);
    return () => mq.removeEventListener('change', onChange);
  }, []);

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
  }, [theme]);

  // Pure native Alpha transparent background when opened in OBS (?obs=1) or Desktop Pet (?pet=1) mode
  useEffect(() => {
    if (!isFrameless) return;
    document.documentElement.style.background = 'transparent';
    document.body.style.background = 'transparent';
    const root = document.getElementById('root');
    if (root) root.style.background = 'transparent';
  }, [isFrameless]);

  // Initialize persistent WebGL2 renderer once (with context-loss recovery)
  useEffect(() => {
    if (canvasRef.current && !rendererRef.current) {
      try {
        rendererRef.current = new Live2DWebGLRenderer(canvasRef.current, {
          onContextRestored: () => {
            setContextRestoreTick((n) => n + 1);
          },
        });
      } catch (err) {
        setLoadError(err instanceof Error ? err.message : String(err));
      }
    }
    return () => {
      window.clearTimeout(toastTimerRef.current);
      rendererRef.current?.dispose();
      rendererRef.current = null;
      cameraStartRef.current = null;
      trackerRef.current.stop();
      audioRef.current.stop();
      speechEngine.stop();
    };
  }, [audioRef, trackerRef]);

  // Keep browser document.title synced with active character pack & locale
  useEffect(() => {
    document.title = activeCopy.studioTitle;
  }, [activeCopy.studioTitle]);

  // Load or hot-swap active Live2D character rig
  useEffect(() => {
    let cancelled = false;
    const pack = getCharacterPack(targetCharacterId);

    async function loadCharacter() {
      setLoadError(null);
      try {
        const res = await fetch(pack.rigUrl);
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        const rawJson: unknown = await res.json();
        const data = parseRigManifest(rawJson, pack.id);
        if (cancelled) return;

        const initialParts: Record<string, { visible: boolean; opacity: number }> = {};
        for (const p of data.parts) {
          initialParts[p.id] = { visible: p.visible, opacity: p.opacity };
        }
        if (isObsMode && syncedControlRef.current?.partVisibility) {
          for (const [partId, visible] of Object.entries(syncedControlRef.current.partVisibility)) {
            if (initialParts[partId]) {
              initialParts[partId] = { ...initialParts[partId], visible };
            }
          }
        }

        if (rendererRef.current) {
          await rendererRef.current.loadRig(data, pack.render);
          if (cancelled) return;
          rendererRef.current.updatePartState(initialParts);
        }

        if (!cancelled) {
          setManifest(data);
          setPartStates(initialParts);
          physicsRef.current.reset();
          undoStackRef.current = [];
          redoStackRef.current = [];
          syncHistoryMeta();
          setShownCharacterId(pack.id);
        }
      } catch (err) {
        if (!cancelled) {
          setLoadError(err instanceof Error ? err.message : String(err));
        }
      }
    }
    void loadCharacter();
    return () => {
      cancelled = true;
    };
  }, [contextRestoreTick, isObsMode, physicsRef, syncHistoryMeta, targetCharacterId]);

  useEffect(() => {
    rendererRef.current?.updatePartState(partStates);
  }, [partStates]);

  // Mouse pointer look-at on desktop (touch devices drive cursorTarget directly from canvas touch handlers)
  useEffect(() => {
    const onPointerMove = (e: PointerEvent) => {
      if (e.pointerType === 'touch') return;
      const nx = (e.clientX / window.innerWidth) * 2 - 1;
      const ny = -((e.clientY / window.innerHeight) * 2 - 1);
      cursorTargetRef.current = {
        x: Math.max(-1, Math.min(1, nx)),
        y: Math.max(-1, Math.min(1, ny)),
      };
    };
    window.addEventListener('pointermove', onPointerMove);
    return () => window.removeEventListener('pointermove', onPointerMove);
  }, []);

  // Optional showcase demo bridge (inert unless explicitly invoked)
  useEffect(() => {
    const win = window as unknown as Record<string, unknown>;
    win.__studioDemo = {
      setMockTracking: (
        payload: {
          enabled: boolean;
          params?: Partial<ParamValues>;
          telemetry?: TrackingTelemetry;
          landmarks?: Array<{ x: number; y: number; z: number }>;
        } | null
      ) => {
        if (!payload || !payload.enabled) {
          mockTrackingRef.current = null;
          setTelemetry((prev) => ({ ...prev, active: false, faceDetected: false, fps: 0 }));
          return;
        }
        mockTrackingRef.current = {
          enabled: true,
          params: payload.params ?? {},
          telemetry: payload.telemetry ?? {
            active: true,
            fps: 30,
            faceDetected: true,
            confidence: 0.98,
            headYaw: 0,
            headPitch: 0,
            headRoll: 0,
            jawOpen: 0,
            eyeBlinkL: 0,
            eyeBlinkR: 0,
          },
          landmarks: payload.landmarks ?? [],
        };
        setTrackingMode('webcam');
        setTrackingConfig((c) => ({ ...c, privacyMode: true, showLandmarks: true }));
      },
      setRenderView: (zoom: number, panX = 0, panY = -0.06) => {
        setRenderOptions((p) => ({ ...p, zoom, panX, panY }));
      },
      setCursorTarget: (x: number, y: number) => {
        cursorTargetRef.current = { x, y };
      },
    };
    return () => {
      delete win.__studioDemo;
    };
  }, []);

  const drawLandmarksOverlay = useCallback(
    (landmarks: Array<{ x: number; y: number; z: number }>, privacyMode: boolean) => {
      const cv = overlayCanvasRef.current;
      if (!cv) return;
      const ctx = cv.getContext('2d');
      if (!ctx) return;
      ctx.clearRect(0, 0, cv.width, cv.height);
      if (!landmarks.length) return;

      const drawContour = (indices: number[], color: string, lineWidth: number, closed = false) => {
        ctx.beginPath();
        let started = false;
        for (const idx of indices) {
          const lm = landmarks[idx];
          if (!lm) continue;
          const x = lm.x * cv.width;
          const y = lm.y * cv.height;
          if (!started) {
            ctx.moveTo(x, y);
            started = true;
          } else {
            ctx.lineTo(x, y);
          }
        }
        if (closed) ctx.closePath();
        ctx.strokeStyle = color;
        ctx.lineWidth = lineWidth;
        ctx.stroke();
      };

      if (privacyMode) {
        const faceOval = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176, 149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109];
        const leftEye = [33, 246, 161, 160, 159, 158, 157, 173, 133, 155, 154, 153, 145, 144, 163, 7];
        const rightEye = [362, 398, 384, 385, 386, 387, 388, 466, 263, 249, 390, 373, 374, 380, 381, 382];
        const leftBrow = [70, 63, 105, 66, 107];
        const rightBrow = [300, 293, 334, 296, 336];
        const outerLip = [61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, 375, 321, 405, 314, 17, 84, 181, 91, 146];
        const noseBridge = [168, 6, 197, 195, 5, 4, 1];

        drawContour(faceOval, 'rgba(95, 211, 243, 0.45)', 1.2, true);
        drawContour(leftBrow, 'rgba(118, 204, 248, 0.85)', 1.5, false);
        drawContour(rightBrow, 'rgba(118, 204, 248, 0.85)', 1.5, false);
        drawContour(leftEye, 'rgba(110, 242, 76, 0.92)', 1.4, true);
        drawContour(rightEye, 'rgba(110, 242, 76, 0.92)', 1.4, true);
        drawContour(outerLip, 'rgba(95, 211, 243, 0.9)', 1.4, true);
        drawContour(noseBridge, 'rgba(95, 211, 243, 0.55)', 1.1, false);
      }

      ctx.fillStyle = privacyMode ? 'rgba(95, 211, 243, 0.5)' : 'rgba(95, 211, 243, 0.78)';
      const step = privacyMode ? 4 : 3;
      for (let i = 0; i < landmarks.length; i += step) {
        const lm = landmarks[i];
        ctx.beginPath();
        ctx.arc(lm.x * cv.width, lm.y * cv.height, privacyMode ? 1.1 : 1.2, 0, Math.PI * 2);
        ctx.fill();
      }
      ctx.fillStyle = '#6EF24C';
      const keyIndices = [33, 133, 159, 145, 362, 263, 386, 374, 13, 14, 61, 291, 1, 468, 473];
      for (const idx of keyIndices) {
        const lm = landmarks[idx];
        if (!lm) continue;
        ctx.beginPath();
        ctx.arc(lm.x * cv.width, lm.y * cv.height, privacyMode ? 2.4 : 2.1, 0, Math.PI * 2);
        ctx.fill();
      }
    },
    []
  );

  // Main 60-120 FPS animation loop (zero per-frame React FPS state re-renders, zero working-object alloc)
  useEffect(() => {
    let rafId = 0;
    let lastTime = performance.now();
    let uiSyncAccum = 0;
    let lastDetectedState = false;
    let fpsFrames = 0;
    let fpsTimer = performance.now();

    const frame = (now: number) => {
      rafId = requestAnimationFrame(frame);
      const dt = Math.min((now - lastTime) / 1000, 0.05);
      lastTime = now;

      fpsFrames++;
      if (now - fpsTimer >= 600) {
        const fpsNum = Math.round((fpsFrames * 1000) / (now - fpsTimer));
        renderFpsRef.current = fpsNum;
        const fpsVal = String(fpsNum);
        if (desktopFpsSpanRef.current) desktopFpsSpanRef.current.textContent = fpsVal;
        if (mobileFpsSpanRef.current) mobileFpsSpanRef.current.textContent = fpsVal;
        fpsFrames = 0;
        fpsTimer = now;
      }

      if (targetExprRef.current) {
        const alpha = 1 - Math.exp(-11 * dt);
        let maxDiff = 0;
        for (const [k, targetVal] of Object.entries(targetExprRef.current)) {
          const id = k as ParamId;
          const cur = manualParamsRef.current[id];
          const next = lerp(cur, targetVal as number, alpha);
          manualParamsRef.current[id] = next;
          maxDiff = Math.max(maxDiff, Math.abs(next - (targetVal as number)));
        }
        if (maxDiff < 0.004) {
          for (const [k, targetVal] of Object.entries(targetExprRef.current)) {
            manualParamsRef.current[k as ParamId] = targetVal as number;
          }
          targetExprRef.current = null;
        }
      }

      const mode = trackingModeRef.current;
      const working = workingParamsRef.current;
      Object.assign(working, manualParamsRef.current);
      let allowAutoBlink = true;

      if (mode === 'cursor') {
        const cAlpha = 1 - Math.exp(-8.5 * dt);
        cursorSmoothRef.current.x = lerp(cursorSmoothRef.current.x, cursorTargetRef.current.x, cAlpha);
        cursorSmoothRef.current.y = lerp(cursorSmoothRef.current.y, cursorTargetRef.current.y, cAlpha);
        const cx = cursorSmoothRef.current.x;
        const cy = cursorSmoothRef.current.y;

        working.ParamAngleX = cx * 24;
        working.ParamAngleY = cy * 18;
        working.ParamAngleZ = cx * -7.5;
        working.ParamBodyAngleX = cx * 9.5;
        working.ParamBodyAngleY = cy * 4.5;
        working.ParamBodyAngleZ = cx * -5.5;
        working.ParamEyeBallX = cx * 0.88;
        working.ParamEyeBallY = cy * 0.75;
        working.ParamArmL = -cx * 0.14 + cy * 0.08;
        working.ParamArmR = cx * 0.14 + cy * 0.08;
      } else if (mode === 'demo') {
        const tSec = now / 1000;
        working.ParamAngleX = Math.sin(tSec * 0.92) * 16 + Math.sin(tSec * 0.37) * 4;
        working.ParamAngleY = Math.sin(tSec * 1.2) * 8;
        working.ParamAngleZ = Math.cos(tSec * 0.78) * 7.5;
        working.ParamBodyAngleX = Math.sin(tSec * 0.92 - 0.35) * 7.5;
        working.ParamBodyAngleY = Math.sin(tSec * 1.2 - 0.4) * 3.5;
        working.ParamBodyAngleZ = Math.cos(tSec * 0.78 - 0.32) * 5.2;
        working.ParamArmL = Math.sin(tSec * 1.15) * 0.2;
        working.ParamArmR = Math.sin(tSec * 1.15 + 0.6) * 0.2;
        working.ParamEyeBallX = Math.sin(tSec * 1.35) * 0.7;
        working.ParamEyeBallY = Math.sin(tSec * 0.85) * 0.32;
        const talkGate = Math.max(0, Math.sin(tSec * 0.85));
        const syllable = Math.max(0, Math.sin(tSec * 5.2) * 0.5 + 0.5) * talkGate;
        working.ParamMouthOpenY = Math.max(working.ParamMouthOpenY, syllable * 0.68);
        working.ParamMouthFunnel = Math.max(working.ParamMouthFunnel, Math.max(0, Math.cos(tSec * 2.1)) * 0.4 * talkGate);
        working.ParamMouthForm = lerp(working.ParamMouthForm, 0.35 + Math.sin(tSec * 1.7) * 0.5, talkGate * 0.6);
      }

      let latestTelemetry: TrackingTelemetry | null = null;
      const useIphoneNow =
        iphoneTrackerRef.current.isReceiving() &&
        (isObsMode || (mode === 'webcam' && trackingSourceRef.current === 'iphone'));
      const iphoneWaiting =
        !isObsMode &&
        mode === 'webcam' &&
        trackingSourceRef.current === 'iphone' &&
        iphoneStatusRef.current.connected;

      if (mode === 'webcam' && mockTrackingRef.current?.enabled) {
        const mock = mockTrackingRef.current;
        latestTelemetry = mock.telemetry;
        allowAutoBlink = false;
        Object.assign(working, mock.params);
        drawLandmarksOverlay(mock.landmarks, trackingConfigRef.current.privacyMode);
      } else if (useIphoneNow || iphoneWaiting) {
        const { params: tracked, telemetry: tel } = iphoneTrackerRef.current.step(
          trackingConfigRef.current
        );
        latestTelemetry = tel;
        if (tracked && tel.faceDetected) {
          allowAutoBlink = false;
          const baseCheek = working.ParamCheek;
          Object.assign(working, tracked);
          working.ParamCheek = Math.max(baseCheek, tracked.ParamCheek ?? 0);
        }
      } else if (mode === 'webcam' && trackerRef.current.isRunning()) {
        const { params: tracked, telemetry: tel } = trackerRef.current.step(
          trackingConfigRef.current
        );
        latestTelemetry = tel;
        if (tracked && tel.faceDetected) {
          allowAutoBlink = false;
          Object.assign(working, tracked);
        }
        drawLandmarksOverlay(
          trackerRef.current.getLandmarks(),
          trackingConfigRef.current.privacyMode
        );
      }

      if (audioActiveRef.current) {
        const lip = audioRef.current.getMouthOpen();
        if (lip > 0.03) {
          working.ParamMouthOpenY = Math.max(working.ParamMouthOpenY, lip);
        }
      }

      // Speech synthesis viseme override takes priority over face/audio/manual mouth values
      if (speechEngine.sampleMouth(speechMouth, dt)) {
        working.ParamMouthOpenY = speechMouth.open;
        working.ParamMouthForm = speechMouth.form;
        working.ParamMouthFunnel = speechMouth.funnel;
        working.ParamMouthPucker = speechMouth.pucker;
      } else if (petTalkingRef.current) {
        // Lightweight silent lip-motion when external AI chat is streaming replies in pet mode
        const tTalk = now / 1000;
        const gate = 0.35 + 0.65 * Math.max(0, Math.sin(tTalk * 2.4));
        const syl = (Math.sin(tTalk * 11.5) * 0.5 + 0.5) * (Math.sin(tTalk * 4.3) * 0.35 + 0.65);
        working.ParamMouthOpenY = Math.max(working.ParamMouthOpenY, syl * 0.58 * gate);
        working.ParamMouthFunnel = Math.max(working.ParamMouthFunnel, Math.max(0, Math.cos(tTalk * 3.1)) * 0.28 * gate);
        working.ParamMouthForm = lerp(working.ParamMouthForm, 0.35 + Math.sin(tTalk * 2.9) * 0.25, 0.5);
      }

      // Smooth zero-tear body-part click reaction envelope (auto-returns cleanly after ~2s!)
      const activeReact = interactionRef.current;
      if (activeReact) {
        const age = (now - activeReact.startedAt) / 1000;
        if (age >= activeReact.duration) {
          interactionRef.current = null;
        } else {
          const attack = Math.min(1, age / 0.2);
          const release = Math.min(1, Math.max(0, (activeReact.duration - age) / 0.72));
          const env = attack * attack * (3 - 2 * attack) * (release * release * (3 - 2 * release));
          switch (activeReact.zone) {
            case 'headpat': {
              // Happy closed-eye crescent smile + gentle appreciative head nod & warm blush
              working.ParamEyeLOpen = lerp(working.ParamEyeLOpen, 0.06, env);
              working.ParamEyeROpen = lerp(working.ParamEyeROpen, 0.06, env);
              working.ParamEyeLSmile = Math.max(working.ParamEyeLSmile, env * 0.98);
              working.ParamEyeRSmile = Math.max(working.ParamEyeRSmile, env * 0.98);
              working.ParamCheek = Math.max(working.ParamCheek, env * 0.85);
              working.ParamMouthForm = lerp(working.ParamMouthForm, 0.72, env);
              working.ParamAngleY -= 7.5 * env;
              working.ParamAngleZ += (4.8 + Math.sin(age * 5.2) * 1.6) * env;
              break;
            }
            case 'cheek': {
              // Playful puffed-cheek shy blush + tiny cute pout + subtle shy head turn away
              working.ParamCheekPuff = Math.max(working.ParamCheekPuff, env * 0.9);
              working.ParamCheek = Math.max(working.ParamCheek, env * 1.0);
              working.ParamBrowLAngle = lerp(working.ParamBrowLAngle, 0.72, env);
              working.ParamBrowRAngle = lerp(working.ParamBrowRAngle, 0.72, env);
              working.ParamMouthOpenY = lerp(working.ParamMouthOpenY, 0, env);
              working.ParamMouthForm = lerp(working.ParamMouthForm, -0.65, env);
              working.ParamMouthPucker = Math.max(working.ParamMouthPucker, env * 0.85);
              working.ParamAngleX -= activeReact.side * 8.5 * env;
              working.ParamAngleZ -= activeReact.side * 4.5 * env;
              break;
            }
            case 'fan': {
              // Graceful 3-beat folding fan wave (strictly clamped inside safe wrist envelope!) + warm smile
              const wave = Math.sin(age * Math.PI * 2.6) * env;
              working.ParamArmR = Math.max(-0.65, Math.min(0.65, working.ParamArmR + wave * 0.58));
              working.ParamEyeLSmile = Math.max(working.ParamEyeLSmile, env * 0.72);
              working.ParamEyeRSmile = Math.max(working.ParamEyeRSmile, env * 0.72);
              working.ParamMouthOpenY = Math.max(working.ParamMouthOpenY, env * 0.28);
              working.ParamMouthForm = lerp(working.ParamMouthForm, 0.65, env);
              working.ParamCheek = Math.max(working.ParamCheek, env * 0.56);
              working.ParamBodyAngleZ -= 2.8 * env;
              break;
            }
            case 'handbag': {
              // Playful fingertip-pivoted handbag pendulum swing (strictly within +-8 deg!) + charming Wink
              const swing = Math.sin(age * Math.PI * 2.2) * env;
              working.ParamArmL = Math.max(-0.78, Math.min(0.78, working.ParamArmL + swing * 0.72));
              working.ParamEyeLOpen = lerp(working.ParamEyeLOpen, 0.0, env);
              working.ParamEyeLSmile = Math.max(working.ParamEyeLSmile, env * 1.0);
              working.ParamEyeRSmile = Math.max(working.ParamEyeRSmile, env * 0.42);
              working.ParamMouthForm = lerp(working.ParamMouthForm, 0.72, env);
              working.ParamAngleX += 6.5 * env;
              working.ParamAngleZ += 3.8 * env;
              break;
            }
            case 'emblem': {
              // Starry Qwen inspiration spark! Bright starry eyes + gentle delighted look up
              working.ParamEyeStarry = Math.max(working.ParamEyeStarry, env * 1.0);
              working.ParamEyeLOpen = Math.min(1.16, working.ParamEyeLOpen + 0.12 * env);
              working.ParamEyeROpen = Math.min(1.16, working.ParamEyeROpen + 0.12 * env);
              working.ParamBrowLY = Math.max(working.ParamBrowLY, env * 0.48);
              working.ParamBrowRY = Math.max(working.ParamBrowRY, env * 0.48);
              working.ParamMouthOpenY = Math.max(working.ParamMouthOpenY, env * 0.34);
              working.ParamMouthForm = lerp(working.ParamMouthForm, 0.58, env);
              working.ParamCheek = Math.max(working.ParamCheek, env * 0.58);
              working.ParamAngleY += 5.5 * env;
              break;
            }
          }
        }
      }

      const finalParams = physicsRef.current.update(
        dt,
        working,
        physicsConfigRef.current,
        allowAutoBlink
      );
      liveParamsRef.current = finalParams;

      const sheetOpen = isMobileRef.current && mobileSheetRef.current !== null;
      const targetPanYOffset = sheetOpen
        ? mobileSheetRef.current === 'expr' || mobileSheetRef.current === 'params'
          ? 0.1
          : 0.08
        : 0;
      const camAlpha = 1 - Math.exp(-9 * dt);
      sheetAutoOffsetRef.current.panY = lerp(sheetAutoOffsetRef.current.panY, targetPanYOffset, camAlpha);

      const baseOpts = renderOptionsRef.current;
      const effectiveOpts: RenderOptions =
        sheetOpen || Math.abs(sheetAutoOffsetRef.current.panY) > 0.002
          ? {
              ...baseOpts,
              zoom: baseOpts.zoom + sheetAutoOffsetRef.current.zoomAdd,
              panY: baseOpts.panY + sheetAutoOffsetRef.current.panY,
            }
          : baseOpts;

      rendererRef.current?.render(finalParams, effectiveOpts);

      if (latestTelemetry) {
        telemetryRef.current = latestTelemetry;
      }

      if (!isFrameless) {
        uiSyncAccum += dt;
        const detectedChanged =
          latestTelemetry !== null && latestTelemetry.faceDetected !== lastDetectedState;
        if (uiSyncAccum >= 0.066 || detectedChanged) {
          if (uiSyncAccum >= 0.066) {
            uiSyncAccum = 0;
            setUiParams({ ...finalParams });
          }
          if (latestTelemetry) {
            lastDetectedState = latestTelemetry.faceDetected;
            setTelemetry(latestTelemetry);
          }
        }
      }
    };

    rafId = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(rafId);
  }, [audioRef, drawLandmarksOverlay, iphoneTrackerRef, isFrameless, isObsMode, liveParamsRef, manualParamsRef, physicsRef, trackerRef, workingParamsRef]);

  const clearCamera = useCallback(() => {
    cameraStartRef.current = null;
    trackerRef.current.stop();
    setCameraStarting(false);
  }, [trackerRef]);

  const showPetBubble = useCallback(
    (text: string, durationMs = 2200) => {
      if (!isPetMode) return;
      const id = ++toastIdRef.current;
      const x = window.innerWidth * 0.5;
      const y = Math.max(76, window.innerHeight * 0.16);
      setInteractionBubble({ id, x, y, text });
      window.clearTimeout(bubbleTimerRef.current);
      bubbleTimerRef.current = window.setTimeout(() => {
        setInteractionBubble((cur) => (cur?.id === id ? null : cur));
      }, durationMs);
    },
    [isPetMode]
  );

  const showCameraError = useCallback((err: unknown) => {
    const error = err instanceof Error ? err.message : t.toastCameraFailed;
    const nextTel = { ...IDLE_TELEMETRY, error };
    telemetryRef.current = nextTel;
    setTelemetry(nextTel);
    showToast(t.toastCameraFailed);
    if (isPetMode) {
      setTrackingMode('cursor');
      showPetBubble(
        locale === 'zh-CN' || locale === 'zh-TW'
          ? '摄像头启动失败，已切回鼠标跟随 📷'
          : 'Camera unavailable, back to cursor mode 📷',
        3200
      );
    }
  }, [isPetMode, locale, showPetBubble, showToast, t.toastCameraFailed]);

  useEffect(() => {
    const video = videoRef.current;
    const tracker = trackerRef.current;
    if (!video || (!tracker.isRunning() && !cameraStartRef.current)) return;
    void tracker.attachVideo(video).catch((err: unknown) => {
      if (videoRef.current !== video) return;
      clearCamera();
      showCameraError(err);
    });
  }, [isMobile, clearCamera, showCameraError, trackerRef]);

  const startWebcam = useCallback(async () => {
    const video = videoRef.current;
    if (!video || cameraStartRef.current) return;
    const tracker = trackerRef.current;
    const start = tracker.start(video, t.cameraUnsupported);
    cameraStartRef.current = start;
    setCameraStarting(true);
    setTelemetry((prev) => ({ ...prev, error: undefined }));
    if (isPetMode) {
      showPetBubble(
        locale === 'zh-CN' || locale === 'zh-TW' ? '正在启动面部跟踪… 📷' : 'Starting face tracking… 📷',
        2600
      );
    }
    try {
      await start;
      if (cameraStartRef.current !== start || !tracker.isRunning()) return;
      setTrackingMode('webcam');
      setTelemetry((prev) => ({ ...prev, active: true, error: undefined }));
      showToast(t.toastTrackingOn);
      if (isPetMode) {
        showPetBubble(
          locale === 'zh-CN' || locale === 'zh-TW' ? '摄像头面部跟踪已开启 ✨' : 'Face tracking active ✨',
          2200
        );
      }
    } catch (err) {
      if (cameraStartRef.current === start) showCameraError(err);
    } finally {
      if (cameraStartRef.current === start) {
        cameraStartRef.current = null;
        setCameraStarting(false);
      }
    }
  }, [isPetMode, locale, showCameraError, showPetBubble, showToast, t.cameraUnsupported, t.toastTrackingOn, trackerRef]);

  const stopWebcam = useCallback((nextMode: TrackingMode = 'cursor') => {
    clearCamera();
    telemetryRef.current = IDLE_TELEMETRY;
    setTelemetry(IDLE_TELEMETRY);
    setTrackingMode(nextMode);
    showToast(t.toastTrackingOff);
  }, [clearCamera, showToast, t.toastTrackingOff]);

  const handleToggleCamera = useCallback(() => {
    if (trackerRef.current.isRunning()) {
      stopWebcam();
    } else {
      void startWebcam();
    }
  }, [startWebcam, stopWebcam, trackerRef]);

  const pushSharedControl = useCallback(
    (patch: Partial<SharedStudioControl>) => {
      if (isObsMode) return;
      void iphoneTrackerRef.current.pushControl(patch);
    },
    [iphoneTrackerRef, isObsMode]
  );

  const handleSelectCharacter = useCallback(
    (id: CharacterId) => {
      if (id === targetCharacterId) return;
      setTargetCharacterId(id);
      pushSharedControl({ characterId: id });
      const nextCopy = resolvePackCopy(getCharacterPack(id), locale);
      showToast(`${t.characterSwitched} ${nextCopy.name}`);
    },
    [locale, pushSharedControl, showToast, t.characterSwitched, targetCharacterId]
  );

  const handleChangeRenderOptions = useCallback((patch: Partial<RenderOptions>) => {
    setRenderOptions((prev) => ({ ...prev, ...patch }));
  }, []);

  const handleToggleTheme = useCallback(() => {
    setTheme((prev) => (prev === 'light' ? 'dark' : 'light'));
  }, []);

  const handleChangeTrackingConfig = useCallback(
    (patch: Partial<FaceTrackingConfig>) => {
      setTrackingConfig((c) => {
        const next = { ...c, ...patch };
        pushSharedControl({ trackingConfig: next });
        return next;
      });
    },
    [pushSharedControl]
  );

  const handleChangePartState = useCallback(
    (id: string, patch: { visible?: boolean; opacity?: number }) => {
      setPartStates((prev) => {
        const nextPart = { ...(prev[id] ?? { visible: true, opacity: 1 }), ...patch };
        if (typeof patch.visible === 'boolean') {
          pushSharedControl({ partVisibility: { [id]: nextPart.visible } });
        }
        return { ...prev, [id]: nextPart };
      });
    },
    [pushSharedControl]
  );

  const handleTogglePartGroup = useCallback(
    (groupLabel: string, partIds: string[], visible: boolean) => {
      pushHistory(groupLabel);
      const visPatch: Record<string, boolean> = {};
      setPartStates((prev) => {
        const next = { ...prev };
        for (const id of partIds) {
          next[id] = { ...(next[id] ?? { visible: true, opacity: 1 }), visible };
          visPatch[id] = visible;
        }
        return next;
      });
      pushSharedControl({ partVisibility: visPatch });
      showToast(`${visible ? extras.toastGroupShown : extras.toastGroupHidden}: ${groupLabel}`, { canUndo: true });
    },
    [extras.toastGroupHidden, extras.toastGroupShown, pushHistory, pushSharedControl, showToast]
  );

  const handleToggleProp = useCallback(
    (propId: string) => {
      const prop = activePack.props.find((p) => p.id === propId);
      const label = prop ? resolvePropLabel(prop, locale) : propId;
      const curVisible = !!partStatesRef.current[propId]?.visible;
      const nextVisible = !curVisible;
      pushHistory(label);
      setPartStates((prev) => ({
        ...prev,
        [propId]: { ...(prev[propId] ?? { visible: false, opacity: 1 }), visible: nextVisible },
      }));
      pushSharedControl({ partVisibility: { [propId]: nextVisible } });
      showToast(
        `${nextVisible ? extras.toastPropEnabled : extras.toastPropDisabled}: ${prop ? `${prop.icon} ` : ''}${label}`,
        { canUndo: true }
      );
    },
    [activePack.props, extras.toastPropDisabled, extras.toastPropEnabled, locale, pushHistory, pushSharedControl, showToast]
  );

  const handleToggleAllProps = useCallback(
    (visible: boolean) => {
      if (activePack.props.length === 0) return;
      pushHistory(extras.propsTitle);
      const visPatch: Record<string, boolean> = {};
      setPartStates((prev) => {
        const next = { ...prev };
        for (const prop of activePack.props) {
          next[prop.id] = { ...(next[prop.id] ?? { visible: false, opacity: 1 }), visible };
          visPatch[prop.id] = visible;
        }
        return next;
      });
      pushSharedControl({ partVisibility: visPatch });
      showToast(visible ? extras.toastPropsAllOn : extras.toastPropsAllOff, { canUndo: true });
    },
    [activePack.props, extras.propsTitle, extras.toastPropsAllOff, extras.toastPropsAllOn, pushHistory, pushSharedControl, showToast]
  );

  const handleResetParts = useCallback(() => {
    if (!manifest) return;
    pushHistory(extras.resetLayers);
    const resetMap: Record<string, { visible: boolean; opacity: number }> = {};
    const visPatch: Record<string, boolean> = {};
    for (const p of manifest.parts) {
      resetMap[p.id] = { visible: p.visible, opacity: p.opacity };
      visPatch[p.id] = p.visible;
    }
    setPartStates(resetMap);
    pushSharedControl({ partVisibility: visPatch });
    showToast(extras.toastLayersReset, { canUndo: true });
  }, [extras.resetLayers, extras.toastLayersReset, manifest, pushHistory, pushSharedControl, showToast]);

  const handleChangePhysics = useCallback((patch: Partial<PhysicsConfig>) => {
    setPhysicsConfig((prev) => ({ ...prev, ...patch }));
  }, []);

  const handleResetPhysics = useCallback(() => {
    pushHistory(extras.resetPhysics);
    setPhysicsConfig({ ...DEFAULT_PHYSICS_CONFIG });
    physicsRef.current.reset();
    showToast(extras.toastPhysicsReset, { canUndo: true });
  }, [extras.resetPhysics, extras.toastPhysicsReset, physicsRef, pushHistory, showToast]);

  const handleChangeTrackingSource = useCallback(
    (src: TrackingSource) => {
      setTrackingSource(src);
      try {
        window.localStorage.setItem(TRACKING_SOURCE_STORAGE_KEY, src);
      } catch {
        // ignore storage errors
      }
      if (src === 'iphone') {
        if (trackerRef.current.isRunning() || cameraStartRef.current) {
          clearCamera();
        }
        if (!iphoneStatusRef.current.connected) {
          setTelemetry(IDLE_TELEMETRY);
        }
      }
    },
    [clearCamera, trackerRef]
  );

  const handleChangeMode = useCallback(
    (mode: TrackingMode) => {
      if (mode !== 'webcam' && (trackerRef.current.isRunning() || cameraStartRef.current)) {
        stopWebcam(mode);
        return;
      }
      setTrackingMode(mode);
      if (mode === 'webcam' && trackingSourceRef.current === 'webcam' && !trackerRef.current.isRunning()) {
        if (isMobileRef.current) {
          setMobileSheet('tracking');
        }
        void startWebcam();
      }
    },
    [startWebcam, stopWebcam, trackerRef]
  );

  const handleStartPrivacyTracking = useCallback(() => {
    setTrackingSource('webcam');
    setTrackingConfig((c) => ({ ...c, privacyMode: true }));
    handleChangeMode('webcam');
  }, [handleChangeMode]);

  const handleSelectExpression = useCallback(
    (id: string) => {
      const preset = EXPRESSION_PRESETS.find((e) => e.id === id);
      pushHistory(t.exprNames[id] ?? preset?.nameZh ?? id);
      setActiveExpressionId(id);
      setActiveVowelId(null);
      if (preset) {
        targetExprRef.current = { ...preset.params };
      }
      pushSharedControl({ expressionId: id });
    },
    [pushHistory, pushSharedControl, t.exprNames]
  );

  const handleSelectVowel = useCallback((vowel: VowelPreset) => {
    setActiveVowelId(vowel.id);
    targetExprRef.current = { ...vowel.params };
  }, []);

  const handleChangeParam = useCallback((id: ParamId, value: number) => {
    targetExprRef.current = null;
    manualParamsRef.current[id] = value;
    setUiParams((prev) => ({ ...prev, [id]: value }));
    if (
      (trackingModeRef.current === 'cursor' || trackingModeRef.current === 'demo') &&
      (id.startsWith('ParamAngle') ||
        id.startsWith('ParamBody') ||
        id.startsWith('ParamEyeBall') ||
        id.startsWith('ParamArm'))
    ) {
      handleChangeMode('manual');
    }
  }, [handleChangeMode, manualParamsRef]);

  const handleResetParams = useCallback(() => {
    pushHistory(t.reset);
    const def = createDefaultParams();
    manualParamsRef.current = def;
    targetExprRef.current = null;
    physicsRef.current.reset();
    setActiveExpressionId('default');
    setActiveVowelId('REST');
    setUiParams(def);
    showToast(t.toastParamsReset, { canUndo: true });
  }, [manualParamsRef, physicsRef, pushHistory, showToast, t.reset, t.toastParamsReset]);

  const handleResetView = useCallback(() => {
    setRenderOptions((p) => ({
      ...p,
      zoom: isMobileRef.current ? 1.18 : 0.88,
      panX: 0,
      panY: isMobileRef.current ? -0.02 : -0.06,
    }));
  }, []);

  const handleToggleAudioLipSync = useCallback(async () => {
    if (audioActive) {
      audioRef.current.stop();
      setAudioActive(false);
      showToast(t.toastAudioOff);
    } else {
      try {
        await audioRef.current.start();
        setAudioActive(true);
        showToast(t.toastAudioOn);
      } catch {
        showToast(t.toastMicDenied);
      }
    }
  }, [audioActive, audioRef, showToast, t.toastAudioOff, t.toastAudioOn, t.toastMicDenied]);

  const handleCalibrate = useCallback(() => {
    trackerRef.current.calibrateNeutral();
    iphoneTrackerRef.current.calibrateNeutral();
    pushSharedControl({ calibrateSeq: Date.now() });
    showToast(t.toastCalibrated);
  }, [iphoneTrackerRef, pushSharedControl, showToast, t.toastCalibrated, trackerRef]);

  const handleToggleIphoneConnect = useCallback(async () => {
    if (iphoneStatusRef.current.connected) {
      setIphoneConnecting(true);
      try {
        const st = await iphoneTrackerRef.current.disconnectPhone();
        setIphoneStatus(st);
        setTelemetry(IDLE_TELEMETRY);
        showToast(t.toastIphoneDisconnected);
      } finally {
        setIphoneConnecting(false);
      }
      return;
    }

    const cleanIp = iphoneIpInput.trim();
    if (!cleanIp) {
      showToast(t.toastIphoneNeedIp);
      return;
    }
    try {
      window.localStorage.setItem(IPHONE_IP_STORAGE_KEY, cleanIp);
    } catch {
      // ignore storage errors
    }

    setIphoneConnecting(true);
    setTelemetry((prev) => ({ ...prev, error: undefined }));
    try {
      clearCamera();
      const portNum = Number(iphonePortInput.trim()) || 21412;
      const st = await iphoneTrackerRef.current.connectPhone(cleanIp, portNum);
      setIphoneBridgeAvailable(true);
      setIphoneStatus(st);
      setTrackingSource('iphone');
      setTrackingMode('webcam');
      const partVis: Record<string, boolean> = {};
      for (const [id, ps] of Object.entries(partStatesRef.current)) {
        partVis[id] = ps.visible;
      }
      pushSharedControl({
        characterId: targetCharacterId,
        expressionId: activeExpressionRef.current,
        partVisibility: partVis,
        trackingConfig: trackingConfigRef.current,
      });
      showToast(t.toastIphoneRequested);
    } catch (err) {
      const code = err instanceof Error ? err.message : '';
      const msg =
        code === 'INVALID_IPV4'
          ? t.toastIphoneInvalidIp
          : code === 'BRIDGE_UNAVAILABLE'
            ? t.iphoneBridgeLocalOnly
            : code && code !== 'CONNECT_FAILED'
              ? code
              : t.toastIphoneConnectFailed;
      if (code === 'BRIDGE_UNAVAILABLE') {
        setIphoneBridgeAvailable(false);
      }
      setTelemetry({ ...IDLE_TELEMETRY, error: msg });
      showToast(msg);
    } finally {
      setIphoneConnecting(false);
    }
  }, [
    clearCamera,
    iphoneIpInput,
    iphonePortInput,
    iphoneTrackerRef,
    pushSharedControl,
    showToast,
    t.iphoneBridgeLocalOnly,
    t.toastIphoneConnectFailed,
    t.toastIphoneDisconnected,
    t.toastIphoneInvalidIp,
    t.toastIphoneNeedIp,
    t.toastIphoneRequested,
    targetCharacterId,
  ]);

  const handleCopyObsUrl = useCallback(() => {
    const basePath = `${window.location.origin}${window.location.pathname}`;
    const obsUrl = `${basePath}?obs=1&char=${encodeURIComponent(targetCharacterId)}&zoom=1.25&panY=-0.18`;
    if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
      void navigator.clipboard.writeText(obsUrl).then(
        () => showToast(t.toastObsUrlCopied),
        () => showToast(obsUrl)
      );
    } else {
      showToast(obsUrl);
    }
  }, [showToast, t.toastObsUrlCopied, targetCharacterId]);

  // Probe & subscribe to the local Vite iPhone UDP -> SSE bridge (gracefully skipped on static hosts & pet mode)
  const shouldProbeBridge = !isPetMode && (isObsMode || trackingSource === 'iphone' || isLocalBridgeHost());
  useEffect(() => {
    if (!shouldProbeBridge) return;
    let cancelled = false;
    const tracker = iphoneTrackerRef.current;

    async function initBridge() {
      const probed = await tracker.probeBridge();
      if (cancelled) return;
      if (!probed) {
        setIphoneBridgeAvailable(false);
        return;
      }
      setIphoneBridgeAvailable(true);
      setIphoneStatus(probed);
      if (probed.iphoneIp) {
        setIphoneIpInput((cur) => cur || probed.iphoneIp);
      }

      tracker.subscribe({
        onStatus: (st) => {
          setIphoneStatus(st);
          if (st.iphoneIp) {
            setIphoneIpInput((cur) => cur || st.iphoneIp);
          }
          if (
            !isObsMode &&
            st.receiving &&
            trackingSourceRef.current === 'iphone' &&
            trackingModeRef.current !== 'webcam'
          ) {
            setTrackingMode('webcam');
          }
          if (
            !st.connected &&
            trackingSourceRef.current === 'iphone' &&
            !trackerRef.current.isRunning()
          ) {
            setTelemetry((prev) => (prev.error ? prev : IDLE_TELEMETRY));
          }
        },
        onControl: (ctrl) => {
          syncedControlRef.current = ctrl;
          if (!isObsMode) return;
          const syncedPack = findCharacterPack(ctrl.characterId);
          if (syncedPack) {
            setTargetCharacterId(syncedPack.id);
          }
          if (ctrl.expressionId) {
            setActiveExpressionId(ctrl.expressionId);
            setActiveVowelId(null);
            const preset = EXPRESSION_PRESETS.find((e) => e.id === ctrl.expressionId);
            if (preset) {
              targetExprRef.current = { ...preset.params };
            }
          }
          if (ctrl.partVisibility && typeof ctrl.partVisibility === 'object') {
            const visPatch = ctrl.partVisibility;
            setPartStates((prev) => {
              const next = { ...prev };
              for (const [partId, visible] of Object.entries(visPatch)) {
                next[partId] = { ...(next[partId] ?? { visible: true, opacity: 1 }), visible };
              }
              return next;
            });
          }
          if (ctrl.trackingConfig) {
            setTrackingConfig((c) => ({ ...c, ...ctrl.trackingConfig }));
          }
          if (ctrl.calibrateSeq && ctrl.calibrateSeq > lastAppliedCalibrateSeqRef.current) {
            lastAppliedCalibrateSeqRef.current = ctrl.calibrateSeq;
            tracker.calibrateNeutral();
          }
        },
        onHotkey: (hk) => {
          if (hk >= 1 && hk <= EXPRESSION_PRESETS.length) {
            const preset = EXPRESSION_PRESETS[hk - 1];
            if (preset) {
              setActiveExpressionId(preset.id);
              setActiveVowelId(null);
              targetExprRef.current = { ...preset.params };
              if (!isObsMode) {
                pushSharedControl({ expressionId: preset.id });
              }
            }
          }
        },
      });
    }

    void initBridge();
    return () => {
      cancelled = true;
      tracker.unsubscribe();
    };
  }, [iphoneTrackerRef, isObsMode, pushSharedControl, shouldProbeBridge, trackerRef]);

  const handleSnapshot = useCallback(() => {
    const dataUrl = rendererRef.current?.captureSnapshot();
    if (!dataUrl) return;
    const a = document.createElement('a');
    a.href = dataUrl;
    a.download = `${activePack.id}-live2d-${Date.now()}.png`;
    a.click();
    showToast(t.toastSnapshotSaved);
  }, [activePack.id, showToast, t.toastSnapshotSaved]);

  const handleExportRigJson = useCallback(() => {
    if (!manifest) return;
    const payload = {
      ...manifest,
      currentParams: liveParamsRef.current,
      physicsConfig,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: 'application/json' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${activePack.id}-live2d-rig.json`;
    a.click();
    URL.revokeObjectURL(url);
    showToast(t.toastExported);
  }, [activePack.id, liveParamsRef, manifest, physicsConfig, showToast, t.toastExported]);

  const handleToggleInspector = useCallback(() => {
    setInspectorOpen((v) => !v);
  }, []);

  const handleOpenCommandPalette = useCallback(() => setCommandPaletteOpen(true), []);
  const handleCloseCommandPalette = useCallback(() => setCommandPaletteOpen(false), []);
  const handleOpenShortcuts = useCallback(() => setShortcutsOpen(true), []);
  const handleCloseShortcuts = useCallback(() => setShortcutsOpen(false), []);

  useEffect(() => {
    const stage = stageRef.current;
    if (!stage || isPetMode) return;

    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const factor = e.deltaY < 0 ? 1.07 : 0.93;
      setRenderOptions((prev) => ({
        ...prev,
        zoom: Math.max(0.55, Math.min(3.2, prev.zoom * factor)),
      }));
    };
    stage.addEventListener('wheel', onWheel, { passive: false });
    return () => stage.removeEventListener('wheel', onWheel);
  }, [isPetMode]);

  const triggerZoneInteraction = useCallback(
    (zone: HitZone, side: number, bubbleX: number, bubbleY: number) => {
      if (isObsMode) return;
      interactionRef.current = {
        zone,
        startedAt: performance.now(),
        duration: zone === 'fan' || zone === 'handbag' ? 2.15 : 1.95,
        side,
      };
      const isZh = locale === 'zh-CN' || locale === 'zh-TW';
      const labels: Record<HitZone, string> = isZh
        ? {
            headpat: '轻轻摸头 ～ 很舒服呢 ✨',
            cheek: '欸…别戳脸啦 😳',
            fan: '轻摇折扇 · 清风徐来 🎐',
            handbag: '手包里装满了灵感喔 👜✨',
            emblem: '千问灵感已点亮 ✦',
          }
        : {
            headpat: 'Headpat ~ so comfy ✨',
            cheek: 'Hey… don’t poke my cheek! 😳',
            fan: 'Gentle breeze from the fan 🎐',
            handbag: 'Full of ideas inside! 👜✨',
            emblem: 'Spark of inspiration ✦',
          };
      const id = ++toastIdRef.current;
      setInteractionBubble({ id, x: bubbleX, y: bubbleY, text: labels[zone] });
      window.clearTimeout(bubbleTimerRef.current);
      bubbleTimerRef.current = window.setTimeout(() => {
        setInteractionBubble((cur) => (cur?.id === id ? null : cur));
      }, 1750);
    },
    [isObsMode, locale]
  );

  const triggerHitInteraction = useCallback(
    (clientX: number, clientY: number) => {
      if (isObsMode) return;
      const hit = rendererRef.current?.hitTestClientPoint(clientX, clientY, renderOptionsRef.current);
      if (!hit) return;
      triggerZoneInteraction(hit.zone, hit.side, clientX, clientY);
    },
    [isObsMode, triggerZoneInteraction]
  );

  // Desktop Pet Bridge (`window.__live2dPet`) for transparent always-on-top native shell
  useEffect(() => {
    if (!isPetMode) return;
    const api = {
      setGlobalCursor: (nx: number, ny: number) => {
        cursorTargetRef.current = {
          x: Math.max(-1, Math.min(1, nx)),
          y: Math.max(-1, Math.min(1, ny)),
        };
      },
      setExpression: (id: string) => {
        handleSelectExpression(id);
      },
      setCharacter: (id: string) => {
        const pack = findCharacterPack(id);
        if (pack) handleSelectCharacter(pack.id);
      },
      setFollowMode: (mode: TrackingMode) => {
        if (mode === 'webcam') {
          trackingSourceRef.current = 'webcam';
          setTrackingSource('webcam');
        } else {
          mockTrackingRef.current = null;
        }
        handleChangeMode(mode);
      },
      startWebcam: () => {
        trackingSourceRef.current = 'webcam';
        setTrackingSource('webcam');
        mockTrackingRef.current = null;
        setTrackingMode('webcam');
        void startWebcam();
      },
      stopWebcam: (nextMode: TrackingMode = 'cursor') => {
        mockTrackingRef.current = null;
        stopWebcam(nextMode);
      },
      calibrateFace: () => {
        handleCalibrate();
        showPetBubble(
          locale === 'zh-CN' || locale === 'zh-TW' ? '面捕正脸中心已校准 🎯' : 'Face center calibrated 🎯',
          2000
        );
      },
      showBubble: (text: string, durationMs = 2400) => {
        showPetBubble(text, durationMs);
      },
      setTalking: (talking: boolean) => {
        petTalkingRef.current = Boolean(talking);
      },
      setExternalFaceFrame: (
        payload: {
          enabled: boolean;
          params?: Partial<ParamValues>;
          faceDetected?: boolean;
          fps?: number;
        } | null
      ) => {
        if (!payload || !payload.enabled) {
          mockTrackingRef.current = null;
          setTelemetry((prev) => ({ ...prev, active: false, faceDetected: false, fps: 0 }));
          return;
        }
        const detected = payload.faceDetected ?? true;
        mockTrackingRef.current = {
          enabled: true,
          params: payload.params ?? {},
          telemetry: {
            active: true,
            fps: payload.fps ?? 30,
            faceDetected: detected,
            confidence: detected ? 0.96 : 0,
            headYaw: payload.params?.ParamAngleX ?? 0,
            headPitch: payload.params?.ParamAngleY ?? 0,
            headRoll: payload.params?.ParamAngleZ ?? 0,
            jawOpen: payload.params?.ParamMouthOpenY ?? 0,
            eyeBlinkL: 1 - (payload.params?.ParamEyeLOpen ?? 1),
            eyeBlinkR: 1 - (payload.params?.ParamEyeROpen ?? 1),
          },
          landmarks: [],
        };
        setTrackingMode('webcam');
      },
      triggerInteraction: (zone: HitZone) => {
        const cx = window.innerWidth * 0.5;
        const cy = Math.max(84, window.innerHeight * 0.24);
        triggerZoneInteraction(zone, zone === 'fan' ? -1 : 1, cx, cy);
      },
      triggerClickAt: (clientX: number, clientY: number) => {
        triggerHitInteraction(clientX, clientY);
      },
      hitTestCharacter: (clientX: number, clientY: number): boolean => {
        return (
          rendererRef.current?.isPointOnCharacter(clientX, clientY, renderOptionsRef.current) ??
          false
        );
      },
      getState: () => {
        const tel = telemetryRef.current;
        return {
          ready: shownCharacterId !== null,
          characterId: targetCharacterId,
          expressionId: activeExpressionId,
          trackingMode,
          cameraStarting,
          webcamRunning: trackerRef.current.isRunning() || Boolean(mockTrackingRef.current?.enabled),
          faceDetected: tel.faceDetected,
          trackingFps: tel.fps,
          renderFps: renderFpsRef.current,
          detectMs: trackerRef.current.getAverageDetectMs(),
          trackingError: tel.error ?? null,
        };
      },
    };
    (window as unknown as { __live2dPet?: typeof api }).__live2dPet = api;
    return () => {
      delete (window as unknown as { __live2dPet?: typeof api }).__live2dPet;
    };
  }, [
    activeExpressionId,
    cameraStarting,
    handleCalibrate,
    handleChangeMode,
    handleSelectCharacter,
    handleSelectExpression,
    isPetMode,
    locale,
    showPetBubble,
    shownCharacterId,
    startWebcam,
    stopWebcam,
    targetCharacterId,
    trackerRef,
    trackingMode,
    triggerHitInteraction,
    triggerZoneInteraction,
  ]);

  // Desktop drag pan (guarded strictly to canvas clicks so HUD buttons inside <main> never start drags)
  const handleStageMouseDown = (e: React.MouseEvent) => {
    if (e.button !== 0 || e.target !== canvasRef.current) return;
    isDraggingRef.current = true;
    dragStartRef.current = {
      x: e.clientX,
      y: e.clientY,
      panX: renderOptions.panX,
      panY: renderOptions.panY,
    };
  };

  const handleStageMouseMove = (e: React.MouseEvent) => {
    if (!isDraggingRef.current || isPetMode) return;
    const dx = ((e.clientX - dragStartRef.current.x) / window.innerWidth) * 2;
    const dy = -((e.clientY - dragStartRef.current.y) / window.innerHeight) * 2;
    setRenderOptions((prev) => ({
      ...prev,
      panX: Math.max(-1.0, Math.min(1.0, dragStartRef.current.panX + dx)),
      panY: Math.max(-1.2, Math.min(1.2, dragStartRef.current.panY + dy)),
    }));
  };

  const handleStageMouseUp = (e: React.MouseEvent) => {
    const wasDragging = isDraggingRef.current;
    isDraggingRef.current = false;
    if (!wasDragging || e.target !== canvasRef.current) return;
    const dist = Math.hypot(e.clientX - dragStartRef.current.x, e.clientY - dragStartRef.current.y);
    if (dist < 5) {
      triggerHitInteraction(e.clientX, e.clientY);
    }
  };

  const handleStageMouseLeave = () => {
    isDraggingRef.current = false;
  };

  const handleStageDoubleClick = (e: React.MouseEvent) => {
    if (isPetMode || e.target !== canvasRef.current) return;
    interactionRef.current = null;
    setInteractionBubble(null);
    handleResetView();
  };

  // Mobile native multi-touch gestures: 1-finger follow/pan, 2-finger pinch-zoom & pan, double-tap reset
  const handleStageTouchStart = (e: React.TouchEvent) => {
    if (e.target !== canvasRef.current) return;
    const g = touchGestureRef.current;
    if (e.touches.length === 1) {
      const touch = e.touches[0];
      const now = Date.now();
      if (now - g.lastTapTime < 280) {
        handleResetView();
        g.lastTapTime = 0;
        g.mode = 'none';
        return;
      }
      g.lastTapTime = now;
      g.mode = 'single';
      g.startX = touch.clientX;
      g.startY = touch.clientY;
      g.startPanX = renderOptionsRef.current.panX;
      g.startPanY = renderOptionsRef.current.panY;

      if (trackingModeRef.current === 'cursor') {
        const nx = (touch.clientX / window.innerWidth) * 2 - 1;
        const ny = -((touch.clientY / window.innerHeight) * 2 - 1);
        cursorTargetRef.current = {
          x: Math.max(-1, Math.min(1, nx)),
          y: Math.max(-1, Math.min(1, ny)),
        };
      }
    } else if (e.touches.length === 2) {
      const [t0, t1] = [e.touches[0], e.touches[1]];
      const dist = Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
      g.mode = 'pinch';
      g.startDist = Math.max(10, dist);
      g.startZoom = renderOptionsRef.current.zoom;
      g.startX = (t0.clientX + t1.clientX) * 0.5;
      g.startY = (t0.clientY + t1.clientY) * 0.5;
      g.startPanX = renderOptionsRef.current.panX;
      g.startPanY = renderOptionsRef.current.panY;
    }
  };

  const handleStageTouchMove = (e: React.TouchEvent) => {
    const g = touchGestureRef.current;
    if (g.mode === 'single' && e.touches.length === 1) {
      const touch = e.touches[0];
      if (trackingModeRef.current === 'cursor') {
        const nx = (touch.clientX / window.innerWidth) * 2 - 1;
        const ny = -((touch.clientY / window.innerHeight) * 2 - 1);
        cursorTargetRef.current = {
          x: Math.max(-1, Math.min(1, nx)),
          y: Math.max(-1, Math.min(1, ny)),
        };
      } else {
        const dx = ((touch.clientX - g.startX) / window.innerWidth) * 2;
        const dy = -((touch.clientY - g.startY) / window.innerHeight) * 2;
        setRenderOptions((prev) => ({
          ...prev,
          panX: Math.max(-0.85, Math.min(0.85, g.startPanX + dx)),
          panY: Math.max(-0.85, Math.min(0.85, g.startPanY + dy)),
        }));
      }
    } else if (g.mode === 'pinch' && e.touches.length === 2) {
      const [t0, t1] = [e.touches[0], e.touches[1]];
      const dist = Math.hypot(t1.clientX - t0.clientX, t1.clientY - t0.clientY);
      const midX = (t0.clientX + t1.clientX) * 0.5;
      const midY = (t0.clientY + t1.clientY) * 0.5;
      const nextZoom = Math.max(0.55, Math.min(2.6, g.startZoom * (dist / g.startDist)));
      const dx = ((midX - g.startX) / window.innerWidth) * 2;
      const dy = -((midY - g.startY) / window.innerHeight) * 2;
      setRenderOptions((prev) => ({
        ...prev,
        zoom: nextZoom,
        panX: Math.max(-0.85, Math.min(0.85, g.startPanX + dx)),
        panY: Math.max(-0.85, Math.min(0.85, g.startPanY + dy)),
      }));
    }
  };

  const handleStageTouchEnd = (e: React.TouchEvent) => {
    if (e.touches.length === 0) {
      touchGestureRef.current.mode = 'none';
    }
  };

  const stageBgClass = isFrameless
    ? ''
    : renderOptions.backgroundStyle === 'transparent'
      ? 'checker-backdrop'
      : renderOptions.backgroundStyle === 'studio'
        ? 'studio-stage-grid'
        : '';

  const stageBgStyle: React.CSSProperties = isFrameless
    ? { background: 'transparent' }
    : renderOptions.backgroundStyle === 'dark'
      ? { background: 'radial-gradient(circle at 50% 40%, #17223a 0%, #090d16 100%)' }
      : renderOptions.backgroundStyle === 'chroma'
        ? { background: '#00b140' }
        : {};

  // Auto-start webcam face tracking in OBS/Pet mode when explicitly requested via ?mode=webcam
  useEffect(() => {
    if (
      (isObsMode || isPetMode) &&
      initialQueryRef.current.mode === 'webcam' &&
      (isPetMode || initialQueryRef.current.source === 'webcam')
    ) {
      void startWebcam();
    }
  }, [initialQueryRef, isObsMode, isPetMode, startWebcam]);

  // Global keyboard-first studio shortcuts
  useEffect(() => {
    if (isFrameless) return;
    const onKey = (e: KeyboardEvent) => {
      const mod = e.metaKey || e.ctrlKey;
      if (mod && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setShortcutsOpen(false);
        setCommandPaletteOpen((v) => !v);
        return;
      }
      if (mod && e.key.toLowerCase() === 'z') {
        if (e.target instanceof HTMLInputElement || e.target instanceof HTMLTextAreaElement) return;
        e.preventDefault();
        if (e.shiftKey) {
          handleRedo();
        } else {
          handleUndo();
        }
        return;
      }
      if (e.key === 'Escape') {
        if (commandPaletteOpen) {
          setCommandPaletteOpen(false);
          return;
        }
        if (shortcutsOpen) {
          setShortcutsOpen(false);
          return;
        }
        return;
      }
      if (commandPaletteOpen || shortcutsOpen) return;
      if (
        e.target instanceof HTMLInputElement ||
        e.target instanceof HTMLTextAreaElement ||
        e.target instanceof HTMLSelectElement
      ) {
        return;
      }
      if (mod || e.altKey) return;

      const lower = e.key.toLowerCase();
      if (e.key === '?') {
        e.preventDefault();
        setShortcutsOpen(true);
      } else if (lower === 'm' && CHARACTER_PACKS.length > 1) {
        e.preventDefault();
        handleSelectCharacter(getNextCharacterId(targetCharacterId));
      } else if (lower === 'w') {
        e.preventDefault();
        setRenderOptions((p) => ({ ...p, showMeshWireframe: !p.showMeshWireframe }));
      } else if (lower === 'd') {
        e.preventDefault();
        handleToggleTheme();
      } else if (e.key === '0') {
        e.preventDefault();
        handleResetView();
      } else if (e.key === ' ') {
        e.preventDefault();
        handleChangeMode(trackingModeRef.current === 'demo' ? 'cursor' : 'demo');
      } else {
        const idx = parseInt(e.key, 10);
        if (idx >= 1 && idx <= EXPRESSION_PRESETS.length) {
          handleSelectExpression(EXPRESSION_PRESETS[idx - 1].id);
        }
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [
    commandPaletteOpen,
    handleChangeMode,
    handleRedo,
    handleResetView,
    handleSelectCharacter,
    handleSelectExpression,
    handleToggleTheme,
    handleUndo,
    isFrameless,
    shortcutsOpen,
    targetCharacterId,
  ]);

  return (
    <div
      className="relative w-full h-full overflow-hidden select-none"
      style={{
        position: 'relative',
        width: '100vw',
        height: '100vh',
        overflow: 'hidden',
        userSelect: 'none',
        background: isFrameless ? 'transparent' : undefined,
      }}
    >
      {/* Hidden video element for headless OBS & Desktop Pet webcam mode */}
      {isFrameless && (
        <video
          ref={videoRef}
          playsInline
          autoPlay
          muted
          style={{
            position: 'fixed',
            top: 0,
            left: 0,
            width: '2px',
            height: '2px',
            opacity: 0.001,
            pointerEvents: 'none',
          }}
        />
      )}

      {/* Desktop Chrome (>= 1024px) */}
      {!isFrameless && !isMobile && (
        <>
          <TopToolbar
            activeCharacterId={targetCharacterId}
            onSelectCharacter={handleSelectCharacter}
            characterLoading={isSwitchingCharacter}
            trackingMode={trackingMode}
            onChangeMode={handleChangeMode}
            showMeshWireframe={renderOptions.showMeshWireframe}
            backgroundStyle={renderOptions.backgroundStyle}
            onChangeRenderOptions={handleChangeRenderOptions}
            theme={theme}
            onToggleTheme={handleToggleTheme}
            onSnapshot={handleSnapshot}
            faceDetected={telemetry.faceDetected}
            onOpenCommandPalette={handleOpenCommandPalette}
            onOpenShortcuts={handleOpenShortcuts}
          />

          <TrackingDock
            activeExpressionId={activeExpressionId}
            onSelectExpression={handleSelectExpression}
            activeVowelId={activeVowelId}
            onSelectVowel={handleSelectVowel}
            characterProps={activePack.props}
            partStates={partStates}
            onToggleProp={handleToggleProp}
            onToggleAllProps={handleToggleAllProps}
            trackingConfig={trackingConfig}
            onChangeTrackingConfig={handleChangeTrackingConfig}
            telemetry={telemetry}
            cameraStarting={cameraStarting}
            onToggleCamera={handleToggleCamera}
            onCalibrate={handleCalibrate}
            onToggleAudioLipSync={() => void handleToggleAudioLipSync()}
            audioActive={audioActive}
            videoRef={videoRef}
            overlayCanvasRef={overlayCanvasRef}
            trackingSource={trackingSource}
            onChangeTrackingSource={handleChangeTrackingSource}
            iphoneBridgeAvailable={iphoneBridgeAvailable}
            iphoneStatus={iphoneStatus}
            iphoneIpInput={iphoneIpInput}
            onChangeIphoneIpInput={setIphoneIpInput}
            iphonePortInput={iphonePortInput}
            onChangeIphonePortInput={setIphonePortInput}
            iphoneConnecting={iphoneConnecting}
            onToggleIphoneConnect={() => void handleToggleIphoneConnect()}
            onCopyObsUrl={handleCopyObsUrl}
          />

          <InspectorPanel
            open={inspectorOpen}
            onToggleOpen={handleToggleInspector}
            tab={inspectorTab}
            onChangeTab={setInspectorTab}
            capabilities={capabilities}
            params={uiParams}
            onChangeParam={handleChangeParam}
            onResetParams={handleResetParams}
            manifest={manifest}
            partStates={partStates}
            onChangePartState={handleChangePartState}
            onTogglePartGroup={handleTogglePartGroup}
            onResetParts={handleResetParts}
            physicsConfig={physicsConfig}
            onChangePhysics={handleChangePhysics}
            onResetPhysics={handleResetPhysics}
            onExportRigJson={handleExportRigJson}
          />
        </>
      )}

      {/* Mobile & Compact Tablet Chrome (< 1024px) */}
      {!isFrameless && isMobile && (
        <MobileStudioChrome
          activeCharacterId={targetCharacterId}
          onSelectCharacter={handleSelectCharacter}
          characterLoading={isSwitchingCharacter}
          capabilities={capabilities}
          characterProps={activePack.props}
          onToggleProp={handleToggleProp}
          onToggleAllProps={handleToggleAllProps}
          activeSheet={mobileSheet}
          onChangeSheet={setMobileSheet}
          trackingMode={trackingMode}
          onChangeMode={handleChangeMode}
          renderOptions={renderOptions}
          onChangeRenderOptions={handleChangeRenderOptions}
          onResetView={handleResetView}
          theme={theme}
          onToggleTheme={handleToggleTheme}
          onSnapshot={handleSnapshot}
          fpsSpanRef={mobileFpsSpanRef}
          activeExpressionId={activeExpressionId}
          onSelectExpression={handleSelectExpression}
          activeVowelId={activeVowelId}
          onSelectVowel={handleSelectVowel}
          trackingConfig={trackingConfig}
          onChangeTrackingConfig={handleChangeTrackingConfig}
          telemetry={telemetry}
          cameraStarting={cameraStarting}
          onToggleCamera={handleToggleCamera}
          onCalibrate={handleCalibrate}
          onToggleAudioLipSync={() => void handleToggleAudioLipSync()}
          audioActive={audioActive}
          videoRef={videoRef}
          overlayCanvasRef={overlayCanvasRef}
          params={uiParams}
          onChangeParam={handleChangeParam}
          onResetParams={handleResetParams}
          manifest={manifest}
          partStates={partStates}
          onChangePartState={handleChangePartState}
          physicsConfig={physicsConfig}
          onChangePhysics={handleChangePhysics}
          onExportRigJson={handleExportRigJson}
        />
      )}

      {/* Full-Bleed Live2D WebGL2 Stage (Mouse + Multi-Touch Pinch/Pan/Follow) */}
      <main
        ref={stageRef}
        className={`relative w-full h-full flex items-center justify-center touch-none ${isPetMode ? 'cursor-default' : 'cursor-grab active:cursor-grabbing'} ${stageBgClass}`}
        style={{
          position: 'relative',
          width: '100%',
          height: '100%',
          overflow: 'hidden',
          ...stageBgStyle,
        }}
        onMouseDown={handleStageMouseDown}
        onMouseMove={handleStageMouseMove}
        onMouseUp={handleStageMouseUp}
        onMouseLeave={handleStageMouseLeave}
        onDoubleClick={handleStageDoubleClick}
        onTouchStart={handleStageTouchStart}
        onTouchMove={handleStageTouchMove}
        onTouchEnd={handleStageTouchEnd}
        onTouchCancel={handleStageTouchEnd}
      >
        <canvas
          ref={canvasRef}
          className="w-full h-full block relative z-10 stage-canvas-transition"
          style={{
            display: 'block',
            position: 'relative',
            width: '100%',
            height: '100%',
            zIndex: 10,
            opacity: isSwitchingCharacter ? 0.65 : 1,
            transform: isSwitchingCharacter ? 'scale(0.985)' : 'scale(1)',
          }}
        />

        {!isObsMode && interactionBubble && (
          <div
            key={interactionBubble.id}
            className="fixed z-30 pointer-events-none px-3.5 py-1.5 rounded-full text-[12px] font-medium shadow-lg backdrop-blur-md border transition-all duration-300"
            style={{
              position: 'fixed',
              zIndex: 30,
              pointerEvents: 'none',
              padding: '6px 14px',
              borderRadius: '9999px',
              fontSize: '12px',
              fontWeight: 600,
              whiteSpace: 'nowrap',
              boxShadow: '0 8px 24px rgba(47, 38, 102, 0.16)',
              left: Math.max(88, Math.min(window.innerWidth - 88, interactionBubble.x)),
              top: Math.max(48, interactionBubble.y - 28),
              transform: 'translate(-50%, -100%)',
              background: 'rgba(255, 255, 255, 0.92)',
              border: '1px solid rgba(124, 108, 230, 0.36)',
              color: '#2F2666',
            }}
          >
            {interactionBubble.text}
          </div>
        )}

        {isInitialLoading && (
          <div className="absolute inset-0 z-20 flex flex-col items-center justify-center gap-3 pointer-events-none">
            <div className="w-10 h-10 rounded-full border-[3px] border-[var(--md-sys-color-primary)] border-t-transparent animate-spin" />
            <p className="text-[13px] font-medium text-[var(--md-sys-color-on-surface-variant)]">
              {t.loadingModel}
            </p>
          </div>
        )}

        {loadError && (
          <div
            className="absolute z-20 px-4 py-3 rounded-[16px] text-[13px] font-medium"
            style={{
              background: 'var(--md-sys-color-error-container)',
              color: 'var(--md-sys-color-on-error-container)',
            }}
          >
            {t.loadFailed}: {loadError}
          </div>
        )}

        {/* Desktop Floating Bottom Stage HUD Pill */}
        {!isFrameless && !isMobile && (
          <div className="fixed bottom-4 left-1/2 -translate-x-1/2 z-20 h-10 px-2 rounded-full hig-material flex items-center gap-1">
            <button
              type="button"
              onClick={handleUndo}
              disabled={!historyMeta.canUndo}
              className="md3-interactive w-7 h-7 rounded-full flex items-center justify-center cursor-pointer disabled:opacity-35 disabled:cursor-default hover:bg-black/5 dark:hover:bg-white/10"
              title={`${t.undo} (⌘Z)`}
              aria-label={t.undo}
            >
              <Undo2 className="w-3.5 h-3.5" />
            </button>

            <button
              type="button"
              onClick={handleRedo}
              disabled={!historyMeta.canRedo}
              className="md3-interactive w-7 h-7 rounded-full flex items-center justify-center cursor-pointer disabled:opacity-35 disabled:cursor-default hover:bg-black/5 dark:hover:bg-white/10"
              title={`${t.redo} (⌘⇧Z)`}
              aria-label={t.redo}
            >
              <Redo2 className="w-3.5 h-3.5" />
            </button>

            <div className="w-px h-4 mx-0.5" style={{ background: 'var(--hig-separator)' }} />

            <button
              type="button"
              onClick={() =>
                setRenderOptions((p) => ({ ...p, zoom: Math.max(0.55, p.zoom - 0.12) }))
              }
              className="md3-interactive w-7 h-7 rounded-full flex items-center justify-center cursor-pointer hover:bg-black/5 dark:hover:bg-white/10"
              title={t.zoomOut}
            >
              <ZoomOut className="w-3.5 h-3.5" />
            </button>

            <span className="font-mono-num text-[11px] font-semibold w-11 text-center">
              {Math.round(renderOptions.zoom * 100)}%
            </span>

            <button
              type="button"
              onClick={() =>
                setRenderOptions((p) => ({ ...p, zoom: Math.min(3.2, p.zoom + 0.12) }))
              }
              className="md3-interactive w-7 h-7 rounded-full flex items-center justify-center cursor-pointer hover:bg-black/5 dark:hover:bg-white/10"
              title={t.zoomIn}
            >
              <ZoomIn className="w-3.5 h-3.5" />
            </button>

            <div className="w-px h-4 mx-0.5" style={{ background: 'var(--hig-separator)' }} />

            <button
              type="button"
              onClick={handleResetView}
              className="md3-interactive px-2 h-7 rounded-full text-[11px] font-medium flex items-center gap-1 cursor-pointer hover:bg-black/5 dark:hover:bg-white/10"
              title={`${t.recenter} (0)`}
            >
              <Maximize2 className="w-3 h-3" />
              <span>{t.recenter}</span>
            </button>

            <div className="w-px h-4 mx-0.5" style={{ background: 'var(--hig-separator)' }} />

            <div className="flex items-center gap-1.5 px-2 text-[11px] font-mono-num text-[var(--md-sys-color-on-surface-variant)]">
              <span className="w-2 h-2 rounded-full" style={{ background: '#49C936' }} />
              <span>
                <span ref={desktopFpsSpanRef}>60</span> FPS
              </span>
            </div>
          </div>
        )}
      </main>

      {/* Command Palette (⌘K / Ctrl+K) */}
      {!isFrameless && (
        <CommandPalette
          open={commandPaletteOpen}
          onClose={handleCloseCommandPalette}
          activeCharacterId={targetCharacterId}
          onSelectCharacter={handleSelectCharacter}
          activeExpressionId={activeExpressionId}
          onSelectExpression={handleSelectExpression}
          characterProps={activePack.props}
          partStates={partStates}
          onToggleProp={handleToggleProp}
          onToggleAllProps={handleToggleAllProps}
          trackingMode={trackingMode}
          onChangeMode={handleChangeMode}
          onStartPrivacyTracking={handleStartPrivacyTracking}
          onToggleAudioLipSync={() => void handleToggleAudioLipSync()}
          audioActive={audioActive}
          showMeshWireframe={renderOptions.showMeshWireframe}
          backgroundStyle={renderOptions.backgroundStyle}
          onChangeRenderOptions={handleChangeRenderOptions}
          theme={theme}
          onToggleTheme={handleToggleTheme}
          onSnapshot={handleSnapshot}
          onResetParams={handleResetParams}
          onResetView={handleResetView}
          onResetParts={handleResetParts}
          onResetPhysics={handleResetPhysics}
          onToggleInspector={handleToggleInspector}
          inspectorOpen={inspectorOpen}
          onExportRigJson={handleExportRigJson}
          onUndo={handleUndo}
          onRedo={handleRedo}
          canUndo={historyMeta.canUndo}
          canRedo={historyMeta.canRedo}
          onOpenShortcuts={handleOpenShortcuts}
        />
      )}

      {/* Keyboard Shortcuts Reference Modal (?) */}
      {!isFrameless && <ShortcutHelpModal open={shortcutsOpen} onClose={handleCloseShortcuts} />}

      {/* Adaptive Toast Notification with optional Undo button */}
      {!isPetMode && toast && (
        <div
          className="fixed left-1/2 -translate-x-1/2 z-40 px-4 py-2 rounded-full hig-material-elevated flex items-center gap-2 text-[12px] font-medium whitespace-nowrap"
          style={{
            color: 'var(--md-sys-color-on-surface)',
            ...(isMobile
              ? { top: 'calc(max(8px, env(safe-area-inset-top)) + 58px)' }
              : { bottom: '64px' }),
          }}
        >
          <Sparkles className="w-3.5 h-3.5 text-[var(--md-sys-color-primary)]" />
          <span>{toast.message}</span>
          {toast.canUndo && (
            <button
              type="button"
              onClick={handleUndo}
              className="md3-interactive ml-1 px-2 py-0.5 rounded-full text-[11px] font-semibold cursor-pointer"
              style={{
                background: 'var(--md-sys-color-primary-container)',
                color: 'var(--md-sys-color-on-primary-container)',
              }}
            >
              {t.undo}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

export default App;
