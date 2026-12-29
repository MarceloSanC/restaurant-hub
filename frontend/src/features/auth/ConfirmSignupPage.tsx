import { MailCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { errorCode } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { FormError } from '@/shared/ui/field'
import { AuthLayout } from './AuthLayout'
import { SignupClosed } from './SignupClosed'
import { isSignupClosed, signupApi, signupErrorMessage } from './signup-api'

/** O caminho de `/definir-senha?token=` dentro desta SPA, sem depender da origem que o servidor escreveu. */
function setupPath(link: string): string {
  const { pathname, search } = new URL(link, window.location.origin)
  return `${pathname}${search}`
}

/**
 * Chegada do link do e-mail do cadastro (path fixo pelo backend). Pede um clique em vez de confirmar ao
 * abrir: o leitor de e-mail que visita os links gastaria o token antes da pessoa. Confirmado, segue para
 * definir a senha.
 */
export function ConfirmSignupPage() {
  const [params] = useSearchParams()
  const token = params.get('token') ?? ''
  const navigate = useNavigate()
  const [state, setState] = useState<'ready' | 'invalid' | 'closed'>(token ? 'ready' : 'invalid')
  const [pending, setPending] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)

  async function confirm() {
    setPending(true)
    setProblem(null)
    try {
      const { setup_link: link } = await signupApi.confirm({ token })
      navigate(setupPath(link), { replace: true })
    } catch (error) {
      if (isSignupClosed(error)) setState('closed')
      else if (errorCode(error) === 'invalid_signup_link') setState('invalid')
      else setProblem(signupErrorMessage(error))
      setPending(false)
    }
  }

  if (state === 'closed') return <SignupClosed />
  if (state === 'invalid') {
    return (
      <AuthLayout title="Link inválido ou vencido">
        <Callout tone="warning" title="Este link não pode ser usado">
          O link vale por um tempo e só funciona uma vez. Se você já tinha confirmado, o restaurante existe: peça um link para definir a
          senha. Se não, faça o cadastro de novo.
        </Callout>
        <Button asChild>
          <Link to="/esqueci-senha">Já confirmei, definir a senha</Link>
        </Button>
        <Button asChild variant="outline">
          <Link to="/cadastro">Fazer o cadastro de novo</Link>
        </Button>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Confirme seu cadastro" description="Falta um clique para criar o seu restaurante. Em seguida você define a senha.">
      <FormError message={problem} />
      <Button pending={pending} onClick={() => void confirm()}>
        <MailCheck aria-hidden />
        Confirmar cadastro
      </Button>
      <p className="text-center text-sm text-muted-foreground">Se não foi você que pediu, feche esta página: nada será criado.</p>
    </AuthLayout>
  )
}
