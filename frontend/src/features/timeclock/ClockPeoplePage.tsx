import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link2, Link2Off, UsersRound } from 'lucide-react'
import { useId, useMemo, useState, type FormEvent } from 'react'
import { useParams, useSearchParams } from 'react-router-dom'
import { ApiError, errorCode } from '@/shared/api/errors'
import type { ClockPeople, ClockPerson, Employee } from '@/shared/api/schema'
import { plural } from '@/shared/lib/format'
import { BackLink } from '@/shared/ui/back-link'
import { Badge } from '@/shared/ui/badge'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { SettingRow, Switch } from '@/shared/ui/controls'
import { FormError, Label } from '@/shared/ui/field'
import { toast } from '@/shared/ui/misc'
import { Page, PageHeader } from '@/shared/ui/page'
import { Select } from '@/shared/ui/select'
import { PageSkeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { hubKeys } from '@/entities/hub'
import { useSession } from '@/entities/session'
import { useEmployees } from '@/entities/staff'
import { useCurrentUnit } from '@/entities/workspace'
import { timeclockApi, timeclockKeys } from './api'
import { suggestEmployee } from './lib/match-person'
import { clockProblem, linkErrorMessage } from './lib/messages'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })
const NO_NAME = 'Sem nome no relógio'
const nameOf = (person: ClockPerson) => person.name ?? NO_NAME
const isClockFailure = (error: unknown) => errorCode(error)?.startsWith('time_record_source_') ?? false

/**
 * `/u/:unitId/ponto/pessoas` — qual funcionário é cada pessoa do relógio. O relógio identifica pelo CPF, que
 * o nosso cadastro não guarda: quem liga os dois é o gestor, uma vez por pessoa (ADR 7.5.0002 do backend).
 */
