import { Link } from 'react-router-dom'
import { plural } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { useNow, useTillNotice } from '../hooks'
import { needsSomeone } from '../lib/till'

/**
 * Aviso, nas telas que a equipe já olha, de pedido que pede alguém no caixa. Se a leitura falha ele se cala: a
 * tela já avisa que está sem conexão. `linked` é falso na tela fixa, de onde não se navega.
 */
export function TillNotice({ unitId, linked = true }: { unitId: string; linked?: boolean }) {
  const orders = useTillNotice(unitId)
  const now = useNow()
  const count = orders.data?.filter((order) => needsSomeone(order, now)).length ?? 0
  return (
    // Sempre montada, para o aviso que chega depois ser anunciado; vazia, sai do fluxo e não abre espaço.
    <div aria-live="polite" className="empty:absolute">
      {count > 0 && !orders.failure && (
        <Callout
          tone="warning"
          title={`${plural(count, 'pedido precisa', 'pedidos precisam')} de alguém no caixa`}
          action={
            linked && (
              <Button asChild variant="outline">
                <Link to={`/u/${unitId}/mesas/caixa`}>Ver o que fazer</Link>
              </Button>
            )
          }
        >
          {!linked && 'Veja o que fazer em Mesas, no botão “Pedidos para o caixa”.'}
        </Callout>
      )}
    </div>
  )
}
