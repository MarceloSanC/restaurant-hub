import type { Courier } from '@/shared/api/schema'
import type { FieldControlProps } from '@/shared/ui/field'
import { Select } from '@/shared/ui/select'

/** Só os ativos: o servidor recusa saída de entregador desativado. */
export function CourierSelect({ couriers, value, onChange, ...aria }: { couriers: readonly Courier[]; value: string; onChange: (courierId: string) => void } & FieldControlProps) {
  return (
    <Select value={value} onChange={(event) => onChange(event.target.value)} {...aria}>
      <option value="" disabled>
        Escolha o entregador
      </option>
      {couriers
        .filter((courier) => courier.active)
        .map((courier) => (
          <option key={courier.courier_id} value={courier.courier_id}>
            {courier.name}
          </option>
        ))}
    </Select>
  )
}
