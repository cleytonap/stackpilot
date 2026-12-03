'use client'

import { useState, useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import {
  Plus,
  MessageCircle,
  Instagram,
  Send,
  Home,
  Settings,
  Trash2,
  CheckCircle,
  XCircle,
  AlertCircle,
  Loader2,
  Copy,
  ExternalLink,
  Bot,
  Terminal,
  Menu,
  BookOpen
} from 'lucide-react'
import Sidebar from '@/components/Sidebar'

// Types
interface Channel {
  id: number
  name: string
  channel_type: 'whatsapp' | 'instagram' | 'telegram' | 'airbnb'
  provider: string
  identifier: string | null
  status: 'pending' | 'active' | 'error' | 'paused' | 'disconnected'
  status_message: string | null
  is_active: boolean
  auto_reply_enabled: boolean
  webhook_url: string | null
}

const CHANNEL_TYPES = [
  { value: 'whatsapp', label: 'WhatsApp', icon: MessageCircle, color: 'bg-green-500' },
  { value: 'instagram', label: 'Instagram', icon: Instagram, color: 'bg-pink-500' },
  { value: 'telegram', label: 'Telegram', icon: Send, color: 'bg-blue-500' },
  { value: 'airbnb', label: 'Airbnb', icon: Home, color: 'bg-red-500' },
]

const PROVIDERS = {
  whatsapp: [
    { value: '360dialog', label: '360dialog (Recomendado)' },
    { value: 'twilio', label: 'Twilio' },
    { value: 'meta_cloud', label: 'Meta Cloud API' },
  ],
  instagram: [
    { value: 'meta_graph', label: 'Meta Graph API' },
  ],
  telegram: [
    { value: 'telegram_bot', label: 'Telegram Bot API' },
  ],
  airbnb: [
    { value: 'airbnb_api', label: 'Airbnb API' },
  ],
}

const STATUS_BADGES = {
  pending: { label: 'Pendente', color: 'bg-yellow-100 text-yellow-800', icon: AlertCircle },
  active: { label: 'Ativo', color: 'bg-green-100 text-green-800', icon: CheckCircle },
  error: { label: 'Erro', color: 'bg-red-100 text-red-800', icon: XCircle },
  paused: { label: 'Pausado', color: 'bg-gray-100 text-gray-800', icon: AlertCircle },
  disconnected: { label: 'Desconectado', color: 'bg-red-100 text-red-800', icon: XCircle },
}

export default function ChannelsPage() {
  const router = useRouter()
  const { token, isAuthenticated, isLoading: authLoading } = useAuth()

  const [channels, setChannels] = useState<Channel[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')
  const [showModal, setShowModal] = useState(false)
  const [showInstructions, setShowInstructions] = useState<number | null>(null)
  const [instructions, setInstructions] = useState<{ webhook_url: string; instructions: string } | null>(null)
  const [testingChannel, setTestingChannel] = useState<number | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(true)

  // Form state
  const [formData, setFormData] = useState({
    name: '',
    channel_type: 'whatsapp',
    provider: '360dialog',
    identifier: '',
    api_token: '',
    // Twilio specific
    account_sid: '',
  })
  const [isSubmitting, setIsSubmitting] = useState(false)

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login')
    }
  }, [isAuthenticated, authLoading, router])

  useEffect(() => {
    if (token) {
      loadChannels()
    }
  }, [token])

  const loadChannels = async () => {
    if (!token) return
    setIsLoading(true)
    setError('')

    try {
      const data = await api.channels.list(token)
      setChannels(data)
    } catch (err: any) {
      // Tratar erro de workspace não encontrado de forma amigável
      if (err.message?.includes('no workspace') || err.message?.includes('workspace')) {
        setError('NEEDS_WORKSPACE')
      } else {
        setError(err.message || 'Falha ao carregar canais')
      }
    } finally {
      setIsLoading(false)
    }
  }

  const handleCreateChannel = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!token) return

    setIsSubmitting(true)
    try {
      // Preparar dados para enviar
      const dataToSend: any = {
        name: formData.name,
        channel_type: formData.channel_type,
        provider: formData.provider,
        identifier: formData.identifier,
        api_token: formData.api_token,
      }

      // Para Twilio, adicionar account_sid no provider_config
      if (formData.provider === 'twilio' && formData.account_sid) {
        dataToSend.provider_config = {
          account_sid: formData.account_sid,
          phone_number: formData.identifier
        }
      }

      const newChannel = await api.channels.create(token, dataToSend)
      setChannels([newChannel, ...channels])
      setShowModal(false)
      setFormData({
        name: '',
        channel_type: 'whatsapp',
        provider: '360dialog',
        identifier: '',
        api_token: '',
        account_sid: '',
      })
    } catch (err: any) {
      alert(`Erro ao criar canal: ${err.message}`)
    } finally {
      setIsSubmitting(false)
    }
  }

  const handleDeleteChannel = async (id: number) => {
    if (!token || !confirm('Tem certeza que deseja excluir este canal?')) return

    try {
      await api.channels.delete(token, id)
      setChannels(channels.filter(c => c.id !== id))
    } catch (err: any) {
      alert(`Erro ao excluir: ${err.message}`)
    }
  }

  const handleTestConnection = async (channelId: number) => {
    if (!token) return

    setTestingChannel(channelId)
    try {
      const result = await api.channels.test(token, channelId)

      // Update channel status in list
      setChannels(channels.map(c =>
        c.id === channelId
          ? { ...c, status: result.status as Channel['status'], status_message: result.message }
          : c
      ))

      if (result.success) {
        alert('Conexão verificada com sucesso!')
      } else {
        alert(`Falha na conexão: ${result.message}`)
      }
    } catch (err: any) {
      alert(`Erro ao testar: ${err.message}`)
    } finally {
      setTestingChannel(null)
    }
  }

  const handleShowInstructions = async (channelId: number) => {
    if (!token) return

    try {
      const data = await api.channels.getWebhookInstructions(token, channelId)
      setInstructions(data)
      setShowInstructions(channelId)
    } catch (err: any) {
      alert(`Erro ao carregar instruções: ${err.message}`)
    }
  }

  const copyToClipboard = (text: string) => {
    navigator.clipboard.writeText(text)
    alert('Copiado para a área de transferência!')
  }

  const getChannelIcon = (type: string) => {
    const channel = CHANNEL_TYPES.find(c => c.value === type)
    return channel ? channel.icon : MessageCircle
  }

  const getChannelColor = (type: string) => {
    const channel = CHANNEL_TYPES.find(c => c.value === type)
    return channel ? channel.color : 'bg-gray-500'
  }

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto"></div>
          <p className="mt-4 text-slate-600 font-medium">Carregando canais...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="h-screen flex bg-slate-50 overflow-hidden">
      {/* Sidebar */}
      <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Header */}
        <header className="bg-white border-b border-slate-200 flex-shrink-0">
          <div className="px-4 sm:px-6 lg:px-8 h-14 flex justify-between items-center">
            <div className="flex items-center space-x-3">
              {/* Mobile menu button */}
              <button
                onClick={() => setSidebarOpen(!sidebarOpen)}
                className="lg:hidden p-2 rounded-lg hover:bg-slate-100 transition-colors"
              >
                <Menu className="w-5 h-5 text-slate-600" />
              </button>
              <div className="flex items-center space-x-2">
                <div className="bg-green-500 p-1.5 rounded-lg">
                  <MessageCircle className="w-4 h-4 text-white" />
                </div>
                <h1 className="text-lg font-bold text-slate-900">Canais de Atendimento</h1>
              </div>
            </div>
            <div className="flex items-center space-x-3">
              <button
                onClick={() => router.push('/channels/knowledge')}
                className="flex items-center space-x-2 px-4 py-2 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors"
              >
                <BookOpen className="w-5 h-5" />
                <span className="hidden sm:inline">Base de Conhecimento</span>
              </button>
              <button
                onClick={() => router.push('/channels/ai-config')}
                className="flex items-center space-x-2 px-4 py-2 text-slate-600 hover:text-slate-900 hover:bg-slate-100 rounded-lg transition-colors"
              >
                <Bot className="w-5 h-5" />
                <span className="hidden sm:inline">Configurar IA</span>
              </button>
              <button
                onClick={() => setShowModal(true)}
                className="flex items-center space-x-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors"
              >
                <Plus className="w-5 h-5" />
                <span>Adicionar Canal</span>
              </button>
            </div>
          </div>
        </header>

        {/* Main Content */}
        <main className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-8">
          {/* Workspace needed state */}
          {error === 'NEEDS_WORKSPACE' ? (
            <div className="max-w-lg mx-auto text-center py-16">
              <div className="bg-amber-100 p-4 rounded-full w-20 h-20 mx-auto mb-6 flex items-center justify-center">
                <Settings className="w-10 h-10 text-amber-600" />
              </div>
              <h2 className="text-xl font-semibold text-slate-900 mb-2">
                Configuração Necessária
              </h2>
              <p className="text-slate-600 mb-6">
                Para usar os canais de atendimento, você precisa ter um workspace configurado.
                Entre em contato com o suporte ou acesse o dashboard para criar seu workspace.
              </p>
              <button
                onClick={() => router.push('/dashboard')}
                className="inline-flex items-center space-x-2 px-6 py-3 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors"
              >
                <span>Ir para Dashboard</span>
              </button>
            </div>
          ) : error ? (
            <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
              {error}
            </div>
          ) : null}

          {/* Empty State */}
          {!error && channels.length === 0 ? (
            <div className="text-center py-16">
              <MessageCircle className="w-16 h-16 text-slate-300 mx-auto mb-4" />
              <h2 className="text-xl font-semibold text-slate-900 mb-2">
                Nenhum canal configurado
              </h2>
              <p className="text-slate-600 mb-6 max-w-md mx-auto">
                Configure seu primeiro canal de atendimento para começar a receber
                mensagens e responder automaticamente com IA.
              </p>
              <button
                onClick={() => setShowModal(true)}
                className="inline-flex items-center space-x-2 px-6 py-3 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors"
              >
                <Plus className="w-5 h-5" />
                <span>Adicionar Primeiro Canal</span>
              </button>
            </div>
          ) : !error && channels.length > 0 && (
            /* Channels Grid */
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-6">
              {channels.map((channel) => {
                const Icon = getChannelIcon(channel.channel_type)
                const StatusBadge = STATUS_BADGES[channel.status] || STATUS_BADGES.pending
                const StatusIcon = StatusBadge.icon

                return (
                  <div
                    key={channel.id}
                    className="bg-white rounded-xl border border-slate-200 overflow-hidden hover:shadow-lg transition-shadow"
                  >
                    {/* Channel Header */}
                    <div className={`${getChannelColor(channel.channel_type)} p-4`}>
                      <div className="flex items-center justify-between">
                        <div className="flex items-center space-x-3">
                          <div className="bg-white/20 p-2 rounded-lg">
                            <Icon className="w-6 h-6 text-white" />
                          </div>
                          <div>
                            <h3 className="font-semibold text-white">{channel.name}</h3>
                            <p className="text-white/80 text-sm">{channel.identifier || 'Não configurado'}</p>
                          </div>
                        </div>
                      </div>
                    </div>

                    {/* Channel Body */}
                    <div className="p-4">
                      {/* Status Badge */}
                      <div className="flex items-center justify-between mb-4">
                        <span className={`inline-flex items-center space-x-1 px-2.5 py-1 rounded-full text-xs font-medium ${StatusBadge.color}`}>
                          <StatusIcon className="w-3.5 h-3.5" />
                          <span>{StatusBadge.label}</span>
                        </span>
                        <span className="text-xs text-slate-500">
                          {channel.provider}
                        </span>
                      </div>

                      {/* Status Message */}
                      {channel.status_message && (
                        <p className="text-sm text-slate-600 mb-4 bg-slate-50 p-2 rounded">
                          {channel.status_message}
                        </p>
                      )}

                      {/* Auto Reply Toggle */}
                      <div className="flex items-center justify-between py-2 border-t border-slate-100">
                        <span className="text-sm text-slate-600">Resposta automática</span>
                        <span className={`text-sm font-medium ${channel.auto_reply_enabled ? 'text-green-600' : 'text-slate-400'}`}>
                          {channel.auto_reply_enabled ? 'Ativada' : 'Desativada'}
                        </span>
                      </div>

                      {/* Actions */}
                      <div className="flex items-center space-x-2 mt-4 pt-4 border-t border-slate-100">
                        <button
                          onClick={() => handleTestConnection(channel.id)}
                          disabled={testingChannel === channel.id}
                          className="flex-1 flex items-center justify-center space-x-1 px-3 py-2 text-sm text-indigo-600 hover:bg-indigo-50 rounded-lg transition-colors disabled:opacity-50"
                        >
                          {testingChannel === channel.id ? (
                            <Loader2 className="w-4 h-4 animate-spin" />
                          ) : (
                            <CheckCircle className="w-4 h-4" />
                          )}
                          <span>Testar</span>
                        </button>
                        <button
                          onClick={() => handleShowInstructions(channel.id)}
                          className="flex-1 flex items-center justify-center space-x-1 px-3 py-2 text-sm text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
                        >
                          <Settings className="w-4 h-4" />
                          <span>Webhook</span>
                        </button>
                        <button
                          onClick={() => handleDeleteChannel(channel.id)}
                          className="p-2 text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                        >
                          <Trash2 className="w-4 h-4" />
                        </button>
                      </div>
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </main>

        {/* Create Channel Modal */}
        {showModal && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="bg-white rounded-xl max-w-lg w-full max-h-[90vh] overflow-y-auto">
              <div className="p-6 border-b border-slate-200">
                <h2 className="text-xl font-semibold text-slate-900">Adicionar Canal</h2>
                <p className="text-slate-600 text-sm mt-1">
                  Configure um novo canal de atendimento
                </p>
              </div>

              <form onSubmit={handleCreateChannel} className="p-6 space-y-4">
                {/* Channel Type */}
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-2">
                    Tipo de Canal
                  </label>
                  <div className="grid grid-cols-2 gap-3">
                    {CHANNEL_TYPES.map((type) => {
                      const Icon = type.icon
                      return (
                        <button
                          key={type.value}
                          type="button"
                          onClick={() => setFormData({
                            ...formData,
                            channel_type: type.value,
                            provider: PROVIDERS[type.value as keyof typeof PROVIDERS]?.[0]?.value || ''
                          })}
                          className={`flex items-center space-x-3 p-3 rounded-lg border-2 transition-colors ${formData.channel_type === type.value
                            ? 'border-indigo-600 bg-indigo-50'
                            : 'border-slate-200 hover:border-slate-300'
                            }`}
                        >
                          <div className={`${type.color} p-2 rounded-lg`}>
                            <Icon className="w-5 h-5 text-white" />
                          </div>
                          <span className="font-medium text-slate-900">{type.label}</span>
                        </button>
                      )
                    })}
                  </div>
                </div>

                {/* Provider */}
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-2">
                    Provedor
                  </label>
                  <select
                    value={formData.provider}
                    onChange={(e) => setFormData({ ...formData, provider: e.target.value })}
                    className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                  >
                    {PROVIDERS[formData.channel_type as keyof typeof PROVIDERS]?.map((provider) => (
                      <option key={provider.value} value={provider.value}>
                        {provider.label}
                      </option>
                    ))}
                  </select>
                </div>

                {/* Name */}
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-2">
                    Nome do Canal
                  </label>
                  <input
                    type="text"
                    value={formData.name}
                    onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                    placeholder="Ex: WhatsApp Principal"
                    className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    required
                  />
                </div>

                {/* Identifier */}
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-2">
                    Número / Identificador
                  </label>
                  <input
                    type="text"
                    value={formData.identifier}
                    onChange={(e) => setFormData({ ...formData, identifier: e.target.value })}
                    placeholder="Ex: +5511999999999"
                    className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                  />
                </div>

                {/* Twilio specific fields */}
                {formData.provider === 'twilio' && (
                  <>
                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-2">
                        Account SID
                      </label>
                      <input
                        type="text"
                        value={formData.account_sid}
                        onChange={(e) => setFormData({ ...formData, account_sid: e.target.value })}
                        placeholder="ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
                        className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 font-mono text-sm"
                        required
                      />
                      <p className="mt-1 text-xs text-slate-500">
                        Encontre no console Twilio → Account Info
                      </p>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-2">
                        Auth Token
                      </label>
                      <input
                        type="password"
                        value={formData.api_token}
                        onChange={(e) => setFormData({ ...formData, api_token: e.target.value })}
                        placeholder="Cole seu Auth Token aqui"
                        className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                        required
                      />
                      <p className="mt-1 text-xs text-slate-500">
                        Encontre no console Twilio → Account Info (clique para revelar)
                      </p>
                    </div>
                  </>
                )}

                {/* Generic API Token (for other providers) */}
                {formData.provider !== 'twilio' && (
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Token de API
                    </label>
                    <input
                      type="password"
                      value={formData.api_token}
                      onChange={(e) => setFormData({ ...formData, api_token: e.target.value })}
                      placeholder="Cole seu token de API aqui"
                      className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                      required
                    />
                    <p className="mt-1 text-xs text-slate-500">
                      Obtenha o token no painel do provedor ({formData.provider})
                    </p>
                  </div>
                )}

                {/* Actions */}
                <div className="flex items-center justify-end space-x-3 pt-4">
                  <button
                    type="button"
                    onClick={() => setShowModal(false)}
                    className="px-4 py-2 text-slate-600 hover:text-slate-900 transition-colors"
                  >
                    Cancelar
                  </button>
                  <button
                    type="submit"
                    disabled={isSubmitting}
                    className="flex items-center space-x-2 px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors disabled:opacity-50"
                  >
                    {isSubmitting && <Loader2 className="w-4 h-4 animate-spin" />}
                    <span>Criar Canal</span>
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}

        {/* Webhook Instructions Modal */}
        {showInstructions && instructions && (
          <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
            <div className="bg-white rounded-xl max-w-2xl w-full max-h-[90vh] overflow-y-auto">
              <div className="p-6 border-b border-slate-200">
                <h2 className="text-xl font-semibold text-slate-900">Configuração de Webhook</h2>
              </div>

              <div className="p-6 space-y-6">
                {/* Webhook URL */}
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-2">
                    URL do Webhook
                  </label>
                  <div className="flex items-center space-x-2">
                    <input
                      type="text"
                      value={instructions.webhook_url}
                      readOnly
                      className="flex-1 px-4 py-2 bg-slate-50 border border-slate-300 rounded-lg text-sm font-mono"
                    />
                    <button
                      onClick={() => copyToClipboard(instructions.webhook_url)}
                      className="p-2 text-slate-600 hover:bg-slate-100 rounded-lg transition-colors"
                    >
                      <Copy className="w-5 h-5" />
                    </button>
                  </div>
                </div>

                {/* Instructions */}
                <div>
                  <label className="block text-sm font-medium text-slate-700 mb-2">
                    Instruções
                  </label>
                  <div className="bg-slate-50 p-4 rounded-lg prose prose-sm max-w-none">
                    <pre className="whitespace-pre-wrap text-sm text-slate-700">
                      {instructions.instructions}
                    </pre>
                  </div>
                </div>

                {/* Close Button */}
                <div className="flex justify-end pt-4">
                  <button
                    onClick={() => {
                      setShowInstructions(null)
                      setInstructions(null)
                    }}
                    className="px-6 py-2 bg-slate-100 text-slate-700 rounded-lg hover:bg-slate-200 transition-colors"
                  >
                    Fechar
                  </button>
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
