import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UserPlus } from 'lucide-react'
import { useId, useMemo, useState } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { errorMessage, isApiError } from '@/shared/api/errors'
import { PLANNED, type UnitDetails } from '@/shared/api/planned'
import type { Role, UserResponse } from '@/shared/api/schema'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { RadioGroup, RadioItem } from '@/shared/ui/controls'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger } from '@/shared/ui/dialog'
import { Field, FieldGroup, FieldSet, FormError } from '@/shared/ui/field'
import { Input, Textarea } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { grantableRoles } from '@/entities/session'
import { usersApi, usersKeys } from '../api'
import {
  buildNewUserSchema,
  parseExtraUnitIds,
  PASSWORD_MAX,
  PASSWORD_MIN,
  resolveUnitIds,
  type NewUserMode,
  type NewUserValues,
} from '../schemas'
import { AccessFields } from './AccessFields'

const EMPTY: NewUserValues = { email: '', role: '', unitIds: [], extraUnitIds: '', password: '', confirm: '' }

const MODES: Array<{ value: NewUserMode; label: string; hint: string }> = [
  {
    value: 'invite',
    label: 'Convidar por e-mail (recomendado)',
    hint: 'A pessoa recebe um link válido por 72 horas e define a própria senha. Você nunca fica sabendo a senha dela.',
  },
  {
    value: 'password',
    label: 'Criar com senha',
    hint: 'Você define a senha agora e a entrega em mãos. Use só quando a pessoa não consegue abrir o e-mail.',
  },
]

/**
 * Novo usuário — os dois fluxos REAIS do backend num formulário só: convite por e-mail
 * (`POST /users/invitations`) e criação com senha (`POST /users`).
 */
