import { Check, Copy, Printer } from 'lucide-react'
import { useState } from 'react'
import { branding } from '@/shared/config/branding'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Dialog, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'
import { toast } from '@/shared/ui/misc'

export interface IssuedSetupLink {
  /** URL completo `…/definir-senha?token=…` — vem UMA vez na resposta do servidor. */
  link: string
  email: string
  employeeName: string
}

/**
 * Mostra o link de definição de senha do canal "entregar em mãos". O servidor não tem
 * rota que o reemita (A.4): fechou, perdeu — por isso não fecha ao clicar fora e o aviso
 * vem antes de tudo. O cartão é o bloco de impressão: na impressão só ele aparece
 * (o resto do diálogo e a ficha por trás levam `data-print-hide`).
 */
export function SetupLinkDialog({ issued, onClose }: { issued: IssuedSetupLink | null; onClose: () => void }) {
  return (
    <Dialog open={issued !== null} onOpenChange={(open) => !open && onClose()}>
      <DialogContent
        size="md"
        onInteractOutside={(event) => event.preventDefault()}
        onEscapeKeyDown={(event) => event.preventDefault()}
        className="print:static print:max-h-none print:max-w-none print:translate-x-0 print:translate-y-0 print:border-0 print:p-0 print:shadow-none print:[&>button]:hidden"
      >
        {issued && <SetupLinkBody issued={issued} onClose={onClose} />}
      </DialogContent>
    </Dialog>
  )
}

function SetupLinkBody({ issued, onClose }: { issued: IssuedSetupLink; onClose: () => void }) {
  const [copied, setCopied] = useState(false)

  async function copy() {
    try {
      await navigator.clipboard.writeText(issued.link)
      setCopied(true)
      toast.success('Link copiado.')
    } catch {
      toast.error('Não foi possível copiar automaticamente. Selecione o link no cartão e copie manualmente.')
    }
  }

  return (
    <>
      <div data-print-hide className="flex flex-col gap-4">
        <DialogHeader
          title="Link de acesso gerado"
          description={`Entregue este link a ${issued.employeeName}: é por ele que a senha é definida.`}
        />
        <Callout tone="warning" title="Copie ou imprima agora — este link não aparece de novo">
          Depois de fechar esta janela não há como ver o link outra vez. Se ele se perder, a pessoa abre a tela de login,
          toca em “Esqueci minha senha” e informa o e-mail abaixo para receber um link novo.
        </Callout>
      </div>

      <section
        aria-label="Cartão de acesso"
        className="flex flex-col gap-3 rounded-lg border border-dashed border-border bg-card p-4 text-sm text-foreground"
      >
        <p className="text-xs font-medium tracking-wide text-muted-foreground uppercase">{branding.appName} · primeiro acesso</p>
        <div className="flex flex-col gap-0.5">
          <p className="text-base font-semibold">{issued.employeeName}</p>
          <p className="text-muted-foreground">
            Seu login: <span className="font-medium text-foreground">{issued.email}</span>
          </p>
        </div>
        <ol className="flex list-decimal flex-col gap-1 pl-5 text-muted-foreground">
          <li>Abra o link abaixo no celular ou no computador.</li>
          <li>Crie a sua senha.</li>
          <li>Entre com o seu e-mail e a senha criada.</li>
        </ol>
        <p className="rounded-md bg-muted px-3 py-2 font-mono text-xs break-all select-all">{issued.link}</p>
        <p className="text-xs text-muted-foreground">Vale por 7 dias (168 horas) e funciona uma única vez.</p>
      </section>

      <DialogFooter data-print-hide>
        <Button variant="ghost" onClick={onClose}>
          Já entreguei, fechar
        </Button>
        <Button variant="outline" onClick={() => window.print()}>
          <Printer aria-hidden />
          Imprimir cartão
        </Button>
        <Button onClick={() => void copy()}>
          {copied ? <Check aria-hidden /> : <Copy aria-hidden />}
          {copied ? 'Link copiado' : 'Copiar link'}
        </Button>
      </DialogFooter>
    </>
  )
}
