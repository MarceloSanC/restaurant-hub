import type { MyUnitResponse } from '@/shared/api/schema'
import { Checkbox, RadioGroup, RadioItem } from '@/shared/ui/controls'
import { FieldSet, Label } from '@/shared/ui/field'

export type UnitScope = 'all' | 'specific'

interface UnitScopeFieldsProps {
  idPrefix: string
  /** Unidades que o ator enxerga. */
  units: MyUnitResponse[]
  /** "Todas as unidades" é do dono (`manage_tenant`); para os demais só há a lista. */
  isOwner: boolean
  scope: UnitScope
  onScopeChange: (scope: UnitScope) => void
  selected: string[]
  onSelectedChange: (ids: string[]) => void
  problem: string | null
}

/** Onde a função vale: "todas as unidades" (só o dono) ou as unidades marcadas. */
export function UnitScopeFields({
  idPrefix,
  units,
  isOwner,
  scope,
  onScopeChange,
  selected,
  onSelectedChange,
  problem,
}: UnitScopeFieldsProps) {
  function toggle(unitId: string, checked: boolean) {
    onSelectedChange(checked ? [...selected.filter((id) => id !== unitId), unitId] : selected.filter((id) => id !== unitId))
  }

  return (
    <>
      {isOwner && (
        <FieldSet legend="Onde a função vale">
          <RadioGroup value={scope} onValueChange={(value) => onScopeChange(value as UnitScope)} aria-label="Onde a função vale">
            <div className="flex items-start gap-2">
              <RadioItem id={`${idPrefix}-scope-all`} value="all" className="mt-0.5" />
              <div className="flex flex-col gap-0.5">
                <Label htmlFor={`${idPrefix}-scope-all`}>Todas as unidades</Label>
                <p className="text-xs text-muted-foreground">Inclui as unidades que forem criadas depois.</p>
              </div>
            </div>
            <div className="flex items-start gap-2">
              <RadioItem id={`${idPrefix}-scope-specific`} value="specific" className="mt-0.5" />
              <Label htmlFor={`${idPrefix}-scope-specific`} className="leading-normal">
                Só em unidades específicas
              </Label>
            </div>
          </RadioGroup>
        </FieldSet>
      )}

      {scope === 'specific' && (
        <FieldSet
          legend="Unidades habilitadas"
          description={isOwner ? undefined : 'Você habilita a função nas unidades a que tem acesso.'}
          error={problem ?? undefined}
        >
          {units.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma unidade disponível para você.</p>
          ) : (
            units.map((unit) => {
              const id = `${idPrefix}-unit-${unit.id}`
              return (
                <div key={unit.id} className="flex items-center gap-2">
                  <Checkbox id={id} checked={selected.includes(unit.id)} onCheckedChange={(checked) => toggle(unit.id, checked === true)} />
                  <Label htmlFor={id}>{unit.name}</Label>
                </div>
              )
            })
          )}
        </FieldSet>
      )}
    </>
  )
}
