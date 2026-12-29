import { WifiOff } from 'lucide-react'
import { formatInstantTime } from '@/shared/lib/format'
import type { Polled } from '@/shared/lib/usePolled'
import { Button } from './button'

/**
 * Dado velho na tela sem ninguém saber é o erro caro aqui: o aviso diz de que hora é o que se vê.
 * `what` abre a frase: “A fila abaixo é a” das 20:15 e pode ter mudado.
 */
export function ConnectionNotice({ polled, what }: { polled: Pick<Polled<unknown>, 'lost' | 'updatedAt' | 'retry'>; what: string }) {
  if (!polled.lost) return null
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-lg border border-negative/30 bg-negative/10 px-4 py-3 text-foreground"
    >
      <WifiOff className="size-5 shrink-0 text-negative" aria-hidden />
      <p className="min-w-0 flex-1 basis-56 text-sm">
        <strong className="block font-semibold">Sem conexão com o servidor</strong>
        {what} das {formatInstantTime(polled.updatedAt)} e pode ter mudado. Esta tela tenta de novo sozinha.
      </p>
      <Button variant="outline" onClick={polled.retry}>
        Tentar agora
      </Button>
    </div>
  )
}
