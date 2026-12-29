import { useSyncExternalStore } from 'react'
import { forgetVisit } from './visit'

/**
 * O código da mesa, do fragmento do endereço (`/mesa#{código}`, ADR 11.1.0001). Ele fica onde está, para
 * recarregar a página funcionar, e não é copiado para storage nem para o título. `null`: não há código, ou
 * o texto não tem a forma de um (e um cabeçalho não aceitaria qualquer caractere).
 */
export function readTableCode(): string | null {
  const code = window.location.hash.slice(1)
  return /^[\w-]{1,64}$/.test(code) ? code : null
}

function subscribe(notify: () => void) {
  // Ler outro QR code com esta aba aberta só troca o fragmento: a página não recarrega sozinha.
  const onChange = () => {
    forgetVisit()
    notify()
  }
  window.addEventListener('hashchange', onChange)
  return () => window.removeEventListener('hashchange', onChange)
}

export const useTableCode = () => useSyncExternalStore(subscribe, readTableCode)
