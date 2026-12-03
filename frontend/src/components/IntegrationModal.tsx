'use client'

import { useState, useEffect } from 'react'
import { api } from '@/lib/api'
import { ProviderLogo } from './ProviderLogos'
import { APICredential, CredentialCreate } from '@/types/credential'
import { useTranslation } from '@/contexts/I18nContext'
import { X, Check, ExternalLink, Loader2 } from 'lucide-react'

// Standard logo size for all providers
const LOGO_SIZE = 48

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

interface CatalogItem {
  id: string
  display_name: string
  description: string
  auth_type: 'api_key' | 'oauth'
  category: string
  instructions: string
  docs_url: string
}

interface IntegrationModalProps {
  credential?: APICredential | null
  onClose: () => void
  onSuccess: () => void
  token: string
}

export default function IntegrationModal({ credential, onClose, onSuccess, token }: IntegrationModalProps) {
  const { t } = useTranslation()
  const [catalog, setCatalog] = useState<CatalogItem[]>([])
  const [isCatalogLoading, setIsCatalogLoading] = useState(true)
  const [step, setStep] = useState<'select' | 'configure'>(credential ? 'configure' : 'select')
  const [selectedProvider, setSelectedProvider] = useState(
    credential?.provider || ''
  )
  const [formData, setFormData] = useState<CredentialCreate>({
    provider: credential?.provider || 'asaas',
    api_token: '',
    nickname: credential?.nickname || ''
  })
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isOAuthLoading, setIsOAuthLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    const fetchCatalog = async () => {
      try {
        const res = await fetch(`${API_URL}/api/v1/integrations/catalog`)
        if (res.ok) {
          const data: CatalogItem[] = await res.json()
          setCatalog(data)
        }
      } catch {
        // catalog unavailable — list will be empty
      } finally {
        setIsCatalogLoading(false)
      }
    }
    fetchCatalog()
  }, [])

  const currentProvider = catalog.find(p => p.id === selectedProvider)

  const handleSelectProvider = (providerId: string) => {
    setSelectedProvider(providerId)
    setFormData({ ...formData, provider: providerId as any })
    setStep('configure')
  }

  const handleOAuthConnect = async () => {
    setError('')
    setIsOAuthLoading(true)

    try {
      const response = await fetch(`${API_URL}/api/v1/oauth/google/authorize`, {
        headers: {
          'Authorization': `Bearer ${token}`
        }
      })

      if (!response.ok) {
        const data = await response.json()
        throw new Error(data.detail || 'Erro ao iniciar autenticação')
      }

      const data = await response.json()

      // Redirect to Google OAuth
      window.location.href = data.authorization_url
    } catch (err: any) {
      setError(err.message || t('errors.generic'))
      setIsOAuthLoading(false)
    }
  }

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setIsSubmitting(true)

    try {
      if (credential) {
        // Update existing - only nickname can be updated
        // For now, we'll just close and reload
        // TODO: Implement update endpoint if needed
      } else {
        await api.credentials.create(token, formData)
      }
      onSuccess()
    } catch (err: any) {
      setError(err.message || t('errors.generic'))
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/60 backdrop-blur-sm flex items-end sm:items-center justify-center z-50 sm:p-4">
      <div className="bg-white rounded-t-2xl sm:rounded-2xl w-full sm:max-w-lg shadow-2xl overflow-hidden max-h-[90vh] flex flex-col">
        {/* Header */}
        <div className="flex items-center justify-between px-4 sm:px-6 py-4 border-b border-slate-200 flex-shrink-0">
          <h3 className="text-lg sm:text-xl font-bold text-slate-900 truncate pr-2">
            {credential ? t('common.edit') : step === 'select' ? t('integrations.title') : `${t('integrations.configure')} ${currentProvider?.display_name}`}
          </h3>
          <button
            onClick={onClose}
            className="p-2 hover:bg-slate-100 rounded-lg transition-colors flex-shrink-0"
          >
            <X className="w-5 h-5 text-slate-500" />
          </button>
        </div>

        {/* Content */}
        <div className="p-4 sm:p-6 overflow-y-auto flex-1">
          {step === 'select' ? (
            // Provider selection
            <div className="space-y-3">
              <p className="text-sm text-slate-600 mb-4">
                {t('integrations.selectProvider')}:
              </p>

              {isCatalogLoading ? (
                <div className="flex items-center justify-center py-8">
                  <Loader2 className="w-6 h-6 animate-spin text-indigo-600" />
                </div>
              ) : (
                catalog.map((provider) => (
                  <button
                    key={provider.id}
                    onClick={() => handleSelectProvider(provider.id)}
                    className="w-full flex items-center p-3 sm:p-4 border border-slate-200 rounded-xl hover:border-indigo-500 hover:bg-indigo-50/50 active:bg-indigo-100 transition-all group"
                  >
                    <div className="w-12 h-12 sm:w-14 sm:h-14 rounded-xl overflow-hidden bg-slate-100 flex items-center justify-center flex-shrink-0">
                      <ProviderLogo provider={provider.id} size={LOGO_SIZE} />
                    </div>
                    <div className="ml-3 sm:ml-4 flex-1 text-left min-w-0 overflow-hidden">
                      <h4 className="font-semibold text-slate-900 group-hover:text-indigo-600 truncate">
                        {provider.display_name}
                      </h4>
                      <p className="text-xs sm:text-sm text-slate-500 truncate">{provider.description}</p>
                    </div>
                    <div className="w-6 h-6 border-2 border-slate-200 rounded-full group-hover:border-indigo-500 group-hover:bg-indigo-500 flex items-center justify-center transition-all flex-shrink-0 ml-2">
                      <Check className="w-4 h-4 text-white opacity-0 group-hover:opacity-100 transition-opacity" />
                    </div>
                  </button>
                ))
              )}

              <p className="text-xs text-slate-400 text-center mt-4">
                {t('common.next')}...
              </p>
            </div>
          ) : (
            // Configuration form
            <form onSubmit={handleSubmit} className="space-y-5">
              {error && (
                <div className="bg-red-50 border border-red-100 text-red-600 p-3 rounded-lg text-sm">
                  {error}
                </div>
              )}

              {/* Provider info */}
              {currentProvider && (
                <div className="flex items-center p-3 bg-slate-50 rounded-xl">
                  <div className="w-12 h-12 rounded-lg overflow-hidden bg-white flex items-center justify-center">
                    <ProviderLogo provider={currentProvider.id} size={LOGO_SIZE} />
                  </div>
                  <div className="ml-3 flex-1">
                    <h4 className="font-medium text-slate-900">{currentProvider.display_name}</h4>
                    <p className="text-xs text-slate-500">{currentProvider.description}</p>
                  </div>
                  {!credential && (
                    <button
                      type="button"
                      onClick={() => setStep('select')}
                      className="text-xs text-indigo-600 hover:text-indigo-700 font-medium"
                    >
                      {t('common.edit')}
                    </button>
                  )}
                </div>
              )}

              {/* OAuth or API Token */}
              {!credential && currentProvider && (
                currentProvider.auth_type === 'oauth' ? (
                  // OAuth flow
                  <div className="space-y-4">
                    <div className="bg-blue-50 border border-blue-100 rounded-xl p-4">
                      <p className="text-sm text-blue-800">
                        {currentProvider.instructions}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={handleOAuthConnect}
                      disabled={isOAuthLoading}
                      className="w-full flex items-center justify-center gap-2 px-4 py-3.5 bg-white border-2 border-slate-200 text-slate-700 font-semibold rounded-xl hover:bg-slate-50 hover:border-slate-300 transition-colors disabled:opacity-50"
                    >
                      {isOAuthLoading ? (
                        <>
                          <Loader2 className="w-5 h-5 animate-spin" />
                          Conectando...
                        </>
                      ) : (
                        <>
                          <svg className="w-5 h-5" viewBox="0 0 24 24">
                            <path fill="#4285F4" d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"/>
                            <path fill="#34A853" d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"/>
                            <path fill="#FBBC05" d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.07H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.93l2.85-2.22.81-.62z"/>
                            <path fill="#EA4335" d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.07l3.66 2.84c.87-2.6 3.3-4.53 6.16-4.53z"/>
                          </svg>
                          Conectar com Google
                        </>
                      )}
                    </button>
                  </div>
                ) : (
                  // API Key flow
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-1.5">
                      {t('integrations.apiKey')} *
                    </label>
                    <input
                      type="password"
                      value={formData.api_token}
                      onChange={(e) => setFormData({ ...formData, api_token: e.target.value })}
                      className="w-full px-4 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                      placeholder={t('integrations.apiKeyPlaceholder')}
                      required
                    />
                    <p className="mt-2 text-xs text-slate-500">
                      💡 {currentProvider.instructions}
                      {currentProvider.docs_url && (
                        <a
                          href={currentProvider.docs_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="ml-1 text-indigo-600 hover:underline inline-flex items-center"
                        >
                          {t('integrations.docsLink')} <ExternalLink className="w-3 h-3 ml-0.5" />
                        </a>
                      )}
                    </p>
                  </div>
                )
              )}

              {/* Nickname - only for API key flow */}
              {currentProvider?.auth_type === 'api_key' && (
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-1.5">
                    {t('integrations.nickname')}
                  </label>
                  <input
                    type="text"
                    value={formData.nickname}
                    onChange={(e) => setFormData({ ...formData, nickname: e.target.value })}
                    className="w-full px-4 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                    placeholder={t('integrations.nicknamePlaceholder')}
                  />
                  <p className="mt-1.5 text-xs text-slate-500">
                    {t('integrations.nicknameHelp')}
                  </p>
                </div>
              )}

              {/* Actions - only for API key flow */}
              {currentProvider?.auth_type === 'api_key' && (
                <div className="flex flex-col-reverse sm:flex-row gap-2 sm:gap-3 pt-4">
                  <button
                    type="button"
                    onClick={onClose}
                    className="flex-1 px-4 py-3.5 sm:py-3 border border-slate-200 text-slate-700 font-medium rounded-xl hover:bg-slate-50 active:bg-slate-100 transition-colors"
                    disabled={isSubmitting}
                  >
                    {t('common.cancel')}
                  </button>
                  <button
                    type="submit"
                    disabled={isSubmitting || (!credential && !formData.api_token)}
                    className="flex-1 px-4 py-3.5 sm:py-3 bg-indigo-600 text-white font-semibold rounded-xl hover:bg-indigo-700 active:bg-indigo-800 transition-colors disabled:opacity-50 disabled:cursor-not-allowed"
                  >
                    {isSubmitting ? t('integrations.saving') : credential ? t('common.save') : t('sidebar.addIntegration')}
                  </button>
                </div>
              )}

              {/* Cancel button for OAuth flow */}
              {currentProvider?.auth_type === 'oauth' && (
                <div className="pt-4">
                  <button
                    type="button"
                    onClick={onClose}
                    className="w-full px-4 py-3 border border-slate-200 text-slate-700 font-medium rounded-xl hover:bg-slate-50 transition-colors"
                  >
                    {t('common.cancel')}
                  </button>
                </div>
              )}
            </form>
          )}
        </div>
      </div>
    </div>
  )
}
