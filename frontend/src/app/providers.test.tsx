import { useQuery } from '@tanstack/react-query'
import { act, render, screen, waitFor } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { PLANNED } from '@/shared/api/planned'
import { fetchTransport, setTransport } from '@/shared/api/transport'
import { useAppearance } from '@/shared/theme/appearance'
import { toast } from '@/shared/ui/misc'
import { useSession } from '@/entities/session'
import { installMock } from '@/test/render'
import App from '../App'
import { AppProviders, createQueryClient } from './providers'
import { SETTINGS_SECTIONS } from './settings-sections'

afterEach(() => {
  setTransport(fetchTransport)
  document.documentElement.classList.remove('dark')
})

describe('createQueryClient — política de retry', () => {
  const retry = createQueryClient().getDefaultOptions().queries?.retry as (count: number, error: unknown) => boolean

  it('é uma função de (tentativas, erro)', () => {
    expect(typeof retry).toBe('function')
  })

  it.each([
    ['rede (status 0)', new ApiError({ status: 0, type: 'network' })],
    ['500 em texto', new ApiError({ status: 500, type: 'unknown' })],
    ['500 tratado', new ApiError({ status: 500, type: 'internal_error' })],
    ['503', new ApiError({ status: 503, type: 'unknown' })],
    ['erro que não é da API', new Error('falha inesperada')],
  ])('falha transitória (%s): repete UMA vez', (_, error) => {
    expect(retry(0, error)).toBe(true)
    expect(retry(1, error)).toBe(false)
    expect(retry(2, error)).toBe(false)
  })

  it.each([
    ['401', new ApiError({ status: 401, type: 'unauthorized' })],
    ['403', new ApiError({ status: 403, type: 'forbidden' })],
    ['404', new ApiError({ status: 404, type: 'staff_error', detail: 'x' })],
    ['409', new ApiError({ status: 409, type: 'staff_error', detail: 'x' })],
    ['422', new ApiError({ status: 422, type: 'validation_error' })],
    ['rota prevista (501 not_available)', new ApiError({ status: 501, type: 'not_available', planned: PLANNED.scheduleChanges })],
  ])('erro de autorização, de contrato ou de rota prevista (%s): NÃO repete', (_, error) => {
    expect(retry(0, error)).toBe(false)
  })

  it('consultas: 30 s de frescor, sem refetch ao focar a janela; mutações nunca repetem', () => {
    const options = createQueryClient().getDefaultOptions()
    expect(options.queries).toMatchObject({ staleTime: 30_000, refetchOnWindowFocus: false })
    expect(options.mutations?.retry).toBe(false)
  })

  it('cada chamada cria um cliente novo (sem cache compartilhado entre árvores)', () => {
    expect(createQueryClient()).not.toBe(createQueryClient())
  })

  it('na prática: rota prevista em erro não é chamada de novo; 500 é chamado duas vezes', async () => {
    const notAvailable = vi.fn().mockRejectedValue(new ApiError({ status: 501, type: 'not_available', planned: PLANNED.scheduleChanges }))
    const server = vi.fn().mockRejectedValue(new ApiError({ status: 500, type: 'unknown' }))
    function Probe() {
      const a = useQuery({ queryKey: ['a'], queryFn: notAvailable, retryDelay: 1 })
      const b = useQuery({ queryKey: ['b'], queryFn: server, retryDelay: 1 })
      return <p>{a.isError && b.isError ? 'falharam' : 'carregando'}</p>
    }
    installMock()
    render(
      <AppProviders>
        <Probe />
      </AppProviders>,
    )
    expect(await screen.findByText('falharam')).toBeInTheDocument()
    expect(notAvailable).toHaveBeenCalledTimes(1)
    expect(server).toHaveBeenCalledTimes(2)
  })
})

describe('AppProviders', () => {
  it('fornece sessão, aparência e o toaster no tema em vigor', async () => {
    installMock()
    function Probe() {
      const { status } = useSession()
      const { resolvedTheme, update } = useAppearance()
      return (
        <button type="button" onClick={() => update({ theme: 'dark' })}>
          {status}/{resolvedTheme}
        </button>
      )
    }
    render(
      <AppProviders>
        <Probe />
      </AppProviders>,
    )
    expect(screen.getByRole('button', { name: 'anonymous/light' })).toBeInTheDocument()
    act(() => {
      toast.success('Escala publicada')
    })
    expect(await screen.findByText('Escala publicada')).toBeInTheDocument()
    act(() => screen.getByRole('button', { name: 'anonymous/light' }).click())
    expect(screen.getByRole('button', { name: 'anonymous/dark' })).toBeInTheDocument()
    await waitFor(() => expect(document.querySelector('[data-sonner-toaster]')).toHaveAttribute('data-sonner-theme', 'dark'))
  })
})

describe('App', () => {
  it('sobe inteiro: anônimo na raiz cai na tela de login', async () => {
    installMock()
    window.history.replaceState(null, '', '/')
    render(<App />)
    expect(await screen.findByRole('heading', { level: 1, name: 'Entrar' }, { timeout: 8000 })).toBeInTheDocument()
    expect(window.location.pathname).toBe('/login')
    window.history.replaceState(null, '', '/')
  })
})

describe('SETTINGS_SECTIONS', () => {
  it('paths únicos, em dois grupos, com as seções pessoais sem permissão', () => {
    expect(new Set(SETTINGS_SECTIONS.map((s) => s.path)).size).toBe(SETTINGS_SECTIONS.length)
    expect([...new Set(SETTINGS_SECTIONS.map((s) => s.group))]).toEqual(['Restaurante', 'Pessoal'])
    for (const section of SETTINGS_SECTIONS) {
      expect(section.path, section.label).toMatch(/^[a-z-]+$/)
      expect(section.label.length).toBeGreaterThan(2)
      expect(section.icon).toBeTruthy()
      expect(section.permission === undefined, section.path).toBe(section.group === 'Pessoal')
    }
  })

  it('cada seção do restaurante exige a permissão certa', () => {
    expect(Object.fromEntries(SETTINGS_SECTIONS.filter((s) => s.permission).map((s) => [s.path, s.permission]))).toEqual({
      unidades: 'manage_tenant',
      usuarios: 'manage_users',
      // quem vê a escala vê a seção; editar segue só do dono (a tela fica em somente leitura)
      escala: 'view_schedule',
      // só o dono lê e grava as tolerâncias; os outros as veem no relatório de ponto
      ponto: 'manage_tenant',
      eyemobile: 'manage_pos_connection',
      modulos: 'manage_tenant',
      assinatura: 'manage_tenant',
    })
  })

  it('nenhuma seção é de recurso previsto: sem selo "Prévia"', () => {
    expect(SETTINGS_SECTIONS.filter((s) => s.badge !== undefined).map((s) => s.path)).toEqual([])
  })
})
