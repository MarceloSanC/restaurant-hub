import { useCallback, useEffect, useRef, useState } from 'react'

/** Lê o foco no primeiro render do conteúdo, antes que um campo com `autoFocus` o tome. */
function RememberOpener({ remember }: { remember: (element: Element | null) => void }) {
  const [opener] = useState(() => document.activeElement)
  useEffect(() => remember(opener), [opener, remember])
  return null
}

/** O item de menu some com o menu: quem responde por ele é o botão que abriu o menu. */
function reachable(opener: Element | null): HTMLElement | null {
  const menu = opener?.closest('[role="menu"]')
  const element = menu ? document.getElementById(menu.getAttribute('aria-labelledby') ?? '') : opener
  return element instanceof HTMLElement && element !== document.body ? element : null
}

/**
 * Devolve o foco a quem abriu o diálogo. O Radix só o devolve ao `Trigger` dele; no diálogo que a tela
 * abre por estado, o foco caía no `<body>` e o teclado recomeçava do alto da página.
 *
 * `opener` vai dentro do conteúdo; `onCloseAutoFocus`, na propriedade de mesmo nome. Se a tela já levou o
 * foco a outro lugar, ou se quem abriu saiu da tela, nada muda.
 */
export function useOpenerFocus(onCloseAutoFocus?: (event: Event) => void) {
  const element = useRef<HTMLElement | null>(null)
  const remember = useCallback((opener: Element | null) => {
    element.current = reachable(opener)
  }, [])
  return {
    opener: <RememberOpener remember={remember} />,
    onCloseAutoFocus: (event: Event) => {
      onCloseAutoFocus?.(event)
      const lost = document.activeElement === null || document.activeElement === document.body
      if (event.defaultPrevented || !lost || !element.current?.isConnected) return
      event.preventDefault()
      element.current.focus()
    },
  }
}
