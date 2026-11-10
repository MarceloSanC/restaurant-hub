/**
 * Contas de demonstração — registradas pelo `app/` quando o mock é instalado, para a
 * tela de login oferecer "entrar como…". Vazio no modo live. (Porta: a feature de auth
 * não pode importar `mocks/`.)
 */
export interface DemoAccount {
  email: string
  role: string
  label: string
}

let accounts: readonly DemoAccount[] = []
let password = ''

export function registerDemoAccounts(list: readonly DemoAccount[], demoPassword: string): void {
  accounts = list
  password = demoPassword
}

export function demoAccounts(): { accounts: readonly DemoAccount[]; password: string } {
  return { accounts, password }
}
