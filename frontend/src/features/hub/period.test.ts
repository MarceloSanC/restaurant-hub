import { describe, expect, it } from 'vitest'
import { isPreset, presetRange, resolvePeriod } from './period'

/** Quinta-feira. */
const TODAY = '2026-11-19'

describe('presetRange', () => {
  it('esta semana começa no dia configurado pelo restaurante', () => {
    expect(presetRange('semana', TODAY, 'monday')).toEqual({ firstDay: '2026-11-16', lastDay: '2026-11-22' })
    expect(presetRange('semana', TODAY, 'sunday')).toEqual({ firstDay: '2026-11-15', lastDay: '2026-11-21' })
  })

  it('últimas 4 semanas = 3 anteriores + a atual inteira (28 dias)', () => {
    expect(presetRange('4-semanas', TODAY, 'monday')).toEqual({ firstDay: '2026-10-26', lastDay: '2026-11-22' })
  })
})

describe('resolvePeriod', () => {
  const resolve = (periodo: string | null, de: string | null = null, ate: string | null = null) =>
    resolvePeriod({ periodo, de, ate }, TODAY, 'monday')

  it('sem parâmetro ou com valor desconhecido cai em "esta semana"', () => {
    expect(resolve(null)).toEqual({ ok: true, preset: 'semana', firstDay: '2026-11-16', lastDay: '2026-11-22' })
    expect(resolve('trimestre')).toMatchObject({ ok: true, preset: 'semana' })
    expect(isPreset('4-semanas')).toBe(true)
    expect(isPreset(null)).toBe(false)
  })

  it('personalizado usa as datas da URL e, na falta delas, as últimas 4 semanas', () => {
    expect(resolve('personalizado', '2026-11-01', '2026-11-10')).toEqual({
      ok: true,
      preset: 'personalizado',
      firstDay: '2026-11-01',
      lastDay: '2026-11-10',
    })
    expect(resolve('personalizado')).toMatchObject({ ok: true, firstDay: '2026-10-26', lastDay: '2026-11-22' })
  })

  it('aceita exatamente 42 dias e recusa 43 dizendo quantos foram pedidos', () => {
    expect(resolve('personalizado', '2026-10-01', '2026-11-11')).toMatchObject({ ok: true })
    expect(resolve('personalizado', '2026-10-01', '2026-11-12')).toMatchObject({
      ok: false,
      error: 'O período pode ter no máximo 42 dias; o escolhido tem 43.',
    })
  })

  it('recusa datas invertidas, vazias ou inexistentes', () => {
    expect(resolve('personalizado', '2026-11-10', '2026-11-01')).toMatchObject({
      ok: false,
      error: 'A data inicial precisa ser anterior ou igual à final.',
    })
    expect(resolve('personalizado', '', '2026-11-01')).toMatchObject({ ok: false, firstDay: '', error: 'Informe as duas datas do período.' })
    expect(resolve('personalizado', '2026-02-31', '2026-03-05')).toMatchObject({ ok: false })
    expect(resolve('personalizado', 'ontem', 'hoje')).toMatchObject({ ok: false })
  })
})
