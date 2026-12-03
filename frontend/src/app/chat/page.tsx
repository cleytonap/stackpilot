'use client'

import { useState, useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { api, APIError } from '@/lib/api'
import { Send, Bot, User as UserIcon, Sparkles, Trash2, AlertCircle, Menu, MessageSquare, Bug } from 'lucide-react'
import { ChatMessage } from '@/types/chat'
import ReactMarkdown from 'react-markdown'
import Sidebar from '@/components/Sidebar'
import { useTranslation } from '@/contexts/I18nContext'
import { useStreamingChat, ExecutionStep, StreamingResponse } from '@/hooks/useStreamingChat'
import ExecutionStatus from '@/components/chat/ExecutionStatus'

// Extended message type with optional verification data
interface ExtendedMessage extends ChatMessage {
  verification?: {
    is_verified: boolean
    confidence_score: number
    warnings: string[]
    providers_used: string[]
  }
  provenance?: {
    badges: Array<{ provider: string; actions: string[]; icon: string; label: string }>
    warnings: Array<{ type: string; message: string; icon: string }>
    confidence: number
    verified: boolean
  }
  debugSteps?: ExecutionStep[] // Store debug steps with the message
}

export default function ChatPage() {
  const router = useRouter()
  const { token, user, isAuthenticated, isLoading: authLoading } = useAuth()
  
  const [messages, setMessages] = useState<ExtendedMessage[]>([])
  const [input, setInput] = useState('')
  const [isLoading, setIsLoading] = useState(false)
  const [isSending, setIsSending] = useState(false)
  const [error, setError] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [debugMode, setDebugMode] = useState(false)
  const { t } = useTranslation()
  
  // Streaming hook
  const { isStreaming, steps, sendMessage: sendStreamingMessage, reset: resetStreaming } = useStreamingChat()
  
  // Check if user is admin
  const isAdmin = user?.is_superuser || false
  
  const messagesEndRef = useRef<HTMLDivElement>(null)
  const textareaRef = useRef<HTMLTextAreaElement>(null)
  const nextTempIdRef = useRef(-1)

  const getNextTempId = () => {
    const nextId = nextTempIdRef.current
    nextTempIdRef.current -= 1
    return nextId
  }

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login')
    }
  }, [isAuthenticated, authLoading, router])

  useEffect(() => {
    if (token) {
      loadHistory()
    }
  }, [token])

  useEffect(() => {
    scrollToBottom()
  }, [messages])
  
  // Check screen size for sidebar
  useEffect(() => {
    const handleResize = () => {
      if (window.innerWidth < 1024) {
        setSidebarOpen(false)
      }
    }
    handleResize()
    window.addEventListener('resize', handleResize)
    return () => window.removeEventListener('resize', handleResize)
  }, [])

  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }

  // Auto-scroll when streaming starts or steps update
  useEffect(() => {
    if (isStreaming || steps.length > 0) {
      scrollToBottom()
    }
  }, [isStreaming, steps])

  const loadHistory = async () => {
    if (!token) return
    
    setIsLoading(true)
    setError('')
    
    try {
      const data = await api.chat.getHistory(token)
      setMessages(data.messages)
    } catch (err: any) {
      console.error('Error loading history:', err)
      // Don't show error for empty history
    } finally {
      setIsLoading(false)
    }
  }

  const handleSend = async (e: React.FormEvent) => {
    e.preventDefault()
    
    if (!token || !input.trim() || isSending) return
    
    const userMessage = input.trim()
    setInput('')
    setError('')
    setIsSending(true)
    resetStreaming()
    
    // Reset textarea height
    if (textareaRef.current) {
      textareaRef.current.style.height = 'auto'
    }
    
    // Add user message immediately (with temporary ID)
    const tempUserMessage: ExtendedMessage = {
      id: getNextTempId(), // Guaranteed unique local ID
      role: 'user',
      content: userMessage,
      created_at: new Date().toISOString()
    }
    setMessages(prev => [...prev, tempUserMessage])
    
    try {
      // Try streaming endpoint first
      const streamingResponse = await sendStreamingMessage(userMessage, token)
      
      if (streamingResponse) {
        // Success with streaming - add assistant message with verification data and debug steps
        const assistantMessage: ExtendedMessage = {
          id: getNextTempId(),
          role: 'assistant',
          content: streamingResponse.content,
          created_at: new Date().toISOString(),
          verification: streamingResponse.verification,
          provenance: streamingResponse.provenance,
          debugSteps: streamingResponse.debug?.execution_log || steps // Save debug steps
        }
        setMessages(prev => [
          ...prev.filter(m => m.id !== tempUserMessage.id),
          tempUserMessage,
          assistantMessage
        ])
      } else {
        // Streaming cancelled or returned null - don't add message
        setMessages(prev => prev.filter(m => m.id !== tempUserMessage.id))
        setInput(userMessage)
      }
    } catch (err: any) {
      // Client errors (4xx) are definitive — skip fallback to avoid a duplicate request
      if (err instanceof APIError && err.status >= 400 && err.status < 500) {
        setError(err.message || t('chat.errorProcessing'))
        setMessages(prev => prev.filter((m: any) => m.id !== tempUserMessage.id))
        setInput(userMessage)
        return
      }

      // Transient errors — fallback to regular endpoint
      console.log('Streaming failed, falling back to regular endpoint:', err.message)
      try {
        const response = await api.chat.sendMessage(token, userMessage)
        setMessages(prev => [
          ...prev.filter((m: any) => m.id !== tempUserMessage.id),
          response.user_message,
          response.assistant_message
        ])
      } catch (fallbackErr: any) {
        setError(fallbackErr.message || t('chat.errorProcessing'))
        setMessages(prev => prev.filter((m: any) => m.id !== tempUserMessage.id))
        setInput(userMessage)
      }
    } finally {
      setIsSending(false)
    }
  }

  const handleClearHistory = async () => {
    if (!token || !confirm(t('chat.clearHistoryConfirm'))) return
    
    try {
      await api.chat.clearHistory(token)
      setMessages([])
    } catch (err: any) {
      setError(err.message || t('errors.generic'))
    }
  }

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault()
      handleSend(e)
    }
  }

  const handleInputChange = (e: React.ChangeEvent<HTMLTextAreaElement>) => {
    setInput(e.target.value)
    
    // Auto-resize textarea
    e.target.style.height = 'auto'
    e.target.style.height = Math.min(e.target.scrollHeight, 200) + 'px'
  }

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto"></div>
          <p className="mt-4 text-slate-600 font-medium">{t('common.loading')}</p>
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
          <div className="px-4 sm:px-6 h-14 flex justify-between items-center">
            <div className="flex items-center space-x-3">
              {/* Mobile menu button */}
              <button
                onClick={() => setSidebarOpen(!sidebarOpen)}
                className="lg:hidden p-2 rounded-lg hover:bg-slate-100 transition-colors"
              >
                <Menu className="w-5 h-5 text-slate-600" />
              </button>
              <div className="flex items-center space-x-2">
                <div className="bg-gradient-to-br from-indigo-600 to-purple-600 p-1.5 rounded-lg">
                  <MessageSquare className="w-4 h-4 text-white" />
                </div>
                <h1 className="text-lg font-bold text-slate-900">{t('sidebar.newChat')}</h1>
              </div>
            </div>
            
            <div className="flex items-center space-x-2">
              {/* Debug mode toggle for admins */}
              {isAdmin && (
                <button
                  onClick={() => setDebugMode(!debugMode)}
                  className={`text-sm transition-colors flex items-center space-x-1 px-2 py-1.5 rounded-lg ${
                    debugMode 
                      ? 'text-amber-600 bg-amber-50' 
                      : 'text-slate-500 hover:text-amber-600 hover:bg-amber-50'
                  }`}
                  title="Debug Mode"
                >
                  <Bug className="w-4 h-4" />
                  <span className="hidden sm:inline">Debug</span>
                </button>
              )}
              {messages.length > 0 && (
                <button
                  onClick={handleClearHistory}
                  className="text-sm text-slate-500 hover:text-red-600 transition-colors flex items-center space-x-1 px-2 py-1.5 rounded-lg hover:bg-red-50"
                  title={t('chat.clearHistory')}
                >
                  <Trash2 className="w-4 h-4" />
                  <span className="hidden sm:inline">{t('chat.clear')}</span>
                </button>
              )}
            </div>
          </div>
        </header>

        {/* Messages Area */}
        <div className="flex-1 overflow-y-auto overflow-x-hidden">
          <div className="max-w-3xl mx-auto px-3 sm:px-4 py-4 sm:py-6">
            {messages.length === 0 ? (
              <EmptyState onSuggestionClick={(suggestion) => setInput(suggestion)} />
            ) : (
              <div className="space-y-6">
                {messages.map((message) => (
                  <MessageBubble key={message.id} message={message} isAdmin={debugMode} />
                ))}
                {/* Streaming status indicator */}
                {isStreaming && steps.length > 0 && (
                  <div className="flex justify-start animate-fadeIn">
                    <div className="flex items-start space-x-3 w-full max-w-[95%] sm:max-w-[85%]">
                      <div className="flex-shrink-0 w-8 h-8 rounded-full bg-gradient-to-br from-indigo-600 to-purple-600 text-white flex items-center justify-center">
                        <Bot className="w-4 h-4" />
                      </div>
                      <div className="flex-1">
                        <ExecutionStatus 
                          steps={steps} 
                          isComplete={false} 
                          isAdmin={debugMode}
                        />
                      </div>
                    </div>
                  </div>
                )}
                {isSending && !isStreaming && <TypingIndicator />}
              </div>
            )}
            <div ref={messagesEndRef} />
          </div>
        </div>

        {/* Error Message */}
        {error && (
          <div className="max-w-3xl mx-auto px-4 pb-2">
            <div className="bg-red-50 border border-red-100 text-red-600 p-3 rounded-lg flex items-start text-sm">
              <AlertCircle className="w-4 h-4 mr-2 mt-0.5 flex-shrink-0" />
              <p>{error}</p>
            </div>
          </div>
        )}

        {/* Contextual Suggestions */}
        {messages.length > 0 && !isSending && (
          <ContextualSuggestions 
            messages={messages} 
            onSuggestionClick={(suggestion) => setInput(suggestion)}
            disabled={isSending}
          />
        )}

        {/* Input Area */}
        <div className="bg-white border-t border-slate-200 flex-shrink-0 safe-area-bottom">
          <div className="max-w-3xl mx-auto px-3 sm:px-4 py-2 sm:py-3">
            <form onSubmit={handleSend} className="relative">
              <textarea
                ref={textareaRef}
                value={input}
                onChange={handleInputChange}
                onKeyDown={handleKeyDown}
                placeholder={t('chat.placeholder')}
                className="w-full px-3 sm:px-4 py-3 pr-12 border border-slate-200 rounded-xl resize-none focus:outline-none focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 text-slate-900 placeholder:text-slate-400 text-base"
                style={{ minHeight: '48px', maxHeight: '150px' }}
                disabled={isSending}
                rows={1}
              />
              <button
                type="submit"
                disabled={!input.trim() || isSending}
                className="absolute right-2 bottom-2 p-2.5 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 active:bg-indigo-800 transition-all disabled:opacity-40 disabled:cursor-not-allowed"
              >
                <Send className="w-5 h-5" />
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  )
}

