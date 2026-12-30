import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiFetch, configureAuth } from '@/shared/api/client'
import type { MeResponse } from '@/shared/api/schema'
import type { Employee, EmployeeLoginResponse, JobFunctionResponse, TokenResponse } from '@/shared/api/schema'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { compareBytes } from '@/shared/lib/utils'
import { apiFailure, connectStoredSessionAuth, loginTokens, toStoredSession, writeStoredSession } from '@/test/helpers'
import { IDS, installMock, loginAs, TEST_ACCOUNTS } from '@/test/render'
import { getDb, type MockEmail } from '../db'

/**
 * staff — rota a rota contra o catálogo do backend (A.4), por `apiFetch` → transporte mock.
 * Semente: 11 registros no Centro (Karina desligada; Ana com login), 5 no Shopping, 6 funções.
 */
const FORBIDDEN = { status: 403, type: 'forbidden', detail: 'acesso negado' }
const SCHEMA = { status: 422, type: 'validation_error', detail: 'requisição inválida' }
const invalid = (detail: string | RegExp) => ({ status: 422, type: 'staff_error', detail: typeof detail === 'string' ? detail : (expect.stringMatching(detail) as string) })
const missing = (detail: string) => ({ status: 404, type: 'staff_error', detail })
const taken = (detail: string | RegExp) => ({ status: 409, type: 'staff_error', detail: typeof detail === 'string' ? detail : (expect.stringMatching(detail) as string) })

