import { Link } from 'react-router-dom'
import { branding } from '@/shared/config/branding'
import { Button } from '@/shared/ui/button'
import { AuthLayout } from './AuthLayout'

/** O servidor (ou esta SPA) está com o cadastro público desligado. */
export function SignupClosed() {
  return (
    <AuthLayout
      title="O cadastro não está aberto"
      description={`Por enquanto, quem cadastra os restaurantes é a administração do ${branding.appName}. Se você já recebeu um convite, use o link do e-mail.`}
    >
      <Button asChild variant="outline">
        <Link to="/login">Ir para o login</Link>
      </Button>
    </AuthLayout>
  )
}
