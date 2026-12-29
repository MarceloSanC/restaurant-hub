import { expect, it } from 'vitest'
import { tableTitle } from './status'

it('mesa só com número ganha a palavra; a que já tem nome fica como está', () => {
  expect(tableTitle('5')).toBe('Mesa 5')
  expect(tableTitle('Varanda 1')).toBe('Varanda 1')
})
