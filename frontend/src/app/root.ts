import type { ComponentType } from 'react'

/**
 * A SPA tem duas raízes, e o endereço escolhe qual baixar: `/mesa` é a do cliente na mesa, e o resto é a da
 * equipe. A escolha vem antes do roteador, que importa a sessão e o menu (ADR 11.2.0001).
 */
export async function loadRoot(pathname: string): Promise<ComponentType> {
  const root = pathname.replace(/\/+$/, '') === '/mesa' ? await import('./TableApp') : await import('../App')
  return root.default
}
