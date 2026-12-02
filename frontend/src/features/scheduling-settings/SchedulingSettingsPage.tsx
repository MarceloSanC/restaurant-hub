import { ApiError, isApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import { Callout, PreviewNotice } from '@/shared/ui/callout'
import { useDocumentTitle } from '@/shared/ui/page'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { ErrorState, NotAvailableState } from '@/shared/ui/states'
import { DEFAULT_SETTINGS, useSchedulingSettings } from '@/entities/schedule'
import { useSession } from '@/entities/session'
import { SettingsForm } from './components/SettingsForm'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/**
 * Configurações → Escala e validações (PREVISTA: Stage 4.8 + flag da 4.6).
 *
 * Lê quem lê a escala (`view_schedule`: dono, gerente e RH); grava só o dono — a
 * configuração é uma só para todas as unidades, e o gerente de uma unidade não decide
 * pelas outras. Os demais veem tudo em modo de leitura.
 */
export function SchedulingSettingsPage() {
  useDocumentTitle('Escala e validações')
  const { can } = useSession()
  if (!can('view_schedule')) return <ErrorState error={FORBIDDEN} />
  return <SchedulingSettingsContent canEdit={can('manage_scheduling_settings')} />
}

function SchedulingSettingsContent({ canEdit }: { canEdit: boolean }) {
  const settings = useSchedulingSettings()

  if (settings.isPending) return <PageSkeleton rows={6} />

  if (settings.isError) {
    if (isApiError(settings.error) && settings.error.isNotAvailable) {
      // Sem a rota, ninguém grava configuração: todo restaurante roda com os padrões (C.2).
      return (
        <div className="flex flex-col gap-6">
          <NotAvailableState planned={settings.error.planned} />
          <Callout tone="info" title="Regras em vigor hoje: os padrões do sistema">
            Enquanto a edição não chega, toda escala é avaliada com os padrões abaixo. Eles estão aqui só para consulta.
          </Callout>
          <SettingsForm settings={DEFAULT_SETTINGS} readOnly />
        </div>
      )
    }
    return <ErrorState error={settings.error} onRetry={() => void settings.refetch()} />
  }

  return (
    <div className="flex flex-col gap-6">
      <PreviewNotice planned={PLANNED.schedulingSettings} />
      {!canEdit && (
        <Callout tone="info" title="Somente leitura">
          Só o dono do restaurante altera o calendário e as validações da escala — a configuração vale para todas as
          unidades. Você está vendo as regras em vigor.
        </Callout>
      )}
      <SettingsForm key={settings.data.version} settings={settings.data} readOnly={!canEdit} />
    </div>
  )
}
