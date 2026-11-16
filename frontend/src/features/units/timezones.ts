/**
 * Fusos IANA do Brasil para o seletor da unidade (ADR 4.1.0005 do backend: chave IANA,
 * default `America/Sao_Paulo`). O Brasil não tem horário de verão desde 2019, então o
 * deslocamento no rótulo é fixo.
 */
export interface TimezoneOption {
  id: string
  label: string
}

export const BRAZIL_TIMEZONES: readonly TimezoneOption[] = [
  { id: 'America/Sao_Paulo', label: 'Horário de Brasília — Sul, Sudeste, GO e DF (UTC−3)' },
  { id: 'America/Bahia', label: 'Bahia (UTC−3)' },
  { id: 'America/Fortaleza', label: 'Fortaleza — CE, MA, PI, RN e PB (UTC−3)' },
  { id: 'America/Recife', label: 'Recife — PE (UTC−3)' },
  { id: 'America/Maceio', label: 'Maceió — AL e SE (UTC−3)' },
  { id: 'America/Belem', label: 'Belém — AP e leste do PA (UTC−3)' },
  { id: 'America/Araguaina', label: 'Araguaína — TO (UTC−3)' },
  { id: 'America/Noronha', label: 'Fernando de Noronha (UTC−2)' },
  { id: 'America/Cuiaba', label: 'Cuiabá — MT (UTC−4)' },
  { id: 'America/Campo_Grande', label: 'Campo Grande — MS (UTC−4)' },
  { id: 'America/Manaus', label: 'Manaus — AM (UTC−4)' },
  { id: 'America/Porto_Velho', label: 'Porto Velho — RO (UTC−4)' },
  { id: 'America/Boa_Vista', label: 'Boa Vista — RR (UTC−4)' },
  { id: 'America/Rio_Branco', label: 'Rio Branco — AC (UTC−5)' },
]

/** Rótulo do fuso; um fuso fora da lista (gravado por outra via) aparece pela chave IANA. */
export function timezoneLabel(id: string): string {
  return BRAZIL_TIMEZONES.find((tz) => tz.id === id)?.label ?? id
}

/** Opções do seletor, garantindo que o fuso atual da unidade esteja presente. */
export function timezoneOptions(current: string): readonly TimezoneOption[] {
  return BRAZIL_TIMEZONES.some((tz) => tz.id === current) ? BRAZIL_TIMEZONES : [{ id: current, label: current }, ...BRAZIL_TIMEZONES]
}
