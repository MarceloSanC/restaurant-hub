/**
 * Branding white-label: tudo que é específico de uma marca vive aqui, não espalhado
 * pela UI. O nome do produto ainda é de trabalho (overview §1), então nada é fixo.
 */
export interface Branding {
  appName: string
  tagline: string
  accentColor: string | null
}

export const branding: Branding = {
  appName: import.meta.env.VITE_BRAND_NAME ?? 'Restaurant Hub',
  tagline: import.meta.env.VITE_BRAND_TAGLINE ?? 'Gestão de restaurantes',
  accentColor: import.meta.env.VITE_BRAND_ACCENT ?? null,
}

/** Aplica a cor de acento e o título do documento. Chamar uma vez no bootstrap. */
export function applyBranding(b: Branding = branding): void {
  if (b.accentColor) document.documentElement.style.setProperty('--accent', b.accentColor)
  document.title = b.appName
}
