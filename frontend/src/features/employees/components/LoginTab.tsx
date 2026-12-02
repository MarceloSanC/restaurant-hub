import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { ArrowLeftRight, KeyRound, Link2, Link2Off, Send } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import type { Employee } from '@/shared/api/schema'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { RadioGroup, RadioItem } from '@/shared/ui/controls'
import { Field, FieldSet, FormError, Label } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { useSession } from '@/entities/session'
import { staffApi, staffKeys } from '@/entities/staff'
import { useCreateLogin, useEmployeeWrite } from '../api/employees'
import { employeeErrorMessage, isLoginDeliveryFailure } from '../lib/messages'
import { createLoginSchema, linkLoginSchema, type CreateLoginValues, type LinkLoginValues } from '../schemas'
import type { IssuedSetupLink } from './SetupLinkDialog'

interface LoginTabProps {
  unitId: string
  employee: Employee
  /** O link do canal "em mãos" sai UMA vez — a página o exibe num diálogo. */
  onSetupLink: (issued: IssuedSetupLink) => void
}

/** O que acabou de acontecer com o login nesta visita (o servidor não devolve o e-mail da conta). */
type Outcome =
  | { kind: 'invited'; email: string }
  | { kind: 'link'; email: string }
  | { kind: 'delivery-failed'; email: string }
  | { kind: 'linked'; email: string }
  | { kind: 'swapped'; email: string }
  | { kind: 'unlinked' }

/**
 * Aba "Acesso": o funcionário é um cadastro; o login é uma conta opcional vinculada a ele.
 * Criar o login (convite por e-mail ou link em mãos), vincular uma conta que já existe,
 * trocar e desvincular (Stage 3.10 do backend).
 */
export function LoginTab({ unitId, employee, onSetupLink }: LoginTabProps) {
  const { can } = useSession()
  const [outcome, setOutcome] = useState<Outcome | null>(null)

  if (!can('manage_users')) {
    return (
      <Callout tone="info" title="Seu papel não gerencia logins">
        Criar ou vincular o login de um funcionário exige permissão de usuários nesta unidade.
      </Callout>
    )
  }

  return (
    <div className="flex flex-col gap-4">
      <OutcomeNotice outcome={outcome} />
      {employee.user_id ? (
        <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
          <LinkedCard employee={employee} />
          <LinkCard
            title="Trocar ou desvincular"
            description="Troque a conta deste cadastro por outra que já existe no restaurante, ou separe a conta do cadastro. Nenhuma conta é apagada."
          >
            {employee.active && (
              <ExistingAccountForm
                unitId={unitId}
                employee={employee}
                mode="swap"
                onDone={(email) => setOutcome({ kind: 'swapped', email })}
              />
            )}
            <UnlinkAction unitId={unitId} employee={employee} onDone={() => setOutcome({ kind: 'unlinked' })} />
          </LinkCard>
        </div>
      ) : !employee.active ? (
        <Callout tone="warning" title="Funcionário desligado não recebe login">
          Recontrate o funcionário (aba “Ações”) para criar ou vincular o acesso.
        </Callout>
      ) : (
        <div className="grid grid-cols-1 items-start gap-4 xl:grid-cols-2">
          <CreateLoginCard unitId={unitId} employee={employee} onOutcome={setOutcome} onSetupLink={onSetupLink} />
          <LinkCard
            title="Vincular conta existente"
            description="Para quem já tem conta no restaurante com acesso a esta unidade — o gerente que também entra na escala, por exemplo. Nenhuma conta nova é criada."
          >
            <ExistingAccountForm
              unitId={unitId}
              employee={employee}
              mode="link"
              onDone={(email) => setOutcome({ kind: 'linked', email })}
            />
          </LinkCard>
        </div>
      )}
    </div>
  )
}

