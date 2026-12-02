import { zodResolver } from '@hookform/resolvers/zod'
import { KeyRound, LogOut } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router-dom'
import { z } from 'zod'
import { errorMessage } from '@/shared/api/errors'
import { formatInstant } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Field, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { useDocumentTitle } from '@/shared/ui/page'
import { Skeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { authApi, ROLE_DESCRIPTIONS, ROLE_LABELS, useSession } from '@/entities/session'
import { useWorkspace, type Workspace } from '@/entities/workspace'

/** Mesmo regex do backend (catálogo A.7): o servidor faz trim + minúsculas. */
const emailSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, 'Informe o e-mail da sua conta.')
    .max(254, 'E-mail longo demais.')
    .regex(/^[^@\s]+@[^@\s]+\.[^@\s]+$/, 'Informe um e-mail válido, como nome@restaurante.com.'),
})
type EmailValues = z.infer<typeof emailSchema>

const UNKNOWN = 'Indisponível — a API ainda não devolve o perfil do usuário.'

function Row({ term, children }: { term: string; children: ReactNode }) {
  return (
    <>
      <dt className="text-muted-foreground">{term}</dt>
      <dd className="min-w-0 text-foreground">{children}</dd>
    </>
  )
}

/**
 * Configurações → Minha conta: quem sou eu neste sistema (papel, restaurante, unidades),
 * até quando a sessão vale, redefinição da própria senha e sair.
 */
export function AccountPage() {
  useDocumentTitle('Minha conta')
  const { role, tenantId, sessionExpiresAt, logout } = useSession()
  const workspace = useWorkspace()
  const navigate = useNavigate()
  const [leaving, setLeaving] = useState(false)

  async function leave() {
    setLeaving(true)
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader>
          <CardTitle>Minha conta</CardTitle>
          <CardDescription>Seu acesso neste sistema. Papel e unidades são definidos por quem administra o restaurante.</CardDescription>
        </CardHeader>
        <CardContent>
          {workspace.isPending ? (
            <div className="flex flex-col gap-2" aria-busy="true" aria-label="Carregando a conta">
              <Skeleton className="h-5 w-64" />
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-5 w-56" />
            </div>
          ) : workspace.isError ? (
            <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />
          ) : (
            <dl className="grid gap-x-6 gap-y-3 text-sm sm:grid-cols-[11rem_1fr]">
              <Row term="E-mail">
                {workspace.data.email ? (
                  <span className="font-medium break-all">{workspace.data.email}</span>
                ) : (
                  <span className="text-muted-foreground">{UNKNOWN}</span>
                )}
              </Row>
              <Row term="Papel">
                {role ? (
                  <span className="flex flex-col gap-0.5">
                    <span className="font-medium">{ROLE_LABELS[role]}</span>
                    <span className="text-muted-foreground">{ROLE_DESCRIPTIONS[role]}</span>
                  </span>
                ) : (
                  '—'
                )}
              </Row>
              <Row term="Restaurante">{restaurantLabel(workspace.data, tenantId)}</Row>
              {tenantId && <Row term="Unidades visíveis">{unitsLabel(workspace.data, role === 'owner')}</Row>}
              <Row term="Sessão">
                <span className="flex flex-col gap-0.5">
                  <span className="tabular">Válida até {formatInstant(sessionExpiresAt)}</span>
                  <span className="text-muted-foreground">O prazo se renova sozinho enquanto você usa o sistema.</span>
                </span>
              </Row>
            </dl>
          )}
        </CardContent>
      </Card>

      {/* `key`: quando o e-mail passa a ser conhecido, o cartão recomeça já com ele. */}
      <PasswordResetCard key={workspace.data?.email ?? 'unknown'} knownEmail={workspace.data?.email ?? null} />

      <Card>
        <CardHeader>
          <CardTitle>Sessão</CardTitle>
          <CardDescription>Sair encerra a sessão deste navegador.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div>
            <Button variant="outline" pending={leaving} onClick={() => void leave()}>
              <LogOut aria-hidden />
              Sair
            </Button>
          </div>
          <Callout tone="info" title="Ainda não há “sair de todos os dispositivos”">
            A API não tem essa rota. Se você perdeu um aparelho ou desconfia de um acesso, redefina a sua senha: definir uma
            senha nova encerra todas as sessões abertas, em todos os dispositivos.
          </Callout>
        </CardContent>
      </Card>
    </div>
  )
}