export function NewUserDialog({
  actorRole,
  units,
  unitsSource,
  onCreated,
}: {
  actorRole: Role
  units: UnitDetails[]
  unitsSource: 'api' | 'local'
  onCreated: (user: UserResponse, mode: NewUserMode) => void
}) {
  const uid = useId()
  const queryClient = useQueryClient()
  const [open, setOpen] = useState(false)
  const [mode, setMode] = useState<NewUserMode>('invite')
  const [serverError, setServerError] = useState<string | null>(null)
  const [inviteNotSentTo, setInviteNotSentTo] = useState<string | null>(null)
  const schema = useMemo(() => buildNewUserSchema(mode, actorRole, grantableRoles(actorRole)), [mode, actorRole])
  const form = useForm<NewUserValues>({ resolver: zodResolver(schema), defaultValues: EMPTY })
  const { errors } = form.formState
  const role = useWatch({ control: form.control, name: 'role' })
  const extraUnitIds = useWatch({ control: form.control, name: 'extraUnitIds' })
  const mutation = useMutation({
    mutationFn: (values: NewUserValues) => {
      const access = { email: values.email, role: values.role, unit_ids: resolveUnitIds(values) }
      return mode === 'invite' ? usersApi.invite(access) : usersApi.create({ ...access, password: values.password })
    },
  })

  function onOpenChange(next: boolean) {
    setOpen(next)
    if (!next) {
      form.reset(EMPTY)
      setMode('invite')
      setServerError(null)
      setInviteNotSentTo(null)
    }
  }

  async function submit(values: NewUserValues) {
    setServerError(null)
    try {
      const user = await mutation.mutateAsync(values)
      onCreated(user, mode)
      await queryClient.invalidateQueries({ queryKey: usersKeys.all })
      toast.success(
        mode === 'invite'
          ? `Convite enviado para ${user.email}.`
          : `Usuário ${user.email} criado. Entregue a senha por um canal seguro.`,
      )
      onOpenChange(false)
    } catch (error) {
      if (mode === 'invite' && isApiError(error) && error.status === 500 && error.type === 'internal_error') {
        // A conta JÁ FOI GRAVADA como pendente (A.3.10) — só o e-mail não saiu.
        setInviteNotSentTo(values.email)
        void queryClient.invalidateQueries({ queryKey: usersKeys.all })
      } else if (isApiError(error) && error.isConflict) {
        form.setError(
          'email',
          {
            message:
              'Este e-mail já tem conta. Não é preciso convidar de novo: a pessoa recebe um link novo em “Esqueci minha senha”, na tela de login.',
          },
          { shouldFocus: true },
        )
      } else if (isApiError(error) && error.isForbidden) {
        setServerError(
          'O servidor recusou o acesso pedido: você só concede papéis que detém, nas unidades em que atua. Revise o papel e as unidades.',
        )
      } else {
        setServerError(errorMessage(error))
      }
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogTrigger asChild>
        <Button>
          <UserPlus aria-hidden />
          Novo usuário
        </Button>
      </DialogTrigger>
      <DialogContent>
        <DialogHeader title="Novo usuário" description="Cria uma conta de acesso ao sistema para este restaurante." />
        {inviteNotSentTo ? (
          <>
            <Callout tone="warning" title="Conta criada, mas o convite não foi enviado">
              A conta de <strong className="text-foreground">{inviteNotSentTo}</strong> foi gravada como pendente, mas o
              servidor não conseguiu enviar o e-mail. Não repita o convite — o e-mail já está registrado. Peça à pessoa para
              usar “Esqueci minha senha” na tela de login: o link chega no e-mail dela.
            </Callout>
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Fechar</Button>
              </DialogClose>
            </DialogFooter>
          </>
        ) : (
          <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
            <FieldGroup>
              <FieldSet legend="Como a pessoa recebe o acesso">
                <RadioGroup value={mode} onValueChange={(value) => setMode(value as NewUserMode)} aria-label="Como a pessoa recebe o acesso">
                  {MODES.map((option) => {
                    const id = `${uid}-mode-${option.value}`
                    return (
                      <div key={option.value} className="flex items-start gap-2.5">
                        <RadioItem id={id} value={option.value} className="mt-0.5" aria-describedby={`${id}-hint`} />
                        <div className="flex flex-col gap-0.5">
                          <label htmlFor={id} className="text-sm font-medium text-foreground">
                            {option.label}
                          </label>
                          <p id={`${id}-hint`} className="text-xs text-muted-foreground">
                            {option.hint}
                          </p>
                        </div>
                      </div>
                    )
                  })}
                </RadioGroup>
              </FieldSet>

              <Field id={`${uid}-email`} label="E-mail" error={errors.email?.message} required>
                {(aria) => <Input type="email" autoComplete="off" spellCheck={false} {...aria} {...form.register('email')} />}
              </Field>

              <Controller
                control={form.control}
                name="unitIds"
                render={({ field: unitsField }) => (
                  <AccessFields
                    idPrefix={uid}
                    actorRole={actorRole}
                    units={units}
                    role={role}
                    onRoleChange={(value) => form.setValue('role', value, { shouldValidate: form.formState.isSubmitted })}
                    roleError={errors.role?.message}
                    unitIds={unitsField.value}
                    onUnitIdsChange={(ids) => {
                      unitsField.onChange(ids)
                      if (form.formState.isSubmitted) void form.trigger('unitIds')
                    }}
                    unitsError={errors.unitIds?.message}
                    hasExtraUnits={parseExtraUnitIds(extraUnitIds).length > 0}
                  >
                    {unitsSource === 'local' && (
                      <Field
                        id={`${uid}-extra-units`}
                        label="Outras unidades, pelo identificador"
                        description="A API ainda não lista as unidades. Informe aqui, um por linha, os ids das unidades que não aparecem acima."
                        error={errors.extraUnitIds?.message}
                        className="mt-2"
                      >
                        {(aria) => (
                          <Textarea rows={2} spellCheck={false} className="font-mono text-xs" {...aria} {...form.register('extraUnitIds')} />
                        )}
                      </Field>
                    )}
                  </AccessFields>
                )}
              />

              {role === 'employee' && (
                <Callout tone="info" title="É alguém da equipe?">
                  Uma conta criada aqui não fica vinculada ao cadastro de funcionário (o vínculo posterior chega com a Stage{' '}
                  {PLANNED.loginLink.stage}). Para quem já está na equipe, use “Criar login” no cadastro da pessoa — a conta
                  nasce ligada à escala dela.
                </Callout>
              )}

              {mode === 'password' && (
                <>
                  <Field
                    id={`${uid}-password`}
                    label="Senha"
                    description={`Mínimo de ${PASSWORD_MIN} caracteres. Uma frase fácil de lembrar funciona bem.`}
                    error={errors.password?.message}
                    required
                  >
                    {(aria) => (
                      <Input type="password" autoComplete="new-password" maxLength={PASSWORD_MAX + 1} {...aria} {...form.register('password')} />
                    )}
                  </Field>
                  <Field id={`${uid}-confirm`} label="Repita a senha" error={errors.confirm?.message} required>
                    {(aria) => <Input type="password" autoComplete="new-password" {...aria} {...form.register('confirm')} />}
                  </Field>
                  <Callout tone="warning" title="Você vai conhecer a senha desta pessoa">
                    Entregue-a por um canal seguro e peça que ela crie a própria senha em “Esqueci minha senha”. No convite por
                    e-mail isso não acontece.
                  </Callout>
                </>
              )}
            </FieldGroup>
            <FormError message={serverError} />
            <DialogFooter>
              <DialogClose asChild>
                <Button variant="outline">Cancelar</Button>
              </DialogClose>
              <Button type="submit" pending={form.formState.isSubmitting}>
                {mode === 'invite' ? 'Enviar convite' : 'Criar usuário'}
              </Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
