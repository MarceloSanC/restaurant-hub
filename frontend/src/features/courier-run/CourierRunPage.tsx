import { CheckCircle2, LinkIcon, RefreshCw, WifiOff, type LucideIcon } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import type { CourierRun, CourierStop } from '@/shared/api/schema'
import { formatInstantTime, plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { useDocumentTitle } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { OutcomeSheet, type OutcomeTarget } from './components/OutcomeSheet'
import { SettledStop, StopCard } from './components/StopCard'
import { failureMessage } from './lib/messages'
import { useCourierRun, type Ended } from './useCourierRun'

type Courier = ReturnType<typeof useCourierRun>

/**
 * `/entrega#código` — as paradas de uma saída no celular do entregador, sem login (Stage 12.4 do
 * backend). Página à parte do app da equipe: não usa sessão, roteador nem nada de `entities/`.
 */
export function CourierRunPage() {
  useDocumentTitle('Entregas')
  const courier = useCourierRun()
  const { run, ended } = courier
  return (
    <main className="mx-auto flex min-h-dvh w-full max-w-lg flex-col gap-4 px-4 py-5 text-base">
      {ended ? (
        <EndedScreen ended={ended} courier={courier} />
      ) : run.data ? (
        <Stops run={run.data} courier={courier} />
      ) : run.isError ? (
        <Screen icon={WifiOff} title="Não deu para abrir as entregas" alert>
          <p>{failureMessage(run.error)}</p>
          <BigButton pending={run.isFetching} onClick={() => void run.refetch()}>
            Tentar de novo
          </BigButton>
        </Screen>
      ) : (
        <div className="flex flex-col gap-4" aria-busy="true" aria-label="Carregando as entregas">
          <Skeleton className="h-8 w-40" />
          <Skeleton className="h-64 w-full" />
          <Skeleton className="h-64 w-full" />
        </div>
      )}
    </main>
  )
}

function Stops({ run, courier }: { run: CourierRun; courier: Courier }) {
  const [target, setTarget] = useState<OutcomeTarget | null>(null)
  const departed = run.status === 'en_route'
  const numbered = run.stops.map((stop, index) => ({ stop, position: index + 1 }))
  const open = numbered.filter(({ stop }) => stop.outcome === null)
  const settled = numbered.filter(({ stop }) => stop.outcome !== null)
  const { run: query, marks, unsent, sending } = courier
  // Relida no meio da escolha, a parada pode já ter sido marcada pela equipe.
  const chosen = target && open.some(({ stop }) => stop.delivery_id === target.stop.delivery_id) ? target : null

  return (
    <>
      <header className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Entregas</h1>
          <p role="status">
            {settled.length} de {plural(run.stops.length, 'parada marcada', 'paradas marcadas')}
          </p>
        </div>
        <Button variant="outline" className="h-11 text-base" pending={query.isFetching} onClick={() => void query.refetch()}>
          {!query.isFetching && <RefreshCw aria-hidden />}
          Atualizar
        </Button>
      </header>

      {courier.refusals.length > 0 && (
        <Callout tone="negative" title="Confira a lista" className="text-base">
          <ul className="flex flex-col gap-1 text-foreground">
            {courier.refusals.map((refusal, index) => (
              <li key={index}>{refusal}</li>
            ))}
          </ul>
          <Button variant="outline" className="mt-2 h-11 text-base" onClick={courier.dismissRefusals}>
            Entendi
          </Button>
        </Callout>
      )}
      {unsent > 0 && sending === null && (
        <div role="alert" className="flex flex-col gap-2 rounded-lg border-2 border-negative bg-card p-4">
          <p className="text-lg font-semibold text-negative">
            {plural(unsent, 'parada marcada ainda não foi enviada', 'paradas marcadas ainda não foram enviadas')}
          </p>
          <p>{courier.failure ?? 'O restaurante ainda não recebeu.'} Não feche esta página: ela tenta de novo sozinha.</p>
          <BigButton onClick={courier.resend}>Enviar agora</BigButton>
        </div>
      )}
      {query.isError && unsent === 0 && (
        <Callout tone="warning" title="Esta lista pode estar desatualizada" className="text-base">
          <span className="text-foreground">
            {failureMessage(query.error)} A lista é a das {formatInstantTime(query.dataUpdatedAt)}.
          </span>
        </Callout>
      )}
      {!departed && (
        <Callout tone="info" title="A saída ainda não foi liberada" className="text-base">
          <span className="text-foreground">Você já pode ver as paradas. Para marcar, espere o restaurante registrar a saída.</span>
        </Callout>
      )}

      {open.length > 0 && (
        <ol aria-label="Paradas a fazer" className="flex flex-col gap-4">
          {open.map(({ stop, position }) => (
            <StopCard
              key={stop.delivery_id}
              stop={stop}
              position={position}
              mark={marks[stop.delivery_id]}
              sending={sending === stop.delivery_id}
              canSettle={departed}
              onChoose={(outcome) => setTarget({ stop, outcome })}
            />
          ))}
        </ol>
      )}
      {settled.length > 0 && (
        <section aria-labelledby="settled-stops" className="flex flex-col gap-2">
          <h2 id="settled-stops" className="text-lg font-semibold">
            Já marcadas
          </h2>
          <ol className="flex flex-col gap-2">
            {settled.map(({ stop, position }) => (
              <SettledStop key={stop.delivery_id} stop={stop} position={position} />
            ))}
          </ol>
        </section>
      )}

      <OutcomeSheet
        target={chosen}
        onClose={() => setTarget(null)}
        onConfirm={(stop: CourierStop, outcome) => {
          setTarget(null)
          courier.mark(stop.delivery_id, outcome)
        }}
      />
    </>
  )
}

/** Fim da linha: nada de cliente nesta tela. Link vencido, trocado ou inventado dizem a mesma coisa. */
function EndedScreen({ ended, courier }: { ended: Ended; courier: Courier }) {
  const { unsent, sending } = courier
  return (
    <Screen
      icon={ended === 'finished' ? CheckCircle2 : LinkIcon}
      title={ended === 'finished' ? 'Saída encerrada' : 'Este link não abre nenhuma entrega'}
    >
      <p>
        {ended === 'finished'
          ? 'Todas as paradas foram marcadas. Pode fechar esta página.'
          : 'A saída já foi encerrada ou o link foi trocado. Se você ainda tem entregas para fazer, peça um link novo ao restaurante e abra por ele.'}
      </p>
      {unsent > 0 && (
        <div role="alert" className="flex flex-col gap-3 rounded-lg border-2 border-negative p-4 text-left">
          <p className="font-semibold text-negative">
            O restaurante não recebeu {plural(unsent, 'parada que você marcou', 'paradas que você marcou')}
          </p>
          <p>Ligue para o restaurante e conte o que aconteceu.</p>
          <Button variant="outline" className="h-12 text-base" pending={sending !== null} onClick={courier.resend}>
            Tentar enviar de novo
          </Button>
        </div>
      )}
    </Screen>
  )
}

function Screen({ icon: Icon, title, alert, children }: { icon: LucideIcon; title: string; alert?: boolean; children: ReactNode }) {
  // A lista some e leva o foco junto: ele passa para o título da tela nova.
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => heading.current?.focus(), [])
  return (
    <div role={alert ? 'alert' : undefined} className="flex flex-1 flex-col items-center justify-center gap-4 text-center">
      <Icon className="size-12" aria-hidden />
      <h1 ref={heading} tabIndex={-1} className="text-2xl font-semibold tracking-tight outline-hidden">
        {title}
      </h1>
      {children}
    </div>
  )
}

/** A ação que importa, na largura do polegar e no maior contraste do tema (sol). */
function BigButton(props: React.ComponentProps<typeof Button>) {
  return <Button className="h-12 w-full bg-foreground text-base text-background hover:bg-foreground/90" {...props} />
}