// Prompt suggestions data
const PROMPT_SUGGESTIONS = [
  {
    category: "📊 Consultas",
    prompts: [
      "Qual o saldo da minha conta no Asaas?",
      "Liste meus últimos 5 clientes",
      "Mostre as cobranças pendentes",
      "Quais são as faturas em aberto?"
    ]
  },
  {
    category: "➕ Criar",
    prompts: [
      "Crie um cliente João Silva CPF 12345678901",
      "Gere uma cobrança PIX de R$100 para o cliente cus_xxx vencendo em 2024-12-31"
    ]
  },
  {
    category: "📈 Análises",
    prompts: [
      "Quantos clientes tenho cadastrados?",
      "Qual o total de cobranças pagas este mês?"
    ]
  }
]

// Empty State Component
function EmptyState({ onSuggestionClick }: { onSuggestionClick: (suggestion: string) => void }) {
  return (
    <div className="text-center py-6 sm:py-8 px-2">
      <div className="inline-flex items-center justify-center w-14 h-14 sm:w-16 sm:h-16 rounded-full bg-gradient-to-br from-indigo-100 to-purple-100 mb-4">
        <Sparkles className="w-7 h-7 sm:w-8 sm:h-8 text-indigo-600" />
      </div>
      <h3 className="text-lg sm:text-xl font-semibold text-slate-900 mb-2">Bem-vindo ao StackPilot!</h3>
      <p className="text-sm sm:text-base text-slate-600 max-w-md mx-auto mb-6">
        Faça perguntas em português e receba dados das suas APIs. Toque em uma sugestão:
      </p>
      
      <div className="max-w-2xl mx-auto space-y-3 sm:space-y-4">
        {PROMPT_SUGGESTIONS.map((group, groupIndex) => (
          <div key={groupIndex} className="bg-white rounded-xl border border-slate-200 p-3 sm:p-4 text-left">
            <h4 className="font-semibold text-slate-700 mb-2 sm:mb-3 text-sm">
              {group.category}
            </h4>
            <div className="flex flex-wrap gap-1.5 sm:gap-2">
              {group.prompts.map((prompt, promptIndex) => (
                <button
                  key={promptIndex}
                  onClick={() => onSuggestionClick(prompt)}
                  className="text-xs sm:text-sm px-2.5 sm:px-3 py-1.5 sm:py-2 bg-slate-50 hover:bg-indigo-50 active:bg-indigo-100 text-slate-700 hover:text-indigo-700 rounded-lg border border-slate-200 hover:border-indigo-200 transition-all text-left"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        ))}
      </div>
      
      <p className="text-xs text-slate-500 mt-6 px-4">
        💡 Certifique-se de ter cadastrado suas credenciais de API em <span className="font-medium">Integrações</span> primeiro!
      </p>
    </div>
  )
}

// Message Bubble Component
function MessageBubble({ message, isAdmin = false }: { message: ExtendedMessage; isAdmin?: boolean }) {
  const isUser = message.role === 'user'
  
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} animate-fadeIn`}>
      <div className={`flex max-w-[95%] sm:max-w-[85%] md:max-w-[80%] ${isUser ? 'flex-row-reverse' : 'flex-row'} items-start gap-2 sm:gap-3`}>
        {/* Avatar - hidden on very small screens for user */}
        <div className={`flex-shrink-0 w-7 h-7 sm:w-8 sm:h-8 rounded-full flex items-center justify-center ${isUser ? 'hidden sm:flex' : 'flex'} ${
          isUser 
            ? 'bg-indigo-100 text-indigo-600' 
            : 'bg-gradient-to-br from-indigo-600 to-purple-600 text-white'
        }`}>
          {isUser ? <UserIcon className="w-3.5 h-3.5 sm:w-4 sm:h-4" /> : <Bot className="w-3.5 h-3.5 sm:w-4 sm:h-4" />}
        </div>
        
        {/* Message Content */}
        <div className="flex-1 min-w-0">
          <div className={`rounded-2xl px-3 py-2.5 sm:px-4 sm:py-3 ${
            isUser 
              ? 'bg-indigo-600 text-white' 
              : 'bg-white border border-slate-200 text-slate-900'
          }`}>
            {isUser ? (
              <p className="text-sm whitespace-pre-wrap break-words leading-relaxed">
                {message.content}
              </p>
            ) : (
              <>
                <div className="text-sm prose prose-sm prose-slate max-w-none prose-p:my-1 prose-ul:my-1 prose-ol:my-1 prose-li:my-0 prose-strong:text-slate-900 prose-code:bg-slate-100 prose-code:px-1 prose-code:rounded prose-code:text-indigo-600 prose-code:before:content-none prose-code:after:content-none overflow-x-auto">
                  <ReactMarkdown>{message.content}</ReactMarkdown>
                </div>
                {/* Verification badges for assistant messages */}
                {message.provenance && message.provenance.badges && message.provenance.badges.length > 0 && (
                  <div className="mt-3 pt-3 border-t border-slate-100">
                    <div className="flex flex-wrap gap-1.5">
                      {message.provenance.badges.map((badge, idx) => (
                        <span 
                          key={idx}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs bg-green-50 text-green-700 border border-green-200"
                        >
                          <span>{badge.icon}</span>
                          <span>{badge.label}</span>
                        </span>
                      ))}
                      {message.verification?.is_verified && (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs bg-blue-50 text-blue-700 border border-blue-200">
                          ✓ Verificado
                        </span>
                      )}
                    </div>
                    {/* Admin debug info - basic */}
                    {isAdmin && message.verification && (
                      <div className="mt-2 text-xs text-slate-500">
                        <span>Confiança: {Math.round((message.verification.confidence_score || 0) * 100)}%</span>
                        {message.verification.providers_used && message.verification.providers_used.length > 0 && (
                          <span className="ml-2">• APIs: {message.verification.providers_used.join(', ')}</span>
                        )}
                      </div>
                    )}
                  </div>
                )}
                {/* Admin debug log - detailed execution steps */}
                {isAdmin && message.debugSteps && message.debugSteps.length > 0 && (
                  <div className="mt-3">
                    <ExecutionStatus 
                      steps={message.debugSteps} 
                      isComplete={true} 
                      isAdmin={true}
                    />
                  </div>
                )}
              </>
            )}
          </div>
          <p className={`text-xs text-slate-400 mt-1 ${isUser ? 'text-right' : 'text-left'}`}>
            {new Date(message.created_at).toLocaleTimeString('pt-BR', { 
              hour: '2-digit', 
              minute: '2-digit' 
            })}
          </p>
        </div>
      </div>
    </div>
  )
}

// Typing Indicator Component
function TypingIndicator() {
  return (
    <div className="flex justify-start animate-fadeIn">
      <div className="flex items-start space-x-3">
        <div className="flex-shrink-0 w-8 h-8 rounded-full bg-gradient-to-br from-indigo-600 to-purple-600 text-white flex items-center justify-center">
          <Bot className="w-4 h-4" />
        </div>
        <div className="bg-white border border-slate-200 rounded-2xl px-4 py-3">
          <div className="flex space-x-1">
            <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '0ms' }}></div>
            <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '150ms' }}></div>
            <div className="w-2 h-2 bg-slate-400 rounded-full animate-bounce" style={{ animationDelay: '300ms' }}></div>
          </div>
        </div>
      </div>
    </div>
  )
}

// Contextual suggestions based on last message
const CONTEXTUAL_SUGGESTIONS: Record<string, string[]> = {
  customers: [
    "Mostre os detalhes desse cliente",
    "Crie uma cobrança para este cliente",
    "Liste as cobranças deste cliente"
  ],
  payments: [
    "Mostre cobranças pendentes",
    "Qual o total recebido este mês?",
    "Liste cobranças vencidas"
  ],
  balance: [
    "Liste os últimos pagamentos recebidos",
    "Mostre cobranças a receber",
    "Qual foi a receita da última semana?"
  ],
  invoices: [
    "Mostre faturas pendentes",
    "Qual o total de faturas pagas?",
    "Liste faturas deste mês"
  ],
  created_customer: [
    "Criar uma cobrança para este novo cliente",
    "Listar todos os clientes",
    "Cadastrar outro cliente"
  ],
  created_payment: [
    "Verificar status desta cobrança",
    "Criar outra cobrança",
    "Listar todas as cobranças pendentes"
  ],
  general: [
    "Qual meu saldo atual?",
    "Liste meus clientes",
    "Mostre cobranças pendentes"
  ]
}

function getContextFromMessage(message: string): string {
  const lowerMsg = message.toLowerCase()
  
  // Detect context from assistant response
  if (lowerMsg.includes('cliente criado') || lowerMsg.includes('cliente cadastrado')) {
    return 'created_customer'
  }
  if (lowerMsg.includes('cobrança criada') || lowerMsg.includes('cobrança gerada')) {
    return 'created_payment'
  }
  if (lowerMsg.includes('cliente') && (lowerMsg.includes('lista') || lowerMsg.includes('encontr'))) {
    return 'customers'
  }
  if (lowerMsg.includes('cobrança') || lowerMsg.includes('pagamento') || lowerMsg.includes('boleto') || lowerMsg.includes('pix')) {
    return 'payments'
  }
  if (lowerMsg.includes('saldo') || lowerMsg.includes('disponível') || lowerMsg.includes('r$')) {
    return 'balance'
  }
  if (lowerMsg.includes('fatura') || lowerMsg.includes('invoice')) {
    return 'invoices'
  }
  
  return 'general'
}

// Contextual Suggestions Component
function ContextualSuggestions({ 
  messages, 
  onSuggestionClick,
  disabled 
}: { 
  messages: ChatMessage[]
  onSuggestionClick: (suggestion: string) => void
  disabled: boolean
}) {
  // Get last assistant message
  const lastAssistantMessage = [...messages].reverse().find(m => m.role === 'assistant')
  
  if (!lastAssistantMessage || messages.length === 0) {
    return null
  }
  
  const context = getContextFromMessage(lastAssistantMessage.content)
  const suggestions = CONTEXTUAL_SUGGESTIONS[context] || CONTEXTUAL_SUGGESTIONS.general
  
  return (
    <div className="w-full overflow-hidden px-3 sm:px-4 pb-2">
      <div className="max-w-3xl mx-auto">
        <div className="flex items-center gap-1.5 sm:gap-2 overflow-x-auto pb-1 scrollbar-hide -mx-3 px-3">
          {suggestions.map((suggestion, index) => (
            <button
              key={index}
              onClick={() => onSuggestionClick(suggestion)}
              disabled={disabled}
              className="text-xs px-2.5 sm:px-3 py-1.5 bg-slate-100 hover:bg-indigo-100 active:bg-indigo-200 text-slate-600 hover:text-indigo-700 rounded-full border border-slate-200 hover:border-indigo-200 transition-all whitespace-nowrap disabled:opacity-50 disabled:cursor-not-allowed flex-shrink-0"
            >
              {suggestion}
            </button>
          ))}
        </div>
      </div>
    </div>
  )
}
