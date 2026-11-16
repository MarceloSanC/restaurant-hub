import { useState, type ReactNode } from 'react'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { FormError } from '@/shared/ui/field'
import { errorMessage } from '@/shared/api/errors'

interface ActionDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  /** Explicação da ação e das consequências. */
  children: ReactNode
  /** Verbo específico ("Desligar Ana"), nunca "OK". */
  confirmLabel: string
  tone?: 'default' | 'destructive'
  /** Pode lançar: a mensagem aparece dentro do diálogo e ele continua aberto. */
  onConfirm: () => Promise<unknown>
  /** Traduz o erro lançado para o texto exibido. */
  describeError?: (error: unknown) => string
}

/**
 * Confirmação CONTROLADA (`open`/`onOpenChange`) — a mesma ação é aberta pelo menu do
 * cabeçalho e pela aba "Ações", então o estado mora na página. Para confirmação com
 * gatilho próprio, use o `ConfirmDialog` de `shared/ui`.
 */
export function ActionDialog({ open, onOpenChange, title, children, ...confirm }: ActionDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent size="md">
        <DialogHeader title={title} />
        <div className="flex flex-col gap-3 text-sm text-muted-foreground">{children}</div>
        <ConfirmFooter {...confirm} onDone={() => onOpenChange(false)} />
      </DialogContent>
    </Dialog>
  )
}

/** Rodapé com estado próprio: nasce de novo a cada abertura (erro antigo não reaparece). */
function ConfirmFooter({
  confirmLabel,
  tone = 'default',
  onConfirm,
  describeError = errorMessage,
  onDone,
}: Pick<ActionDialogProps, 'confirmLabel' | 'tone' | 'onConfirm' | 'describeError'> & { onDone: () => void }) {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function confirm() {
    setPending(true)
    setError(null)
    try {
      await onConfirm()
      onDone()
    } catch (err) {
      setError(describeError(err))
      setPending(false)
    }
  }

  return (
    <>
      <FormError message={error} />
      <DialogFooter>
        <DialogClose asChild>
          <Button variant="outline">Cancelar</Button>
        </DialogClose>
        <Button variant={tone === 'destructive' ? 'destructive' : 'default'} pending={pending} onClick={() => void confirm()}>
          {confirmLabel}
        </Button>
      </DialogFooter>
    </>
  )
}
