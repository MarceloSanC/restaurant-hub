import * as AlertDialog from '@radix-ui/react-alert-dialog'
import { useState, type ReactNode } from 'react'
import { cn } from '@/shared/lib/utils'
import { buttonVariants } from './button-variants'
import { FormError } from './field'
import { errorMessage } from '@/shared/api/errors'
import { useOpenerFocus } from './use-opener-focus'

interface ConfirmDialogProps {
  /** Elemento que abre o diálogo (normalmente um Button). Dispensável quando a tela controla `open`. */
  trigger?: ReactNode
  /**
   * Aberto por quem usa, para quando o gatilho pode sumir com o diálogo aberto: um item de menu, ou
   * a linha de uma lista que se atualiza sozinha.
   */
  open?: boolean
  onOpenChange?: (open: boolean) => void
  title: ReactNode
  description: ReactNode
  /** Rótulo da ação — verbo específico ("Desligar Ana"), nunca "OK". */
  confirmLabel: string
  cancelLabel?: string
  tone?: 'default' | 'destructive'
  /** Pode lançar: o erro aparece dentro do diálogo e ele continua aberto. */
  onConfirm: () => Promise<unknown> | void
  /**
   * A pessoa fechou sem confirmar (depois de uma recusa, inclusive). É aqui que se relê uma lista
   * cuja linha contém este diálogo: relida antes, a linha some e leva junto o motivo da recusa.
   */
  onDismiss?: () => void
}

/**
 * Confirmação de ação destrutiva ou irreversível. Mantém o diálogo aberto enquanto a
 * promessa roda e mostra o erro do servidor no próprio diálogo.
 */
export function ConfirmDialog({
  trigger,
  open: controlled,
  onOpenChange,
  title,
  description,
  confirmLabel,
  cancelLabel = 'Cancelar',
  tone = 'default',
  onConfirm,
  onDismiss,
}: ConfirmDialogProps) {
  const [uncontrolled, setUncontrolled] = useState(false)
  const open = controlled ?? uncontrolled
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const focus = useOpenerFocus()

  function setOpen(next: boolean) {
    setUncontrolled(next)
    onOpenChange?.(next)
  }

  async function handleConfirm(event: React.MouseEvent) {
    event.preventDefault()
    setPending(true)
    setError(null)
    try {
      await onConfirm()
      setOpen(false)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <AlertDialog.Root
      open={open}
      onOpenChange={(next) => {
        setOpen(next)
        if (next) return
        setError(null)
        onDismiss?.()
      }}
    >
      {trigger && <AlertDialog.Trigger asChild>{trigger}</AlertDialog.Trigger>}
      <AlertDialog.Portal>
        <AlertDialog.Overlay data-print-hide className="fixed inset-0 z-50 bg-black/50" />
        <AlertDialog.Content
          className="fixed top-1/2 left-1/2 z-50 flex w-[calc(100vw-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 flex-col gap-4 rounded-lg border border-border bg-popover p-6 text-popover-foreground shadow-lg"
          onCloseAutoFocus={focus.onCloseAutoFocus}
        >
          {focus.opener}
          <AlertDialog.Title className="text-lg font-semibold">{title}</AlertDialog.Title>
          <AlertDialog.Description asChild>
            <div className="text-sm text-muted-foreground">{description}</div>
          </AlertDialog.Description>
          <FormError message={error} />
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <AlertDialog.Cancel className={buttonVariants({ variant: 'outline' })}>{cancelLabel}</AlertDialog.Cancel>
            <AlertDialog.Action
              className={cn(buttonVariants({ variant: tone === 'destructive' ? 'destructive' : 'default' }))}
              onClick={handleConfirm}
              disabled={pending}
              aria-busy={pending || undefined}
            >
              {pending ? 'Aguarde…' : confirmLabel}
            </AlertDialog.Action>
          </div>
        </AlertDialog.Content>
      </AlertDialog.Portal>
    </AlertDialog.Root>
  )
}
