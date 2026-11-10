import * as AvatarPrimitive from '@radix-ui/react-avatar'
import { Toaster as SonnerToaster } from 'sonner'
import { cn } from '@/shared/lib/utils'

export { toast } from 'sonner'

/** Iniciais de um nome: "Ana Paula Souza" → "AS". */
export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean)
  if (parts.length === 0) return '?'
  const first = parts[0]?.[0] ?? ''
  const last = parts.length > 1 ? (parts[parts.length - 1]?.[0] ?? '') : ''
  return (first + last).toUpperCase()
}

export function Avatar({ name, className }: { name: string; className?: string }) {
  return (
    <AvatarPrimitive.Root
      className={cn('inline-flex size-8 shrink-0 items-center justify-center overflow-hidden rounded-full bg-accent/15', className)}
    >
      <AvatarPrimitive.Fallback className="text-xs font-semibold text-accent" delayMs={0}>
        {initials(name)}
      </AvatarPrimitive.Fallback>
    </AvatarPrimitive.Root>
  )
}

/** Toaster global (feedback de mutação). Montado uma vez no app. */
export function Toaster({ theme }: { theme: 'light' | 'dark' }) {
  return <SonnerToaster theme={theme} position="bottom-right" richColors closeButton duration={5000} />
}

/** Texto visível só para leitor de tela. */
export function VisuallyHidden({ children }: { children: React.ReactNode }) {
  return <span className="sr-only">{children}</span>
}

/** Atalho de teclado exibido (ex.: ⌘K). */
export function Kbd({ children }: { children: React.ReactNode }) {
  return (
    <kbd className="rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[0.7rem] text-muted-foreground">
      {children}
    </kbd>
  )
}
