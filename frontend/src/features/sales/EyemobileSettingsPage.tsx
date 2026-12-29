import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CheckCircle2, KeyRound, Store, Trash2, Unplug } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ApiError } from '@/shared/api/errors'
import type { MyUnitResponse, PosConnection, PosShop, SavePosCredentialsRequest, ShopLink } from '@/shared/api/schema'
import { formatInstant } from '@/shared/lib/format'
import { Button } from '@/shared/ui/button'
import { Callout } from '@/shared/ui/callout'
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/shared/ui/card'
import { ConfirmDialog } from '@/shared/ui/confirm-dialog'
import { Field, FieldGroup, FormError } from '@/shared/ui/field'
import { Input } from '@/shared/ui/input'
import { toast } from '@/shared/ui/misc'
import { useDocumentTitle } from '@/shared/ui/page'
import { Select } from '@/shared/ui/select'
import { PageSkeleton, Skeleton } from '@/shared/ui/skeleton'
import { EmptyState, ErrorState } from '@/shared/ui/states'
import { useSession } from '@/entities/session'
import { useWorkspace } from '@/entities/workspace'
import { posApi, posKeys } from './api'
import { usePosConnection, usePosShops } from './hooks'
import { salesErrorMessage, withSalesMessage } from './lib/messages'

const FORBIDDEN = new ApiError({ status: 403, type: 'forbidden' })

/** Configurações → Eyemobile (`manage_pos_connection`: só o dono; Stage 10.3 do backend). */
export function EyemobileSettingsPage() {
  useDocumentTitle('Eyemobile')
  const { can } = useSession()
  const allowed = can('manage_pos_connection')
  const connection = usePosConnection(allowed)
  const workspace = useWorkspace()

  if (!allowed) return <ErrorState error={FORBIDDEN} />
  if (connection.isPending || workspace.isPending) return <PageSkeleton rows={3} />
  if (connection.isError && !connection.data) return <ErrorState error={connection.error} onRetry={() => void connection.refetch()} />
  if (workspace.isError) return <ErrorState error={workspace.error} onRetry={() => void workspace.refetch()} />

  return (
    <div className="flex flex-col gap-6">
      <KeysCard connection={connection.data} />
      <ShopsCard connection={connection.data} units={workspace.data.units} />
    </div>
  )
}

function useRefreshPos() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: posKeys.all })
}

// ── chaves ──────────────────────────────────────────────────────────────────
function KeysCard({ connection }: { connection: PosConnection }) {
  const queryClient = useQueryClient()
  const [changing, setChanging] = useState(false)

  async function deleteKeys() {
    await withSalesMessage(posApi.deleteKeys())
    // As lojas lidas com a chave apagada não podem reaparecer.
    queryClient.removeQueries({ queryKey: posKeys.shops })
    await queryClient.invalidateQueries({ queryKey: posKeys.connection })
    toast.success('Chaves do Eyemobile apagadas.')
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Chaves do Eyemobile</CardTitle>
        <CardDescription>
          São as duas chaves que o suporte do Eyemobile entrega ao restaurante. Com elas, a venda do caixa chega sem planilha.
        </CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {connection.connected && (
          <p className="flex items-start gap-2 text-sm">
            <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-positive" aria-hidden />
            <span>
              Chaves gravadas{connection.saved_at && ` em ${formatInstant(connection.saved_at)}`}.{' '}
              <span className="text-muted-foreground">Por segurança, elas não aparecem aqui.</span>
            </span>
          </p>
        )}
        {!connection.connected || changing ? (
          <KeysForm replacing={connection.connected} onDone={() => setChanging(false)} />
        ) : (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={() => setChanging(true)}>
              <KeyRound aria-hidden />
              Trocar chaves
            </Button>
            <ConfirmDialog
              trigger={
                <Button variant="outline" className="text-negative">
                  <Trash2 aria-hidden />
                  Apagar chaves
                </Button>
              }
              title="Apagar as chaves do Eyemobile?"
              description="Ninguém mais sincroniza a venda até você gravar chaves de novo. A venda já gravada e as lojas ligadas continuam."
              confirmLabel="Apagar chaves"
              tone="destructive"
              onConfirm={deleteKeys}
            />
          </div>
        )}
      </CardContent>
    </Card>
  )
}

