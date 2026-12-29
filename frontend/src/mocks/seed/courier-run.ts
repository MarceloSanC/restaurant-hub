import type { CourierStop } from '@/shared/api/schema'
import type { MockCourierRun } from '../db'

const uid = (prefix: string, n: number) => `${prefix}-0000-4000-8000-${String(n).padStart(12, '0')}`

/** Códigos de demonstração: `/entrega#demo-entregas` (em rota) e `/entrega#demo-em-montagem`. */
export const DEMO_COURIER_TOKEN = 'demo-entregas'
export const DEMO_PLANNED_TOKEN = 'demo-em-montagem'

/** Clientes e endereços inventados. */
export function seedCourierRuns(): MockCourierRun[] {
  const stop = (n: number, name: string, address: string, phone: string | null, amount_due: string, note: string | null): CourierStop => ({
    delivery_id: uid('15000000', n),
    customer: { name, address, phone },
    amount_due,
    note,
    map_url: `https://www.google.com/maps/dir/?api=1&destination=${encodeURIComponent(address)}`,
    outcome: null,
    not_delivered_reason: null,
  })
  return [
    {
      token: DEMO_COURIER_TOKEN,
      status: 'en_route',
      stops: [
        stop(1, 'Marina Exemplo', 'Rua das Acácias, 120, ap. 42, Jardim Fictício', '(11) 90000-0001', '89.90', 'Troco para R$ 100. Interfone 42.'),
        stop(2, 'Paulo Exemplo', 'Avenida Modelo, 1500, casa 3, Vila Inventada', '(11) 90000-0002', '0.00', null),
        stop(3, 'Rita Exemplo', 'Travessa do Teste, 8, Centro', null, '54.00', 'Portão azul, sem campainha.'),
      ],
    },
    {
      token: DEMO_PLANNED_TOKEN,
      status: 'planned',
      stops: [stop(4, 'Caio Exemplo', 'Rua do Ensaio, 77, Jardim Fictício', '(11) 90000-0004', '32.50', null)],
    },
  ]
}
