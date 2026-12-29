import { zodResolver } from '@hookform/resolvers/zod'
import { LogIn, UserRound } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { isApiError } from '@/shared/api/errors'
import { branding } from '@/shared/config/branding'
import { demoAccounts } from '@/shared/config/demo'
import { Button } from '@/shared/ui/button'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { safeFrom, useSession } from '@/entities/session'
import { AuthLayout } from './AuthLayout'
import { waitBeforeRetry } from './attempt-limit'
import { loginSchema, type LoginValues } from './schemas'
import { useSignupAvailability } from './useSignupAvailability'

function loginErrorMessage(error: unknown): string {
  if (isApiError(error) && error.status === 401) {
    return 'E-mail ou senha incorretos. Se você recebeu um convite, defina sua senha pelo link do e-mail antes de entrar.'
  }
  if (isApiError(error) && error.status === 429) {
    return `Foram muitas tentativas de entrar. Espere ${waitBeforeRetry(error)} antes da próxima, mesmo com a senha certa.`
  }
  return error instanceof Error ? error.message : 'Não foi possível entrar.'
}

export function LoginPage() {
  const { login } = useSession()
  const navigate = useNavigate()
  const location = useLocation()
  const from = safeFrom(location.state)
  const [serverError, setServerError] = useState<string | null>(null)
  const demo = demoAccounts()
  const signup = useSignupAvailability()

  const form = useForm<LoginValues>({ resolver: zodResolver(loginSchema), defaultValues: { email: '', password: '' } })
  const { errors, isSubmitting } = form.formState

  async function submit(values: LoginValues) {
    setServerError(null)
    try {
      await login(values.email, values.password)
      navigate(from, { replace: true })
    } catch (error) {
      setServerError(loginErrorMessage(error))
    }
  }

  return (
    <AuthLayout
      title="Entrar"
      description="Acesse com o e-mail e a senha da sua conta."
      footer={
        demo.accounts.length > 0 && (
          <section aria-labelledby="demo-title" className="w-full max-w-sm rounded-xl border border-dashed border-border p-4">
            <h2 id="demo-title" className="text-sm font-medium">
              Contas de demonstração
            </h2>
            <p className="mb-3 text-xs text-muted-foreground">
              Modo demonstração: dados locais. Senha de todas: <code className="font-mono">{demo.password}</code>
            </p>
            <div className="flex flex-col gap-1.5">
              {demo.accounts.map((account) => (
                <Button
                  key={account.email}
                  variant="outline"
                  size="sm"
                  className="justify-start"
                  onClick={() => void submit({ email: account.email, password: demo.password })}
                  disabled={isSubmitting}
                >
                  <UserRound aria-hidden />
                  <span className="flex-1 text-left">{account.label}</span>
                  <span className="truncate text-xs text-muted-foreground">{account.email}</span>
                </Button>
              ))}
            </div>
          </section>
        )
      }
    >
      <form onSubmit={form.handleSubmit(submit)} noValidate className="flex flex-col gap-5">
        <FieldGroup>
          <Field id="email" label="E-mail" error={errors.email?.message} required>
            {(aria) => <Input type="email" autoComplete="username" autoFocus spellCheck={false} {...aria} {...form.register('email')} />}
          </Field>
          <Field id="password" label="Senha" error={errors.password?.message} required>
            {(aria) => <Input type="password" autoComplete="current-password" {...aria} {...form.register('password')} />}
          </Field>
        </FieldGroup>
        <FormError message={serverError} />
        <Button type="submit" pending={isSubmitting}>
          <LogIn aria-hidden />
          Entrar
        </Button>
        <Link to="/esqueci-senha" className="text-center text-sm text-accent underline-offset-4 hover:underline">
          Esqueci minha senha
        </Link>
        {signup.data?.is_open && (
          <p className="text-center text-sm text-muted-foreground">
            Ainda não usa o {branding.appName}?{' '}
            <Link to="/cadastro" className="text-accent underline-offset-4 hover:underline">
              Cadastre seu restaurante
            </Link>
          </p>
        )}
      </form>
    </AuthLayout>
  )
}
