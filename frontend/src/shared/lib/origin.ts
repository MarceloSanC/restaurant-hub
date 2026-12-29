/** Um link com o endereço de um computador só não abre no celular de ninguém. */
export function isLocalOrigin(origin: string = window.location.origin): boolean {
  const { hostname } = new URL(origin)
  return hostname === 'localhost' || hostname === '[::1]' || hostname.startsWith('127.')
}
