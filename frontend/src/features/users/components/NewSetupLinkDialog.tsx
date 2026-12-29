import { useQueryClient } from '@tanstack/react-query'
import { Link2 } from 'lucide-react'
import { useState } from 'react'
import { errorMessage, isApiError } from '@/shared/api/errors'
import type { UserSummary } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { SetupLinkDialog, usersApi, usersKeys, type IssuedSetupLink } from '@/entities/users'

function refusalMessage(error: unknown): string {
  if (isApiError(error) && error.isForbidden) {
    return 'O servidor recusou: esta conta está fora do seu alcance. O papel ou as unidades dela podem ter mudado.'
  }
  if (isApiError(error) && error.isConflict) {
    return 'Esta conta já definiu a senha ou foi desativada. Quem já tem senha usa “Esqueci minha senha” na tela de login.'
  }
  return errorMessage(error)
}

/**
 * Gera o link de definição de senha de uma conta que ainda não a definiu, para entregar em mãos
 * (`POST /users/{id}/setup-link`, backend #451). O link fica só no estado desta tela, nunca no cache.
 */
export function NewSetupLinkDialog({
  user,
  size = 'sm',
}: {
  user: UserSummary
  /** Tamanho do botão que abre: `default` no celular, pelo alvo de toque. */
  size?: 'sm' | 'default'
}) {
  const queryClient = useQueryClient()
  const [issued, setIssued] = useState<IssuedSetupLink | null>(null)
  const refresh = () => void queryClient.invalidateQueries({ queryKey: usersKeys.all })

  async function confirm() {
    try {
      const { setup_link: link } = await usersApi.reissueSetupLink(user.id)
      setIssued({ link, email: user.email, name: user.name ?? null })
    } catch (error) {
      throw new Error(refusalMessage(error), { cause: error })
    }
  }

  function close() {
    setIssued(null)
    refresh()
  }

  return (
    <>
      <ConfirmDialog
        trigger={
          <Button variant="outline" size={size} aria-label={`Gerar novo link para ${user.email}`}>
            <Link2 aria-hidden />
            Novo link
          </Button>
        }
        title={<span className="wrap-anywhere">Gerar um novo link para {user.email}?</span>}
        description={
          <p>
            Você recebe um link para entregar em mãos, e a pessoa define a senha por ele. O convite ou o link que ela já
            tinha para de valer.
          </p>
        }
        confirmLabel="Gerar novo link"
        onConfirm={confirm}
        onDismiss={refresh}
      />
      <SetupLinkDialog issued={issued} onClose={close} />
    </>
  )
}