function KeysForm({ replacing, onDone }: { replacing: boolean; onDone: () => void }) {
  const refresh = useRefreshPos()
  const [keys, setKeys] = useState<SavePosCredentialsRequest>({ access_key: '', secret_key: '' })
  const [submitted, setSubmitted] = useState(false)
  const save = useMutation({
    mutationFn: posApi.saveKeys,
    // As chaves são o argumento da mutação: fora daqui, nem em memória elas ficam.
    gcTime: 0,
    onSuccess: async () => {
      setKeys({ access_key: '', secret_key: '' })
      setSubmitted(false)
      toast.success('Chaves gravadas. Agora ligue cada unidade à loja dela.')
      await refresh()
      onDone()
    },
  })
  const missing = (value: string) => (submitted && value.trim() === '' ? 'Cole a chave.' : undefined)

  function submit(event: FormEvent) {
    event.preventDefault()
    setSubmitted(true)
    const empty = keys.access_key.trim() === '' ? 'pos-access-key' : keys.secret_key.trim() === '' ? 'pos-secret-key' : null
    if (empty) document.getElementById(empty)?.focus()
    else if (!save.isPending) save.mutate(keys)
  }

  return (
    <form onSubmit={submit} noValidate className="flex max-w-md flex-col gap-4">
      <FieldGroup>
        <KeyField id="pos-access-key" label="Chave de acesso" value={keys.access_key} error={missing(keys.access_key)} onChange={(access_key) => setKeys({ ...keys, access_key })} />
        <KeyField id="pos-secret-key" label="Chave secreta" value={keys.secret_key} error={missing(keys.secret_key)} onChange={(secret_key) => setKeys({ ...keys, secret_key })} />
      </FieldGroup>
      <FormError message={save.isError ? salesErrorMessage(save.error) : null} />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" pending={save.isPending}>
          {replacing ? 'Trocar chaves' : 'Gravar chaves'}
        </Button>
        {replacing && (
          <Button variant="outline" disabled={save.isPending} onClick={onDone}>
            Cancelar
          </Button>
        )}
      </div>
    </form>
  )
}

function KeyField({ id, label, value, error, onChange }: { id: string; label: string; value: string; error: string | undefined; onChange: (value: string) => void }) {
  return (
    <Field id={id} label={label} error={error} required>
      {(aria) => (
        <Input
          type="password"
          // `new-password`: o navegador não oferece a senha de login para este campo.
          autoComplete="new-password"
          spellCheck={false}
          className="max-md:h-11 max-md:text-base"
          value={value}
          onChange={(e) => onChange(e.target.value)}
          {...aria}
        />
      )}
    </Field>
  )
}

