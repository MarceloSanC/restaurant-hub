import { AlertCircle, Construction, Inbox, Lock, RefreshCw, type LucideIcon } from 'lucide-react'
import type { ReactNode } from 'react'
import { isApiError, plannedObject, type PlannedRef } from '@/shared/api/errors'
import { Button } from './button'
import { cn } from '@/shared/lib/utils'

/**
 * Os quatro estados de uma tela de dados — mutuamente exclusivos (DESIGN.md §4):
 * carregando (skeleton), erro (`ErrorState`), vazio (`EmptyState`) e dado.
 * Um quinto aparece só no modo `live`: rota prevista ainda sem backend
 * (`NotAvailableState`), derivado do `ApiError` `not_available`.
 */

function StateFrame({
  icon: Icon,
  tone,
  title,
  children,
  action,
  className,
  role,
}: {
  icon: LucideIcon
  tone: 'neutral' | 'negative' | 'info' | 'warning'
  title: ReactNode
  children?: ReactNode
  action?: ReactNode
  className?: string
  role?: 'alert' | 'status'
}) {
  const toneClass = {
    neutral: 'bg-muted text-muted-foreground',
    negative: 'bg-negative/15 text-negative',
    info: 'bg-info/15 text-info',
    warning: 'bg-warning/25 text-warning-text',
  }[tone]
  return (
    <div
      role={role}
      className={cn(
        'flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed border-border bg-card px-6 py-10 text-center',
        className,
      )}
    >
      <div className={cn('flex size-11 items-center justify-center rounded-full', toneClass)}>
        <Icon className="size-5" aria-hidden />
      </div>
      <p className="text-sm font-semibold text-foreground">{title}</p>
      {children && <div className="max-w-md text-sm text-muted-foreground">{children}</div>}
      {action && <div className="mt-1 flex flex-wrap justify-center gap-2">{action}</div>}
    </div>
  )
}

export function EmptyState({
  icon = Inbox,
  title,
  children,
  action,
  className,
}: {
  icon?: LucideIcon
  title: ReactNode
  children?: ReactNode
  action?: ReactNode
  className?: string
}) {
  return (
    <StateFrame icon={icon} tone="neutral" title={title} action={action} className={className}>
      {children}
    </StateFrame>
  )
}

export function NotAvailableState({ planned, className }: { planned?: PlannedRef; className?: string }) {
  return (
    <StateFrame icon={Construction} tone="info" title="Recurso em desenvolvimento" className={className} role="status">
      <p>
        O backend ainda não oferece {plannedObject(planned)}
        {planned?.stage ? (
          <>
            {' '}
            — chega com a <strong className="text-foreground">Stage {planned.stage}</strong>.
          </>
        ) : (
          ' — o pedido está registrado como lacuna da API.'
        )}
      </p>
      <p className="mt-2">Para navegar a tela com dados de exemplo, use o modo de demonstração (VITE_USE_MOCK=true).</p>
    </StateFrame>
  )
}

/** Erro de carregamento com retry. Reconhece 403, o restaurante que só consulta e "em desenvolvimento", e muda o tom. */
export function ErrorState({
  error,
  onRetry,
  className,
}: {
  error: unknown
  onRetry?: () => void
  className?: string
}) {
  if (isApiError(error) && error.isNotAvailable) {
    return <NotAvailableState planned={error.planned} className={className} />
  }
  if (isApiError(error) && error.isForbidden) {
    return (
      <StateFrame icon={Lock} tone="warning" title="Acesso negado" className={className} role="alert">
        Seu papel não permite ver este conteúdo, ou a unidade não está entre as suas. Peça acesso ao dono do restaurante.
      </StateFrame>
    )
  }
  if (isApiError(error) && error.isReadOnly) {
    return (
      <StateFrame icon={Lock} tone="warning" title="O restaurante só pode consultar" className={className} role="alert">
        {error.message}
      </StateFrame>
    )
  }
  const message = error instanceof Error ? error.message : 'Não foi possível carregar.'
  return (
    <StateFrame
      icon={AlertCircle}
      tone="negative"
      title="Não foi possível carregar"
      className={className}
      role="alert"
      action={
        onRetry && (
          <Button variant="outline" size="sm" onClick={onRetry}>
            <RefreshCw aria-hidden />
            Tentar novamente
          </Button>
        )
      }
    >
      {message}
    </StateFrame>
  )
}
