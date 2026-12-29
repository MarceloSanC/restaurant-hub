/**
 * Leitura de XML no navegador: respeita a codificação declarada (há emissor que usa ISO-8859-1) e
 * recusa `DOCTYPE`, como o backend. `null` = não é XML que se leia.
 */
export function parseXml(bytes: ArrayBuffer): Document | null {
  const prolog = new TextDecoder('latin1').decode(bytes.slice(0, 200))
  let text: string
  try {
    text = new TextDecoder(/encoding=["']([\w.:-]+)["']/.exec(prolog)?.[1] ?? 'utf-8').decode(bytes)
  } catch {
    return null
  }
  if (text.includes('<!DOCTYPE')) return null
  const document = new DOMParser().parseFromString(text, 'application/xml')
  return document.getElementsByTagName('parsererror').length > 0 ? null : document
}

/** O elemento no caminho (`ide/mod`), pelo nome local; o namespace da NF-e é um só. */
export function xmlChild(parent: Element | null, path: string): Element | null {
  return path
    .split('/')
    .reduce<Element | null>((from, name) => [...(from?.children ?? [])].find((child) => child.localName === name) ?? null, parent)
}

export const xmlText = (parent: Element | null, path: string): string => xmlChild(parent, path)?.textContent.trim() ?? ''
