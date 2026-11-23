import { describe, expect, it } from 'vitest'
import { emailField, forgotSchema, loginSchema, setPasswordSchema } from './schemas'

const messages = (result: { success: boolean; error?: { issues: Array<{ message: string; path: PropertyKey[] }> } }) =>
  result.success ? [] : (result.error?.issues ?? []).map((issue) => issue.message)

describe('emailField (mesma regex do backend, A.7)', () => {
  it.each(['dono@bellavista.dev', 'a@b.c', 'nome.sobrenome+tag@sub.dominio.com.br', 'ÇÃO@domínio.dev'])('aceita %s', (value) => {
    expect(emailField.safeParse(value).success).toBe(true)
  })

  it('apara os espaços das pontas (o servidor também normaliza)', () => {
    expect(emailField.parse('  dono@bellavista.dev  ')).toBe('dono@bellavista.dev')
  })

  it('vazio ou só espaços pede o e-mail', () => {
    expect(messages(emailField.safeParse(''))).toContain('Informe o e-mail.')
    expect(messages(emailField.safeParse('   '))).toContain('Informe o e-mail.')
  })

  it.each(['sem-arroba', 'a@b', '@b.c', 'a@.c ', 'a b@c.d', 'a@b c.d', 'a@@b.c', 'a@b.'])('recusa %j com mensagem que mostra um exemplo', (value) => {
    expect(messages(emailField.safeParse(value))).toContain('Informe um e-mail válido, como nome@restaurante.com.')
  })

  it('tem teto de 254 caracteres', () => {
    const long = `${'a'.repeat(250)}@b.co`
    expect(long.length).toBe(255)
    expect(messages(emailField.safeParse(long))).toContain('E-mail longo demais.')
    expect(emailField.safeParse(long.slice(1)).success).toBe(true)
  })
})

describe('loginSchema', () => {
  it('aceita QUALQUER senha não vazia — a política vale só ao definir senha, não ao entrar', () => {
    for (const password of ['demo1234', 'a', '   ', '12345678', 'x'.repeat(500)]) {
      expect(loginSchema.safeParse({ email: 'dono@bellavista.dev', password }).success, password).toBe(true)
    }
  })

  it('senha vazia e e-mail inválido são barrados no cliente', () => {
    expect(messages(loginSchema.safeParse({ email: 'dono@bellavista.dev', password: '' }))).toEqual(['Informe a senha.'])
    expect(messages(loginSchema.safeParse({ email: 'ruim', password: 'x' }))).toEqual(['Informe um e-mail válido, como nome@restaurante.com.'])
  })

  it('não altera a senha (espaços fazem parte dela)', () => {
    expect(loginSchema.parse({ email: ' dono@bellavista.dev ', password: '  com espaços  ' })).toEqual({
      email: 'dono@bellavista.dev',
      password: '  com espaços  ',
    })
  })
})

describe('forgotSchema', () => {
  it('só o e-mail, com as mesmas regras', () => {
    expect(forgotSchema.parse({ email: ' rh@bellavista.dev ' })).toEqual({ email: 'rh@bellavista.dev' })
    expect(forgotSchema.safeParse({ email: 'ruim' }).success).toBe(false)
  })
})

describe('setPasswordSchema — confirmação', () => {
  const VALID = 'frase longa de lembrar 2026'

  it('senha e confirmação iguais passam', () => {
    expect(setPasswordSchema.safeParse({ password: VALID, confirm: VALID }).success).toBe(true)
  })

  it('confirmação diferente aponta o erro no campo de confirmação', () => {
    const result = setPasswordSchema.safeParse({ password: VALID, confirm: `${VALID} ` })
    expect(result.success).toBe(false)
    expect(result.error?.issues).toEqual([expect.objectContaining({ message: 'As senhas não conferem.', path: ['confirm'] })])
  })

  it('a senha tem teto de 128 caracteres', () => {
    const edge = `${'a'.repeat(127)}1`
    expect(setPasswordSchema.safeParse({ password: edge, confirm: edge }).success).toBe(true)
    const over = `${edge}x`
    expect(messages(setPasswordSchema.safeParse({ password: over, confirm: over }))).toContain('A senha pode ter no máximo 128 caracteres.')
  })
})
