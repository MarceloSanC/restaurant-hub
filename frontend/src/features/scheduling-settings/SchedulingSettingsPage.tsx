import { ApiError } from '@/shared/api/errors'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState } from '@/shared/ui/states'
import { useSchedulingSettings } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { SettingsForm } from './components/SettingsForm'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/**
 * Configurações → Escala e validações (`GET`/`PUT /scheduling-settings`, Stage 4.8 do backend).
 *
 * Só o dono lê e grava (`manage_schedule_settings`, ADR 4.8.0001): a configuração é uma só para
 * todas as unidades, e o gerente de uma unidade não decide pelas outras. Os demais papéis não
 * veem a seção; pela URL, recebem "Acesso negado" sem chamar a API (que responderia 403).
 */
export function SchedulingSettingsPage() {
  useDocumentTitle('Escala e validações')
  const { can } = useSession()
  if (!can('manage_schedule_settings')) return <ErrorState error={FORBIDDEN} />
  return <SchedulingSettingsContent />
}

function SchedulingSettingsContent() {
  const settings = useSchedulingSettings()

  if (settings.isPending) return <PageSkeleton rows={6} />
  if (settings.isError) return <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />

  return <SettingsForm key={settings.data.version} settings={settings.data} />
}
