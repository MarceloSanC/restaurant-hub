import { afterEach, describe, expect, it, vi } from 'vitest'

vi.mock('@/shared/config/env', () => ({ env: { apiBaseUrl: 'http://api.test', apiMode: 'live', mockScenario: undefined } }))

import { fetchTransport, getTransport, setTransport, type Transport } from './transport'

function stubFetch(response: Response | Error) {
  const fetchMock = vi.fn<typeof fetch>()
  if (response instanceof Error) fetchMock.mockRejectedValue(response)
  else fetchMock.mockImplementation(async () => response.clone())
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
  setTransport(fetchTransport)
})

describe('fetchTransport', () => {
  it('chama a origem configurada + url, com método, headers e corpo JSON', async () => {
    const fetchMock = stubFetch(new Response(JSON.stringify({ id: '1' }), { status: 201 }))
    const controller = new AbortController()
    const result = await fetchTransport({
      method: 'POST',
      url: '/api/v1/job-functions',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: { name: 'Caixa' },
      signal: controller.signal,
    })
    expect(fetchMock).toHaveBeenCalledWith('http://api.test/api/v1/job-functions', {
      method: 'POST',
      headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
      body: '{"name":"Caixa"}',
      signal: controller.signal,
    })
    expect(result).toEqual({ status: 201, body: { id: '1' } })
  })

  it('arquivo (`Blob`) vai como está, sem virar JSON', async () => {
    const fetchMock = stubFetch(new Response('{}', { status: 200 }))
    const file = new Blob(['dia;codigo'], { type: 'text/csv' })
    await fetchTransport({ method: 'POST', url: '/api/v1/x', headers: {}, body: file })
    expect(fetchMock.mock.calls[0]?.[1]?.body).toBe(file)
  })

  it('sem corpo não envia body; null vira "null"', async () => {
    const fetchMock = stubFetch(new Response('[]', { status: 200 }))
    await fetchTransport({ method: 'GET', url: '/api/v1/x', headers: {}, body: undefined })
    expect(fetchMock.mock.calls[0]?.[1]?.body).toBeUndefined()
    await fetchTransport({ method: 'PUT', url: '/api/v1/x', headers: {}, body: null })
    expect(fetchMock.mock.calls[1]?.[1]?.body).toBe('null')
  })

  it.each([204, 202])('%i devolve corpo null', async (status) => {
    stubFetch(new Response(null, { status }))
    await expect(fetchTransport({ method: 'POST', url: '/x', headers: {}, body: undefined })).resolves.toEqual({ status, body: null })
  })

  it('resposta vazia (200 sem conteúdo) vira null', async () => {
    stubFetch(new Response('', { status: 200 }))
    await expect(fetchTransport({ method: 'GET', url: '/x', headers: {}, body: undefined })).resolves.toEqual({ status: 200, body: null })
  })

  it('decodifica o envelope de erro JSON mantendo o status', async () => {
    stubFetch(new Response('{"detail":"acesso negado","type":"forbidden"}', { status: 403 }))
    await expect(fetchTransport({ method: 'GET', url: '/x', headers: {}, body: undefined })).resolves.toEqual({
      status: 403,
      body: { detail: 'acesso negado', type: 'forbidden' },
    })
  })

  it.each<[string, number | undefined]>([
    ['42', 42],
    ['Wed, 30 Dec 2026 10:00:00 GMT', undefined],
  ])('`Retry-After: %s` chega em segundos ou não chega', async (value, expected) => {
    stubFetch(new Response('{}', { status: 429, headers: { 'Retry-After': value } }))
    const response = await fetchTransport({ method: 'POST', url: '/x', headers: {}, body: undefined })
    expect(response.retryAfter).toBe(expected)
  })

  it('corpo que não é JSON (500 em texto) volta como texto', async () => {
    stubFetch(new Response('Internal Server Error', { status: 500 }))
    await expect(fetchTransport({ method: 'GET', url: '/x', headers: {}, body: undefined })).resolves.toEqual({
      status: 500,
      body: 'Internal Server Error',
    })
  })

  it('falha de rede do fetch é propagada (o cliente a converte em status 0)', async () => {
    const failure = new TypeError('Failed to fetch')
    stubFetch(failure)
    await expect(fetchTransport({ method: 'GET', url: '/x', headers: {}, body: undefined })).rejects.toBe(failure)
  })
})

describe('porta de transporte', () => {
  it('o default é o fetch real e setTransport troca a implementação', () => {
    expect(getTransport()).toBe(fetchTransport)
    const fake: Transport = async () => ({ status: 200, body: null })
    setTransport(fake)
    expect(getTransport()).toBe(fake)
  })
})
