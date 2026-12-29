import { Store } from 'lucide-react'
import { EmptyState } from '@/shared/ui/states'

/** Login sem vínculo com unidade nenhuma. O dono de um restaurante sem unidade vê os primeiros passos. */
export function NoUnitNotice() {
  return (
    <EmptyState icon={Store} title="Nenhuma unidade visível para você">
      Você ainda não está vinculado a uma unidade do restaurante. Peça ao dono para incluir você em uma unidade — depois disso
      a equipe e a escala aparecem aqui.
    </EmptyState>
  )
}
