import { describe, expect, it } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { copyErrorMessage, employeeErrorMessage, isLoginDeliveryFailure } from './messages'

const staff = (status: number, detail: string) => new ApiError({ status, type: 'staff_error', detail })

describe('employeeErrorMessage', () => {
  it.each([
    [409, "funcionário com login não pode ser removido; desligue-o: 'e1'", /desligue em vez de apagar/i],
    [
      409,
      "funcionário citado na escala ou no ponto não pode ser removido; desligue-o: 'e1'",
      /numa escala ou ligado ao relógio de ponto.*desligue em vez de apagar/i,
    ],
    [409, "funcionário já tem login vinculado: 'e1'", /já tem login vinculado/i],
    [409, "funcionário desligado não pode receber login: 'e1'", /recontrate antes de criar o acesso/i],
    [409, "e-mail já usado como login: 'a@b.co'", /já é o login de outra conta/i],
    [422, "e-mail de login inválido: 'x'", /e-mail inválido/i],
    [422, 'períodos de indisponibilidade não podem se sobrepor', /se sobrepõe a uma indisponibilidade/i],
    [422, 'período de indisponibilidade inválido: início deve anteceder o fim', /o fim precisa ser depois do início/i],
    [422, 'período de indisponibilidade inválido: instantes devem ser ingênuos (sem fuso)', /formato inválido/i],
    [422, 'período de indisponibilidade não encontrado no registro', /não está mais no cadastro/i],
    [422, "cópia exige unidade destino diferente da origem: 'u1'", /unidade diferente da atual/i],
    [422, 'funcionário exige ao menos uma função atribuída', /ao menos uma função/i],
    [422, 'preferência de turno exige ao menos um período', /ao menos um período/i],
    [422, "carga semanal contratada inválida: '0' (deve ser > 0 e finita)", /carga semanal inválida/i],
    [404, "função de trabalho não encontrada: 'f1'", /não existe mais no catálogo/i],
    [404, "funcionário não encontrado: 'e1'", /não existe mais nesta unidade/i],
  ])('traduz %i "%s"', (status, detail, expected) => {
    expect(employeeErrorMessage(staff(status, detail))).toMatch(expected)
  })

  it('regra desconhecida: mostra o detalhe do servidor sem o id cru', () => {
    expect(employeeErrorMessage(staff(409, "função de trabalho não habilitada na unidade: 'd0000000-0000'"))).toBe(
      'Função de trabalho não habilitada na unidade.',
    )
  })

  it('erro fora do domínio de staff mantém a mensagem padrão do cliente', () => {
    expect(employeeErrorMessage(new ApiError({ status: 403, type: 'forbidden' }))).toBe('Você não tem permissão para esta ação.')
    expect(employeeErrorMessage(new ApiError({ status: 0, type: 'network' }))).toMatch(/não foi possível conectar/i)
    expect(employeeErrorMessage(new Error('falhou'))).toBe('falhou')
    expect(employeeErrorMessage('x')).toBe('Erro inesperado.')
  })
})

describe('copyErrorMessage', () => {
  it('o 403 fala da unidade de destino', () => {
    expect(copyErrorMessage(new ApiError({ status: 403, type: 'forbidden' }))).toMatch(/unidade de destino/i)
  })

  it('os demais erros seguem o dicionário de staff', () => {
    expect(copyErrorMessage(staff(404, "funcionário não encontrado: 'e1'"))).toMatch(/não existe mais nesta unidade/i)
  })
})

describe('isLoginDeliveryFailure', () => {
  it('só o 500 internal_error conta como falha de envio', () => {
    expect(isLoginDeliveryFailure(new ApiError({ status: 500, type: 'internal_error' }))).toBe(true)
    expect(isLoginDeliveryFailure(new ApiError({ status: 500, type: 'unknown' }))).toBe(false)
    expect(isLoginDeliveryFailure(staff(409, 'x'))).toBe(false)
    expect(isLoginDeliveryFailure(new Error('x'))).toBe(false)
  })
})
