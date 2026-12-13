import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import { Button } from './button'
import { buttonVariants } from './button-variants'

describe('Button', () => {
  it('é type="button" por default (não submete formulário sem querer)', async () => {
    const onSubmit = vi.fn((event: React.FormEvent) => event.preventDefault())
    const onClick = vi.fn()
    render(
      <form onSubmit={onSubmit}>
        <Button onClick={onClick}>Adicionar turno</Button>
        <Button type="submit">Salvar</Button>
      </form>,
    )
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Adicionar turno' }))
    expect(onClick).toHaveBeenCalledTimes(1)
    expect(onSubmit).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Salvar' }))
    expect(onSubmit).toHaveBeenCalledTimes(1)
  })

  it('pending desabilita, marca aria-busy e não dispara clique', async () => {
    const onClick = vi.fn()
    render(
      <Button pending onClick={onClick}>
        Publicar escala
      </Button>,
    )
    const button = screen.getByRole('button', { name: 'Publicar escala' })
    expect(button).toBeDisabled()
    expect(button).toHaveAttribute('aria-busy', 'true')
    expect(button.querySelector('svg')).toHaveAttribute('aria-hidden', 'true')
    await userEvent.setup().click(button)
    expect(onClick).not.toHaveBeenCalled()
  })

  it('sem pending não há aria-busy nem spinner', () => {
    render(<Button>Salvar</Button>)
    const button = screen.getByRole('button', { name: 'Salvar' })
    expect(button).toBeEnabled()
    expect(button).not.toHaveAttribute('aria-busy')
    expect(button.querySelector('svg')).toBeNull()
  })

  it('disabled desabilita mesmo sem pending', () => {
    render(<Button disabled>Salvar</Button>)
    expect(screen.getByRole('button', { name: 'Salvar' })).toBeDisabled()
  })

  it('asChild estiliza o filho (link) como botão, sem criar <button>', () => {
    render(
      <Button asChild variant="outline" className="extra">
        <a href="/login">Voltar para o login</a>
      </Button>,
    )
    const link = screen.getByRole('link', { name: 'Voltar para o login' })
    expect(link).toHaveAttribute('href', '/login')
    expect(link).toHaveClass('extra', 'border-input')
    expect(screen.queryByRole('button')).toBeNull()
  })

  it('aplica a variante e o tamanho pedidos, e a classe do chamador vence conflito', () => {
    render(
      <Button variant="destructive" size="sm" className="h-12">
        Desligar Ana
      </Button>,
    )
    const button = screen.getByRole('button', { name: 'Desligar Ana' })
    expect(button).toHaveClass('bg-negative', 'h-12')
    expect(button).not.toHaveClass('h-8')
  })
})

describe('buttonVariants', () => {
  it('tem default e todas as variantes documentadas no DESIGN.md', () => {
    expect(buttonVariants()).toContain('bg-accent')
    for (const variant of ['default', 'outline', 'ghost', 'subtle', 'destructive', 'link'] as const) {
      expect(buttonVariants({ variant })).toContain('focus-visible:ring-2')
    }
    expect(buttonVariants({ size: 'icon' })).toContain('size-9')
  })
})