export function ClockPeoplePage() {
  const { unitId = '' } = useParams()
  const { can } = useSession()
  const { unit } = useCurrentUnit()
  const [params, setParams] = useSearchParams()
  const allowed = can('manage_staff')
  const isOwner = can('manage_tenant')
  const everyone = isOwner && params.get('todos') === '1'

  // A lista vem do relógio na hora e pode levar meio minuto: não se repete sozinha.
  const people = useQuery({
    queryKey: timeclockKeys.people(unitId, everyone),
    queryFn: () => timeclockApi.clockPeople(unitId, everyone),
    enabled: allowed,
    retry: false,
    staleTime: 5 * 60_000,
  })
  // Com os desligados: a ligação antiga de quem saiu ainda tem nome.
  const employees = useEmployees(allowed ? unitId : null, true)

  const { waiting, linked, free, nameById } = useMemo(() => {
    const all = people.data?.people ?? []
    const taken = new Set(all.map((person) => person.employee_id))
    const byName = (a: ClockPerson, b: ClockPerson) => nameOf(a).localeCompare(nameOf(b), 'pt-BR')
    return {
      waiting: all.filter((person) => person.employee_id === null).sort(byName),
      linked: all.filter((person) => person.employee_id !== null).sort(byName),
      free: (employees.data ?? []).filter((e) => e.active && !taken.has(e.id)).sort((a, b) => a.name.localeCompare(b.name, 'pt-BR')),
      nameById: new Map((employees.data ?? []).map((e) => [e.id, e.name])),
    }
  }, [people.data, employees.data])

  const unitName = unit?.name ?? 'esta unidade'
  const problem = people.isError && isClockFailure(people.error) ? clockProblem(people.error) : null

  return (
    <Page>
      <PageHeader
        title="Pessoas do relógio"
        eyebrow={<BackLink to={`/u/${unitId}/ponto`}>Ponto</BackLink>}
        description={`Diga qual funcionário de ${unitName} é cada pessoa cadastrada no relógio. As marcações antigas dela entram no previsto × realizado na mesma hora.`}
      />
      {!allowed ? (
        <ErrorState error={FORBIDDEN} />
      ) : (
        <>
          {isOwner && (
            <Card>
              <CardContent className="py-1">
                <SettingRow
                  htmlFor="never-punched"
                  title="Incluir quem nunca marcou o ponto nesta unidade"
                  description="Para ligar alguém antes do primeiro dia. O relógio devolve o cadastro do restaurante inteiro."
                  control={
                    <Switch
                      id="never-punched"
                      checked={everyone}
                      onCheckedChange={(on) => setParams(on ? { todos: '1' } : {}, { replace: true })}
                    />
                  }
                />
              </CardContent>
            </Card>
          )}

          {people.isPending || employees.isPending ? (
            <div className="flex flex-col gap-3" aria-busy="true">
              <p className="text-sm text-muted-foreground" role="status">
                Buscando as pessoas no relógio. Pode levar até um minuto…
              </p>
              <PageSkeleton rows={4} />
            </div>
          ) : problem ? (
            <Callout
              tone="negative"
              title={problem.title}
              action={
                <Button variant="outline" size="sm" pending={people.isFetching} onClick={() => void people.refetch()}>
                  Tentar de novo
                </Button>
              }
            >
              {problem.todo}
            </Callout>
          ) : people.isError || employees.isError ? (
            <ErrorState
              error={people.error ?? employees.error}
              onRetry={() => void (people.isError ? people.refetch() : employees.refetch())}
            />
          ) : (
            <>
              {people.data.without_document > 0 && (
                <Callout
                  tone="warning"
                  title={`${plural(people.data.without_document, 'pessoa está', 'pessoas estão')} no relógio sem CPF`}
                >
                  Sem CPF não dá para reconhecer as marcações. Complete o cadastro no RHiD e abra esta tela de novo.
                </Callout>
              )}
              {people.data.people.length === 0 ? (
                <EmptyState icon={UsersRound} title="Ninguém do relógio para ligar">
                  A lista mostra quem já marcou o ponto em {unitName}. Se o relógio é novo, sincronize na tela de Ponto depois das primeiras
                  marcações. Se a unidade não tem relógio ligado ao sistema, fale com o suporte do Restaurant Hub.
                </EmptyState>
              ) : (
                <>
                  <Card>
                    <CardHeader>
                      <CardTitle>Falta ligar</CardTitle>
                      <CardDescription>
                        {waiting.length === 0
                          ? 'Todas as pessoas da lista já têm funcionário.'
                          : `${plural(waiting.length, 'pessoa', 'pessoas')} do relógio sem funcionário. Quando o nome é igual, o funcionário já vem escolhido; confira antes de ligar.`}
                      </CardDescription>
                    </CardHeader>
                    {waiting.length > 0 && (
                      <CardContent>
                        <ul className="flex flex-col divide-y divide-border">
                          {waiting.map((person) => (
                            <WaitingPerson key={person.person_ref} unitId={unitId} person={person} everyone={everyone} free={free} />
                          ))}
                        </ul>
                      </CardContent>
                    )}
                  </Card>
                  {linked.length > 0 && (
                    <Card>
                      <CardHeader>
                        <CardTitle>Já ligadas</CardTitle>
                        <CardDescription>{plural(linked.length, 'pessoa ligada', 'pessoas ligadas')} a um funcionário.</CardDescription>
                      </CardHeader>
                      <CardContent>
                        <ul className="flex flex-col divide-y divide-border">
                          {linked.map((person) => (
                            <LinkedPerson
                              key={person.person_ref}
                              unitId={unitId}
                              person={person}
                              everyone={everyone}
                              employeeName={nameById.get(person.employee_id ?? '') ?? 'Funcionário não encontrado na equipe'}
                            />
                          ))}
                        </ul>
                      </CardContent>
                    </Card>
                  )}
                </>
              )}
            </>
          )}
        </>
      )}
    </Page>
  )
}

/**
 * Depois de ligar ou desligar, a lista em tela muda sem voltar ao relógio (que leva até um minuto); o
 * relatório e o hub são relidos, porque as marcações da pessoa mudaram de dono.
 */
function useLinkChanged(unitId: string, everyone: boolean) {
  const queryClient = useQueryClient()
  const queryKey = timeclockKeys.people(unitId, everyone)
  return {
    apply(personRef: string, employeeId: string | null) {
      queryClient.setQueryData<ClockPeople>(
        queryKey,
        (shown) =>
          shown && {
            ...shown,
            people: shown.people.map((p) => (p.person_ref === personRef ? { ...p, employee_id: employeeId } : p)),
          },
      )
      // A outra lista (com ou sem quem nunca marcou) ficou velha.
      void queryClient.invalidateQueries({ queryKey: timeclockKeys.people(unitId, !everyone) })
      void queryClient.invalidateQueries({ queryKey: timeclockKeys.unit(unitId) })
      void queryClient.invalidateQueries({ queryKey: hubKeys.all })
    },
    /** A tela estava velha: busca de novo no relógio. */
    reload: () => void queryClient.invalidateQueries({ queryKey }),
  }
}

/** Recusas que dizem que a lista em tela não é mais a do servidor. */
const STALE = new Set(['clock_person_already_linked', 'clock_person_link_not_found'])

