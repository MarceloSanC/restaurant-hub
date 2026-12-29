import { zodResolver } from '@hookform/resolvers/zod'
import { KeyRound } from 'lucide-react'
import { useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { errorMessage, isApiError } from '@/shared/api/errors'
import { PASSWORD_MIN } from '@/shared/lib/password'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { authApi, useSession } from '@/entities/session'
import { AuthLayout } from './AuthLayout'
import { passwordStrength, setPasswordSchema, type SetPasswordValues } from './schemas'

const STRENGTH = ['Fraca', 'Razoável', 'Boa', 'Forte'] as const

/**
 * Definir senha pelo link (convite, redefinição ou link entregue em mãos). O path é fixo
 * pelo backend: `{APP_BASE_URL}/definir-senha?token=…`. Sucesso (204) NÃO autentica —
 * a pessoa vai ao login. 401 = link inválido, expirado ou já usado.
 */
export function SetPasswordPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const navigate = useNavigate()
  const { status, logout } = useSession()
  const [linkInvalid, setLinkInvalid] = useState(token === '')
  const [serverError, setServerError] = useState<string | null>(null)
  const form = useForm<SetPasswordValues>({ resolver: zodResolver(setPasswordSchema), defaultValues: { password: '', confirm: '' } })
  const { errors, isSubmitting } = form.formState
  const password = useWatch({ control: form.control, name: 'password' })
  const strength = passwordStrength(password)

  async function submit(values: SetPasswordValues) {
    setServerError(null)
    try {
      await authApi.setPassword({ token, password: values.password })
      // Definir senha revoga TODAS as sessões do usuário (ADR 2.5.0003).
      if (status === 'authenticated') await logout()
      toast.success('Senha definida. Entre com a nova senha.')
      navigate('/login', { replace: true })
    } catch (error) {
      if (isApiError(error) && error.status === 401) setLinkInvalid(true)
      else setServerError(errorMessage(error))
    }
  }

  if (linkInvalid) {
    return (
      <AuthLayout title="Link inválido ou expirado">
        <Callout tone="warning" title="Este link não pode mais ser usado">
          Links de convite valem 72 horas, links entregues em mãos 7 dias e links de redefinição 30 minutos — e cada um só
          funciona uma vez. Peça um link novo informando seu e-mail.
        </Callout>
        <Button asChild>
          <Link to="/esqueci-senha">Pedir um link novo</Link>
        </Button>
        <Link to="/login" className="text-center text-sm text-accent underline-offset-4 hover:underline">
          Voltar para o login
        </Link>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Defina sua senha" description="Crie a senha que você vai usar para entrar.">
      <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
        <FieldGroup>
          <Field
            id="password"
            label="Nova senha"
            error={errors.password?.message}
            description={`Mínimo de ${PASSWORD_MIN} caracteres. Uma frase fácil de lembrar funciona bem.`}
            required
          >
            {(aria) => <Input type="password" autoComplete="new-password" autoFocus {...aria} {...form.register('password')} />}
          </Field>
          {password && (
            <div className="-mt-3 flex items-center gap-2" aria-live="polite">
              <div className="flex flex-1 gap-1" aria-hidden>
                {[0, 1, 2].map((i) => (
                  <span
                    key={i}
                    className={cn('h-1 flex-1 rounded-full bg-muted', i < strength && (strength >= 2 ? 'bg-positive' : 'bg-warning'))}
                  />
                ))}
              </div>
              <span className="text-xs text-muted-foreground">Força: {STRENGTH[strength]}</span>
            </div>
          )}
          <Field id="confirm" label="Repita a senha" error={errors.confirm?.message} required>
            {(aria) => <Input type="password" autoComplete="new-password" {...aria} {...form.register('confirm')} />}
          </Field>
        </FieldGroup>
        <FormError message={serverError} />
        <Button type="submit" pending={isSubmitting}>
          <KeyRound aria-hidden />
          Definir senha
        </Button>
      </form>
    </AuthLayout>
  )
}
