import { Store } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from '@/shared/ui/button'
import { EmptyState } from '@/shared/ui/states'

/**
 * Nenhuma unidade visível (`GET /me` sem unidades): restaurante sem unidade ou usuário
 * escopado sem vínculo.
 */
export function NoUnitNotice({ canManageUnits }: { canManageUnits: boolean }) {
  if (canManageUnits) {
    return (
      <EmptyState
        icon={Store}
        title="Nenhuma unidade para mostrar"
        action={
          <Button asChild>
            <Link to="/configuracoes/unidades">Ir para Configurações → Unidades</Link>
          </Button>
        }
      >
        Equipe e escala são por unidade. Crie a primeira unidade do restaurante para cadastrar funcionários e montar a escala.
      </EmptyState>
    )
  }
  return (
    <EmptyState icon={Store} title="Nenhuma unidade visível para você">
      Você ainda não está vinculado a uma unidade do restaurante. Peça ao dono para incluir você em uma unidade — depois disso
      a equipe e a escala aparecem aqui.
    </EmptyState>
  )
}
