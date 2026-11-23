import type { ComponentProps, ReactNode } from 'react'
import { useEffect } from 'react'
import { branding } from '@/shared/config/branding'
import { cn } from '@/shared/lib/utils'

/** Define o `<title>` da aba enquanto a página está montada. */
export function useDocumentTitle(title: string | null): void {
  useEffect(() => {
    if (title === null) return
    const previous = document.title
    document.title = `${title} · ${branding.appName}`
    return () => {
      document.title = previous
    }
  }, [title])
}

interface PageHeaderProps {
  title: string
  description?: ReactNode
  /** Ações primárias da página (à direita no desktop, abaixo no mobile). */
  actions?: ReactNode
  /** Linha acima do título: breadcrumb, selo de prévia… */
  eyebrow?: ReactNode
  /**
   * `false` quando uma tela FILHA define o `<title>` (layout com seções): o efeito do pai
   * roda depois do dos filhos e sobrescreveria o título da seção.
   */
  setsDocumentTitle?: boolean
}

/** Cabeçalho de página: um único `h1` por tela + descrição + ações. */
export function PageHeader({ title, description, actions, eyebrow, setsDocumentTitle = true }: PageHeaderProps) {
  useDocumentTitle(setsDocumentTitle ? title : null)
  return (
    <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
      <div className="flex min-w-0 flex-col gap-1.5">
        {/* Em linha: como item da coluna flex, um selo esticaria na largura toda. */}
        {eyebrow && <div className="flex flex-wrap items-center gap-2">{eyebrow}</div>}
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
        {description && <div className="max-w-3xl text-sm text-muted-foreground">{description}</div>}
      </div>
      {actions && <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>}
    </header>
  )
}

/** Container de página padrão dentro do shell. */
export function Page({ className, ...props }: ComponentProps<'div'>) {
  return <div className={cn('mx-auto flex w-full max-w-7xl flex-col gap-6', className)} {...props} />
}

/** Grade responsiva de KPIs/cards. */
export function Grid({ className, ...props }: ComponentProps<'div'>) {
  return <div className={cn('grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4', className)} {...props} />
}

/** Indicador numérico com rótulo — o número é o herói, o rótulo explica. */
export function Stat({
  label,
  value,
  hint,
  icon,
  tone = 'default',
}: {
  label: string
  value: ReactNode
  hint?: ReactNode
  icon?: ReactNode
  tone?: 'default' | 'positive' | 'negative' | 'warning'
}) {
  const valueTone = {
    default: 'text-foreground',
    positive: 'text-positive',
    negative: 'text-negative',
    warning: 'text-warning-text',
  }[tone]
  return (
    <div className="flex flex-col gap-2 rounded-lg border border-border bg-card p-4 shadow-xs">
      <div className="flex items-center justify-between gap-2 text-sm text-muted-foreground">
        <span>{label}</span>
        {icon && <span className="text-muted-foreground [&_svg]:size-4" aria-hidden>{icon}</span>}
      </div>
      <div className={cn('tabular text-2xl font-semibold tracking-tight', valueTone)}>{value}</div>
      {hint && <div className="text-xs text-muted-foreground">{hint}</div>}
    </div>
  )
}
