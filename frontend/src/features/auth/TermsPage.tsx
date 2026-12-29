import { Link } from 'react-router-dom'
import { branding } from '@/shared/config/branding'
import { Callout } from '@/shared/ui/callout'
import { AuthLayout } from './AuthLayout'
import { useSignupAvailability } from './useSignupAvailability'

/**
 * Lugar dos termos de uso. O texto ainda não existe: quem o escreve é o dono do produto, com revisão
 * jurídica. Entrando o texto, ele substitui o aviso, e a `SIGNUP_TERMS_VERSION` do servidor muda junto.
 */
export function TermsPage() {
  const version = useSignupAvailability().data?.terms_version
  return (
    <AuthLayout title="Termos de uso" description={version ? `Versão ${version}` : undefined}>
      <Callout tone="warning" title="Texto pendente">
        Os termos de uso do {branding.appName} ainda não foram escritos. Eles vão aparecer nesta página.
      </Callout>
      <Link to="/login" className="text-center text-sm text-accent underline-offset-4 hover:underline">
        Ir para o login
      </Link>
    </AuthLayout>
  )
}
