/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE_URL?: string
  readonly VITE_USE_MOCK?: string
  readonly VITE_MOCK_SCENARIO?: string
  readonly VITE_SIGNUP_TERMS_VERSION?: string
  readonly VITE_BRAND_NAME?: string
  readonly VITE_BRAND_TAGLINE?: string
  readonly VITE_BRAND_ACCENT?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}
