import { Store } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Button } from '@/shared/ui/button'
import { EmptyState } from '@/shared/ui/states'

/**
 * Nenhuma unidade visível: restaurante sem unidade, usuário escopado sem vínculo, ou modo
 * live com o diretório local vazio (o backend ainda não lista unidades — falta o `GET /me`).
 */
export function NoUnitNotice({ canManageUnits, source }: { canManageUnits: boolean; source: 'api' | 'local' }) {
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
        {source === 'local'
          ? 'A API ainda não informa as unidades do restaurante. Crie uma unidade ou registre uma que já existe — elas ficam guardadas neste navegador e liberam equipe e escala.'
          : 'Equipe e escala são por unidade. Crie a primeira unidade do restaurante para cadastrar funcionários e montar a escala.'}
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
