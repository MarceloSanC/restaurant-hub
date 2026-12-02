import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { Field, FieldGroup, FieldSet, FormError, Label } from './field'
import { Input, Textarea } from './input'
import { Select } from './select'

describe('Field', () => {
  it('liga o label ao controle pelo id', async () => {
    render(
      <Field id="nome" label="Nome">
        {(aria) => <Input {...aria} />}
      </Field>,
    )
    const input = screen.getByLabelText('Nome')
    expect(input).toHaveAttribute('id', 'nome')
    await userEvent.setup().click(screen.getByText('Nome'))
    expect(input).toHaveFocus()
  })

  it('sem erro nem descrição não põe aria-invalid nem aria-describedby', () => {
    render(
      <Field id="nome" label="Nome">
        {(aria) => <Input {...aria} />}
      </Field>,
    )
    const input = screen.getByRole('textbox', { name: 'Nome' })
    expect(input).not.toHaveAttribute('aria-invalid')
    expect(input).not.toHaveAttribute('aria-describedby')
    expect(input).not.toHaveAttribute('aria-required')
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('descrição entra na descrição acessível do controle', () => {
    render(
      <Field id="horas" label="Horas por semana" description="Ex.: 44 ou 22,5.">
        {(aria) => <Input {...aria} />}
      </Field>,
    )
    const input = screen.getByRole('textbox', { name: 'Horas por semana' })
    expect(input).toHaveAttribute('aria-describedby', 'horas-description')
    expect(input).toHaveAccessibleDescription('Ex.: 44 ou 22,5.')
  })

  it('erro é anunciado (role=alert), marca aria-invalid e soma à descrição', () => {
    render(
      <Field id="horas" label="Horas por semana" description="Ex.: 44 ou 22,5." error="A carga semanal precisa ser maior que zero.">
        {(aria) => <Input {...aria} />}
      </Field>,
    )
    const input = screen.getByRole('textbox', { name: 'Horas por semana' })
    expect(input).toBeInvalid()
    expect(input).toHaveAttribute('aria-describedby', 'horas-description horas-error')
    expect(input).toHaveAccessibleDescription('Ex.: 44 ou 22,5. A carga semanal precisa ser maior que zero.')
    expect(screen.getByRole('alert')).toHaveTextContent('A carga semanal precisa ser maior que zero.')
  })

  it('required marca aria-required e o asterisco é decorativo (fora do nome acessível)', () => {
    render(
      <Field id="email" label="E-mail" required>
        {(aria) => <Input type="email" {...aria} />}
      </Field>,
    )
    const input = screen.getByRole('textbox', { name: 'E-mail' })
    expect(input).toBeRequired()
    expect(screen.getByText('*')).toHaveAttribute('aria-hidden', 'true')
  })

  it('funciona com Textarea e Select', () => {
    render(
      <FieldGroup>
        <Field id="obs" label="Observação" error="Texto longo demais.">
          {(aria) => <Textarea {...aria} />}
        </Field>
        <Field id="papel" label="Papel">
          {(aria) => (
            <Select {...aria} defaultValue="hr">
              <option value="manager">Gerente</option>
              <option value="hr">RH</option>
            </Select>
          )}
        </Field>
      </FieldGroup>,
    )
    expect(screen.getByRole('textbox', { name: 'Observação' })).toBeInvalid()
    expect(screen.getByRole('combobox', { name: 'Papel' })).toHaveValue('hr')
    expect(screen.getByRole('option', { name: 'RH' })).toBeInTheDocument()
  })
})

describe('Input', () => {
  it('é type="text" por default e respeita o type pedido', () => {
    render(
      <>
        <Input aria-label="Nome" />
        <Input aria-label="Senha" type="password" />
      </>,
    )
    expect(screen.getByLabelText('Nome')).toHaveAttribute('type', 'text')
    expect(screen.getByLabelText('Senha')).toHaveAttribute('type', 'password')
  })
})

describe('FieldSet', () => {
  it('é um grupo nomeado pela legenda', () => {
    render(
      <FieldSet legend="Funções" description="Escolha ao menos uma.">
        <label>
          <input type="checkbox" /> Caixa
        </label>
      </FieldSet>,
    )
    const group = screen.getByRole('group', { name: 'Funções' })
    expect(group).not.toHaveAttribute('aria-invalid')
    expect(group).toHaveTextContent('Escolha ao menos uma.')
    expect(screen.getByRole('checkbox', { name: 'Caixa' })).toBeInTheDocument()
  })

  it('erro marca o grupo como inválido e é anunciado', () => {
    render(
      <FieldSet legend="Funções" error="Escolha ao menos uma função.">
        <span>opções</span>
      </FieldSet>,
    )
    expect(screen.getByRole('group', { name: 'Funções' })).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByRole('alert')).toHaveTextContent('Escolha ao menos uma função.')
  })
})

describe('FormError', () => {
  it.each([null, undefined, ''])('não renderiza nada para %j', (message) => {
    const { container } = render(<FormError message={message} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('anuncia a mensagem do servidor', () => {
    render(<FormError message="Este e-mail já tem login." />)
    expect(screen.getByRole('alert')).toHaveTextContent('Este e-mail já tem login.')
  })
})

describe('Label', () => {
  it('rotula o controle apontado por htmlFor', () => {
    render(
      <>
        <Label htmlFor="x">Unidade</Label>
        <input id="x" />
      </>,
    )
    expect(screen.getByLabelText('Unidade')).toHaveAttribute('id', 'x')
  })
})
