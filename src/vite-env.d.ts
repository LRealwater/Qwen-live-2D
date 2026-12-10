/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Set to `true` or `1` at build time to include the Dafeiyu character pack. Default: hidden. */
  readonly VITE_SHOW_DAFEIYU?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
