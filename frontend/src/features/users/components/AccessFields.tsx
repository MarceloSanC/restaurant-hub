import type { ReactNode } from 'react'
import type { UnitDetails } from '@/shared/api/planned'
import type { Role } from '@/shared/api/schema'
import { Callout } from '@/shared/ui/callout'
import { Checkbox } from '@/shared/ui/controls'
import { Field, FieldSet } from '@/shared/ui/field'
import { Select } from '@/shared/ui/select'
import { grantableRoles, isUnitScoped, ROLE_DESCRIPTIONS, ROLE_LABELS } from '@/entities/session'

interface AccessFieldsProps {
  idPrefix: string
  actorRole: Role
  /** Unidades que o ATOR enxerga — só elas podem ser concedidas. */
  units: UnitDetails[]
  role: string
  onRoleChange: (role: string) => void
  roleError?: string
  unitIds: string[]
  onUnitIdsChange: (unitIds: string[]) => void
  unitsError?: string
  /** Há unidades informadas por fora das caixas (ids digitados no modo live). */
  hasExtraUnits?: boolean
  /** Campo extra dentro do grupo de unidades. */
  children?: ReactNode
}

/**
 * Papel + unidades de um acesso ("não se concede o que não se detém", catálogo A.3.9):
 * o papel sai de `grantableRoles(ator)`, dono não leva unidade, e papel escopado sem
 * unidade é avisado — a pessoa entraria sem enxergar nada.
 */
export function AccessFields({
  idPrefix,
  actorRole,
  units,
  role,
  onRoleChange,
  roleError,
  unitIds,
  onUnitIdsChange,
  unitsError,
  hasExtraUnits = false,
  children,
}: AccessFieldsProps) {
  const roles = grantableRoles(actorRole)
  const known = roles.includes(role as Role) ? (role as Role) : null
  const scoped = known !== null && isUnitScoped(known)
  const withoutUnits = scoped && unitIds.length === 0 && !hasExtraUnits

  function toggle(unitId: string, checked: boolean) {
    onUnitIdsChange(checked ? [...unitIds.filter((id) => id !== unitId), unitId] : unitIds.filter((id) => id !== unitId))
  }

  return (
    <>
      <Field
        id={`${idPrefix}-role`}
        label="Papel"
        description={known ? ROLE_DESCRIPTIONS[known] : 'O papel define o que a pessoa pode fazer no restaurante.'}
        error={roleError}
        required
      >
        {(aria) => (
          <Select {...aria} value={role} onChange={(event) => onRoleChange(event.target.value)}>
            <option value="">Selecione o papel</option>
            {roles.map((r) => (
              <option key={r} value={r}>
                {ROLE_LABELS[r]}
              </option>
            ))}
          </Select>
        )}
      </Field>

      {known === 'owner' ? (
        <Callout tone="info" title="Dono enxerga todas as unidades">
          Não é preciso escolher unidades: o dono tem acesso total ao restaurante, incluindo as unidades criadas depois.
        </Callout>
      ) : (
        <FieldSet
          legend="Unidades"
          description={
            actorRole === 'owner'
              ? 'Em quais unidades a pessoa vai atuar.'
              : 'Você só concede acesso às unidades em que atua. Marque ao menos uma.'
          }
          error={unitsError}
        >
          {units.length === 0 ? (
            <p className="text-sm text-muted-foreground">Nenhuma unidade conhecida neste navegador.</p>
          ) : (
            <ul className="flex flex-col gap-2">
              {units.map((unit) => {
                const id = `${idPrefix}-unit-${unit.id}`
                return (
                  <li key={unit.id} className="flex items-center gap-2">
                    <Checkbox id={id} checked={unitIds.includes(unit.id)} onCheckedChange={(checked) => toggle(unit.id, checked === true)} />
                    <label htmlFor={id} className="text-sm text-foreground">
                      {unit.name}
                    </label>
                  </li>
                )
              })}
            </ul>
          )}
          {children}
        </FieldSet>
      )}

      {withoutUnits && actorRole === 'owner' && (
        <Callout tone="warning" title="Sem unidade, esta pessoa não enxerga nada">
          {known ? ROLE_LABELS[known] : 'Este papel'} só vê as unidades a que pertence. Sem nenhuma marcada, a conta consegue
          entrar, mas não encontra equipe nem escala.
        </Callout>
      )}
    </>
  )
}
