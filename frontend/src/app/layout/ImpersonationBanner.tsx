import { LogOut, ShieldAlert } from 'lucide-react'
import { useState } from 'react'
import { Button } from '@/shared/ui/button'
import { toast } from '@/shared/ui/misc'
import { useSession } from '@/entities/session'
import { useWorkspace } from '@/entities/workspace'

/** Altura fixa da faixa: o shell desloca a barra lateral e o cabeçalho fixos por ela. */
export const IMPERSONATION_BANNER_HEIGHT = '2.75rem'

/**
 * Faixa do acesso do admin a um restaurante (issue #13): fixa no topo de toda tela enquanto
 * a sessão de acesso durar, para ninguém esquecer que age como dono. Nome e e-mail vêm do
 * `GET /me` (fonte do servidor) e, até ele responder, do que o acesso guardou ao começar.
 */
export function ImpersonationBanner() {
  const { impersonation, stopImpersonation } = useSession()
  const { data } = useWorkspace()
  const [leaving, setLeaving] = useState(false)
  if (!impersonation) return null

  const restaurant = data?.restaurant?.name ?? impersonation.restaurant.name
  const adminEmail = data?.impersonatedBy?.email ?? impersonation.adminEmail

  async function leave() {
    setLeaving(true)
    try {
      await stopImpersonation()
      toast.success(`Acesso a ${restaurant} encerrado.`)
    } finally {
      setLeaving(false)
    }
  }

  return (
    <div
      role="region"
      aria-label="Acesso como administrador"
      data-print-hide
      style={{ height: IMPERSONATION_BANNER_HEIGHT }}
      className="sticky top-0 z-40 flex items-center gap-3 bg-warning px-4 text-sm text-warning-foreground md:px-6"
    >
      <ShieldAlert className="size-4 shrink-0" aria-hidden />
      <p className="min-w-0 flex-1 truncate" title={adminEmail ? `${restaurant} · ${adminEmail}` : restaurant}>
        Acessando <strong className="font-semibold">{restaurant}</strong> como administrador
        {adminEmail && <span className="hidden sm:inline"> ({adminEmail})</span>}
      </p>
      <Button
        size="sm"
        variant="outline"
        className="shrink-0 border-warning-foreground/30 bg-transparent text-warning-foreground hover:bg-warning-foreground/10"
        pending={leaving}
        onClick={() => void leave()}
      >
        <LogOut aria-hidden />
        Sair do acesso
      </Button>
    </div>
  )
}