// ── lojas ───────────────────────────────────────────────────────────────────
function ShopsCard({ connection, units }: { connection: PosConnection; units: MyUnitResponse[] }) {
  const shops = usePosShops(connection.connected)
  const unitName = new Map(units.map((unit) => [unit.id, unit.name]))

  return (
    <Card>
      <CardHeader>
        <CardTitle>Loja de cada unidade</CardTitle>
        <CardDescription>A venda sincronizada de uma unidade vem da loja ligada a ela.</CardDescription>
      </CardHeader>
      <CardContent className="flex flex-col gap-4">
        {!connection.connected ? (
          <Callout tone="info" title="Grave as chaves para escolher as lojas" />
        ) : shops.isError ? (
          <Callout
            tone="negative"
            title="Não deu para ler as lojas do Eyemobile"
            action={
              <Button variant="outline" size="sm" pending={shops.isFetching} onClick={() => void shops.refetch()}>
                Tentar de novo
              </Button>
            }
          >
            {salesErrorMessage(shops.error)}
          </Callout>
        ) : (
          shops.data?.length === 0 && <Callout tone="warning" title="A conta do Eyemobile não tem nenhuma loja" />
        )}
        {units.length === 0 ? (
          <EmptyState icon={Store} title="Nenhuma unidade ainda">
            Crie a primeira em Configurações › Restaurante e unidades.
          </EmptyState>
        ) : (
          <ul aria-label="Unidades" className="flex flex-col divide-y divide-border">
            {units.map((unit) => {
              const link = connection.links.find((item) => item.unit_id === unit.id)
              return (
                <li key={unit.id} className="py-4 first:pt-0 last:pb-0">
                  {/* Ligou ou desligou: a escolha recomeça do que está gravado. */}
                  <UnitShop
                    key={link?.shop_id ?? 'none'}
                    unit={unit}
                    link={link}
                    loading={connection.connected && shops.isPending}
                    shops={shops.isError || !connection.connected ? null : (shops.data ?? null)}
                    takenBy={(shopId) => {
                      const other = connection.links.find((item) => item.shop_id === shopId && item.unit_id !== unit.id)
                      return other && (unitName.get(other.unit_id) ?? 'outra unidade')
                    }}
                  />
                </li>
              )
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  )
}

interface UnitShopProps {
  unit: MyUnitResponse
  link: ShopLink | undefined
  /** `null` = a lista não pôde ser lida: dá para desligar, não para escolher. */
  shops: PosShop[] | null
  loading: boolean
  takenBy: (shopId: string) => string | undefined
}

function UnitShop({ unit, link, shops, loading, takenBy }: UnitShopProps) {
  const refresh = useRefreshPos()
  const [choice, setChoice] = useState(link?.shop_id ?? '')
  const save = useMutation({
    mutationFn: () => posApi.link(unit.id, choice),
    onSuccess: async (saved) => {
      toast.success(`${unit.name} ligada à loja ${saved.shop_name}.`)
      await refresh()
    },
  })
  const fieldId = `shop-${unit.id}`
  const gone = link !== undefined && shops !== null && !shops.some((shop) => shop.shop_id === link.shop_id)

  function submit(event: FormEvent) {
    event.preventDefault()
    if (choice !== '' && choice !== link?.shop_id && !save.isPending) save.mutate()
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <div className="flex flex-col gap-0.5">
        <span className="font-medium wrap-anywhere">{unit.name}</span>
        <span className="text-sm wrap-anywhere text-muted-foreground">
          {link ? `Ligada à loja ${link.shop_name} em ${formatInstant(link.linked_at)}` : 'Sem loja ligada'}
        </span>
      </div>
      {gone && <Callout tone="warning" title="Esta loja não está mais na conta do Eyemobile. Escolha outra." />}
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        {loading ? (
          <Skeleton className="h-9 w-full sm:max-w-sm" aria-busy="true" aria-label={`Carregando as lojas para ${unit.name}`} />
        ) : (
          shops !== null &&
          shops.length > 0 && (
            <>
              <div className="min-w-0 sm:w-80">
                <Select
                  id={fieldId}
                  aria-label={`Loja de ${unit.name}`}
                  className="max-md:h-11 max-md:text-base"
                  value={choice}
                  disabled={save.isPending}
                  onChange={(e) => {
                    save.reset()
                    setChoice(e.target.value)
                  }}
                >
                  <option value="" disabled>
                    Escolha a loja
                  </option>
                  {gone && (
                    <option value={link.shop_id} disabled>
                      {link.shop_name} (fora da conta)
                    </option>
                  )}
                  {shops.map((shop) => {
                    const other = takenBy(shop.shop_id)
                    return (
                      <option key={shop.shop_id} value={shop.shop_id} disabled={other !== undefined}>
                        {shop.name}
                        {other ? ` (ligada a ${other})` : shop.active ? '' : ' (inativa)'}
                      </option>
                    )
                  })}
                </Select>
              </div>
              <Button type="submit" variant="outline" pending={save.isPending} disabled={choice === '' || choice === link?.shop_id} aria-label={`Ligar loja a ${unit.name}`}>
                Ligar loja
              </Button>
            </>
          )
        )}
        {link && (
          <ConfirmDialog
            trigger={
              <Button variant="ghost" className="w-fit" aria-label={`Desligar a loja de ${unit.name}`}>
                <Unplug aria-hidden />
                Desligar
              </Button>
            }
            title={`Desligar ${unit.name} da loja ${link.shop_name}?`}
            description="A unidade deixa de sincronizar até ser ligada a uma loja. A venda já gravada continua."
            confirmLabel="Desligar loja"
            tone="destructive"
            onConfirm={async () => {
              await withSalesMessage(posApi.unlink(unit.id))
              await refresh()
              toast.success(`${unit.name} desligada da loja.`)
            }}
          />
        )}
      </div>
      <FormError message={save.isError ? salesErrorMessage(save.error) : null} />
    </form>
  )
}
