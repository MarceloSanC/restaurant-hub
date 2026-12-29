import { useQuery } from '@tanstack/react-query'
import { signupApi } from './signup-api'

/**
 * Se o cadastro público está aberto e a versão dos termos que ele aceita. Quem lê decide o que fazer sem
 * resposta: o login só não oferece o cadastro.
 */
export const useSignupAvailability = () =>
  useQuery({ queryKey: ['signup-availability'], queryFn: signupApi.availability, networkMode: 'always' })
