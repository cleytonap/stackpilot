export type APIProvider = 'asaas' | 'asaas_sandbox' | 'pagseguro' | 'mercadopago' | 'google_calendar' | 'email'

export interface APICredential {
  id: number
  provider: APIProvider
  nickname: string | null
  token_preview: string
  is_active: boolean
  created_at: string
  updated_at: string | null
}

export interface CredentialCreate {
  provider: APIProvider
  api_token: string
  nickname?: string
}

export interface CredentialUpdate {
  api_token?: string
  nickname?: string
  is_active?: boolean
}

export interface CredentialWithToken extends Omit<APICredential, 'token_preview'> {
  decrypted_token: string
}
