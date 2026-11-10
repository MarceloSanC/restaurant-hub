import { Store } from 'lucide-react'
import type { ReactNode } from 'react'
import { branding } from '@/shared/config/branding'
import { useDocumentTitle } from '@/shared/ui/page'

/** Moldura das telas públicas: marca + um cartão central. */
export function AuthLayout({ title, description, children, footer }: { title: string; description?: ReactNode; children: ReactNode; footer?: ReactNode }) {
  useDocumentTitle(title)
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-8 bg-background px-4 py-10">
      <div className="flex items-center gap-2.5">
        <span className="flex size-9 items-center justify-center rounded-lg bg-accent text-accent-foreground">
          <Store className="size-5" aria-hidden />
        </span>
        <span className="flex flex-col leading-tight">
          <span className="font-semibold">{branding.appName}</span>
          <span className="text-xs text-muted-foreground">{branding.tagline}</span>
        </span>
      </div>
      <div className="flex w-full max-w-sm flex-col gap-6 rounded-xl border border-border bg-card p-6 shadow-sm sm:p-8">
        <div className="flex flex-col gap-1.5">
          <h1 className="text-xl font-semibold tracking-tight">{title}</h1>
          {description && <p className="text-sm text-muted-foreground">{description}</p>}
        </div>
        {children}
      </div>
      {footer}
    </main>
  )
}
