import type { CourierOutcomeRequest } from '@/shared/api/schema'
import { STORAGE_PREFIX } from '@/shared/lib/storage'

const KEY = `${STORAGE_PREFIX}courier-link`

/** O que o entregador marcou e o servidor ainda não confirmou, por entrega. */
export type Marks = Record<string, CourierOutcomeRequest>

export interface CourierLink {
  /** Vazio: a página foi aberta sem link. */
  token: string
  marks: Marks
}

const NO_LINK: CourierLink = { token: '', marks: {} }
/** Reserva para o navegador que bloqueia o armazenamento: aí só recarregar perde o link. */
let memory = NO_LINK

function read(): CourierLink {
  try {
    const saved = window.sessionStorage.getItem(KEY)
    return saved === null ? NO_LINK : (JSON.parse(saved) as CourierLink)
  } catch {
    return memory
  }
}

/** Na aba, e não no navegador: fechar a página esquece o link. Nenhum dado de cliente é guardado. */
export function saveLink(link: CourierLink): void {
  memory = link
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(link))
  } catch {
    /* fica em `memory` */
  }
}

export function forgetLink(): void {
  memory = NO_LINK
  try {
    window.sessionStorage.removeItem(KEY)
  } catch {
    /* idem */
  }
}

/**
 * O link desta aba: o do endereço, que sai de lá na hora, ou o guardado antes de recarregar. O que
 * faltava enviar continua no link novo, que costuma ser a troca do anterior para a mesma saída.
 */
export function takeLink(): CourierLink {
  const code = window.location.hash.slice(1)
  if (code === '') return read()
  window.history.replaceState(window.history.state, '', window.location.pathname)
  // Fora destes caracteres não é um código nosso, e o cabeçalho HTTP nem o levaria.
  const link = { token: /^[\w-]+$/.test(code) ? code : '', marks: read().marks }
  saveLink(link)
  return link
}
