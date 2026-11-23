import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { PageHeader, useDocumentTitle } from './page'

function Section() {
  useDocumentTitle('Aparência')
  return null
}

describe('PageHeader e o <title> da aba', () => {
  it('layout com seções: setsDocumentTitle={false} deixa o título da seção filha', () => {
    render(
      <>
        <PageHeader setsDocumentTitle={false} title="Configurações" />
        <Section />
      </>,
    )
    expect(document.title).toBe('Aparência · Restaurant Hub')
  })

  it('por padrão a página define o próprio título', () => {
    render(<PageHeader title="Equipe" />)
    expect(document.title).toBe('Equipe · Restaurant Hub')
  })
})