const FN = (n: number) => `d0000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const EMP = (n: number) => `e0000000-0000-4000-8000-${String(n).padStart(12, '0')}`
const ANA = EMP(1) // Centro, com login (papel employee), funções Atendente + Caixa
const BRUNO = EMP(2) // Centro, sem login
const ELAINE = EMP(5) // Centro, com uma indisponibilidade na semente
const KARINA = EMP(11) // Centro, desligada
const LARISSA = EMP(21) // Shopping

const CENTRO = `/units/${IDS.centro}/employees`
const SHOPPING = `/units/${IDS.shopping}/employees`

const get = <T>(path: string, query?: Record<string, string | boolean>) => apiFetch<T>(path, { query })
const post = <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'POST', body })
const put = <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'PUT', body })
const patch = <T>(path: string, body?: unknown) => apiFetch<T>(path, { method: 'PATCH', body })
const del = <T>(path: string, query?: Record<string, string>) => apiFetch<T>(path, { method: 'DELETE', query })
const outbox = () => apiFetch<MockEmail[]>('/__mock/outbox', { auth: false })
const employees = (unit = IDS.centro, includeInactive = true) => get<Employee[]>(`/units/${unit}/employees`, { include_inactive: includeInactive })
const find = async (id: string, unit = IDS.centro) => (await employees(unit)).find((e) => e.id === id)
const newEmployee = (overrides: Record<string, unknown> = {}) => ({
  name: 'Zélia Campos',
  workload_profile: { type: 'fixed', weekly_hours: '36' },
  job_function_ids: [FN(1)],
  ...overrides,
})

beforeEach(() => {
  installMock()
  connectStoredSessionAuth()
})

afterEach(() => {
  vi.useRealTimers()
  configureAuth(null)
  setTransport(fetchTransport)
})

describe('GET /job-functions', () => {
  it.each(['owner', 'manager', 'hr'] as const)('%s lê o catálogo INTEIRO do restaurante, por nome (ordem de bytes) e id', async (account) => {
    await loginAs(account)
    const list = await get<JobFunctionResponse[]>('/job-functions')
    expect(list.map((f) => f.name)).toEqual(['Atendente', 'Auxiliar de cozinha', 'Bartender', 'Caixa', 'Cozinheiro', 'Pizzaiolo'])
    expect(list[0]).toEqual({ id: FN(1), tenant_id: IDS.restaurant, name: 'Atendente', all_units: true, unit_ids: [] })
  })

  it('ordem de bytes: maiúsculas antes de minúsculas, acentuadas por último; empate de nome não existe (único)', async () => {
    await loginAs('owner')
    for (const name of ['atendente', 'Zelador', 'Água', 'Ajudante']) await post('/job-functions', { name })
    const names = (await get<JobFunctionResponse[]>('/job-functions')).map((f) => f.name)
    expect(names).toEqual([...names].sort(compareBytes))
    expect(names.indexOf('Zelador')).toBeLessThan(names.indexOf('atendente'))
    expect(names.indexOf('atendente')).toBeLessThan(names.indexOf('Água'))
  })

  it.each(['employee', 'admin'] as const)('403 para %s', async (account) => {
    await loginAs(account)
    expect(await apiFailure(get('/job-functions'))).toMatchObject(FORBIDDEN)
  })
})

describe('POST /job-functions', () => {
  it('201 com id novo; o nome é guardado VERBATIM (sem trim)', async () => {
    await loginAs('manager')
    const created = await post<JobFunctionResponse>('/job-functions', { name: ' Sommelier ', unit_ids: [IDS.centro] })
    expect(created).toEqual({ id: expect.any(String) as string, tenant_id: IDS.restaurant, name: ' Sommelier ', all_units: false, unit_ids: [IDS.centro] })
    expect((await get<JobFunctionResponse[]>('/job-functions')).some((f) => f.id === created.id)).toBe(true)
  })

  it('sem unit_ids (ou null) = todas as unidades: só o dono (manage_tenant); gerente e RH levam 403', async () => {
    for (const account of ['manager', 'hr'] as const) {
      await loginAs(account)
      expect(await apiFailure(post('/job-functions', { name: 'Sommelier' }))).toMatchObject(FORBIDDEN)
      expect(await apiFailure(post('/job-functions', { name: 'Sommelier', unit_ids: null }))).toMatchObject(FORBIDDEN)
    }
    await loginAs('owner')
    await expect(post('/job-functions', { name: 'Sommelier' })).resolves.toMatchObject({ all_units: true, unit_ids: [] })
  })

  it('unit_ids vazio é 422; unidade fora do alcance é 403', async () => {
    await loginAs('owner')
    expect(await apiFailure(post('/job-functions', { name: 'Sommelier', unit_ids: [] }))).toMatchObject(invalid(/ao menos uma unidade/))
    await loginAs('manager')
    expect(await apiFailure(post('/job-functions', { name: 'Sommelier', unit_ids: [IDS.centro, IDS.shopping] }))).toMatchObject(FORBIDDEN)
  })

  it('409 nome já usado — comparação EXATA (caixa e espaço diferentes não conflitam)', async () => {
    await loginAs('hr')
    const here = { unit_ids: [IDS.centro] }
    expect(await apiFailure(post('/job-functions', { name: 'Caixa', ...here }))).toMatchObject(taken("nome de função de trabalho já usado no restaurante: 'Caixa'"))
    await expect(post('/job-functions', { name: 'caixa', ...here })).resolves.toMatchObject({ name: 'caixa' })
    await expect(post('/job-functions', { name: 'Caixa ', ...here })).resolves.toMatchObject({ name: 'Caixa ' })
  })

  it('422 nome vazio, só espaços ou com NUL; 422 de schema', async () => {
    await loginAs('owner')
    for (const name of ['', '   ']) {
      expect(await apiFailure(post('/job-functions', { name }))).toMatchObject(invalid('nome de função de trabalho não pode ser vazio'))
    }
    expect(await apiFailure(post('/job-functions', { name: 'Cai\u0000xa' }))).toMatchObject(invalid('nome de função de trabalho não pode conter o byte NUL'))
    expect(await apiFailure(post('/job-functions', {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(post('/job-functions', { name: 1 }))).toMatchObject(SCHEMA)
  })

  it.each(['employee', 'admin'] as const)('403 para %s', async (account) => {
    await loginAs(account)
    expect(await apiFailure(post('/job-functions', { name: 'Sommelier' }))).toMatchObject(FORBIDDEN)
  })
})

describe('PATCH /job-functions/{id}', () => {
  it('200 renomeia; renomear para o PRÓPRIO nome não é conflito', async () => {
    await loginAs('manager')
    expect(await patch<JobFunctionResponse>(`/job-functions/${FN(6)}`, { name: 'Pizzaiolo-chefe' })).toEqual({
      id: FN(6),
      tenant_id: IDS.restaurant,
      name: 'Pizzaiolo-chefe',
      all_units: false,
      unit_ids: [IDS.centro],
    })
    await expect(patch(`/job-functions/${FN(6)}`, { name: 'Pizzaiolo-chefe' })).resolves.toMatchObject({ name: 'Pizzaiolo-chefe' })
  })

  it('renomear e apagar exigem alcance sobre a habilitação gravada (backend ADR 0.0.0023)', async () => {
    await loginAs('manager')
    // Caixa vale em todas as unidades: só o dono.
    expect(await apiFailure(patch(`/job-functions/${FN(4)}`, { name: 'X' }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(del(`/job-functions/${FN(4)}`))).toMatchObject(FORBIDDEN)
    await loginAs('owner')
    const elsewhere = await post<JobFunctionResponse>('/job-functions', { name: 'Sushiman', unit_ids: [IDS.shopping] })
    await loginAs('manager')
    // Vale só no Shopping, que o gerente do Centro não vê.
    expect(await apiFailure(patch(`/job-functions/${elsewhere.id}`, { name: 'X' }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(del(`/job-functions/${elsewhere.id}`))).toMatchObject(FORBIDDEN)
  })

  it('404 função inexistente; 409 nome de OUTRA função; 422 nome vazio/NUL; 422 de schema', async () => {
    await loginAs('owner')
    expect(await apiFailure(patch('/job-functions/nao-existe', { name: 'X' }))).toMatchObject(missing("função de trabalho não encontrada: 'nao-existe'"))
    expect(await apiFailure(patch(`/job-functions/${FN(4)}`, { name: 'Bartender' }))).toMatchObject(taken(/já usado no restaurante: 'Bartender'/))
    expect(await apiFailure(patch(`/job-functions/${FN(4)}`, { name: ' ' }))).toMatchObject(invalid('nome de função de trabalho não pode ser vazio'))
    expect(await apiFailure(patch(`/job-functions/${FN(4)}`, { name: 'a\u0000' }))).toMatchObject(invalid(/byte NUL/))
    expect(await apiFailure(patch(`/job-functions/${FN(4)}`, {}))).toMatchObject(SCHEMA)
  })

  it('403 para funcionário', async () => {
    await loginAs('employee')
    expect(await apiFailure(patch(`/job-functions/${FN(4)}`, { name: 'X' }))).toMatchObject(FORBIDDEN)
  })
})

describe('DELETE /job-functions/{id}', () => {
  it('204 para função sem uso; some do catálogo', async () => {
    await loginAs('owner')
    const created = await post<JobFunctionResponse>('/job-functions', { name: 'Sommelier' })
    await expect(del(`/job-functions/${created.id}`)).resolves.toBeUndefined()
    expect((await get<JobFunctionResponse[]>('/job-functions')).some((f) => f.id === created.id)).toBe(false)
    expect(await apiFailure(del(`/job-functions/${created.id}`))).toMatchObject(missing(`função de trabalho não encontrada: '${created.id}'`))
  })

  it('409 se algum funcionário ATIVO tem a função', async () => {
    await loginAs('manager')
    expect(await apiFailure(del(`/job-functions/${FN(6)}`))).toMatchObject(taken(`função de trabalho em uso por algum funcionário: '${FN(6)}'`))
  })

  it('409 se só uma escala do restaurante a pede; tirá-la da unidade continua permitido', async () => {
    await loginAs('owner')
    const role = await post<JobFunctionResponse>('/job-functions', { name: 'Sommelier' })
    const demand = getDb().schedules[0]?.bands[0]?.demands[0]
    if (!demand) throw new Error('a semente não tem escala')
    demand.job_function_id = role.id
    expect(await apiFailure(del(`/job-functions/${role.id}`))).toMatchObject(taken(`função de trabalho pedida em alguma escala: '${role.id}'`))
    await expect(put(`/job-functions/${role.id}/units`, { unit_ids: [IDS.shopping] })).resolves.toMatchObject({ unit_ids: [IDS.shopping] })
  })

  it('409 também quando só um DESLIGADO a tem (o desligado continua contando como uso)', async () => {
    await loginAs('owner')
    const role = await post<JobFunctionResponse>('/job-functions', { name: 'Sommelier' })
    await put(`${CENTRO}/${KARINA}/job-functions`, { job_function_ids: [role.id] })
    expect((await find(KARINA))?.active).toBe(false)
    expect(await apiFailure(del(`/job-functions/${role.id}`))).toMatchObject(taken(/em uso por algum funcionário/))
  })

  it('403 para funcionário e admin', async () => {
    for (const account of ['employee', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(del(`/job-functions/${FN(6)}`))).toMatchObject(FORBIDDEN)
    }
  })
})

describe('POST /units/{unit}/employees', () => {
  it('201 com o registro completo: ativo, sem login, sem preferência, funções ordenadas por id', async () => {
    await loginAs('manager')
    const created = await post<Employee>(CENTRO, newEmployee({ job_function_ids: [FN(5), FN(1), FN(5)] }))
    expect(created).toEqual({
      id: expect.any(String) as string,
      tenant_id: IDS.restaurant,
      unit_id: IDS.centro,
      name: 'Zélia Campos',
      workload_profile: { type: 'fixed', weekly_hours: '36' },
      shift_preference: null,
      job_function_ids: [FN(1), FN(5)],
      unavailabilities: [],
      active: true,
      user_id: null,
    })
    expect((await employees(IDS.centro, false)).some((e) => e.id === created.id)).toBe(true)
  })

  it('jornada sob demanda; a escala do decimal é preservada ("22.50"); nome verbatim; homônimo é permitido', async () => {
    await loginAs('owner')
    expect((await post<Employee>(CENTRO, newEmployee({ workload_profile: { type: 'on_demand' } }))).workload_profile).toEqual({ type: 'on_demand' })
    expect((await post<Employee>(CENTRO, newEmployee({ workload_profile: { type: 'fixed', weekly_hours: '22.50' } }))).workload_profile).toEqual({
      type: 'fixed',
      weekly_hours: '22.50',
    })
    const homonym = await post<Employee>(CENTRO, newEmployee({ name: ' Ana Souza ' }))
    expect(homonym.name).toBe(' Ana Souza ')
    expect(homonym.id).not.toBe(ANA)
  })

  it('preferência de turno: sai na ordem canônica (manhã→madrugada), sem repetição; null explícito vale', async () => {
    await loginAs('owner')
    const created = await post<Employee>(CENTRO, newEmployee({ shift_preference: ['overnight', 'morning', 'overnight', 'afternoon'] }))
    expect(created.shift_preference).toEqual(['morning', 'afternoon', 'overnight'])
    expect((await post<Employee>(CENTRO, newEmployee({ shift_preference: null }))).shift_preference).toBeNull()
  })

  it('404 alguma função inexistente no restaurante', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(CENTRO, newEmployee({ job_function_ids: [FN(1), 'nao-existe'] })))).toMatchObject(
      missing("função de trabalho não encontrada: 'nao-existe'"),
    )
  })

  it('422 de domínio: sem função, nome vazio/NUL, carga inválida, período desconhecido, preferência vazia', async () => {
    await loginAs('manager')
    const cases: Array<[Record<string, unknown>, string | RegExp]> = [
      [{ job_function_ids: [] }, 'funcionário exige ao menos uma função atribuída'],
      [{ name: '' }, 'nome de funcionário não pode ser vazio'],
      [{ name: '   ' }, 'nome de funcionário não pode ser vazio'],
      [{ name: 'A\u0000na' }, 'nome de funcionário não pode conter o byte NUL'],
      [{ workload_profile: { type: 'fixed', weekly_hours: 'abc' } }, "carga semanal contratada inválida: 'abc' (deve ser > 0 e finita)"],
      [{ workload_profile: { type: 'fixed', weekly_hours: '' } }, /carga semanal contratada inválida: ''/],
      [{ workload_profile: { type: 'fixed', weekly_hours: ' 40 ' } }, /carga semanal contratada inválida: ' 40 '/],
      [{ workload_profile: { type: 'fixed', weekly_hours: '40,5' } }, /carga semanal contratada inválida: '40,5'/],
      [{ workload_profile: { type: 'fixed', weekly_hours: '0' } }, /carga semanal contratada inválida/],
      [{ workload_profile: { type: 'fixed', weekly_hours: '-8' } }, /carga semanal contratada inválida/],
      [{ shift_preference: ['manha'] }, "período do dia inválido: 'manha'"],
      [{ shift_preference: [] }, 'preferência de turno exige ao menos um período'],
    ]
    for (const [overrides, detail] of cases) {
      expect(await apiFailure(post(CENTRO, newEmployee(overrides))), JSON.stringify(overrides)).toMatchObject(invalid(detail))
    }
    expect(await employees()).toHaveLength(11)
  })

  it('422 de schema: campo faltando, tipo errado, sob demanda COM carga (extra proibido), tipo de jornada desconhecido', async () => {
    await loginAs('manager')
    const bodies: unknown[] = [
      {},
      { name: 'X', job_function_ids: [FN(1)] },
      { name: 'X', workload_profile: { type: 'on_demand' } },
      newEmployee({ name: 7 }),
      newEmployee({ job_function_ids: FN(1) }),
      newEmployee({ job_function_ids: [1] }),
      newEmployee({ workload_profile: { type: 'on_demand', weekly_hours: '40' } }),
      newEmployee({ workload_profile: { type: 'fixed' } }),
      newEmployee({ workload_profile: { type: 'fixed', weekly_hours: 40 } }),
      newEmployee({ workload_profile: { type: 'mensal', weekly_hours: '40' } }),
      newEmployee({ workload_profile: 'fixed' }),
      newEmployee({ shift_preference: 'night' }),
    ]
    for (const body of bodies) expect(await apiFailure(post(CENTRO, body)), JSON.stringify(body)).toMatchObject(SCHEMA)
  })

  it('403: unidade em que o ator não é membro, unidade inexistente, funcionário e admin', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(SHOPPING, newEmployee()))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(post('/units/nao-existe/employees', newEmployee()))).toMatchObject(FORBIDDEN)
    for (const account of ['employee', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(post(CENTRO, newEmployee()))).toMatchObject(FORBIDDEN)
    }
  })
})

describe('GET /units/{unit}/employees', () => {
  it('só os ATIVOS por default, só da unidade pedida, por nome (bytes) e id', async () => {
    await loginAs('hr')
    const centro = await get<Employee[]>(CENTRO)
    expect(centro.map((e) => e.name)).toEqual([
      'Ana Souza',
      'Bruno Lima',
      'Carla Mendes',
      'Diego Rocha',
      'Elaine Prado',
      'Fábio Nunes',
      'Gabriela Teixeira',
      'Henrique Alves',
      'Isabela Costa',
      'João Pereira',
    ])
    expect(centro.every((e) => e.active && e.unit_id === IDS.centro)).toBe(true)
    expect((await get<Employee[]>(SHOPPING)).map((e) => e.name)).toEqual(['Larissa Moura', 'Marcos Vieira', 'Natália Ribeiro', 'Otávio Freitas', 'Paula Azevedo'])
  })

  it('include_inactive=true traz os desligados; false é o default', async () => {
    await loginAs('manager')
    expect((await get<Employee[]>(CENTRO, { include_inactive: true })).map((e) => e.name)).toContain('Karina Duarte')
    expect((await get<Employee[]>(CENTRO, { include_inactive: false })).map((e) => e.name)).not.toContain('Karina Duarte')
  })

  it('homônimos desempatam pelo id', async () => {
    await loginAs('owner')
    for (let i = 0; i < 4; i++) await post(CENTRO, newEmployee({ name: 'Ana Souza' }))
    const anas = (await get<Employee[]>(CENTRO)).filter((e) => e.name === 'Ana Souza').map((e) => e.id)
    expect(anas).toHaveLength(5)
    expect(anas).toEqual([...anas].sort(compareBytes))
  })

  it('o registro traz a forma do contrato (perfil discriminado, preferência ordenada, indisponibilidades por início)', async () => {
    await loginAs('manager')
    const ana = await find(ANA)
    expect(ana).toEqual({
      id: ANA,
      tenant_id: IDS.restaurant,
      unit_id: IDS.centro,
      name: 'Ana Souza',
      workload_profile: { type: 'fixed', weekly_hours: '44' },
      shift_preference: ['night'],
      job_function_ids: [FN(1), FN(4)],
      unavailabilities: [],
      active: true,
      user_id: IDS.users.employee,
    })
    const elaine = await find(ELAINE)
    expect(elaine?.unavailabilities).toHaveLength(1)
    expect(elaine?.unavailabilities[0]?.start).toMatch(/^\d{4}-\d{2}-\d{2}T00:00:00$/)
  })

  it('403: gerente fora da unidade, unidade inexistente (nunca 404), funcionário, admin', async () => {
    await loginAs('manager')
    expect(await apiFailure(get(SHOPPING))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(get('/units/nao-existe/employees'))).toMatchObject(FORBIDDEN)
    for (const account of ['employee', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(get(CENTRO))).toMatchObject(FORBIDDEN)
    }
  })
})

describe('PATCH e DELETE /units/{unit}/employees/{id}', () => {
  it('PATCH renomeia (verbatim) e devolve o registro completo', async () => {
    await loginAs('manager')
    const renamed = await patch<Employee>(`${CENTRO}/${BRUNO}`, { name: 'Bruno  de Lima' })
    expect(renamed).toMatchObject({ id: BRUNO, name: 'Bruno  de Lima', job_function_ids: [FN(5)] })
    expect((await find(BRUNO))?.name).toBe('Bruno  de Lima')
  })

  it('funcionário de OUTRA unidade do mesmo restaurante → 404 ("não existe aqui")', async () => {
    await loginAs('hr') // RH é membro das duas unidades
    expect(await apiFailure(patch(`${SHOPPING}/${BRUNO}`, { name: 'X' }))).toMatchObject(missing(`funcionário não encontrado: '${BRUNO}'`))
    expect(await apiFailure(patch(`${CENTRO}/${LARISSA}`, { name: 'X' }))).toMatchObject(missing(`funcionário não encontrado: '${LARISSA}'`))
    expect(await apiFailure(patch(`${CENTRO}/nao-existe`, { name: 'X' }))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
  })

  it('PATCH: 422 nome vazio/NUL; 422 de schema; 403 fora da unidade', async () => {
    await loginAs('manager')
    expect(await apiFailure(patch(`${CENTRO}/${BRUNO}`, { name: ' ' }))).toMatchObject(invalid('nome de funcionário não pode ser vazio'))
    expect(await apiFailure(patch(`${CENTRO}/${BRUNO}`, { name: 'B\u0000' }))).toMatchObject(invalid('nome de funcionário não pode conter o byte NUL'))
    expect(await apiFailure(patch(`${CENTRO}/${BRUNO}`, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(patch(`${SHOPPING}/${LARISSA}`, { name: 'X' }))).toMatchObject(FORBIDDEN)
  })

  it('DELETE: 204 para cadastro sem login; depois 404', async () => {
    await loginAs('manager')
    const { id } = await post<Employee>(CENTRO, newEmployee())
    await expect(del(`${CENTRO}/${id}`)).resolves.toBeUndefined()
    expect(await find(id)).toBeUndefined()
    expect(await apiFailure(del(`${CENTRO}/${id}`))).toMatchObject(missing(`funcionário não encontrado: '${id}'`))
  })

  it('DELETE: 409 se uma escala o aloca, de qualquer data, ou se está ligado ao ponto', async () => {
    await loginAs('manager')
    const inUse = (id: string) => taken(`funcionário citado na escala ou no ponto não pode ser removido; desligue-o: '${id}'`)
    const db = getDb()
    db.clockLinks = db.clockLinks.filter((l) => l.employee_id !== BRUNO)
    expect(await apiFailure(del(`${CENTRO}/${BRUNO}`))).toMatchObject(inUse(BRUNO))

    const { id } = await post<Employee>(CENTRO, newEmployee())
    db.clockLinks.push({ unit_id: IDS.centro, person_ref: 'pessoa-nova', employee_id: id })
    expect(await apiFailure(del(`${CENTRO}/${id}`))).toMatchObject(inUse(id))
    expect(await find(id)).toBeDefined()
  })

  it('DELETE: 409 se o registro tem login — inclusive depois de desligado', async () => {
    await loginAs('manager')
    const detail = `funcionário com login não pode ser removido; desligue-o: '${ANA}'`
    expect(await apiFailure(del(`${CENTRO}/${ANA}`))).toMatchObject(taken(detail))
    await post(`${CENTRO}/${ANA}/termination`)
    expect(await apiFailure(del(`${CENTRO}/${ANA}`))).toMatchObject(taken(detail))
    expect(await find(ANA)).toBeDefined()
  })

  it('DELETE: desligado SEM login pode ser apagado; 403 fora da unidade', async () => {
    await loginAs('manager')
    const { id } = await post<Employee>(CENTRO, newEmployee())
    await post(`${CENTRO}/${id}/termination`)
    await expect(del(`${CENTRO}/${id}`)).resolves.toBeUndefined()
    expect(await apiFailure(del(`${SHOPPING}/${LARISSA}`))).toMatchObject(FORBIDDEN)
  })
})

describe('PUT …/job-functions, …/workload-profile, …/shift-preference', () => {
  it('job-functions SUBSTITUI o conjunto (não acrescenta), ordenado e sem repetição', async () => {
    await loginAs('manager')
    const updated = await put<Employee>(`${CENTRO}/${ANA}/job-functions`, { job_function_ids: [FN(6), FN(2), FN(6)] })
    expect(updated.job_function_ids).toEqual([FN(2), FN(6)])
    expect((await find(ANA))?.job_function_ids).toEqual([FN(2), FN(6)])
  })

  it('job-functions: 404 funcionário, 404 função, 422 conjunto vazio, 422 de schema', async () => {
    await loginAs('manager')
    expect(await apiFailure(put(`${CENTRO}/nao-existe/job-functions`, { job_function_ids: [FN(1)] }))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
    expect(await apiFailure(put(`${CENTRO}/${ANA}/job-functions`, { job_function_ids: ['fantasma'] }))).toMatchObject(missing("função de trabalho não encontrada: 'fantasma'"))
    expect(await apiFailure(put(`${CENTRO}/${ANA}/job-functions`, { job_function_ids: [] }))).toMatchObject(invalid('funcionário exige ao menos uma função atribuída'))
    expect(await apiFailure(put(`${CENTRO}/${ANA}/job-functions`, {}))).toMatchObject(SCHEMA)
    expect((await find(ANA))?.job_function_ids).toEqual([FN(1), FN(4)])
  })

  it('workload-profile: fixa ↔ sob demanda', async () => {
    await loginAs('manager')
    expect((await put<Employee>(`${CENTRO}/${ANA}/workload-profile`, { workload_profile: { type: 'on_demand' } })).workload_profile).toEqual({ type: 'on_demand' })
    expect((await put<Employee>(`${CENTRO}/${ANA}/workload-profile`, { workload_profile: { type: 'fixed', weekly_hours: '30.5' } })).workload_profile).toEqual({
      type: 'fixed',
      weekly_hours: '30.5',
    })
  })

  it('workload-profile: 422 carga inválida, 422 de schema, 404', async () => {
    await loginAs('manager')
    const path = `${CENTRO}/${ANA}/workload-profile`
    expect(await apiFailure(put(path, { workload_profile: { type: 'fixed', weekly_hours: '0' } }))).toMatchObject(invalid(/carga semanal contratada inválida/))
    expect(await apiFailure(put(path, { workload_profile: { type: 'on_demand', weekly_hours: '10' } }))).toMatchObject(SCHEMA)
    expect(await apiFailure(put(path, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(put(`${CENTRO}/nao-existe/workload-profile`, { workload_profile: { type: 'on_demand' } }))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
  })

  it('shift-preference: lista declara (ordem canônica); null LIMPA', async () => {
    await loginAs('manager')
    const path = `${CENTRO}/${ANA}/shift-preference`
    expect((await put<Employee>(path, { shift_preference: ['night', 'morning'] })).shift_preference).toEqual(['morning', 'night'])
    expect((await put<Employee>(path, { shift_preference: null })).shift_preference).toBeNull()
    expect((await find(ANA))?.shift_preference).toBeNull()
  })

  it('shift-preference: o campo é OBRIGATÓRIO — {} dá 422 de schema e NÃO limpa', async () => {
    await loginAs('manager')
    const path = `${CENTRO}/${ANA}/shift-preference`
    expect(await apiFailure(put(path, {}))).toMatchObject(SCHEMA)
    expect((await find(ANA))?.shift_preference).toEqual(['night'])
  })

  it('shift-preference: [] → 422 (nunca vazio), período inválido → 422, 404', async () => {
    await loginAs('manager')
    const path = `${CENTRO}/${ANA}/shift-preference`
    expect(await apiFailure(put(path, { shift_preference: [] }))).toMatchObject(invalid('preferência de turno exige ao menos um período'))
    expect(await apiFailure(put(path, { shift_preference: ['night', 'tarde'] }))).toMatchObject(invalid("período do dia inválido: 'tarde'"))
    expect(await apiFailure(put(path, { shift_preference: 'night' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(put(`${CENTRO}/nao-existe/shift-preference`, { shift_preference: null }))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
  })

  it('403 fora da unidade nas três rotas', async () => {
    await loginAs('manager')
    expect(await apiFailure(put(`${SHOPPING}/${LARISSA}/job-functions`, { job_function_ids: [FN(1)] }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(put(`${SHOPPING}/${LARISSA}/workload-profile`, { workload_profile: { type: 'on_demand' } }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(put(`${SHOPPING}/${LARISSA}/shift-preference`, { shift_preference: null }))).toMatchObject(FORBIDDEN)
  })
})

describe('indisponibilidades', () => {
  const path = `${CENTRO}/${BRUNO}/unavailabilities`
  const period = (start: string, end: string) => ({ start, end })

  it('POST devolve 200 (não 201) com o registro; os períodos saem ordenados por início', async () => {
    await loginAs('manager')
    await post(path, period('2026-12-20T00:00:00', '2026-12-27T00:00:00'))
    const updated = await post<Employee>(path, period('2026-12-01T08:00:00', '2026-12-01T12:00:00'))
    expect(updated.unavailabilities).toEqual([period('2026-12-01T08:00:00', '2026-12-01T12:00:00'), period('2026-12-20T00:00:00', '2026-12-27T00:00:00')])
  })

  it('aceita sem segundos e devolve com segundos; sem teto de duração', async () => {
    await loginAs('manager')
    const updated = await post<Employee>(path, period('2026-12-01T08:00', '2027-03-01T08:00'))
    expect(updated.unavailabilities).toEqual([period('2026-12-01T08:00:00', '2027-03-01T08:00:00')])
  })

  it.each([
    ['Z', '2026-12-01T08:00:00Z', '2026-12-01T12:00:00Z'],
    ['offset negativo', '2026-12-01T08:00:00-03:00', '2026-12-01T12:00:00-03:00'],
    ['offset só no fim', '2026-12-01T08:00:00', '2026-12-01T12:00:00+00:00'],
  ])('valor com fuso (%s) é RECUSADO (422), nunca convertido', async (_, start, end) => {
    await loginAs('manager')
    expect(await apiFailure(post(path, period(start, end)))).toMatchObject(invalid(/^período de indisponibilidade inválido: instantes devem ser ingênuos/))
    expect((await find(BRUNO))?.unavailabilities).toEqual([])
  })

  it('início deve anteceder o fim (igual também é inválido)', async () => {
    await loginAs('manager')
    const detail = 'período de indisponibilidade inválido: início deve anteceder o fim'
    expect(await apiFailure(post(path, period('2026-12-01T12:00:00', '2026-12-01T08:00:00')))).toMatchObject(invalid(detail))
    expect(await apiFailure(post(path, period('2026-12-01T08:00:00', '2026-12-01T08:00:00')))).toMatchObject(invalid(detail))
  })

  it('sobreposição com período existente → 422; ADJACENTES são aceitos (intervalo semiaberto)', async () => {
    await loginAs('manager')
    await post(path, period('2026-12-10T08:00:00', '2026-12-10T12:00:00'))
    const overlap = invalid('períodos de indisponibilidade não podem se sobrepor')
    for (const [start, end] of [
      ['2026-12-10T11:59:00', '2026-12-10T13:00:00'],
      ['2026-12-10T07:00:00', '2026-12-10T08:01:00'],
      ['2026-12-10T09:00:00', '2026-12-10T10:00:00'],
      ['2026-12-10T07:00:00', '2026-12-10T13:00:00'],
      ['2026-12-10T08:00:00', '2026-12-10T12:00:00'],
    ] as const) {
      expect(await apiFailure(post(path, period(start, end))), `${start}→${end}`).toMatchObject(overlap)
    }
    await post(path, period('2026-12-10T12:00:00', '2026-12-10T14:00:00'))
    const updated = await post<Employee>(path, period('2026-12-10T06:00:00', '2026-12-10T08:00:00'))
    expect(updated.unavailabilities.map((p) => p.start)).toEqual(['2026-12-10T06:00:00', '2026-12-10T08:00:00', '2026-12-10T12:00:00'])
  })

  it('a sobreposição é por REGISTRO: outro funcionário pode ter o mesmo período', async () => {
    await loginAs('manager')
    await post(path, period('2026-12-10T08:00:00', '2026-12-10T12:00:00'))
    await expect(post(`${CENTRO}/${ANA}/unavailabilities`, period('2026-12-10T08:00:00', '2026-12-10T12:00:00'))).resolves.toMatchObject({ id: ANA })
  })

  it('POST: 422 de schema, 404, 403', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(path, { start: '2026-12-01T08:00:00' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(path, { start: null, end: null }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(`${CENTRO}/nao-existe/unavailabilities`, period('2026-12-01T08:00:00', '2026-12-01T09:00:00')))).toMatchObject(
      missing("funcionário não encontrado: 'nao-existe'"),
    )
    expect(await apiFailure(post(`${SHOPPING}/${LARISSA}/unavailabilities`, period('2026-12-01T08:00:00', '2026-12-01T09:00:00')))).toMatchObject(FORBIDDEN)
  })

  it('DELETE remove por IGUALDADE DE VALOR (o período não tem id) e devolve o registro', async () => {
    await loginAs('manager')
    await post(path, period('2026-12-10T08:00:00', '2026-12-10T12:00:00'))
    await post(path, period('2026-12-11T08:00:00', '2026-12-11T12:00:00'))
    const updated = await del<Employee>(path, period('2026-12-10T08:00:00', '2026-12-10T12:00:00'))
    expect(updated.unavailabilities).toEqual([period('2026-12-11T08:00:00', '2026-12-11T12:00:00')])
  })

  it('DELETE sem período exatamente igual → 422 (não 404), e nada é removido', async () => {
    await loginAs('manager')
    await post(path, period('2026-12-10T08:00:00', '2026-12-10T12:00:00'))
    const notFound = invalid('período de indisponibilidade não encontrado no registro')
    expect(await apiFailure(del(path, period('2026-12-10T08:00:00', '2026-12-10T11:59:00')))).toMatchObject(notFound)
    expect(await apiFailure(del(path, period('2026-12-10T08:01:00', '2026-12-10T12:00:00')))).toMatchObject(notFound)
    expect(await apiFailure(del(path, period('2027-01-01T08:00:00', '2027-01-01T12:00:00')))).toMatchObject(notFound)
    expect((await find(BRUNO))?.unavailabilities).toHaveLength(1)
  })

  it('DELETE: query faltando → 422 de schema; 404 funcionário; 403 fora da unidade', async () => {
    await loginAs('manager')
    expect(await apiFailure(del(path))).toMatchObject(SCHEMA)
    expect(await apiFailure(del(path, { start: '2026-12-10T08:00:00' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(del(`${CENTRO}/nao-existe/unavailabilities`, period('2026-12-10T08:00:00', '2026-12-10T12:00:00')))).toMatchObject(
      missing("funcionário não encontrado: 'nao-existe'"),
    )
    expect(await apiFailure(del(`${SHOPPING}/${LARISSA}/unavailabilities`, period('2026-12-10T08:00:00', '2026-12-10T12:00:00')))).toMatchObject(FORBIDDEN)
  })
})

describe('desligar e recontratar', () => {
  it('termination: 200 com active:false; some da listagem default; continua endereçável', async () => {
    await loginAs('manager')
    expect(await post<Employee>(`${CENTRO}/${BRUNO}/termination`)).toMatchObject({ id: BRUNO, active: false })
    expect((await employees(IDS.centro, false)).some((e) => e.id === BRUNO)).toBe(false)
    expect(await find(BRUNO)).toMatchObject({ active: false, job_function_ids: [FN(5)] })
    await expect(patch(`${CENTRO}/${BRUNO}`, { name: 'Bruno L.' })).resolves.toMatchObject({ active: false })
  })

  it('termination é idempotente; rehire devolve à listagem com o histórico; rehire é idempotente', async () => {
    await loginAs('manager')
    await post(`${CENTRO}/${ELAINE}/termination`)
    await expect(post<Employee>(`${CENTRO}/${ELAINE}/termination`)).resolves.toMatchObject({ active: false })
    const rehired = await post<Employee>(`${CENTRO}/${ELAINE}/rehire`)
    expect(rehired).toMatchObject({ id: ELAINE, active: true, shift_preference: ['morning', 'afternoon'] })
    expect(rehired.unavailabilities).toHaveLength(1)
    await expect(post<Employee>(`${CENTRO}/${ELAINE}/rehire`)).resolves.toMatchObject({ active: true })
    expect((await employees(IDS.centro, false)).some((e) => e.id === ELAINE)).toBe(true)
  })

  it('desligar registro COM login de funcionário revoga as sessões da conta (o refresh morre); a conta continua existindo', async () => {
    const anaTokens = await loginTokens('employee')
    await loginAs('manager')
    await post(`${CENTRO}/${ANA}/termination`)
    expect(getDb().sessions.filter((s) => s.user_id === IDS.users.employee).every((s) => s.revoked)).toBe(true)
    expect(await apiFailure(apiFetch('/auth/refresh', { method: 'POST', body: { refresh_token: anaTokens.refresh_token }, auth: false }))).toMatchObject({ status: 401 })
    // A conta ainda consegue entrar (só não alcança nada) e o vínculo é preservado.
    await expect(loginTokens('employee')).resolves.toMatchObject({ token_type: 'bearer' })
    expect((await find(ANA))?.user_id).toBe(IDS.users.employee)
  })

  it('desligar o JÁ desligado não mexe em sessões', async () => {
    await loginAs('manager')
    await post(`${CENTRO}/${ANA}/termination`)
    const fresh = await loginTokens('employee')
    await post(`${CENTRO}/${ANA}/termination`)
    await expect(apiFetch('/auth/refresh', { method: 'POST', body: { refresh_token: fresh.refresh_token }, auth: false })).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('NÃO revoga se outro registro ATIVO da mesma unidade aponta para o mesmo login', async () => {
    const anaTokens = await loginTokens('employee')
    const bruno = getDb().employees.find((e) => e.id === BRUNO)
    if (bruno) bruno.user_id = IDS.users.employee
    await loginAs('manager')
    await post(`${CENTRO}/${ANA}/termination`)
    await expect(apiFetch('/auth/refresh', { method: 'POST', body: { refresh_token: anaTokens.refresh_token }, auth: false })).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('registro de OUTRA unidade com o mesmo login não segura as sessões', async () => {
    const anaTokens = await loginTokens('employee')
    const larissa = getDb().employees.find((e) => e.id === LARISSA)
    if (larissa) larissa.user_id = IDS.users.employee
    await loginAs('manager')
    await post(`${CENTRO}/${ANA}/termination`)
    expect(await apiFailure(apiFetch('/auth/refresh', { method: 'POST', body: { refresh_token: anaTokens.refresh_token }, auth: false }))).toMatchObject({ status: 401 })
  })

  it('NÃO revoga quando o login vinculado não é de papel funcionário (gerente que também é da equipe)', async () => {
    const hrTokens = await loginTokens('hr')
    const bruno = getDb().employees.find((e) => e.id === BRUNO)
    if (bruno) bruno.user_id = IDS.users.hr
    await loginAs('manager')
    await post(`${CENTRO}/${BRUNO}/termination`)
    await expect(apiFetch('/auth/refresh', { method: 'POST', body: { refresh_token: hrTokens.refresh_token }, auth: false })).resolves.toMatchObject({ token_type: 'bearer' })
  })

  it('404 e 403 nas duas rotas', async () => {
    await loginAs('manager')
    for (const action of ['termination', 'rehire']) {
      expect(await apiFailure(post(`${CENTRO}/nao-existe/${action}`))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
      expect(await apiFailure(post(`${SHOPPING}/${LARISSA}/${action}`))).toMatchObject(FORBIDDEN)
    }
  })
})

describe('POST …/copies', () => {
  it('201 com registro NOVO no destino: copia nome, perfil, preferência, funções e indisponibilidades; não copia o login', async () => {
    await loginAs('hr')
    const original = await find(ELAINE)
    const copy = await post<Employee>(`${CENTRO}/${ELAINE}/copies`, { target_unit_id: IDS.shopping })
    expect(copy).toEqual({ ...original, id: expect.any(String) as string, unit_id: IDS.shopping, user_id: null })
    expect(copy.id).not.toBe(ELAINE)
    expect(copy.unavailabilities).toHaveLength(1)
    expect((await employees(IDS.shopping)).some((e) => e.id === copy.id)).toBe(true)
    expect(await find(ELAINE)).toEqual(original)
  })

  it('não copia o login, e copia o estado "desligado"', async () => {
    await loginAs('hr')
    expect((await post<Employee>(`${CENTRO}/${ANA}/copies`, { target_unit_id: IDS.shopping })).user_id).toBeNull()
    expect((await post<Employee>(`${CENTRO}/${KARINA}/copies`, { target_unit_id: IDS.shopping })).active).toBe(false)
  })

  it('os dois registros ficam independentes', async () => {
    await loginAs('hr')
    const copy = await post<Employee>(`${CENTRO}/${ELAINE}/copies`, { target_unit_id: IDS.shopping })
    await patch(`${SHOPPING}/${copy.id}`, { name: 'Elaine (Shopping)' })
    await put(`${SHOPPING}/${copy.id}/job-functions`, { job_function_ids: [FN(3)] })
    const removed = copy.unavailabilities[0]
    await del(`${SHOPPING}/${copy.id}/unavailabilities`, { start: removed?.start ?? '', end: removed?.end ?? '' })
    expect(await find(ELAINE)).toMatchObject({ name: 'Elaine Prado', job_function_ids: [FN(1)] })
    expect((await find(ELAINE))?.unavailabilities).toHaveLength(1)
  })

  it('403 quando o destino não é visível, é inexistente ou de outro tenant — mesma resposta para os três', async () => {
    const db = getDb()
    db.units.push({ id: 'unidade-alheia', restaurant_id: 'tenant-alheio', name: 'Alheia', timezone: 'America/Sao_Paulo' })
    await loginAs('manager')
    for (const target of [IDS.shopping, 'nao-existe', 'unidade-alheia']) {
      expect(await apiFailure(post(`${CENTRO}/${BRUNO}/copies`, { target_unit_id: target })), target).toMatchObject(FORBIDDEN)
    }
    expect(db.employees).toHaveLength(16)
  })

  it('403 quando a ORIGEM não é visível', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(`${SHOPPING}/${LARISSA}/copies`, { target_unit_id: IDS.centro }))).toMatchObject(FORBIDDEN)
  })

  it('404 origem inexistente; 422 destino igual à origem; 422 de schema', async () => {
    await loginAs('hr')
    expect(await apiFailure(post(`${CENTRO}/nao-existe/copies`, { target_unit_id: IDS.shopping }))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
    expect(await apiFailure(post(`${CENTRO}/${BRUNO}/copies`, { target_unit_id: IDS.centro }))).toMatchObject(
      invalid(`cópia exige unidade destino diferente da origem: '${IDS.centro}'`),
    )
    expect(await apiFailure(post(`${CENTRO}/${BRUNO}/copies`, {}))).toMatchObject(SCHEMA)
  })
})

describe('POST …/login (criar login do funcionário)', () => {
  const path = (id: string) => `${CENTRO}/${id}/login`
  const tokenOf = (link: string | null | undefined) => new URL(link ?? '').searchParams.get('token') ?? ''

  it('canal "email": 201, setup_link null, convite de 72 h na caixa de saída, registro vinculado', async () => {
    await loginAs('manager')
    const result = await post<EmployeeLoginResponse>(path(BRUNO), { email: ' Bruno@BellaVista.dev ', delivery: 'email' })
    expect(result.setup_link).toBeNull()
    expect(result.employee).toMatchObject({ id: BRUNO, user_id: expect.any(String) as string })
    const account = getDb().users.find((u) => u.id === result.employee.user_id)
    expect(account).toMatchObject({ email: 'bruno@bellavista.dev', name: 'Bruno Lima', role: 'employee', tenant_id: IDS.restaurant, unit_ids: [IDS.centro], status: 'pending', password: null })
    const [mail] = await outbox()
    expect(mail?.to).toBe('bruno@bellavista.dev')
    const record = getDb().setupTokens.find((t) => t.token === tokenOf(mail?.link))
    const ttlHours = (Date.parse(record?.expires_at ?? '') - Date.now()) / 3_600_000
    expect(ttlHours).toBeGreaterThan(71.9)
    expect(ttlHours).toBeLessThanOrEqual(72)
  })

  it('canal "link": setup_link traz o URL /definir-senha?token= (168 h), uma única vez', async () => {
    await loginAs('manager')
    const result = await post<EmployeeLoginResponse>(path(BRUNO), { email: 'bruno@bellavista.dev', delivery: 'link' })
    expect(new URL(result.setup_link ?? '').pathname).toBe('/definir-senha')
    const record = getDb().setupTokens.find((t) => t.token === tokenOf(result.setup_link))
    expect(record).toMatchObject({ purpose: 'invitation', used: false })
    const ttlHours = (Date.parse(record?.expires_at ?? '') - Date.now()) / 3_600_000
    expect(ttlHours).toBeGreaterThan(167.9)
    expect(ttlHours).toBeLessThanOrEqual(168)
    // Nenhuma leitura devolve o link de novo.
    expect(JSON.stringify(await find(BRUNO))).not.toContain('definir-senha')
  })

  it('fluxo completo: a pessoa define a senha pelo link, entra como funcionário e enxerga só a própria unidade', async () => {
    await loginAs('manager')
    const result = await post<EmployeeLoginResponse>(path(BRUNO), { email: 'bruno@bellavista.dev', delivery: 'link' })
    await apiFetch('/auth/password', { method: 'POST', body: { token: tokenOf(result.setup_link), password: 'senha-do-bruno-1' }, auth: false })
    const tokens = await apiFetch<TokenResponse>('/auth/login', { method: 'POST', body: { email: 'bruno@bellavista.dev', password: 'senha-do-bruno-1' }, auth: false })
    writeStoredSession(toStoredSession(tokens))
    const me = await apiFetch<MeResponse>('/me')
    expect(me).toMatchObject({ role: 'employee', email: 'bruno@bellavista.dev' })
    expect(me.units.map((u) => u.id)).toEqual([IDS.centro])
    expect(await apiFailure(get(CENTRO))).toMatchObject(FORBIDDEN)
  })

  it('409: registro já tem login', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(path(ANA), { email: 'outra@bellavista.dev', delivery: 'email' }))).toMatchObject(taken(`funcionário já tem login vinculado: '${ANA}'`))
  })

  it('409: registro desligado não recebe login', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(path(KARINA), { email: 'karina@bellavista.dev', delivery: 'email' }))).toMatchObject(
      taken(`funcionário desligado não pode receber login: '${KARINA}'`),
    )
  })

  it('409: e-mail já usado como login (único globalmente) — nada é vinculado', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(path(BRUNO), { email: ' GERENTE@bellavista.dev', delivery: 'link' }))).toMatchObject(
      taken("e-mail já usado como login: 'gerente@bellavista.dev'"),
    )
    expect((await find(BRUNO))?.user_id).toBeNull()
    expect(await outbox()).toEqual([])
  })

  it('422 e-mail inválido (staff_error); 422 de schema para canal ausente ou desconhecido', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(path(BRUNO), { email: 'ruim', delivery: 'email' }))).toMatchObject(invalid("e-mail de login inválido: 'ruim'"))
    expect(await apiFailure(post(path(BRUNO), { email: 'bruno@bellavista.dev' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(path(BRUNO), { email: 'bruno@bellavista.dev', delivery: 'sms' }))).toMatchObject(SCHEMA)
    expect((await find(BRUNO))?.user_id).toBeNull()
  })

  it('404 funcionário inexistente; 403 fora da unidade; 403 para funcionário e admin', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(path('nao-existe'), { email: 'x@bellavista.dev', delivery: 'email' }))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
    expect(await apiFailure(post(`${SHOPPING}/${LARISSA}/login`, { email: 'x@bellavista.dev', delivery: 'email' }))).toMatchObject(FORBIDDEN)
    for (const account of ['employee', 'admin'] as const) {
      await loginAs(account)
      expect(await apiFailure(post(path(BRUNO), { email: 'x@bellavista.dev', delivery: 'email' }))).toMatchObject(FORBIDDEN)
    }
  })

  it.each(['owner', 'hr'] as const)('%s também cria login', async (account) => {
    await loginAs(account)
    await expect(post<EmployeeLoginResponse>(path(BRUNO), { email: 'bruno@bellavista.dev', delivery: 'email' })).resolves.toMatchObject({ setup_link: null })
  })
})

/**
 * Paridade fina com o backend real (lido em `restaurant-hub/.../staff/adapters/inbound/http/router.py`
 * e nos use cases): toda rota avalia autenticar → schema → identificadores → autorizar →
 * value objects → carregar (404) → regra de domínio.
 */
describe('paridade com o backend — ordem de avaliação', () => {
  const idError = (entity: string) => invalid(`identificador de ${entity} não pode ser vazio`)

  it('schema vem ANTES da autorização (quem receberia 403 recebe 422 pelo corpo torto)', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(SHOPPING, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(patch(`${SHOPPING}/${LARISSA}`, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(`${SHOPPING}/${LARISSA}/copies`, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(`${SHOPPING}/${LARISSA}/login`, { email: 'a@b.dev' }))).toMatchObject(SCHEMA)
    await loginAs('employee')
    expect(await apiFailure(post('/job-functions', {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(patch(`/job-functions/${FN(1)}`, {}))).toMatchObject(SCHEMA)
  })

  it('identificador vazio/só espaços no path, na query ou no corpo → 422 staff_error ANTES da autorização', async () => {
    await loginAs('employee')
    expect(await apiFailure(get('/units/%20/employees'))).toMatchObject(idError('unidade'))
    expect(await apiFailure(patch('/job-functions/%20', { name: 'X' }))).toMatchObject(idError('função de trabalho'))
    expect(await apiFailure(del('/job-functions/%20%20'))).toMatchObject(idError('função de trabalho'))
    expect(await apiFailure(post(`${CENTRO}/%20/termination`))).toMatchObject(idError('funcionário'))
    expect(await apiFailure(post(CENTRO, newEmployee({ job_function_ids: [' '] })))).toMatchObject(idError('função de trabalho'))
    expect(await apiFailure(put(`${CENTRO}/${ANA}/job-functions`, { job_function_ids: [FN(1), '\u0000'] }))).toMatchObject(idError('função de trabalho'))
    expect(await apiFailure(post(`${CENTRO}/${ANA}/copies`, { target_unit_id: ' ' }))).toMatchObject(idError('unidade'))
  })

  it('criação: carga e preferência inválidas (value objects) vêm antes do 404 de função', async () => {
    await loginAs('manager')
    const ghost = { job_function_ids: ['nao-existe'] }
    expect(await apiFailure(post(CENTRO, newEmployee({ ...ghost, workload_profile: { type: 'fixed', weekly_hours: 'abc' } })))).toMatchObject(invalid(/carga semanal contratada inválida/))
    expect(await apiFailure(post(CENTRO, newEmployee({ ...ghost, shift_preference: [] })))).toMatchObject(invalid('preferência de turno exige ao menos um período'))
    expect(await apiFailure(post(CENTRO, newEmployee({ ...ghost, name: '' })))).toMatchObject(missing("função de trabalho não encontrada: 'nao-existe'"))
  })

  it('criação: nome vazio é checado antes de "sem função"; a função ausente reportada é a de MENOR id', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(CENTRO, newEmployee({ name: ' ', job_function_ids: [] })))).toMatchObject(invalid('nome de funcionário não pode ser vazio'))
    expect(await apiFailure(post(CENTRO, newEmployee({ job_function_ids: [FN(1), 'zzz', 'aaa'] })))).toMatchObject(missing("função de trabalho não encontrada: 'aaa'"))
    expect(await apiFailure(put(`${CENTRO}/${ANA}/job-functions`, { job_function_ids: ['zzz', 'aaa'] }))).toMatchObject(missing("função de trabalho não encontrada: 'aaa'"))
  })

  it('jornada fixa também proíbe campo extra; preferência exige lista de STRINGS (422 de schema)', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(CENTRO, newEmployee({ workload_profile: { type: 'fixed', weekly_hours: '40', bonus: 1 } })))).toMatchObject(SCHEMA)
    expect(await apiFailure(put(`${CENTRO}/${ANA}/workload-profile`, { workload_profile: { type: 'fixed', weekly_hours: '40', extra: null } }))).toMatchObject(SCHEMA)
    expect(await apiFailure(put(`${CENTRO}/${ANA}/shift-preference`, { shift_preference: [1] }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(CENTRO, newEmployee({ shift_preference: ['night', null] })))).toMatchObject(SCHEMA)
  })

  it('edições de jornada/preferência: value object inválido vem antes do 404 de funcionário', async () => {
    await loginAs('manager')
    expect(await apiFailure(put(`${CENTRO}/nao-existe/workload-profile`, { workload_profile: { type: 'fixed', weekly_hours: '0' } }))).toMatchObject(invalid(/carga semanal/))
    expect(await apiFailure(put(`${CENTRO}/nao-existe/shift-preference`, { shift_preference: [] }))).toMatchObject(invalid(/ao menos um período/))
  })

  it('renomear função: 404 vem antes do nome inválido; renomear funcionário idem', async () => {
    await loginAs('manager')
    expect(await apiFailure(patch('/job-functions/nao-existe', { name: '' }))).toMatchObject(missing("função de trabalho não encontrada: 'nao-existe'"))
    expect(await apiFailure(patch(`${CENTRO}/nao-existe`, { name: '' }))).toMatchObject(missing("funcionário não encontrado: 'nao-existe'"))
  })

  it('indisponibilidade: texto que não é data/hora (ou data impossível) → 422 de SCHEMA, não de domínio', async () => {
    await loginAs('manager')
    const path = `${CENTRO}/${BRUNO}/unavailabilities`
    for (const [start, end] of [
      ['ontem', 'amanhã'],
      ['2026-02-30T08:00:00', '2026-03-01T08:00:00'],
      ['2026-12-01T25:00:00', '2026-12-02T08:00:00'],
      ['', ''],
    ] as const) {
      expect(await apiFailure(post(path, { start, end })), start).toMatchObject(SCHEMA)
      expect(await apiFailure(del(path, { start, end })), start).toMatchObject(SCHEMA)
    }
  })

  it('indisponibilidade: a mensagem de "ingênuo" é a do backend; value object vem antes do 404', async () => {
    await loginAs('manager')
    const naive = invalid('período de indisponibilidade inválido: instantes devem ser ingênuos (wall-clock do fuso da unidade, sem tzinfo)')
    expect(await apiFailure(post(`${CENTRO}/${BRUNO}/unavailabilities`, { start: '2026-12-01T08:00:00Z', end: '2026-12-01T12:00:00Z' }))).toMatchObject(naive)
    expect(await apiFailure(post(`${CENTRO}/nao-existe/unavailabilities`, { start: '2026-12-01T12:00:00', end: '2026-12-01T08:00:00' }))).toMatchObject(
      invalid('período de indisponibilidade inválido: início deve anteceder o fim'),
    )
    expect(await apiFailure(del(`${CENTRO}/nao-existe/unavailabilities`, { start: '2026-12-01T08:00:00+00:00', end: '2026-12-01T12:00:00+00:00' }))).toMatchObject(naive)
    expect(await apiFailure(del(`${CENTRO}/${BRUNO}/unavailabilities`, { start: '2026-12-01T12:00:00', end: '2026-12-01T08:00:00' }))).toMatchObject(
      invalid('período de indisponibilidade inválido: início deve anteceder o fim'),
    )
  })

  it('remoção de indisponibilidade compara INSTANTES: o mesmo horário sem segundos casa com o gravado', async () => {
    await loginAs('manager')
    const path = `${CENTRO}/${BRUNO}/unavailabilities`
    await post(path, { start: '2026-12-10T08:00:00', end: '2026-12-10T12:00:00' })
    const updated = await del<Employee>(path, { start: '2026-12-10T08:00', end: '2026-12-10T12:00' })
    expect(updated.unavailabilities).toEqual([])
  })

  it('cópia: as DUAS unidades são autorizadas antes de procurar o funcionário', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(`${CENTRO}/nao-existe/copies`, { target_unit_id: IDS.shopping }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(post(`${CENTRO}/nao-existe/copies`, { target_unit_id: 'unidade-fantasma' }))).toMatchObject(FORBIDDEN)
  })

  it('login: o corpo sem e-mail é 422 de schema (não "e-mail inválido: undefined")', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(`${CENTRO}/${BRUNO}/login`, { delivery: 'email' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(post(`${CENTRO}/${BRUNO}/login`, { email: 7, delivery: 'email' }))).toMatchObject(SCHEMA)
  })

  it('login: as guardas do registro (já tem login, desligado) vêm antes da validação do e-mail', async () => {
    await loginAs('manager')
    expect(await apiFailure(post(`${CENTRO}/${ANA}/login`, { email: 'ruim', delivery: 'email' }))).toMatchObject(taken(`funcionário já tem login vinculado: '${ANA}'`))
    expect(await apiFailure(post(`${CENTRO}/${KARINA}/login`, { email: 'ruim', delivery: 'email' }))).toMatchObject(taken(/desligado não pode receber login/))
    // "Já tem login" é checado antes de "desligado".
    await post(`${CENTRO}/${ANA}/termination`)
    expect(await apiFailure(post(`${CENTRO}/${ANA}/login`, { email: 'nova@bellavista.dev', delivery: 'email' }))).toMatchObject(taken(/já tem login vinculado/))
  })

  it('include_inactive aceita os booleanos do FastAPI (1/0, yes/no, on/off) e recusa o resto com 422 de schema', async () => {
    await loginAs('manager')
    for (const truthy of ['1', 'true', 'True', 'yes', 'on']) {
      expect((await get<Employee[]>(CENTRO, { include_inactive: truthy })).length, truthy).toBe(11)
    }
    for (const falsy of ['0', 'false', 'no', 'off']) {
      expect((await get<Employee[]>(CENTRO, { include_inactive: falsy })).length, falsy).toBe(10)
    }
    expect(await apiFailure(get(CENTRO, { include_inactive: 'talvez' }))).toMatchObject(SCHEMA)
    expect(await apiFailure(get(CENTRO, { include_inactive: '' }))).toMatchObject(SCHEMA)
  })
})

describe('vínculo de login com conta existente (Stage 3.10)', () => {
  const link = (unit: string, id: string) => `${unit}/${id}/login-link`

  it('POST vincula uma conta EXISTENTE que alcança a unidade, sem criar membro', async () => {
    await loginAs('owner')
    // O dono alcança todas as unidades sem ser membro de nenhuma.
    expect(await post<Employee>(link(SHOPPING, LARISSA), { email: TEST_ACCOUNTS.owner })).toMatchObject({ id: LARISSA, user_id: IDS.users.owner })
    // O RH é membro do Centro: vincula ao Bruno.
    expect(await post<Employee>(link(CENTRO, BRUNO), { email: TEST_ACCOUNTS.hr })).toMatchObject({ id: BRUNO, user_id: IDS.users.hr })
    expect(getDb().users.find((u) => u.id === IDS.users.hr)?.unit_ids).toEqual([IDS.centro, IDS.shopping])
  })

  it('POST: o mesmo 404 para conta desconhecida, admin da plataforma e conta sem acesso à unidade', async () => {
    await loginAs('owner')
    const notLinkable = { status: 404, type: 'staff_error', detail: expect.stringMatching(/^nenhuma conta deste restaurante com o e-mail nesta unidade/) as string }
    expect(await apiFailure(post(link(CENTRO, BRUNO), { email: 'ninguem@x.dev' }))).toMatchObject(notLinkable)
    expect(await apiFailure(post(link(CENTRO, BRUNO), { email: 'admin@restauranthub.dev' }))).toMatchObject(notLinkable)
    // O gerente é membro só do Centro: no Shopping a conta dele não é elegível (o vínculo não cria membro).
    expect(await apiFailure(post(link(SHOPPING, LARISSA), { email: TEST_ACCOUNTS.manager }))).toMatchObject(notLinkable)
    expect(await apiFailure(post(link(CENTRO, BRUNO), { email: 'ruim' }))).toMatchObject({ status: 422, type: 'staff_error' })
  })

  it('POST: 409 registro com login, registro desligado e conta já em outro registro da unidade', async () => {
    await loginAs('owner')
    expect(await apiFailure(post(link(CENTRO, ANA), { email: TEST_ACCOUNTS.hr }))).toMatchObject(taken(/já tem login vinculado/))
    expect(await apiFailure(post(link(CENTRO, KARINA), { email: TEST_ACCOUNTS.hr }))).toMatchObject(taken(/desligado não pode receber login/))
    expect(await apiFailure(post(link(CENTRO, BRUNO), { email: TEST_ACCOUNTS.employee }))).toMatchObject(
      taken(/já está vinculada a outro registro da unidade/),
    )
  })

  it('PUT troca a conta vinculada; a própria conta volta sem erro; sem login → 409', async () => {
    await loginAs('manager')
    expect(await put<Employee>(link(CENTRO, ANA), { email: TEST_ACCOUNTS.hr })).toMatchObject({ id: ANA, user_id: IDS.users.hr })
    await expect(put(link(CENTRO, ANA), { email: TEST_ACCOUNTS.hr })).resolves.toMatchObject({ user_id: IDS.users.hr })
    expect(await apiFailure(put(link(CENTRO, BRUNO), { email: TEST_ACCOUNTS.hr }))).toMatchObject(taken(/não tem login vinculado/))
  })

  it('DELETE desvincula; sem vínculo → 409', async () => {
    await loginAs('manager')
    expect(await del<Employee>(link(CENTRO, ANA))).toMatchObject({ id: ANA, user_id: null })
    expect(await apiFailure(del(link(CENTRO, ANA)))).toMatchObject(taken(/não tem login vinculado/))
    // Sem login, o que ainda impede de apagar é a escala.
    expect(await apiFailure(del(`${CENTRO}/${ANA}`))).toMatchObject(taken(/citado na escala ou no ponto/))
  })

  it('as três exigem manage_staff e manage_users na unidade do registro', async () => {
    await loginAs('employee')
    expect(await apiFailure(post(link(CENTRO, BRUNO), { email: TEST_ACCOUNTS.hr }))).toMatchObject(FORBIDDEN)
    await loginAs('manager')
    expect(await apiFailure(del(link(SHOPPING, LARISSA)))).toMatchObject(FORBIDDEN)
  })
})

describe('habilitação de função por unidade (Stage 3.11)', () => {
  it('GET /job-functions traz a habilitação por unidade', async () => {
    await loginAs('owner')
    const list = await get<JobFunctionResponse[]>('/job-functions')
    expect(list.find((f) => f.name === 'Pizzaiolo')).toMatchObject({ all_units: false, unit_ids: [IDS.centro] })
    expect(list.find((f) => f.name === 'Caixa')).toMatchObject({ all_units: true, unit_ids: [] })
  })

  it('GET /units/{id}/job-functions: só as funções habilitadas na unidade', async () => {
    await loginAs('hr')
    expect((await get<JobFunctionResponse[]>(`/units/${IDS.centro}/job-functions`)).map((f) => f.name)).toContain('Pizzaiolo')
    expect((await get<JobFunctionResponse[]>(`/units/${IDS.shopping}/job-functions`)).map((f) => f.name)).not.toContain('Pizzaiolo')
    await loginAs('manager')
    expect(await apiFailure(get(`/units/${IDS.shopping}/job-functions`))).toMatchObject(FORBIDDEN)
  })

  it('POST /job-functions com unit_ids cria a função já restrita às unidades', async () => {
    await loginAs('manager')
    const created = await post<JobFunctionResponse>('/job-functions', { name: 'Sushiman', unit_ids: [IDS.centro] })
    await loginAs('owner')
    const list = await get<JobFunctionResponse[]>('/job-functions')
    expect(list.find((f) => f.id === created.id)).toMatchObject({ all_units: false, unit_ids: [IDS.centro] })
    await loginAs('manager')
    expect(await apiFailure(post('/job-functions', { name: 'Outro', unit_ids: [IDS.shopping] }))).toMatchObject(FORBIDDEN)
  })

  it('PUT /job-functions/{id}/units: dono restringe e libera; unidade com funcionário usando a função não pode ser removida', async () => {
    await loginAs('owner')
    const path = `/job-functions/${FN(3)}/units`
    // Bartender está em uso no Centro (Diego) e no Shopping (Otávio).
    expect(await apiFailure(put(path, { unit_ids: [IDS.centro] }))).toMatchObject({ status: 409, type: 'staff_error' })
    const created = await post<JobFunctionResponse>('/job-functions', { name: 'Sushiman' })
    expect(created).toMatchObject({ all_units: true })
    const unitsPath = `/job-functions/${created.id}/units`
    expect(await put<JobFunctionResponse>(unitsPath, { unit_ids: [IDS.shopping] })).toMatchObject({ all_units: false, unit_ids: [IDS.shopping] })
    expect(await put<JobFunctionResponse>(unitsPath, { unit_ids: null })).toMatchObject({ all_units: true, unit_ids: [] })
    expect(await apiFailure(put(unitsPath, { unit_ids: [] }))).toMatchObject({ status: 422, type: 'staff_error' })
    expect(await apiFailure(put(unitsPath, {}))).toMatchObject(SCHEMA)
    expect(await apiFailure(put('/job-functions/nao-existe/units', { unit_ids: null }))).toMatchObject({ status: 404 })
  })

  it('PUT /job-functions/{id}/units: "todas as unidades" é decisão do dono; gerente só mexe nas suas', async () => {
    await loginAs('manager')
    expect(await apiFailure(put(`/job-functions/${FN(6)}/units`, { unit_ids: null }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(put(`/job-functions/${FN(4)}/units`, { unit_ids: [IDS.centro] }))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(put(`/job-functions/${FN(6)}/units`, { unit_ids: [IDS.centro, IDS.shopping] }))).toMatchObject(FORBIDDEN)
    await expect(put<JobFunctionResponse>(`/job-functions/${FN(6)}/units`, { unit_ids: [IDS.centro] })).resolves.toMatchObject({ unit_ids: [IDS.centro] })
  })
})

describe('isolamento de tenant', () => {
  it('o catálogo e as unidades de outro restaurante são invisíveis', async () => {
    const db = getDb()
    db.restaurants.push({ id: 'tenant-alheio', name: 'Concorrente' })
    db.units.push({ id: 'unidade-alheia', restaurant_id: 'tenant-alheio', name: 'Alheia', timezone: 'America/Sao_Paulo' })
    db.jobFunctions.push({ id: 'funcao-alheia', tenant_id: 'tenant-alheio', name: 'Segredo', all_units: true, unit_ids: [] })
    await loginAs('owner')
    expect((await get<JobFunctionResponse[]>('/job-functions')).map((f) => f.name)).not.toContain('Segredo')
    expect(await apiFailure(get('/units/unidade-alheia/employees'))).toMatchObject(FORBIDDEN)
    expect(await apiFailure(patch('/job-functions/funcao-alheia', { name: 'X' }))).toMatchObject(missing("função de trabalho não encontrada: 'funcao-alheia'"))
    expect(await apiFailure(del('/job-functions/funcao-alheia'))).toMatchObject({ status: 404 })
    expect(await apiFailure(post(CENTRO, newEmployee({ job_function_ids: ['funcao-alheia'] })))).toMatchObject(missing("função de trabalho não encontrada: 'funcao-alheia'"))
  })
})
