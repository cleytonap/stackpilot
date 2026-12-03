'use client'

import { useState, useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import {
  Bot,
  Save,
  ArrowLeft,
  Terminal,
  Loader2,
  Info,
  MessageSquare,
  Shield,
  Clock,
  Zap,
  Menu,
  Database,
  BookOpen
} from 'lucide-react'
import Sidebar from '@/components/Sidebar'

interface AIConfig {
  id: number
  workspace_id: number
  is_enabled: boolean
  assistant_name: string
  tone_of_voice: 'formal' | 'cordial' | 'casual' | 'professional'
  system_prompt: string | null
  business_info: string | null
  action_policies: Record<string, string> | null
  limits: Record<string, any> | null
  fallback_message: string | null
  fallback_notify_email: string | null
  handoff_keywords: string[] | null
  handoff_message: string | null
  greeting_message: string | null
  out_of_hours_message: string | null
}

const TONE_OPTIONS = [
  { value: 'formal', label: 'Formal', description: 'Linguagem profissional e respeitosa' },
  { value: 'cordial', label: 'Cordial', description: 'Amigável mas profissional' },
  { value: 'casual', label: 'Casual', description: 'Descontraído e informal' },
  { value: 'professional', label: 'Executivo', description: 'Direto e objetivo' },
]

const DEFAULT_ACTION_POLICIES = {
  'default_read': 'auto',
  'default_create': 'confirm',
  'default_modify': 'confirm',
  'default_delete': 'blocked',
}

const DEFAULT_LIMITS = {
  max_payment_amount: 1000,
  daily_actions_limit: 50,
  require_customer_match: false,
}

export default function AIConfigPage() {
  const router = useRouter()
  const { token, isAuthenticated, isLoading: authLoading } = useAuth()

  const [config, setConfig] = useState<AIConfig | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(true)

  // Form state
  const [formData, setFormData] = useState({
    assistant_name: 'Assistente',
    tone_of_voice: 'cordial',
    system_prompt: '',
    business_info: '',
    fallback_message: 'Vou verificar com a equipe e retorno em breve!',
    fallback_notify_email: '',
    handoff_keywords: '',
    handoff_message: 'Um momento, vou transferir para nossa equipe!',
    greeting_message: '',
    out_of_hours_message: '',
    max_payment_amount: 1000,
    require_customer_match: false,
  })

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login')
    }
  }, [isAuthenticated, authLoading, router])

  useEffect(() => {
    if (token) {
      loadConfig()
    }
  }, [token])

  const loadConfig = async () => {
    if (!token) return
    setIsLoading(true)
    setError('')

    try {
      const data = await api.channels.getAIConfig(token)
      setConfig(data)

      // Populate form
      setFormData({
        assistant_name: data.assistant_name || 'Assistente',
        tone_of_voice: data.tone_of_voice || 'cordial',
        system_prompt: data.system_prompt || '',
        business_info: data.business_info || '',
        fallback_message: data.fallback_message || 'Vou verificar com a equipe e retorno em breve!',
        fallback_notify_email: data.fallback_notify_email || '',
        handoff_keywords: (data.handoff_keywords || []).join(', '),
        handoff_message: data.handoff_message || 'Um momento, vou transferir para nossa equipe!',
        greeting_message: data.greeting_message || '',
        out_of_hours_message: data.out_of_hours_message || '',
        max_payment_amount: data.limits?.max_payment_amount || 1000,
        require_customer_match: data.limits?.require_customer_match || false,
      })
    } catch (err: any) {
      setError(err.message || 'Falha ao carregar configuração')
    } finally {
      setIsLoading(false)
    }
  }

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!token) return

    setIsSaving(true)
    setError('')
    setSuccessMessage('')

    try {
      const payload = {
        assistant_name: formData.assistant_name,
        tone_of_voice: formData.tone_of_voice,
        system_prompt: formData.system_prompt || null,
        business_info: formData.business_info || null,
        fallback_message: formData.fallback_message || null,
        fallback_notify_email: formData.fallback_notify_email || null,
        handoff_keywords: formData.handoff_keywords
          ? formData.handoff_keywords.split(',').map(k => k.trim()).filter(k => k)
          : null,
        handoff_message: formData.handoff_message || null,
        greeting_message: formData.greeting_message || null,
        out_of_hours_message: formData.out_of_hours_message || null,
        action_policies: DEFAULT_ACTION_POLICIES,
        limits: {
          max_payment_amount: formData.max_payment_amount,
          daily_actions_limit: 50,
          require_customer_match: formData.require_customer_match,
        },
      }

      await api.channels.updateAIConfig(token, payload)
      setSuccessMessage('Configuração salva com sucesso!')

      setTimeout(() => setSuccessMessage(''), 3000)
    } catch (err: any) {
      setError(err.message || 'Falha ao salvar configuração')
    } finally {
      setIsSaving(false)
    }
  }

  const handleToggleAI = async () => {
    if (!token || !config) return

    try {
      const newState = !config.is_enabled
      await api.channels.toggleAI(token, newState)
      setConfig({ ...config, is_enabled: newState })
    } catch (err: any) {
      alert(`Erro: ${err.message}`)
    }
  }

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto"></div>
          <p className="mt-4 text-slate-600 font-medium">Carregando configuração...</p>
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
              <button
                onClick={() => router.push('/channels')}
                className="p-2 hover:bg-slate-100 rounded-lg transition-colors"
              >
                <ArrowLeft className="w-5 h-5 text-slate-600" />
              </button>
              <div className="flex items-center space-x-2">
                <div className="bg-indigo-600 p-1.5 rounded-lg">
                  <Bot className="w-4 h-4 text-white" />
                </div>
                <h1 className="text-lg font-bold text-slate-900">Configuração da IA</h1>
              </div>
            </div>

            {/* AI Toggle */}
            <div className="flex items-center space-x-3">
              <span className="text-sm text-slate-600">IA</span>
              <button
                onClick={handleToggleAI}
                className={`relative w-12 h-6 rounded-full transition-colors ${config?.is_enabled ? 'bg-green-500' : 'bg-slate-300'
                  }`}
              >
                <span
                  className={`absolute top-1 w-4 h-4 bg-white rounded-full transition-transform ${config?.is_enabled ? 'left-7' : 'left-1'
                    }`}
                />
              </button>
              <span className={`text-sm font-medium ${config?.is_enabled ? 'text-green-600' : 'text-slate-400'}`}>
                {config?.is_enabled ? 'Ativada' : 'Desativada'}
              </span>
            </div>
          </div>
        </header>

        {/* Main Content - Scrollable */}
        <main className="flex-1 overflow-y-auto">
          <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
            {error && (
              <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
                {typeof error === 'string' ? error : 'Erro ao carregar configuração'}
              </div>
            )}

            {successMessage && (
              <div className="mb-6 p-4 bg-green-50 border border-green-200 rounded-lg text-green-700">
                {successMessage}
              </div>
            )}

            <form onSubmit={handleSave} className="space-y-8">
              {/* Identity Section */}
              <section className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="p-6 border-b border-slate-200 bg-slate-50">
                  <div className="flex items-center space-x-3">
                    <Bot className="w-5 h-5 text-indigo-600" />
                    <h2 className="text-lg font-semibold text-slate-900">Identidade do Assistente</h2>
                  </div>
                </div>

                <div className="p-6 space-y-6">
                  {/* Assistant Name */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Nome do Assistente
                    </label>
                    <input
                      type="text"
                      value={formData.assistant_name}
                      onChange={(e) => setFormData({ ...formData, assistant_name: e.target.value })}
                      placeholder="Ex: Maria, Assistente, Atendente"
                      className="w-full max-w-md px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                  </div>

                  {/* Tone of Voice */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-3">
                      Tom de Voz
                    </label>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                      {TONE_OPTIONS.map((tone) => (
                        <button
                          key={tone.value}
                          type="button"
                          onClick={() => setFormData({ ...formData, tone_of_voice: tone.value })}
                          className={`p-4 rounded-lg border-2 text-left transition-colors ${formData.tone_of_voice === tone.value
                            ? 'border-indigo-600 bg-indigo-50'
                            : 'border-slate-200 hover:border-slate-300'
                            }`}
                        >
                          <span className="block font-medium text-slate-900">{tone.label}</span>
                          <span className="block text-xs text-slate-500 mt-1">{tone.description}</span>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </section>

              {/* Instructions Section */}
              <section className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="p-6 border-b border-slate-200 bg-slate-50">
                  <div className="flex items-center space-x-3">
                    <MessageSquare className="w-5 h-5 text-indigo-600" />
                    <h2 className="text-lg font-semibold text-slate-900">Instruções Personalizadas</h2>
                  </div>
                </div>

                <div className="p-6 space-y-6">
                  {/* System Prompt */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Instruções para a IA
                    </label>
                    <textarea
                      value={formData.system_prompt}
                      onChange={(e) => setFormData({ ...formData, system_prompt: e.target.value })}
                      placeholder="Ex: Você é assistente da Pousada Sol Nascente. Seja sempre cordial. Check-in às 14h, check-out às 12h. Para novas reservas, direcione para pousada.com/reservar"
                      rows={5}
                      className="w-full px-4 py-3 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                    <p className="mt-2 text-xs text-slate-500 flex items-start space-x-1">
                      <Info className="w-4 h-4 flex-shrink-0 mt-0.5" />
                      <span>Descreva como a IA deve se comportar, regras do seu negócio e o que ela pode ou não fazer.</span>
                    </p>
                  </div>

                  {/* Business Info */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Informações do Negócio (FAQ)
                    </label>
                    <textarea
                      value={formData.business_info}
                      onChange={(e) => setFormData({ ...formData, business_info: e.target.value })}
                      placeholder="Ex:
- Horário de funcionamento: 8h às 18h
- Endereço: Rua das Flores, 123
- WiFi: rede 'Empresa' senha 'bemvindo2024'
- Formas de pagamento: Pix, cartão, boleto"
                      rows={5}
                      className="w-full px-4 py-3 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                    <p className="mt-2 text-xs text-slate-500">
                      Informações que a IA pode usar para responder perguntas frequentes.
                    </p>
                  </div>

                  {/* Greeting Message */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Mensagem de Boas-vindas (opcional)
                    </label>
                    <input
                      type="text"
                      value={formData.greeting_message}
                      onChange={(e) => setFormData({ ...formData, greeting_message: e.target.value })}
                      placeholder="Ex: Olá! Sou a assistente virtual. Como posso ajudar?"
                      className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                  </div>
                </div>
              </section>

              {/* Security Section */}
              <section className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="p-6 border-b border-slate-200 bg-slate-50">
                  <div className="flex items-center space-x-3">
                    <Shield className="w-5 h-5 text-indigo-600" />
                    <h2 className="text-lg font-semibold text-slate-900">Segurança e Limites</h2>
                  </div>
                </div>

                <div className="p-6 space-y-6">
                  {/* Max Payment Amount */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Valor máximo por cobrança (R$)
                    </label>
                    <input
                      type="number"
                      value={formData.max_payment_amount}
                      onChange={(e) => setFormData({ ...formData, max_payment_amount: parseFloat(e.target.value) || 0 })}
                      min={0}
                      step={100}
                      className="w-full max-w-xs px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                    <p className="mt-2 text-xs text-slate-500">
                      A IA não criará cobranças acima deste valor automaticamente.
                    </p>
                  </div>

                  {/* Require Customer Match */}
                  <div className="flex items-start space-x-3">
                    <input
                      type="checkbox"
                      id="require_match"
                      checked={formData.require_customer_match}
                      onChange={(e) => setFormData({ ...formData, require_customer_match: e.target.checked })}
                      className="mt-1 w-4 h-4 text-indigo-600 border-slate-300 rounded focus:ring-indigo-500"
                    />
                    <div>
                      <label htmlFor="require_match" className="text-sm font-medium text-slate-700">
                        Exigir identificação do cliente
                      </label>
                      <p className="text-xs text-slate-500 mt-1">
                        A IA só executará ações se conseguir identificar o contato como cliente no sistema.
                      </p>
                    </div>
                  </div>

                  {/* Action Policies Info */}
                  <div className="bg-slate-50 p-4 rounded-lg">
                    <h4 className="text-sm font-medium text-slate-700 mb-2">Políticas de Ação</h4>
                    <ul className="text-xs text-slate-600 space-y-1">
                      <li className="flex items-center space-x-2">
                        <span className="w-2 h-2 bg-green-500 rounded-full"></span>
                        <span><strong>Consultas:</strong> Executadas automaticamente</span>
                      </li>
                      <li className="flex items-center space-x-2">
                        <span className="w-2 h-2 bg-yellow-500 rounded-full"></span>
                        <span><strong>Criações:</strong> Pedem confirmação do contato</span>
                      </li>
                      <li className="flex items-center space-x-2">
                        <span className="w-2 h-2 bg-orange-500 rounded-full"></span>
                        <span><strong>Alterações:</strong> Pedem confirmação do contato</span>
                      </li>
                      <li className="flex items-center space-x-2">
                        <span className="w-2 h-2 bg-red-500 rounded-full"></span>
                        <span><strong>Exclusões:</strong> Bloqueadas por segurança</span>
                      </li>
                    </ul>
                  </div>
                </div>
              </section>

              {/* Data Sources Section */}
              <section className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="p-6 border-b border-slate-200 bg-slate-50">
                  <div className="flex items-center space-x-3">
                    <Database className="w-5 h-5 text-indigo-600" />
                    <h2 className="text-lg font-semibold text-slate-900">Fontes de Dados para IA</h2>
                  </div>
                </div>

                <div className="p-6 space-y-6">
                  <p className="text-sm text-slate-600">
                    A IA de atendimento pode consultar as seguintes integrações para responder seus clientes:
                  </p>

                  {/* Available for Bot */}
                  <div className="space-y-3">
                    <h3 className="text-sm font-medium text-slate-700">✅ Disponíveis para o Bot</h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {[
                        { name: 'Asaas', desc: 'Consultar clientes, cobranças, saldo', actions: ['Consultar', 'Criar cobrança'] },
                        { name: 'Google Calendar', desc: 'Verificar agenda, disponibilidade', actions: ['Consultar', 'Agendar'] },
                        { name: 'RD Station CRM', desc: 'Buscar dados de contatos', actions: ['Consultar'] },
                      ].map((int) => (
                        <div key={int.name} className="p-4 border border-green-200 bg-green-50 rounded-lg">
                          <div className="flex items-center justify-between">
                            <span className="font-medium text-slate-900">{int.name}</span>
                            <span className="text-xs bg-green-100 text-green-700 px-2 py-0.5 rounded-full">Atendimento</span>
                          </div>
                          <p className="text-xs text-slate-600 mt-1">{int.desc}</p>
                          <div className="flex flex-wrap gap-1 mt-2">
                            {int.actions.map((a) => (
                              <span key={a} className="text-xs bg-white px-2 py-0.5 rounded border border-slate-200">{a}</span>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Internal Only */}
                  <div className="space-y-3">
                    <h3 className="text-sm font-medium text-slate-700">🔒 Apenas Gestão Interna</h3>
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {[
                        { name: 'SendGrid (Email)', desc: 'Envio de emails' },
                        { name: 'Slack', desc: 'Notificações internas' },
                        { name: 'PagBank / MercadoPago', desc: 'Outras formas de pagamento' },
                        { name: 'RD Station Marketing', desc: 'Automações de marketing' },
                      ].map((int) => (
                        <div key={int.name} className="p-4 border border-slate-200 bg-slate-50 rounded-lg">
                          <div className="flex items-center justify-between">
                            <span className="font-medium text-slate-900">{int.name}</span>
                            <span className="text-xs bg-slate-200 text-slate-600 px-2 py-0.5 rounded-full">Interno</span>
                          </div>
                          <p className="text-xs text-slate-500 mt-1">{int.desc}</p>
                        </div>
                      ))}
                    </div>
                    <p className="text-xs text-slate-500 mt-2">
                      Estas integrações são usadas apenas no painel web, não no atendimento automatizado.
                    </p>
                  </div>

                  {/* Knowledge Base Link */}
                  <div className="p-4 border border-amber-200 bg-amber-50 rounded-lg">
                    <div className="flex items-start space-x-3">
                      <BookOpen className="w-5 h-5 text-amber-600 flex-shrink-0 mt-0.5" />
                      <div>
                        <p className="font-medium text-slate-900">Base de Conhecimento</p>
                        <p className="text-sm text-slate-600 mt-1">
                          Além das integrações, você pode enviar documentos (PDF, Excel, TXT) para a IA consultar.
                        </p>
                        <button
                          type="button"
                          onClick={() => router.push('/channels/knowledge')}
                          className="mt-2 text-sm text-amber-700 hover:text-amber-800 font-medium"
                        >
                          Gerenciar documentos →
                        </button>
                      </div>
                    </div>
                  </div>
                </div>
              </section>

              {/* Fallback Section */}
              <section className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <div className="p-6 border-b border-slate-200 bg-slate-50">
                  <div className="flex items-center space-x-3">
                    <Zap className="w-5 h-5 text-indigo-600" />
                    <h2 className="text-lg font-semibold text-slate-900">Fallback e Handoff</h2>
                  </div>
                </div>

                <div className="p-6 space-y-6">
                  {/* Fallback Message */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Mensagem de Fallback
                    </label>
                    <input
                      type="text"
                      value={formData.fallback_message}
                      onChange={(e) => setFormData({ ...formData, fallback_message: e.target.value })}
                      placeholder="Ex: Vou verificar com a equipe e retorno em breve!"
                      className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                    <p className="mt-2 text-xs text-slate-500">
                      Usada quando a IA não sabe responder.
                    </p>
                  </div>

                  {/* Notify Email */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Email para notificação (opcional)
                    </label>
                    <input
                      type="email"
                      value={formData.fallback_notify_email}
                      onChange={(e) => setFormData({ ...formData, fallback_notify_email: e.target.value })}
                      placeholder="Ex: contato@empresa.com"
                      className="w-full max-w-md px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                  </div>

                  {/* Handoff Keywords */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Palavras-chave para transferir (separadas por vírgula)
                    </label>
                    <input
                      type="text"
                      value={formData.handoff_keywords}
                      onChange={(e) => setFormData({ ...formData, handoff_keywords: e.target.value })}
                      placeholder="Ex: falar com atendente, humano, pessoa real"
                      className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                    <p className="mt-2 text-xs text-slate-500">
                      Quando o contato usar essas palavras, a conversa será transferida para atendimento humano.
                    </p>
                  </div>

                  {/* Handoff Message */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Mensagem de transferência
                    </label>
                    <input
                      type="text"
                      value={formData.handoff_message}
                      onChange={(e) => setFormData({ ...formData, handoff_message: e.target.value })}
                      placeholder="Ex: Um momento, vou transferir para nossa equipe!"
                      className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                  </div>

                  {/* Out of Hours Message */}
                  <div>
                    <label className="block text-sm font-medium text-slate-700 mb-2">
                      Mensagem fora do horário (opcional)
                    </label>
                    <input
                      type="text"
                      value={formData.out_of_hours_message}
                      onChange={(e) => setFormData({ ...formData, out_of_hours_message: e.target.value })}
                      placeholder="Ex: Nosso atendimento é das 8h às 18h. Retornaremos em breve!"
                      className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                    />
                  </div>
                </div>
              </section>

              {/* Save Button */}
              <div className="flex justify-end">
                <button
                  type="submit"
                  disabled={isSaving}
                  className="flex items-center space-x-2 px-6 py-3 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors disabled:opacity-50"
                >
                  {isSaving ? (
                    <Loader2 className="w-5 h-5 animate-spin" />
                  ) : (
                    <Save className="w-5 h-5" />
                  )}
                  <span>Salvar Configuração</span>
                </button>
              </div>
            </form>
          </div>
        </main>
      </div>
    </div>
  )
}
