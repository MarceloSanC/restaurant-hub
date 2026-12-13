import { Building2, Check } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { Page, PageHeader } from '@/shared/ui/page'
import { ROLE_DESCRIPTIONS, ROLE_LABELS } from '@/entities/session'

const CAPABILITIES = [
  'Provisionar um restaurante novo já com o primeiro dono',
  'Convidar outro dono para um restaurante existente',
  'Corrigir o e-mail de um dono que ainda não aceitou o convite',
]

/** Início do admin da plataforma: o papel não pertence a restaurante — só gerencia quem entra. */
export function PlatformAdminHome() {
  return (
    <Page>
      <PageHeader
        title="Início"
        description="Você entrou como admin da plataforma do Restaurant Hub."
        actions={
          <Button asChild>
            <Link to="/plataforma/restaurantes">
              <Building2 aria-hidden />
              Abrir restaurantes
            </Link>
          </Button>
        }
      />
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-center gap-2">
            <CardTitle>O seu papel</CardTitle>
            <Badge variant="accent">{ROLE_LABELS.platform_admin}</Badge>
          </div>
          <CardDescription>{ROLE_DESCRIPTIONS.platform_admin}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4 text-sm">
          <ul className="flex flex-col gap-2">
            {CAPABILITIES.map((capability) => (
              <li key={capability} className="flex items-start gap-2">
                <Check className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
                {capability}
              </li>
            ))}
          </ul>
          <p className="text-muted-foreground">
            Equipe, escala, ponto e hub pertencem a cada restaurante: quem os vê é o dono e as pessoas que ele convida. Por isso
            esta conta não tem unidade em foco nem essas telas no menu.
          </p>
        </CardContent>
      </Card>
    </Page>
  )
}
