import { useLocation } from 'react-router-dom'

/** Destino de navegação nos testes: mostra o endereço em que a tela chegou. */
export function WhereAmI() {
  const { pathname, search } = useLocation()
  return <p data-testid="onde">{pathname + search}</p>
}
