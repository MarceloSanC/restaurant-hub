import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from '@/shared/api/errors'
import { Button } from './button'
import { ConfirmDialog } from './confirm-dialog'

function setup(onConfirm: () => Promise<unknown> | void, tone?: 'default' | 'destructive') {
  render(
    <ConfirmDialog
      trigger={<Button variant="outline">Desligar</Button>}
      title="Desligar Ana Souza?"
      description="Ela sai da listagem e das próximas escalas."
      confirmLabel="Desligar Ana"
      tone={tone}
      onConfirm={onConfirm}
    />,
  )
  return userEvent.setup()
}

describe('ConfirmDialog', () => {
  it('começa fechado e abre pelo gatilho, com título e descrição acessíveis', async () => {
    const user = setup(vi.fn())
    expect(screen.queryByRole('alertdialog')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    const dialog = screen.getByRole('alertdialog', { name: 'Desligar Ana Souza?' })
    expect(dialog).toHaveAccessibleDescription('Ela sai da listagem e das próximas escalas.')
    expect(screen.getByRole('button', { name: 'Desligar Ana' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeEnabled()
  })

  it('confirma, espera a promessa e fecha no sucesso', async () => {
    let finish: () => void = () => {}
    const onConfirm = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)))
    const user = setup(onConfirm)
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.click(screen.getByRole('button', { name: 'Desligar Ana' }))

    expect(onConfirm).toHaveBeenCalledTimes(1)
    const pending = screen.getByRole('button', { name: 'Aguarde…' })
    expect(pending).toBeDisabled()
    expect(pending).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()

    finish()
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
  })

  it('quando onConfirm rejeita, continua aberto e mostra o erro do servidor', async () => {
    const error = new ApiError({ status: 409, type: 'staff_error', detail: "funcionário com login não pode ser removido; desligue-o: 'e1'" })
    const onConfirm = vi.fn().mockRejectedValue(error)
    const user = setup(onConfirm, 'destructive')
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.click(screen.getByRole('button', { name: 'Desligar Ana' }))

    expect(await screen.findByRole('alert')).toHaveTextContent("Funcionário com login não pode ser removido; desligue-o: 'e1'")
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    const confirm = screen.getByRole('button', { name: 'Desligar Ana' })
    expect(confirm).toBeEnabled()
    expect(confirm).not.toHaveAttribute('aria-busy')
  })

  it('pode tentar de novo depois do erro: a mensagem some e fecha no sucesso', async () => {
    const onConfirm = vi.fn().mockRejectedValueOnce(new Error('Falhou')).mockResolvedValueOnce(undefined)
    const user = setup(onConfirm)
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.click(screen.getByRole('button', { name: 'Desligar Ana' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Falhou')
    await user.click(screen.getByRole('button', { name: 'Desligar Ana' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(onConfirm).toHaveBeenCalledTimes(2)
  })

  it('onConfirm síncrono que lança também vira erro no diálogo', async () => {
    const user = setup(() => {
      throw new Error('Regra violada')
    })
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.click(screen.getByRole('button', { name: 'Desligar Ana' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Regra violada')
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
  })

  it('onConfirm síncrono sem retorno fecha o diálogo', async () => {
    const onConfirm = vi.fn()
    const user = setup(onConfirm)
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.click(screen.getByRole('button', { name: 'Desligar Ana' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(onConfirm).toHaveBeenCalledTimes(1)
  })

  it('Cancelar fecha sem confirmar, e o erro anterior não reaparece ao reabrir', async () => {
    const onConfirm = vi.fn().mockRejectedValue(new Error('Falhou'))
    const user = setup(onConfirm)
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.click(screen.getByRole('button', { name: 'Desligar Ana' }))
    await screen.findByRole('alert')

    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(onConfirm).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    expect(screen.getByRole('alertdialog')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('Escape fecha sem confirmar', async () => {
    const onConfirm = vi.fn()
    const user = setup(onConfirm)
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(onConfirm).not.toHaveBeenCalled()
  })

  it('aceita rótulo de cancelar próprio', async () => {
    render(
      <ConfirmDialog
        trigger={<Button>Apagar</Button>}
        title="Apagar cadastro?"
        description="Não dá para desfazer."
        confirmLabel="Apagar cadastro"
        cancelLabel="Manter"
        onConfirm={vi.fn()}
      />,
    )
    await userEvent.setup().click(screen.getByRole('button', { name: 'Apagar' }))
    expect(screen.getByRole('button', { name: 'Manter' })).toBeInTheDocument()
  })

  it('onDismiss avisa quando a pessoa fecha sem confirmar, e não quando a ação deu certo', async () => {
    const onDismiss = vi.fn()
    const onConfirm = vi.fn().mockRejectedValueOnce(new Error('recusado')).mockResolvedValue(undefined)
    render(
      <ConfirmDialog trigger={<Button>Apagar</Button>} title="Apagar?" description="Some da lista." confirmLabel="Apagar item" onConfirm={onConfirm} onDismiss={onDismiss} />,
    )
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Apagar' }))
    await user.click(screen.getByRole('button', { name: 'Apagar item' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('recusado')
    expect(onDismiss).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(onDismiss).toHaveBeenCalledTimes(1)

    await user.click(screen.getByRole('button', { name: 'Apagar' }))
    await user.click(screen.getByRole('button', { name: 'Apagar item' }))
    await waitFor(() => expect(screen.queryByRole('alertdialog')).toBeNull())
    expect(onDismiss).toHaveBeenCalledTimes(1)
  })

  it('controlado pela tela: abre sem gatilho e avisa quando fecha', async () => {
    const onOpenChange = vi.fn()
    const dialog = (open: boolean) => (
      <ConfirmDialog open={open} onOpenChange={onOpenChange} title="Apagar?" description="Some da lista." confirmLabel="Apagar item" onConfirm={vi.fn()} />
    )
    const { rerender } = render(dialog(false))
    expect(screen.queryByRole('alertdialog')).toBeNull()
    rerender(dialog(true))
    await userEvent.setup().click(screen.getByRole('button', { name: 'Apagar item' }))
    await waitFor(() => expect(onOpenChange).toHaveBeenCalledWith(false))
    rerender(dialog(false))
    expect(screen.queryByRole('alertdialog')).toBeNull()
  })

  it('aberto pela tela, sem gatilho: cancelar devolve o foco ao botão que abriu', async () => {
    function Row() {
      const [open, setOpen] = useState(false)
      return (
        <>
          <Button onClick={() => setOpen(true)}>Desligar</Button>
          <ConfirmDialog
            open={open}
            onOpenChange={setOpen}
            title="Desligar Ana Souza?"
            description="Ela sai da listagem."
            confirmLabel="Desligar Ana"
            onConfirm={vi.fn()}
          />
        </>
      )
    }
    render(<Row />)
    const user = userEvent.setup()
    await user.click(screen.getByRole('button', { name: 'Desligar' }))
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Desligar' })).toHaveFocus())
  })
})
