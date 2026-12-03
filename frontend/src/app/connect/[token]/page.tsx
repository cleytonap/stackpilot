'use client'

import { useState, useEffect, FormEvent } from 'react'
import { useParams, useSearchParams } from 'next/navigation'
import Link from 'next/link'
import { motion } from 'framer-motion'
import { Terminal, Loader2, CheckCircle2, AlertCircle, Key, Shield, ArrowRight, ExternalLink } from 'lucide-react'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

interface TokenInfo {
  provider: string
  user_name: string
  expired: boolean
  used: boolean
  valid: boolean
  auth_type: string
}

interface CatalogItem {
  id: string
  display_name: string
  description: string
  auth_type: string
  category: string
  instructions: string
  docs_url: string
}

export default function ConnectPage() {
  const params = useParams()
  const searchParams = useSearchParams()
  const tokenId = params.token as string

  const oauthSuccess = searchParams.get('oauth_success')
  const oauthError = searchParams.get('oauth_error')

  const [isLoading, setIsLoading] = useState(true)
  const [tokenInfo, setTokenInfo] = useState<TokenInfo | null>(null)
  const [catalogItem, setCatalogItem] = useState<CatalogItem | null>(null)
  const [error, setError] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [isSuccess, setIsSuccess] = useState(false)
  const [successMessage, setSuccessMessage] = useState('')
  const [isOAuthRedirecting, setIsOAuthRedirecting] = useState(false)

  useEffect(() => {
    // Handle OAuth callback redirect results
    if (oauthSuccess === 'true') {
      setIsSuccess(true)
      setSuccessMessage('Integração autorizada com sucesso!')
      setIsLoading(false)
      return
    }

    if (oauthError) {
      setError(`Erro ao autorizar: ${oauthError}`)
    }

    const fetchData = async () => {
      try {
        const [tokenRes, catalogRes] = await Promise.all([
          fetch(`${API_URL}/api/v1/connect/${tokenId}`),
          fetch(`${API_URL}/api/v1/integrations/catalog`),
        ])

        if (!tokenRes.ok) {
          const data = await tokenRes.json()
          setError(data.detail || 'Link inválido')
          return
        }

        const tokenData: TokenInfo = await tokenRes.json()
        setTokenInfo(tokenData)

        if (!tokenData.valid) {
          if (tokenData.used) {
            setError('Este link já foi utilizado.')
          } else if (tokenData.expired) {
            setError('Este link expirou. Peça um novo link no WhatsApp.')
          }
        }

        if (catalogRes.ok) {
          const catalog: CatalogItem[] = await catalogRes.json()
          const item = catalog.find((c) => c.id === tokenData.provider)
          if (item) setCatalogItem(item)
        }
      } catch (err) {
        setError('Erro ao carregar página. Tente novamente.')
      } finally {
        setIsLoading(false)
      }
    }

    fetchData()
  }, [tokenId, oauthSuccess, oauthError])

  const handleOAuthConnect = async () => {
    setError('')
    setIsOAuthRedirecting(true)
    try {
      const res = await fetch(`${API_URL}/api/v1/connect/${tokenId}/oauth-url`)
      if (!res.ok) {
        const data = await res.json()
        throw new Error(data.detail || 'Erro ao iniciar autorização')
      }
      const data = await res.json()
      window.location.href = data.authorization_url
    } catch (err: any) {
      setError(err.message || 'Erro ao iniciar autorização. Tente novamente.')
      setIsOAuthRedirecting(false)
    }
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')

    if (!apiKey.trim() || apiKey.trim().length < 10) {
      setError('A API Key parece ser muito curta. Verifique e tente novamente.')
      return
    }

    setIsSubmitting(true)

    try {
      const response = await fetch(`${API_URL}/api/v1/connect/${tokenId}/submit`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ api_key: apiKey.trim() }),
      })

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Erro ao conectar')
      }

      setIsSuccess(true)
      setSuccessMessage(data.message || 'Conectado com sucesso!')
    } catch (err: any) {
      setError(err.message || 'Erro ao conectar. Tente novamente.')
    } finally {
      setIsSubmitting(false)
    }
  }

  // Loading
  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <Loader2 className="w-8 h-8 animate-spin text-indigo-600" />
      </div>
    )
  }

  // Error state (invalid/expired/used link)
  if (error && !tokenInfo?.valid) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="max-w-md w-full bg-white rounded-2xl p-8 shadow-xl border border-slate-100 text-center"
        >
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-6">
            <AlertCircle className="w-8 h-8 text-red-600" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900 mb-2">Link inválido</h1>
          <p className="text-slate-600 mb-6">{error}</p>
          <p className="text-sm text-slate-500">
            Volte ao WhatsApp e digite <strong>novo link</strong> para receber outro.
          </p>
        </motion.div>
      </div>
    )
  }

  // Success state
  if (isSuccess) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <motion.div
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="max-w-md w-full bg-white rounded-2xl p-8 shadow-xl border border-slate-100 text-center"
        >
          <div className="w-16 h-16 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-6">
            <CheckCircle2 className="w-8 h-8 text-emerald-600" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900 mb-2">Conectado!</h1>
          <p className="text-slate-600 mb-6">{successMessage}</p>
          <p className="text-sm text-slate-500">
            Volte ao WhatsApp e comece a usar o StackPilot!
          </p>
        </motion.div>
      </div>
    )
  }

  const displayName = catalogItem?.display_name || tokenInfo?.provider || ''
  const instructions = catalogItem?.instructions || ''
  const isOAuth = tokenInfo?.auth_type === 'oauth'

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Background */}
      <div className="fixed inset-0 z-0 pointer-events-none">
        <div className="absolute top-0 right-0 w-[800px] h-[600px] bg-indigo-200/30 rounded-full blur-3xl -translate-y-1/2" />
        <div className="absolute bottom-0 left-0 w-[600px] h-[400px] bg-emerald-200/20 rounded-full blur-3xl translate-y-1/3" />
      </div>

      {/* Header */}
      <nav className="relative z-50 max-w-7xl mx-auto px-6 py-6">
        <Link href="/" className="inline-flex items-center space-x-2">
          <div className="bg-indigo-600 p-2 rounded-lg">
            <Terminal className="w-5 h-5 text-white" />
          </div>
          <span className="text-xl font-bold text-slate-900">StackPilot</span>
        </Link>
      </nav>

      {/* Content */}
      <div className="relative z-10 max-w-md mx-auto px-6 py-8">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white rounded-2xl p-8 shadow-xl border border-slate-100"
        >
          {/* Header section */}
          <div className="text-center mb-8">
            <h1 className="text-2xl font-bold text-slate-900 mb-2">
              Conectar {displayName}
            </h1>
            <p className="text-slate-600">
              Olá, <strong>{tokenInfo?.user_name}</strong>!{' '}
              {isOAuth
                ? 'Clique no botão abaixo para autorizar o acesso.'
                : 'Cole sua API Key abaixo para conectar.'}
            </p>
          </div>

          {/* Security badge */}
          <div className="flex items-center gap-2 bg-emerald-50 border border-emerald-100 rounded-xl p-3 mb-6">
            <Shield className="w-5 h-5 text-emerald-600 flex-shrink-0" />
            <p className="text-sm text-emerald-700">
              Conexão segura via HTTPS. Suas credenciais são criptografadas e nunca compartilhadas.
            </p>
          </div>

          {/* Instructions */}
          {instructions && (
            <div className="bg-slate-50 rounded-xl p-4 mb-6">
              <p className="text-sm text-slate-600">{instructions}</p>
            </div>
          )}

          {/* Error banner */}
          {error && (
            <motion.div
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              className="bg-red-50 border border-red-100 text-red-600 p-4 rounded-xl text-sm mb-4"
            >
              {error}
            </motion.div>
          )}

          {/* OAuth flow */}
          {isOAuth ? (
            <button
              onClick={handleOAuthConnect}
              disabled={isOAuthRedirecting}
              className="w-full flex justify-center items-center py-3 px-4 border border-transparent rounded-xl shadow-lg shadow-indigo-200 text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
            >
              {isOAuthRedirecting ? (
                <>
                  <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                  Redirecionando...
                </>
              ) : (
                <>
                  Autorizar {displayName}
                  <ExternalLink className="w-5 h-5 ml-2" />
                </>
              )}
            </button>
          ) : (
            /* API Key flow */
            <form onSubmit={handleSubmit} className="space-y-5">
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-1">
                  API Key *
                </label>
                <div className="relative">
                  <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                    <Key className="h-5 w-5 text-slate-400" />
                  </div>
                  <input
                    type="password"
                    required
                    value={apiKey}
                    onChange={(e) => { setApiKey(e.target.value); setError('') }}
                    className="block w-full pl-10 pr-3 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                    placeholder="Cole sua API Key aqui"
                    autoFocus
                  />
                </div>
              </div>

              <button
                type="submit"
                disabled={isSubmitting || !apiKey.trim()}
                className="w-full flex justify-center items-center py-3 px-4 border border-transparent rounded-xl shadow-lg shadow-indigo-200 text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
              >
                {isSubmitting ? (
                  <>
                    <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                    Validando e conectando...
                  </>
                ) : (
                  <>
                    Conectar {displayName}
                    <ArrowRight className="w-5 h-5 ml-2" />
                  </>
                )}
              </button>
            </form>
          )}
        </motion.div>

        {/* Footer note */}
        <p className="text-center text-xs text-slate-400 mt-6">
          Este link expira em 30 minutos e é de uso único.
        </p>
      </div>
    </div>
  )
}
