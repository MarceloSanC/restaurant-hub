import { useQueryClient } from '@tanstack/react-query'
import { errorMessage, isApiError } from '@/shared/api/errors'
import type { UserSummary } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { toast } from '@/shared/ui/misc'
import { usersApi, usersKeys } from '@/entities/users'

/** Motivo da recusa na língua de quem administra; o que não for regra de acesso segue como veio. */
function refusalMessage(error: unknown, user: UserSummary): string {
  if (isApiError(error) && error.isForbidden) {
    return 'O servidor recusou: esta conta está fora do seu alcance. O papel ou as unidades dela podem ter mudado; recarregue a página para ver como está.'
  }
  // A própria conta (o outro 409) não chega aqui: a lista não oferece desativá-la.
  if (isApiError(error) && error.isConflict && user.role === 'owner') {
    return 'Este é o único dono com conta ativa, e o restaurante não pode ficar sem dono. Convide outro dono e, quando ele definir a senha, desative esta conta.'
  }
  return errorMessage(error)
}

/** Desativa ou reativa uma conta (`POST /users/{id}/deactivation|reactivation`, backend #259). */
export function AccountStatusDialog({
  user,
  size = 'sm',
}: {
  user: UserSummary
  /** Tamanho do botão que abre: `default` no celular, pelo alvo de toque. */
  size?: 'sm' | 'default'
}) {
  const queryClient = useQueryClient()
  const disabled = user.status === 'disabled'

  async function confirm() {
    try {
      await (disabled ? usersApi.reactivate(user.id) : usersApi.deactivate(user.id))
    } catch (error) {
      throw new Error(refusalMessage(error, user), { cause: error })
    }
    toast.success(disabled ? `Conta de ${user.email} reativada.` : `Conta de ${user.email} desativada.`)
    // Sem esperar: a lista nova inverteria o texto do diálogo antes de ele fechar.
    void queryClient.invalidateQueries({ queryKey: usersKeys.all })
  }

  return (
    <ConfirmDialog
      trigger={
        <Button variant="outline" size={size} aria-label={`${disabled ? 'Reativar' : 'Desativar'} conta de ${user.email}`}>
          {disabled ? 'Reativar' : 'Desativar'}
        </Button>
      }
      title={<span className="wrap-anywhere">{disabled ? `Reativar a conta de ${user.email}?` : `Desativar a conta de ${user.email}?`}</span>}
      description={
        disabled ? (
          <p>
            A conta volta como estava: mesmo papel, mesmas unidades e mesma senha, ou o convite que ainda estava em aberto. A
            pessoa precisa entrar de novo.
          </p>
        ) : (
          <div className="flex flex-col gap-2">
            <p>
              A pessoa sai do sistema na hora, em todos os aparelhos, não consegue mais entrar e deixa de receber o aviso de
              escala por e-mail.
            </p>
            <p>O cadastro em Equipe e os turnos dela não mudam. Você pode reativar a conta quando quiser.</p>
          </div>
        )
      }
      confirmLabel={disabled ? 'Reativar conta' : 'Desativar conta'}
      tone={disabled ? 'default' : 'destructive'}
      onConfirm={confirm}
    />
  )
}