function OutcomeNotice({ outcome }: { outcome: Outcome | null }) {
  if (!outcome) return null
  switch (outcome.kind) {
    case 'invited':
      return (
        <Callout tone="positive" title={`Convite enviado para ${outcome.email}`}>
          O link do e-mail vale 72 horas. Se expirar ou se perder, a pessoa usa “Esqueci minha senha” na tela de login.
        </Callout>
      )
    case 'link':
      return (
        <Callout tone="positive" title={`Login criado para ${outcome.email}`}>
          O link de acesso vale 7 dias e não pode ser exibido de novo. Se ele se perder, a pessoa usa “Esqueci minha senha”
          na tela de login.
        </Callout>
      )
    case 'delivery-failed':
      return (
        <Callout tone="warning" title="O login foi criado, mas o convite não foi enviado">
          A conta de <strong className="text-foreground">{outcome.email}</strong> já existe e está vinculada a este cadastro —
          só o e-mail de convite falhou. Não crie o login de novo: peça para a pessoa abrir a tela de login, tocar em
          “Esqueci minha senha” e informar esse e-mail para receber um link novo.
        </Callout>
      )
    case 'linked':
      return (
        <Callout tone="positive" title={`Conta ${outcome.email} vinculada`}>
          A pessoa passa a ver a própria escala por este cadastro com a conta que já usa.
        </Callout>
      )
    case 'swapped':
      return (
        <Callout tone="positive" title={`Login trocado para ${outcome.email}`}>
          A partir de agora a escala deste cadastro aparece para a conta {outcome.email}. A conta anterior continua existindo.
        </Callout>
      )
    case 'unlinked':
      return (
        <Callout tone="positive" title="Login desvinculado">
          Este cadastro está sem login. A conta continua existindo.
        </Callout>
      )
  }
}

// ── estado vinculado ────────────────────────────────────────────────────────
function LinkedCard({ employee }: { employee: Employee }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="flex flex-wrap items-center gap-2">
          Login
          <Badge variant="positive">
            <KeyRound aria-hidden />
            Vinculado
          </Badge>
        </CardTitle>
        <CardDescription>Este cadastro tem uma conta de acesso vinculada.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-2 text-sm text-muted-foreground">
        <p>A pessoa entra com o e-mail e a senha dela e consulta a própria escala.</p>
        <p>
          <strong className="text-foreground">Esqueceu a senha ou perdeu o convite?</strong> Ela mesma resolve em “Esqueci
          minha senha”, na tela de login — o link novo chega por e-mail.
        </p>
        <p>
          <strong className="text-foreground">Saiu da equipe?</strong>{' '}
          {employee.active
            ? 'Desligue o funcionário (aba “Ações”): o acesso a esta unidade é encerrado.'
            : 'Este cadastro já está desligado: a conta não alcança mais esta unidade por ele.'}
        </p>
      </CardContent>
    </Card>
  )
}

// ── criar login (rota real) ─────────────────────────────────────────────────
function CreateLoginCard({
  unitId,
  employee,
  onOutcome,
  onSetupLink,
}: {
  unitId: string
  employee: Employee
  onOutcome: (outcome: Outcome | null) => void
  onSetupLink: (issued: IssuedSetupLink) => void
}) {
  const queryClient = useQueryClient()
  const create = useCreateLogin(unitId, employee.id)
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<CreateLoginValues>({
    resolver: zodResolver(createLoginSchema),
    defaultValues: { email: '', delivery: 'email' },
  })
  const delivery = useWatch({ control: form.control, name: 'delivery' })

  const submit = form.handleSubmit(async ({ email, delivery }) => {
    setServerError(null)
    onOutcome(null)
    try {
      const result = await create.mutateAsync({ email, delivery })
      if (result.setupLink) {
        onOutcome({ kind: 'link', email })
        onSetupLink({ link: result.setupLink, email, employeeName: employee.name })
        toast.success('Link de acesso gerado.')
      } else {
        onOutcome({ kind: 'invited', email })
        toast.success(`Convite enviado para ${email}.`)
      }
    } catch (error) {
      // `useCreateLogin` recarrega a equipe antes de rejeitar: no 500 de envio de e-mail a
      // conta e o vínculo JÁ foram gravados — só afirmamos isso se a releitura confirmar.
      const saved = queryClient
        .getQueryData<Employee[]>(staffKeys.employeeList(unitId, true))
        ?.find((item) => item.id === employee.id)
      if (delivery === 'email' && isLoginDeliveryFailure(error) && saved?.user_id) {
        onOutcome({ kind: 'delivery-failed', email })
        return
      }
      setServerError(employeeErrorMessage(error))
    }
  })

  return (
    <Card>
      <form onSubmit={submit} noValidate aria-label="Criar login">
        <CardHeader>
          <CardTitle>Criar login</CardTitle>
          <CardDescription>
            Cria uma conta de funcionário para {employee.name}, com acesso só a esta unidade, para consultar a própria escala.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-5">
          <Field
            id="login-email"
            label="E-mail"
            description="É com ele que a pessoa entra. Precisa ser um e-mail que ainda não seja login de ninguém."
            error={form.formState.errors.email?.message}
            required
          >
            {(aria) => <Input type="email" autoComplete="off" spellCheck={false} {...aria} {...form.register('email')} />}
          </Field>
          <Controller
            control={form.control}
            name="delivery"
            render={({ field }) => (
              <FieldSet legend="Como a pessoa recebe o acesso">
                <RadioGroup value={field.value} onValueChange={field.onChange} aria-label="Como a pessoa recebe o acesso">
                  <div className="flex items-start gap-2">
                    <RadioItem id="login-delivery-email" value="email" className="mt-0.5" />
                    <div className="flex flex-col gap-0.5">
                      <Label htmlFor="login-delivery-email">Enviar convite por e-mail</Label>
                      <p className="text-xs text-muted-foreground">
                        A pessoa recebe um link para definir a senha. Vale 72 horas.
                      </p>
                    </div>
                  </div>
                  <div className="flex items-start gap-2">
                    <RadioItem id="login-delivery-link" value="link" className="mt-0.5" />
                    <div className="flex flex-col gap-0.5">
                      <Label htmlFor="login-delivery-link">Gerar link para entregar em mãos</Label>
                      <p className="text-xs text-muted-foreground">
                        Você recebe o link para imprimir ou mandar por mensagem. Vale 7 dias (168 horas) e aparece uma única
                        vez.
                      </p>
                    </div>
                  </div>
                </RadioGroup>
              </FieldSet>
            )}
          />
          <FormError message={serverError} />
        </CardContent>
        <CardFooter className="justify-end">
          <Button type="submit" pending={form.formState.isSubmitting}>
            {delivery === 'link' ? <KeyRound aria-hidden /> : <Send aria-hidden />}
            {delivery === 'link' ? 'Gerar link' : 'Enviar convite'}
          </Button>
        </CardFooter>
      </form>
    </Card>
  )
}

