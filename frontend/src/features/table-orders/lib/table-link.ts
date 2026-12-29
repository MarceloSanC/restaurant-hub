/**
 * Endereço que o QR code da mesa abre: `{origem da SPA}/mesa#{código}`. O código vai no fragmento
 * porque ele é a credencial da mesa e o fragmento não chega a servidor nem a log de acesso; a página
 * (`features/table-page`) o manda à API no cabeçalho `Table-Code` (ADR 11.1.0001). Vai para o papel: mudar isto
 * depois invalida o que já foi impresso.
 */
export function tableLink(code: string, origin: string = window.location.origin): string {
  return `${origin}/mesa#${code}`
}

/** O celular do cliente não abre o endereço de um computador só. */
export function isLocalOrigin(origin: string = window.location.origin): boolean {
  const { hostname } = new URL(origin)
  return hostname === 'localhost' || hostname === '[::1]' || hostname.startsWith('127.')
}
