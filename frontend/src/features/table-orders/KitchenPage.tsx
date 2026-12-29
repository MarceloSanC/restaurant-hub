import { Maximize, Minimize, MonitorUp, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Button } from '@/shared/ui/button'
import { Page, PageHeader, useDocumentTitle } from '@/shared/ui/page'
import { useCurrentUnit } from '@/entities/workspace'
import { KitchenBoard } from './components/KitchenBoard'
import { OrderingGate } from './components/OrderingGate'

/** `/u/:unitId/cozinha` — a fila de pedidos por entregar (Stage 11.1). */
export function KitchenPage() {
  const { unitId = '' } = useParams()
  return (
    <OrderingGate title="Cozinha" permission="operate_ordering">
      <Page>
        <PageHeader
          title="Cozinha"
          description="Os pedidos das mesas, do mais antigo para o mais novo. A fila se atualiza sozinha."
          actions={
            <Button asChild variant="outline">
              <Link to={`/u/${unitId}/cozinha/tela-cheia`}>
                <MonitorUp aria-hidden />
                Abrir em tela cheia
              </Link>
            </Button>
          }
        />
        <KitchenBoard key={unitId} unitId={unitId} />
      </Page>
    </OrderingGate>
  )
}

/** `/u/:unitId/cozinha/tela-cheia` — a mesma fila sem o menu, para a tela fixa: letra grande e tela sempre acesa. */
export function KitchenScreenPage() {
  const { unitId = '' } = useParams()
  return (
    <main className="flex min-h-dvh flex-col bg-background p-4 md:p-6">
      <OrderingGate title="Cozinha" permission="operate_ordering">
        <Screen key={unitId} unitId={unitId} />
      </OrderingGate>
    </main>
  )
}

function Screen({ unitId }: { unitId: string }) {
  const { unit } = useCurrentUnit()
  const { active, toggle } = useFullscreen()
  useDocumentTitle('Cozinha')
  useScreenAwake()
  return (
    <div className="flex flex-col gap-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Cozinha{unit && `: ${unit.name}`}</h1>
        <div className="flex flex-wrap gap-2">
          {document.fullscreenEnabled && (
            <Button variant="outline" onClick={toggle}>
              {active ? <Minimize aria-hidden /> : <Maximize aria-hidden />}
              {active ? 'Mostrar o navegador' : 'Esconder o navegador'}
            </Button>
          )}
          <Button asChild variant="outline">
            <Link to={`/u/${unitId}/cozinha`}>
              <X aria-hidden />
              Sair da tela cheia
            </Link>
          </Button>
        </div>
      </header>
      <KitchenBoard unitId={unitId} large />
    </div>
  )
}

/** Tela cheia do navegador; o `Esc` também sai, por isso o estado vem do evento. Sair da página desfaz. */
function useFullscreen() {
  const [active, setActive] = useState(() => Boolean(document.fullscreenElement))
  useEffect(() => {
    const sync = () => setActive(Boolean(document.fullscreenElement))
    document.addEventListener('fullscreenchange', sync)
    return () => {
      document.removeEventListener('fullscreenchange', sync)
      if (document.fullscreenElement) void document.exitFullscreen().catch(() => undefined)
    }
  }, [])
  const toggle = () =>
    void (document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen()).catch(() => undefined)
  return { active, toggle }
}

/**
 * Impede a tela da cozinha de apagar. O navegador solta a trava quando a aba some, então ela é pedida
 * de novo na volta; sem suporte (HTTP puro, navegador antigo), a tela segue o ajuste do aparelho.
 */
function useScreenAwake(): void {
  useEffect(() => {
    let lock: WakeLockSentinel | null = null
    let gone = false
    async function request() {
      if (document.visibilityState !== 'visible' || !('wakeLock' in navigator)) return
      try {
        const granted = await navigator.wakeLock.request('screen')
        if (gone) void granted.release()
        else lock = granted
      } catch {
        // Bateria fraca ou política do aparelho: a fila funciona do mesmo jeito.
      }
    }
    void request()
    document.addEventListener('visibilitychange', request)
    return () => {
      gone = true
      document.removeEventListener('visibilitychange', request)
      void lock?.release()
    }
  }, [])
}
