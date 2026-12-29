/** De onde a pessoa veio para os Produtos, no estado do link: o "voltar" cai lá. */
export interface ProductsOrigin {
  /** O filtro da lista de produtos. */
  search?: string
  /** A tela que mandou resolver algo aqui. */
  returnTo?: { path: string; label: string }
}

export const NEW_PRODUCT_PARAM = { code: 'codigo', name: 'nome' } as const

/** Abre o cadastro de produto já com o código e o nome que o caixa usa. */
export const newProductPath = (code: string, name: string): string =>
  `/produtos?${new URLSearchParams({ [NEW_PRODUCT_PARAM.code]: code, [NEW_PRODUCT_PARAM.name]: name })}`
