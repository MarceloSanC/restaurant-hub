import { use, useEffect } from 'react'
import { UNSAFE_DataRouterContext as DataRouterContext, useBlocker } from 'react-router-dom'
import { plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Dialog, DialogContent, DialogFooter, DialogHeader } from '@/shared/ui/dialog'

/** Diálogo "sair sem publicar?" para a navegação DENTRO do app (precisa de data router). */
function NavigationBlocker({ pending }: { pending: number }) {
  const blocker = useBlocker(({ currentLocation, nextLocation }) => pending > 0 && currentLocation.pathname !== nextLocation.pathname)
  const blocked = blocker.state === 'blocked'
  return (
    <Dialog open={blocked} onOpenChange={(open) => !open && blocker.reset?.()}>
      {blocked && (
        <DialogContent size="sm">
          <DialogHeader
            title="Sair sem publicar?"
            description={`${plural(pending, 'alteração pendente será perdida', 'alterações pendentes serão perdidas')}: elas só existem nesta tela até você publicar.`}
          />
          <DialogFooter>
            <Button variant="outline" onClick={() => blocker.reset()}>
              Continuar editando
            </Button>
            <Button variant="destructive" onClick={() => blocker.proceed()}>
              Sair e descartar
            </Button>
          </DialogFooter>
        </DialogContent>
      )}
    </Dialog>
  )
}

/**
 * Protege o lote pendente contra saída acidental: `beforeunload` (fechar/recarregar a
 * aba) e, quando o app roda num data router, a navegação interna. Fora de um data router
 * (ex.: `MemoryRouter` dos testes de página) só o `beforeunload` vale — `useBlocker` não
 * existe ali.
 */
export function UnsavedChangesGuard({ pending }: { pending: number }) {
  const dataRouter = use(DataRouterContext)

  useEffect(() => {
    if (pending === 0) return
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      // Chrome ainda exige `returnValue` para mostrar o aviso nativo.
      event.returnValue = ''
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [pending])

  return dataRouter ? <NavigationBlocker pending={pending} /> : null
}
