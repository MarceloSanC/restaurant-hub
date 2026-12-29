import { z } from 'zod'
import { today } from '@/shared/lib/datetime'

// Os limites são os do backend (`billing/application/use_cases/_payer.py` e `money.py`): o 422 não diz o campo.
const TAX_ID = /^(\d{11}|[\dA-Z]{12}\d{2})$/
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
const AMOUNT = /^\d{1,7}(\.\d{1,2})?$/

/** Só os algarismos e letras do documento, como o backend compara. */
export const cleanTaxId = (raw: string) => raw.replace(/[.\-/ ]/g, '').toUpperCase()

/** `1.500,00` e `1500.00` → `1500.00`; com vírgula, o ponto é separador de milhar. */
export function parseAmount(raw: string): string {
  const text = raw.replace(/^R\$/i, '').trim()
  return text.includes(',') ? text.replaceAll('.', '').replace(',', '.') : text
}

export const payerSchema = z.object({
  method: z.enum(['pix', 'boleto', 'credit_card']),
  name: z.string().trim().min(1, 'Digite o nome ou a razão social.').max(200, 'Use até 200 caracteres.'),
  taxId: z.string().refine((v) => TAX_ID.test(cleanTaxId(v)), 'Digite um CPF ou CNPJ completo.'),
  email: z.string().trim().max(254, 'E-mail longo demais.').regex(EMAIL, 'Digite um e-mail válido, como nome@restaurante.com.'),
})
export type PayerValues = z.infer<typeof payerSchema>

export const paymentSchema = z.object({
  amount: z
    .string()
    .refine((v) => AMOUNT.test(parseAmount(v)) && Number(parseAmount(v)) > 0, 'Digite o valor em reais, como 150,00.'),
  receivedOn: z
    .string()
    .min(1, 'Escolha o dia do recebimento.')
    .refine((v) => v <= today(), 'O recebimento não pode ser no futuro.'),
})
export type PaymentValues = z.infer<typeof paymentSchema>