function PersonName({ person }: { person: ClockPerson }) {
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <span className="font-medium wrap-anywhere">{nameOf(person)}</span>
      <span className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
        {person.registration && <span className="tabular">Matrícula {person.registration}</span>}
        {!person.has_punched && <Badge variant="neutral">Nunca marcou nesta unidade</Badge>}
      </span>
    </div>
  )
}

function WaitingPerson({ unitId, person, everyone, free }: { unitId: string; person: ClockPerson; everyone: boolean; free: Employee[] }) {
  const selectId = useId()
  const changed = useLinkChanged(unitId, everyone)
  const [picked, setPicked] = useState<string | null>(null)
  const [missing, setMissing] = useState(false)
  const suggestion = suggestEmployee(person, free)
  // O funcionário escolhido pode ter sido ligado a outra pessoa da lista enquanto isso.
  const chosen = free.find((e) => e.id === (picked ?? suggestion?.id)) ?? null

  const link = useMutation({
    mutationFn: (employee: Employee) =>
      timeclockApi.linkPerson(unitId, employee.id, { person_ref: person.person_ref, before_first_punch: everyone && !person.has_punched }),
    onSuccess: (_, employee) => {
      toast.success(`Ligação feita: ${nameOf(person)} é ${employee.name}.`)
      changed.apply(person.person_ref, employee.id)
    },
    onError: (error) => {
      if (STALE.has(errorCode(error) ?? '')) changed.reload()
    },
  })

  function submit(event: FormEvent) {
    event.preventDefault()
    if (link.isPending) return
    setMissing(!chosen)
    if (chosen) link.mutate(chosen)
    else document.getElementById(selectId)?.focus()
  }

  return (
    <li className="py-4 first:pt-0 last:pb-0">
      <form onSubmit={submit} noValidate className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <PersonName person={person} />
        <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
          <div className="flex min-w-0 flex-col gap-1.5 sm:w-64">
            <Label htmlFor={selectId}>
              Funcionário<span className="sr-only"> que é {nameOf(person)}</span>
            </Label>
            <Select
              id={selectId}
              className="max-md:h-11 max-md:text-base"
              value={chosen?.id ?? ''}
              aria-invalid={missing || undefined}
              aria-describedby={missing || link.isError ? `${selectId}-error` : undefined}
              onChange={(event) => {
                setPicked(event.target.value)
                setMissing(false)
              }}
            >
              <option value="">Escolha…</option>
              {free.map((employee) => (
                <option key={employee.id} value={employee.id}>
                  {employee.name}
                </option>
              ))}
            </Select>
          </div>
          <Button type="submit" variant="outline" className="max-md:h-11" pending={link.isPending} aria-label={`Ligar ${nameOf(person)}`}>
            {!link.isPending && <Link2 aria-hidden />}
            Ligar
          </Button>
        </div>
      </form>
      <div id={`${selectId}-error`} className="pt-2 empty:hidden">
        <FormError message={missing ? 'Escolha o funcionário.' : link.isError ? linkErrorMessage(link.error) : null} />
      </div>
    </li>
  )
}

function LinkedPerson({
  unitId,
  person,
  everyone,
  employeeName,
}: {
  unitId: string
  person: ClockPerson
  everyone: boolean
  employeeName: string
}) {
  const changed = useLinkChanged(unitId, everyone)

  async function unlink() {
    try {
      await timeclockApi.unlinkPerson(unitId, person.employee_id ?? '')
    } catch (error) {
      if (STALE.has(errorCode(error) ?? '')) changed.reload()
      throw new Error(linkErrorMessage(error), { cause: error })
    }
    toast.success(`Ligação de ${nameOf(person)} desfeita.`)
    changed.apply(person.person_ref, null)
  }

  return (
    <li className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0 sm:flex-row sm:items-center sm:justify-between">
      <PersonName person={person} />
      <div className="flex items-center justify-between gap-3 sm:justify-end">
        <span className="min-w-0 text-sm wrap-anywhere">{employeeName}</span>
        <ConfirmDialog
          trigger={
            <Button variant="ghost" size="sm" className="max-md:h-11" aria-label={`Desfazer a ligação de ${nameOf(person)}`}>
              <Link2Off aria-hidden />
              Desfazer
            </Button>
          }
          title={`Desfazer a ligação de ${nameOf(person)}?`}
          description={`As marcações deixam de contar para ${employeeName}, e os turnos voltam a ficar pendentes. Nada é apagado: ligar de novo traz tudo de volta.`}
          confirmLabel="Desfazer ligação"
          tone="destructive"
          onConfirm={unlink}
        />
      </div>
    </li>
  )
}