// ── vínculo de conta existente (Stage 3.10) ─────────────────────────────────
function LinkCard({ title, description, children }: { title: string; description: string; children: ReactNode }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">{children}</CardContent>
    </Card>
  )
}

/** Vincular (registro sem login, R18) ou trocar (registro com login, R19) por uma conta existente. */
function ExistingAccountForm({
  unitId,
  employee,
  mode,
  onDone,
}: {
  unitId: string
  employee: Employee
  mode: 'link' | 'swap'
  onDone: (email: string) => void
}) {
  const write = useEmployeeWrite((email: string) =>
    mode === 'link' ? staffApi.linkLogin(unitId, employee.id, { email }) : staffApi.swapLogin(unitId, employee.id, { email }),
  )
  const form = useForm<LinkLoginValues>({ resolver: zodResolver(linkLoginSchema), defaultValues: { email: '' } })

  const submit = form.handleSubmit(async ({ email }) => {
    try {
      await write.mutateAsync(email)
      toast.success(mode === 'link' ? `Conta ${email} vinculada.` : `Login trocado para ${email}.`)
      form.reset()
      onDone(email)
    } catch {
      /* erro exibido no formulário */
    }
  })

  return (
    <form
      onSubmit={submit}
      noValidate
      aria-label={mode === 'link' ? 'Vincular conta existente' : 'Trocar a conta vinculada'}
      className="flex flex-col gap-4"
    >
      <Field
        id={`${mode}-email`}
        label={mode === 'link' ? 'E-mail da conta' : 'E-mail da nova conta'}
        error={form.formState.errors.email?.message}
        required
      >
        {(aria) => <Input type="email" autoComplete="off" spellCheck={false} {...aria} {...form.register('email')} />}
      </Field>
      <FormError message={write.isError ? employeeErrorMessage(write.error) : null} />
      <div className="flex justify-end">
        <Button type="submit" variant="outline" pending={write.isPending}>
          {mode === 'link' ? <Link2 aria-hidden /> : <ArrowLeftRight aria-hidden />}
          {mode === 'link' ? 'Vincular conta' : 'Trocar conta'}
        </Button>
      </div>
    </form>
  )
}

function UnlinkAction({ unitId, employee, onDone }: { unitId: string; employee: Employee; onDone: () => void }) {
  const unlink = useEmployeeWrite(() => staffApi.unlinkLogin(unitId, employee.id))

  async function confirm() {
    try {
      await unlink.mutateAsync()
    } catch (error) {
      throw new Error(employeeErrorMessage(error), { cause: error })
    }
    toast.success('Login desvinculado.')
    onDone()
  }

  return (
    <div className="flex justify-end">
      <ConfirmDialog
        trigger={
          <Button variant="outline">
            <Link2Off aria-hidden />
            Desvincular login
          </Button>
        }
        title={`Desvincular o login de ${employee.name}?`}
        description="O cadastro fica sem login e a pessoa deixa de ver a escala por ele. A conta não é apagada: pode ser vinculada de novo depois."
        confirmLabel="Desvincular login"
        tone="destructive"
        onConfirm={confirm}
      />
    </div>
  )
}
