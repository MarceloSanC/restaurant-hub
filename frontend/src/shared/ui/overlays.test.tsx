import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { Button } from './button'
import {
  Checkbox,
  Popover,
  PopoverContent,
  PopoverTrigger,
  RadioGroup,
  RadioItem,
  Separator,
  SettingRow,
  Switch,
  Tooltip,
  TooltipProvider,
} from './controls'
import { Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTrigger, SheetContent } from './dialog'
import { Menu, MenuContent, MenuGroup, MenuItem, MenuLabel, MenuSeparator, MenuTrigger } from './menu'
import { Tabs, TabsContent, TabsList, TabsTrigger } from './tabs'

describe('Dialog', () => {
  function Example({ description }: { description?: string }) {
    return (
      <Dialog>
        <DialogTrigger asChild>
          <Button>Nova função</Button>
        </DialogTrigger>
        <DialogContent size="sm">
          <DialogHeader title="Nova função de trabalho" description={description} />
          <p>Corpo do formulário</p>
          <DialogFooter>
            <DialogClose asChild>
              <Button variant="outline">Cancelar</Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    )
  }

  it('abre pelo gatilho e o título é o nome acessível do diálogo', async () => {
    render(<Example description="O nome aparece na escala." />)
    expect(screen.queryByRole('dialog')).toBeNull()
    await userEvent.setup().click(screen.getByRole('button', { name: 'Nova função' }))
    const dialog = screen.getByRole('dialog', { name: 'Nova função de trabalho' })
    expect(dialog).toHaveAccessibleDescription('O nome aparece na escala.')
    expect(within(dialog).getByRole('heading', { name: 'Nova função de trabalho' })).toBeInTheDocument()
    expect(dialog).toHaveClass('max-w-sm')
  })

  it('sem descrição, o título serve de descrição (Radix não reclama de diálogo sem descrição)', async () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    render(<Example />)
    await userEvent.setup().click(screen.getByRole('button', { name: 'Nova função' }))
    expect(screen.getByRole('dialog')).toHaveAccessibleDescription('Nova função de trabalho')
    expect(warn).not.toHaveBeenCalled()
    expect(error).not.toHaveBeenCalled()
    warn.mockRestore()
    error.mockRestore()
  })

  it('fecha pelo botão "Fechar", pelo DialogClose e por Escape', async () => {
    const user = userEvent.setup()
    render(<Example />)
    const open = () => user.click(screen.getByRole('button', { name: 'Nova função' }))

    await open()
    await user.click(screen.getByRole('button', { name: 'Fechar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    await open()
    await user.click(screen.getByRole('button', { name: 'Cancelar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())

    await open()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })

  it('SheetContent é o mesmo diálogo ancorado à direita', async () => {
    render(
      <Dialog defaultOpen>
        <SheetContent>
          <DialogHeader title="Filtros" />
        </SheetContent>
      </Dialog>,
    )
    const sheet = screen.getByRole('dialog', { name: 'Filtros' })
    expect(sheet).toHaveClass('right-0')
    await userEvent.setup().click(screen.getByRole('button', { name: 'Fechar' }))
    await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
  })
})

describe('foco ao fechar o diálogo que a tela abre por estado, sem DialogTrigger', () => {
  function Example({ content: Content, autoFocus }: { content: typeof DialogContent | typeof SheetContent; autoFocus?: boolean }) {
    const [open, setOpen] = useState(false)
    return (
      <>
        <button type="button" onClick={() => setOpen(true)}>
          Editar Ana
        </button>
        <Menu>
          <MenuTrigger asChild>
            <Button aria-label="Ações de Ana">⋯</Button>
          </MenuTrigger>
          <MenuContent>
            <MenuItem onSelect={() => setOpen(true)}>Renomear</MenuItem>
          </MenuContent>
        </Menu>
        <Dialog open={open} onOpenChange={setOpen}>
          <Content>
            <DialogHeader title="Editar" />
            <input aria-label="Nome" autoFocus={autoFocus} />
          </Content>
        </Dialog>
      </>
    )
  }

  it.each([
    ['DialogContent', DialogContent, false],
    ['DialogContent com campo em autoFocus', DialogContent, true],
    ['SheetContent', SheetContent, false],
  ])('%s: volta ao botão que abriu', async (_, content, autoFocus) => {
    const user = userEvent.setup()
    render(<Example content={content} autoFocus={autoFocus} />)
    await user.click(screen.getByRole('button', { name: 'Editar Ana' }))
    expect(screen.getByRole('dialog')).toContainElement(document.activeElement as HTMLElement)
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.getByRole('button', { name: 'Editar Ana' })).toHaveFocus())
  })

  it('aberto por um item de menu: volta ao botão do menu', async () => {
    const user = userEvent.setup()
    render(<Example content={DialogContent} />)
    await user.click(screen.getByRole('button', { name: 'Ações de Ana' }))
    await user.click(screen.getByRole('menuitem', { name: 'Renomear' }))
    await user.click(await screen.findByRole('button', { name: 'Fechar' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Ações de Ana' })).toHaveFocus())
  })
})

describe('Menu', () => {
  function Example({ onRename, onDelete }: { onRename: () => void; onDelete: () => void }) {
    return (
      <Menu>
        <MenuTrigger asChild>
          <Button aria-label="Ações de Ana">⋯</Button>
        </MenuTrigger>
        <MenuContent>
          <MenuLabel>Ana Souza</MenuLabel>
          <MenuGroup>
            <MenuItem onSelect={onRename}>Renomear</MenuItem>
            <MenuItem disabled>Copiar para outra unidade</MenuItem>
          </MenuGroup>
          <MenuSeparator />
          <MenuItem tone="destructive" onSelect={onDelete}>
            Desligar Ana
          </MenuItem>
        </MenuContent>
      </Menu>
    )
  }

  it('abre pelo gatilho, lista os itens e dispara onSelect fechando o menu', async () => {
    const onRename = vi.fn()
    const onDelete = vi.fn()
    const user = userEvent.setup()
    render(<Example onRename={onRename} onDelete={onDelete} />)
    const trigger = screen.getByRole('button', { name: 'Ações de Ana' })
    expect(trigger).toHaveAttribute('aria-expanded', 'false')

    await user.click(trigger)
    const menu = screen.getByRole('menu')
    expect(within(menu).getAllByRole('menuitem').map((item) => item.textContent)).toEqual([
      'Renomear',
      'Copiar para outra unidade',
      'Desligar Ana',
    ])
    expect(within(menu).getByText('Ana Souza')).toBeInTheDocument()
    expect(within(menu).getByRole('separator')).toBeInTheDocument()

    await user.click(screen.getByRole('menuitem', { name: 'Renomear' }))
    expect(onRename).toHaveBeenCalledTimes(1)
    await waitFor(() => expect(screen.queryByRole('menu')).toBeNull())
    expect(onDelete).not.toHaveBeenCalled()
  })

  it('item desabilitado não dispara; item destrutivo tem o tom negativo', async () => {
    const onRename = vi.fn()
    const user = userEvent.setup()
    render(<Example onRename={onRename} onDelete={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Ações de Ana' }))
    const disabled = screen.getByRole('menuitem', { name: 'Copiar para outra unidade' })
    expect(disabled).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getByRole('menuitem', { name: 'Desligar Ana' })).toHaveClass('text-negative')
    expect(screen.getByRole('menuitem', { name: 'Renomear' })).not.toHaveClass('text-negative')
  })

  it('é operável por teclado (Enter abre, seta navega, Enter seleciona, Escape fecha)', async () => {
    const onRename = vi.fn()
    const user = userEvent.setup()
    render(<Example onRename={onRename} onDelete={vi.fn()} />)
    screen.getByRole('button', { name: 'Ações de Ana' }).focus()
    await user.keyboard('{Enter}')
    expect(await screen.findByRole('menu')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByRole('menu')).toBeNull())

    await user.keyboard('{Enter}')
    await screen.findByRole('menu')
    await waitFor(() => expect(screen.getByRole('menuitem', { name: 'Renomear' })).toHaveFocus())
    await user.keyboard('{Enter}')
    expect(onRename).toHaveBeenCalledTimes(1)
  })
})

describe('Tabs', () => {
  function Example() {
    return (
      <Tabs defaultValue="dados">
        <TabsList aria-label="Seções do funcionário">
          <TabsTrigger value="dados">Dados</TabsTrigger>
          <TabsTrigger value="jornada">Jornada</TabsTrigger>
          <TabsTrigger value="login" disabled>
            Login
          </TabsTrigger>
        </TabsList>
        <TabsContent value="dados">Painel de dados</TabsContent>
        <TabsContent value="jornada">Painel de jornada</TabsContent>
        <TabsContent value="login">Painel de login</TabsContent>
      </Tabs>
    )
  }

  it('mostra só o painel da aba ativa e troca no clique', async () => {
    const user = userEvent.setup()
    render(<Example />)
    expect(screen.getByRole('tablist', { name: 'Seções do funcionário' })).toBeInTheDocument()
    expect(screen.getByRole('tab', { name: 'Dados' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Painel de dados')

    await user.click(screen.getByRole('tab', { name: 'Jornada' }))
    expect(screen.getByRole('tab', { name: 'Jornada' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Dados' })).toHaveAttribute('aria-selected', 'false')
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Painel de jornada')
    expect(screen.queryByText('Painel de dados')).toBeNull()
  })

  it('navega por seta e pula a aba desabilitada', async () => {
    const user = userEvent.setup()
    render(<Example />)
    screen.getByRole('tab', { name: 'Dados' }).focus()
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Jornada' })).toHaveFocus()
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Painel de jornada')
    await user.keyboard('{ArrowRight}')
    expect(screen.getByRole('tab', { name: 'Dados' })).toHaveFocus()
    expect(screen.getByRole('tab', { name: 'Login' })).toBeDisabled()
  })
})

describe('controles', () => {
  it('Checkbox alterna e avisa a mudança', async () => {
    const onCheckedChange = vi.fn()
    render(<Checkbox aria-label="Caixa" onCheckedChange={onCheckedChange} />)
    const checkbox = screen.getByRole('checkbox', { name: 'Caixa' })
    expect(checkbox).not.toBeChecked()
    await userEvent.setup().click(checkbox)
    expect(checkbox).toBeChecked()
    expect(onCheckedChange).toHaveBeenCalledWith(true)
  })

  it('Switch alterna e respeita disabled', async () => {
    const onCheckedChange = vi.fn()
    const user = userEvent.setup()
    render(
      <>
        <Switch aria-label="Avisar por e-mail" onCheckedChange={onCheckedChange} />
        <Switch aria-label="Travado" disabled />
      </>,
    )
    const toggle = screen.getByRole('switch', { name: 'Avisar por e-mail' })
    expect(toggle).toHaveAttribute('aria-checked', 'false')
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-checked', 'true')
    expect(onCheckedChange).toHaveBeenCalledWith(true)
    expect(screen.getByRole('switch', { name: 'Travado' })).toBeDisabled()
  })

  it('RadioGroup seleciona uma opção por vez', async () => {
    const onValueChange = vi.fn()
    render(
      <RadioGroup aria-label="Modo" defaultValue="warn" onValueChange={onValueChange}>
        <RadioItem value="warn" aria-label="Avisar" />
        <RadioItem value="block" aria-label="Bloquear" />
      </RadioGroup>,
    )
    expect(screen.getByRole('radiogroup', { name: 'Modo' })).toBeInTheDocument()
    expect(screen.getByRole('radio', { name: 'Avisar' })).toBeChecked()
    await userEvent.setup().click(screen.getByRole('radio', { name: 'Bloquear' }))
    expect(screen.getByRole('radio', { name: 'Bloquear' })).toBeChecked()
    expect(screen.getByRole('radio', { name: 'Avisar' })).not.toBeChecked()
    expect(onValueChange).toHaveBeenCalledWith('block')
  })

  it('SettingRow liga o título ao controle por htmlFor', async () => {
    render(<SettingRow title="Notificar publicação" description="Envia e-mail à equipe." htmlFor="notify" control={<Switch id="notify" />} />)
    const toggle = screen.getByRole('switch', { name: 'Notificar publicação' })
    expect(screen.getByText('Envia e-mail à equipe.')).toBeInTheDocument()
    await userEvent.setup().click(screen.getByText('Notificar publicação'))
    expect(toggle).toHaveAttribute('aria-checked', 'true')
  })

  it('Tooltip aparece ao focar o elemento', async () => {
    render(
      <TooltipProvider>
        <Tooltip content="Conta para a carga contratada" side="bottom">
          <button type="button">Extra</button>
        </Tooltip>
      </TooltipProvider>,
    )
    expect(screen.queryByRole('tooltip')).toBeNull()
    await userEvent.setup().tab()
    expect(screen.getByRole('button', { name: 'Extra' })).toHaveFocus()
    expect(await screen.findByRole('tooltip')).toHaveTextContent('Conta para a carga contratada')
  })

  it('Popover abre e fecha pelo gatilho', async () => {
    const user = userEvent.setup()
    render(
      <Popover>
        <PopoverTrigger asChild>
          <Button>Filtros</Button>
        </PopoverTrigger>
        <PopoverContent>Conteúdo do filtro</PopoverContent>
      </Popover>,
    )
    expect(screen.queryByText('Conteúdo do filtro')).toBeNull()
    await user.click(screen.getByRole('button', { name: 'Filtros' }))
    expect(screen.getByRole('dialog')).toHaveTextContent('Conteúdo do filtro')
    await user.keyboard('{Escape}')
    await waitFor(() => expect(screen.queryByText('Conteúdo do filtro')).toBeNull())
  })

  it('Separator: horizontal por default, vertical sob pedido, decorativo some da árvore acessível', () => {
    render(
      <>
        <Separator />
        <Separator orientation="vertical" />
        <Separator decorative data-testid="decorativo" />
      </>,
    )
    const [horizontal, vertical] = screen.getAllByRole('separator')
    expect(screen.getAllByRole('separator')).toHaveLength(2)
    expect(horizontal).toHaveClass('h-px', 'w-full')
    expect(vertical).toHaveClass('w-px', 'h-full')
    expect(vertical).toHaveAttribute('aria-orientation', 'vertical')
    expect(screen.getByTestId('decorativo')).toHaveAttribute('role', 'none')
  })
})
