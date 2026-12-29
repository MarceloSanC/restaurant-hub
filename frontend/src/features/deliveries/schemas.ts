import { z } from 'zod'
import { parseAmount } from '@/shared/lib/money'

/** Espelho dos limites do backend (`delivery/domain`): o 422 não diz o campo. */
export const NAME_MAX = 120
export const ADDRESS_MAX = 300
export const NOTE_MAX = 500
export const PHONE_MAX = 30
export const RUN_STOPS_MAX = 50

const AMOUNT = /^\d{1,8}(\.\d{1,2})?$/
const PHONE = /^[0-9+(). -]+$/
const digitsOf = (raw: string) => raw.replace(/\D/g, '').length
const isPhone = (raw: string) => PHONE.test(raw) && digitsOf(raw) >= 8 && digitsOf(raw) <= 15
const PHONE_MESSAGE = 'Digite um telefone com DDD, como (11) 98765-4321.'
const upTo = (max: number) => `Use até ${max} caracteres.`

export const courierSchema = z.object({
  name: z.string().trim().min(1, 'Digite o nome do entregador.').max(NAME_MAX, upTo(NAME_MAX)),
  phone: z.string().trim().max(PHONE_MAX, upTo(PHONE_MAX)).refine(isPhone, PHONE_MESSAGE),
})
export type CourierValues = z.infer<typeof courierSchema>

export const deliverySchema = z.object({
  customer: z.string().trim().min(1, 'Digite o nome do cliente.').max(NAME_MAX, upTo(NAME_MAX)),
  phone: z.string().trim().max(PHONE_MAX, upTo(PHONE_MAX)).refine((v) => v === '' || isPhone(v), PHONE_MESSAGE),
  address: z.string().trim().min(1, 'Digite o endereço.').max(ADDRESS_MAX, upTo(ADDRESS_MAX)),
  amount: z.string().refine((v) => AMOUNT.test(parseAmount(v)), 'Digite o valor em reais, como 45,90. Use 0 se já está pago.'),
  note: z.string().trim().max(NOTE_MAX, upTo(NOTE_MAX)),
})
export type DeliveryValues = z.infer<typeof deliverySchema>
