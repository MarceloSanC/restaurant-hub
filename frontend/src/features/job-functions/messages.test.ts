import { describe, expect, it } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { deleteErrorMessage, enablementErrorMessage, saveNameErrorMessage } from './messages'

const staff = (status: number, detail: string) => new ApiError({ status, type: 'staff_error', detail })
const forbidden = new ApiError({ status: 403, type: 'forbidden' })

describe('mensagens do catálogo de funções', () => {
  it('criar/renomear: nome repetido, função apagada e o resto', () => {
    expect(saveNameErrorMessage(staff(409, "nome de função de trabalho já usado no restaurante: 'Caixa'"))).toMatch(
      /já existe uma função com este nome/i,
    )
    expect(saveNameErrorMessage(staff(404, "função de trabalho não encontrada: 'f1'"))).toMatch(/não existe mais/i)
    expect(saveNameErrorMessage(forbidden)).toBe('Você não tem permissão para esta ação.')
    expect(saveNameErrorMessage(new Error('falhou'))).toBe('falhou')
  })

  it('apagar: em uso (desligados contam), já apagada e o resto', () => {
    const inUse = deleteErrorMessage(staff(409, "função de trabalho em uso por algum funcionário: 'f1'"))
    expect(inUse).toMatch(/os desligados também contam/i)
    expect(inUse).not.toContain('f1')
    const demanded = deleteErrorMessage(staff(409, "função de trabalho pedida em alguma escala: 'f1'"))
    expect(demanded).toMatch(/pedida em alguma escala.*tire a unidade/i)
    expect(demanded).not.toContain('f1')
    expect(deleteErrorMessage(staff(404, "função de trabalho não encontrada: 'f1'"))).toMatch(/já tinha sido apagada/i)
    expect(deleteErrorMessage(forbidden)).toBe('Você não tem permissão para esta ação.')
  })

  it('habilitação por unidade: em uso numa unidade removida, fora do alcance, apagada e o resto', () => {
    expect(enablementErrorMessage(staff(409, "função de trabalho em uso por algum funcionário: 'f1'"))).toMatch(
      /ainda tem esta função/i,
    )
    expect(enablementErrorMessage(forbidden)).toMatch(/só o dono define/i)
    expect(enablementErrorMessage(staff(404, "função de trabalho não encontrada: 'f1'"))).toMatch(/não existe mais/i)
    expect(enablementErrorMessage(staff(422, 'habilitação exige ao menos uma unidade'))).toBe(
      'Habilitação exige ao menos uma unidade',
    )
  })
})
