import { useQuery } from '@tanstack/react-query'
import { Inbox, RefreshCw, RotateCcw } from 'lucide-react'
import { Link, useNavigate } from 'react-router-dom'
import { formatInstant } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Separator } from '@/shared/ui/controls'
import { toast } from '@/shared/ui/misc'
import { Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { appPath, systemApi, systemKeys, type DemoEmail } from '../api'

/**
 * Ferramentas do modo demonstração — só existem com o servidor em memória. A caixa de
 * saída é como se conclui um convite na demo: o "e-mail" aparece aqui, com o link.
 */
export function DemoTools() {
  const { logout } = useSession()
  const navigate = useNavigate()
  const outbox = useQuery({ queryKey: systemKeys.outbox(), queryFn: systemApi.demoOutbox, staleTime: 0 })

  async function resetDemo() {
    await systemApi.demoReset()
    // A semente nova não tem as sessões antigas: sair agora evita ser derrubado no meio de uma tarefa.
    await logout()
    toast.success('Dados de demonstração restaurados. Entre novamente.')
    navigate('/login', { replace: true })
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Ferramentas de demonstração</CardTitle>
        <CardDescription>
          Disponíveis só no modo demonstração: os dados ficam neste navegador e nenhum e-mail é enviado de verdade.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-5">
        <section aria-labelledby="outbox-title" className="flex flex-col gap-3">
          <div className="flex flex-wrap items-start justify-between gap-2">
            <div className="flex flex-col gap-0.5">
              <h3 id="outbox-title" className="text-sm font-semibold text-foreground">
                Caixa de saída simulada
              </h3>
              <p className="text-sm text-muted-foreground">
                Convites e redefinições de senha “enviados” pela demonstração. Abra o link para definir a senha como se
                fosse a pessoa convidada.
              </p>
            </div>
            <Button variant="outline" size="sm" pending={outbox.isFetching} onClick={() => void outbox.refetch()}>
              <RefreshCw aria-hidden />
              Atualizar
            </Button>
          </div>
          {outbox.isPending ? (
            <Skeleton className="h-16 w-full" />
          ) : outbox.isError ? (
            <ErrorState error={outbox.error} onRetry={() => void outbox.refetch()} />
          ) : outbox.data.length === 0 ? (
            <EmptyState icon={Inbox} title="Nenhum e-mail enviado ainda">
              Convide um usuário ou peça uma redefinição de senha: a mensagem aparece aqui com o link.
            </EmptyState>
          ) : (
            <ul className="flex flex-col divide-y divide-border rounded-md border border-border">
              {outbox.data.map((email) => (
                <OutboxItem key={email.id} email={email} />
              ))}
            </ul>
          )}
        </section>

        <Separator />

        <section aria-labelledby="reset-title" className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex flex-col gap-0.5">
            <h3 id="reset-title" className="text-sm font-semibold text-foreground">
              Dados de demonstração
            </h3>
            <p className="text-sm text-muted-foreground">Apaga tudo o que foi criado ou alterado e volta ao restaurante de exemplo.</p>
          </div>
          <ConfirmDialog
            trigger={
              <Button variant="outline" className="shrink-0">
                <RotateCcw aria-hidden />
                Restaurar dados de demonstração
              </Button>
            }
            title="Restaurar os dados de demonstração?"
            description="Funcionários, escalas, usuários e configurações criados ou alterados nesta demonstração são apagados e o restaurante de exemplo volta ao estado inicial. Você sai da conta e entra de novo."
            confirmLabel="Restaurar dados"
            tone="destructive"
            onConfirm={resetDemo}
          />
        </section>
      </CardContent>
    </Card>
  )
}

function OutboxItem({ email }: { email: DemoEmail }) {
  return (
    <li className="flex flex-col gap-1 px-3 py-3 text-sm">
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5">
        <span className="font-medium text-foreground">{email.subject}</span>
        <span className="tabular text-xs text-muted-foreground">{formatInstant(email.sent_at)}</span>
      </div>
      <span className="break-all text-muted-foreground">Para: {email.to}</span>
      <p className="text-muted-foreground">{email.body}</p>
      {email.link && (
        <Link
          to={appPath(email.link)}
          className="w-fit rounded-sm text-accent underline-offset-4 hover:underline focus-visible:ring-2 focus-visible:ring-ring focus-visible:outline-hidden"
          aria-label={`Abrir o link de definir senha de ${email.to}`}
        >
          Abrir o link de definir senha
        </Link>
      )}
    </li>
  )
}