function restaurantLabel(workspace: Workspace, tenantId: string | null): ReactNode {
  if (!tenantId) return 'Nenhum — a administração da plataforma não pertence a um restaurante.'
  if (workspace.source === 'api' && workspace.restaurant) return <span className="font-medium">{workspace.restaurant.name}</span>
  return (
    <span className="flex flex-col gap-0.5">
      <span className="text-muted-foreground">Nome indisponível — a API ainda não devolve os dados do restaurante.</span>
      <code className="font-mono text-xs break-all text-muted-foreground">{tenantId}</code>
    </span>
  )
}

function unitsLabel(workspace: Workspace, isOwner: boolean): ReactNode {
  const names = workspace.units.map((unit) => unit.name).join(', ')
  if (workspace.source === 'local') {
    return (
      <span className="flex flex-col gap-0.5">
        <span>{names || 'Nenhuma registrada neste navegador.'}</span>
        <span className="text-muted-foreground">
          A API ainda não lista as unidades: esta é a lista guardada neste navegador, não a do servidor.
        </span>
      </span>
    )
  }
  if (!names) return 'Nenhuma — peça a quem administra o restaurante para incluir você em uma unidade.'
  return isOwner ? `Todas as do restaurante: ${names}` : names
}

/**
 * Redefinição da PRÓPRIA senha: a mesma rota pública do "esqueci minha senha", com o
 * e-mail da conta. Sem `GET /me` (modo live) o e-mail não é conhecido — a tela pergunta.
 */
function PasswordResetCard({ knownEmail }: { knownEmail: string | null }) {
  const [sentTo, setSentTo] = useState<string | null>(null)
  const [serverError, setServerError] = useState<string | null>(null)
  const [sending, setSending] = useState(false)
  const form = useForm<EmailValues>({ resolver: zodResolver(emailSchema), defaultValues: { email: '' } })

  async function send(email: string) {
    setServerError(null)
    setSending(true)
    try {
      await authApi.requestPasswordReset({ email })
      setSentTo(email)
    } catch (error) {
      setServerError(errorMessage(error))
    } finally {
      setSending(false)
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Senha</CardTitle>
        <CardDescription>
          A troca é feita por um link enviado ao e-mail da conta — a senha atual não é pedida nem exibida em lugar nenhum.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {sentTo ? (
          <Callout tone="positive" title="Verifique seu e-mail">
            Se existir uma conta para <strong className="text-foreground">{sentTo}</strong>, o link chega em instantes e vale
            30 minutos. Ao definir a senha nova, todas as suas sessões são encerradas e você entra de novo.
          </Callout>
        ) : knownEmail ? (
          <>
            <p className="text-sm text-muted-foreground">
              O link vai para <strong className="break-all text-foreground">{knownEmail}</strong> e vale 30 minutos.
            </p>
            <FormError message={serverError} />
            <div>
              <Button pending={sending} onClick={() => void send(knownEmail)}>
                <KeyRound aria-hidden />
                Redefinir minha senha
              </Button>
            </div>
          </>
        ) : (
          <form onSubmit={form.handleSubmit((values) => send(values.email))} noValidate className="flex max-w-md flex-col gap-4">
            <Field
              id="account-reset-email"
              label="E-mail da sua conta"
              description="A API ainda não informa o seu e-mail a esta tela. Digite-o para receber o link."
              error={form.formState.errors.email?.message}
              required
            >
              {(aria) => <Input type="email" autoComplete="email" spellCheck={false} {...aria} {...form.register('email')} />}
            </Field>
            <FormError message={serverError} />
            <div>
              <Button type="submit" pending={sending}>
                <KeyRound aria-hidden />
                Redefinir minha senha
              </Button>
            </div>
          </form>
        )}
      </CardContent>
    </Card>
  )
}
