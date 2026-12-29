import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { errorMessage } from '@/shared/api/errors'
import { Button } from '@/shared/ui/button'
import { Card } from '@/shared/ui/card'
import { SettingRow, Switch } from '@/shared/ui/controls'
import { FormError } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Skeleton } from '@/shared/ui/skeleton'
import { stockKeys } from '@/entities/inventory'
import { useSession } from '@/entities/session'
import { stockApi } from '../api'

/** O e-mail de reposição da unidade: cada pessoa liga e desliga o seu. */
export function StockAlertCard({ unitId }: { unitId: string }) {
  const { impersonation } = useSession()
  const queryClient = useQueryClient()
  const queryKey = stockKeys.alert(unitId)
  const alert = useQuery({ queryKey, queryFn: () => stockApi.alert(unitId) })
  const save = useMutation({
    mutationFn: (enabled: boolean) => stockApi.setAlert(unitId, enabled),
    onSuccess: (saved) => {
      queryClient.setQueryData(queryKey, saved)
      toast.success(saved.enabled ? 'Aviso por e-mail ligado para você.' : 'Aviso por e-mail desligado para você.')
    },
    onError: () => void queryClient.invalidateQueries({ queryKey }),
  })

  return (
    <Card className="px-4 sm:px-5">
      <SettingRow
        title="Avisar por e-mail"
        htmlFor="stock-alert"
        description={
          impersonation
            ? 'O aviso só chega a contas deste restaurante. A sua é da plataforma: ligar aqui não envia nada.'
            : 'Só para você e só desta unidade: um e-mail quando um insumo chega ao ponto. Cada pessoa liga o seu.'
        }
        control={
          alert.data ? (
            <Switch
              id="stock-alert"
              checked={save.isPending ? save.variables : alert.data.enabled}
              disabled={save.isPending}
              onCheckedChange={(checked) => save.mutate(checked)}
            />
          ) : alert.isError ? (
            <Button variant="outline" size="sm" className="h-9" onClick={() => void alert.refetch()}>
              Não deu para ler. Tentar de novo
            </Button>
          ) : (
            <Skeleton className="h-5 w-9" />
          )
        }
      />
      {save.isError && (
        <div className="pb-4">
          <FormError message={errorMessage(save.error)} />
        </div>
      )}
    </Card>
  )
}
