'use client'

import { useState, useEffect } from 'react'
import { useRouter, usePathname } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { ProviderLogo } from './ProviderLogos'
import { useTranslation } from '@/contexts/I18nContext'
import { api } from '@/lib/api'
import { APICredential } from '@/types/credential'
import {
  MessageSquare,
  MessageCircle,
  Plug,
  Settings,
  LogOut,
  Plus,
  ChevronLeft,
  ChevronRight,
  Trash2,
  Edit2,
  User,
  LayoutDashboard,
  Shield,
  Crown,
  Sparkles,
  Zap
} from 'lucide-react'
import IntegrationModal from './IntegrationModal'

// Provider display names
const PROVIDER_CONFIG: Record<string, { name: string }> = {
  asaas: { name: 'Asaas' },
  asaas_sandbox: { name: 'Asaas Sandbox' },
  pagseguro: { name: 'PagBank' },
  mercadopago: { name: 'MercadoPago' },
  google_calendar: { name: 'Google Calendar' },
  email: { name: 'SendGrid' },
  rdstation_crm: { name: 'RD Station CRM' },
  rdstation_marketing: { name: 'RD Station Marketing' },
}

interface SidebarProps {
  isOpen: boolean
  onToggle: () => void
}

export default function Sidebar({ isOpen, onToggle }: SidebarProps) {
  const router = useRouter()
  const pathname = usePathname()
  const { token, user, logout } = useAuth()
  const { t } = useTranslation()
  
  const [credentials, setCredentials] = useState<APICredential[]>([])
  const [isLoading, setIsLoading] = useState(false)
  const [showModal, setShowModal] = useState(false)
  const [editingCredential, setEditingCredential] = useState<APICredential | null>(null)
  const [activeSection, setActiveSection] = useState<'chat' | 'integrations'>('chat')
  const [subscription, setSubscription] = useState<any>(null)

  // Determine active page based on pathname
  const isOnChat = pathname === '/chat' || pathname === '/'
  const isOnDashboard = pathname === '/dashboard'
  const isOnChannels = pathname?.startsWith('/channels')
  const isOnAdmin = pathname === '/admin'

  useEffect(() => {
    if (token) {
      loadCredentials()
      loadSubscription()
    }
  }, [token])

  const loadSubscription = async () => {
    if (!token) return
    try {
      const data = await api.subscription.getMySubscription(token)
      setSubscription(data)
    } catch (err) {
      console.error('Error loading subscription:', err)
    }
  }

  const getPlanBadge = () => {
    if (!subscription) return null
    const plan = subscription.plan_type || 'free'
    
    const planConfig: Record<string, { label: string; color: string; icon: any; bg: string }> = {
      free: { label: 'Free', color: 'text-slate-400', icon: Zap, bg: 'bg-slate-700' },
      pro: { label: 'Pro', color: 'text-blue-400', icon: Sparkles, bg: 'bg-blue-600/20' },
      business: { label: 'Business', color: 'text-purple-400', icon: Crown, bg: 'bg-purple-600/20' },
      enterprise: { label: 'Enterprise', color: 'text-amber-400', icon: Crown, bg: 'bg-amber-600/20' },
    }
    
    const config = planConfig[plan] || planConfig.free
    const Icon = config.icon
    
    return (
      <div className={`flex items-center space-x-1.5 px-2 py-1 rounded-full ${config.bg}`}>
        <Icon className={`w-3 h-3 ${config.color}`} />
        <span className={`text-xs font-medium ${config.color}`}>{config.label}</span>
      </div>
    )
  }

  const loadCredentials = async () => {
    if (!token) return
    setIsLoading(true)
    try {
      const data = await api.credentials.list(token)
      setCredentials(data)
    } catch (err) {
      console.error('Error loading credentials:', err)
    } finally {
      setIsLoading(false)
    }
  }

  const handleDelete = async (id: number) => {
    if (!token || !confirm(t('integrations.deleteConfirm'))) return
    try {
      await api.credentials.delete(token, id)
      setCredentials(credentials.filter(c => c.id !== id))
    } catch (err: any) {
      alert(`Erro ao excluir: ${err.message}`)
    }
  }

  const handleLogout = () => {
    logout()
    router.push('/login')
  }

  const handleCredentialSaved = () => {
    setShowModal(false)
    setEditingCredential(null)
    loadCredentials()
  }

  return (
    <>
      {/* Mobile overlay */}
      {isOpen && (
        <div 
          className="lg:hidden fixed inset-0 bg-black/50 z-40 backdrop-blur-sm"
          onClick={onToggle}
        />
      )}

      {/* Sidebar */}
      <aside className={`
        fixed lg:relative inset-y-0 left-0 z-50
        w-[85vw] max-w-[280px] sm:w-72 bg-slate-900 text-white
        transform transition-transform duration-300 ease-in-out
        ${isOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0 lg:w-16'}
        flex flex-col safe-area-inset
      `}>
        {/* Header */}
        <div className={`p-4 border-b border-slate-800 flex items-center ${isOpen ? 'justify-between' : 'justify-center'}`}>
          {isOpen ? (
            <>
              <div className="flex items-center space-x-2">
                <div className="bg-indigo-600 p-1.5 rounded-lg">
                  <MessageSquare className="w-5 h-5" />
                </div>
                <span className="font-bold text-lg">StackPilot</span>
              </div>
              <button 
                onClick={onToggle}
                className="p-1.5 rounded-lg hover:bg-slate-800 transition-colors lg:block hidden"
              >
                <ChevronLeft className="w-5 h-5" />
              </button>
            </>
          ) : (
            <button 
              onClick={onToggle}
              className="p-1.5 rounded-lg hover:bg-slate-800 transition-colors hidden lg:block"
            >
              <ChevronRight className="w-5 h-5" />
            </button>
          )}
        </div>

        {/* User info */}
        {isOpen && user && (
          <div className="px-4 py-3 border-b border-slate-800">
            <div className="flex items-center space-x-3">
              <div className="w-8 h-8 bg-indigo-600 rounded-full flex items-center justify-center">
                <User className="w-4 h-4" />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-medium truncate">{user.email}</p>
                <div className="flex items-center space-x-2 mt-1">
                  {getPlanBadge()}
                </div>
              </div>
            </div>
          </div>
        )}

        {/* Navigation */}
        <nav className="flex-1 overflow-y-auto p-2">
          {/* Chat section */}
          <button
            onClick={() => {
              router.push('/chat')
              setActiveSection('chat')
            }}
            className={`w-full flex items-center ${isOpen ? 'justify-start px-3' : 'justify-center'} py-2.5 rounded-lg transition-colors mb-1 ${
              isOnChat && activeSection === 'chat' ? 'bg-indigo-600' : 'hover:bg-slate-800'
            }`}
          >
            <MessageSquare className="w-5 h-5" />
            {isOpen && <span className="ml-3 font-medium">{t('sidebar.newChat')}</span>}
          </button>

          {/* Dashboard section */}
          <button
            onClick={() => router.push('/dashboard')}
            className={`w-full flex items-center ${isOpen ? 'justify-start px-3' : 'justify-center'} py-2.5 rounded-lg transition-colors mb-1 ${
              isOnDashboard ? 'bg-indigo-600' : 'hover:bg-slate-800'
            }`}
          >
            <LayoutDashboard className="w-5 h-5" />
            {isOpen && <span className="ml-3 font-medium">{t('dashboard.title')}</span>}
          </button>

          {/* Channels section - Multicanal */}
          <button
            onClick={() => router.push('/channels')}
            className={`w-full flex items-center ${isOpen ? 'justify-start px-3' : 'justify-center'} py-2.5 rounded-lg transition-colors mb-1 ${
              isOnChannels ? 'bg-green-600' : 'hover:bg-slate-800'
            }`}
          >
            <MessageCircle className={`w-5 h-5 ${isOnChannels ? 'text-white' : 'text-green-400'}`} />
            {isOpen && <span className="ml-3 font-medium">Canais</span>}
          </button>

          {/* Billing section */}
          <button
            onClick={() => router.push('/dashboard/billing')}
            className={`w-full flex items-center ${isOpen ? 'justify-start px-3' : 'justify-center'} py-2.5 rounded-lg transition-colors mb-1 ${
              pathname === '/dashboard/billing' ? 'bg-indigo-600' : 'hover:bg-slate-800'
            }`}
          >
            <Settings className={`w-5 h-5 ${pathname === '/dashboard/billing' ? 'text-white' : 'text-slate-400'}`} />
            {isOpen && <span className="ml-3 font-medium">Plano</span>}
          </button>

          {/* Admin section (only for admins) */}
          {(user?.role === 'admin' || user?.is_superuser) && (
            <button
              onClick={() => router.push('/admin')}
              className={`w-full flex items-center ${isOpen ? 'justify-start px-3' : 'justify-center'} py-2.5 rounded-lg transition-colors mb-1 ${
                isOnAdmin ? 'bg-purple-600' : 'hover:bg-slate-800'
              }`}
            >
              <Shield className={`w-5 h-5 ${isOnAdmin ? 'text-white' : 'text-purple-400'}`} />
              {isOpen && <span className={`ml-3 font-medium ${isOnAdmin ? 'text-white' : 'text-purple-400'}`}>Admin</span>}
            </button>
          )}

          {/* Integrations section */}
          <button
            onClick={() => setActiveSection('integrations')}
            className={`w-full flex items-center ${isOpen ? 'justify-start px-3' : 'justify-center'} py-2.5 rounded-lg transition-colors ${
              activeSection === 'integrations' ? 'bg-indigo-600' : 'hover:bg-slate-800'
            }`}
          >
            <Plug className="w-5 h-5" />
            {isOpen && (
              <>
                <span className="ml-3 font-medium">{t('sidebar.integrations')}</span>
                <span className="ml-auto bg-slate-700 text-xs px-2 py-0.5 rounded-full">
                  {credentials.length}
                </span>
              </>
            )}
          </button>

          {/* Integrations list (when open and active) */}
          {isOpen && activeSection === 'integrations' && (
            <div className="mt-2 space-y-1 pl-2">
              {isLoading ? (
                <div className="text-center py-4">
                  <div className="animate-spin w-5 h-5 border-2 border-slate-600 border-t-white rounded-full mx-auto" />
                </div>
              ) : credentials.length === 0 ? (
                <p className="text-xs text-slate-400 text-center py-3">
                  {t('sidebar.noIntegrations')}
                </p>
              ) : (
                credentials.map((cred) => {
                  const config = PROVIDER_CONFIG[cred.provider] || { name: cred.provider }
                  return (
                    <div 
                      key={cred.id}
                      className="group flex items-center justify-between px-3 py-2 rounded-lg hover:bg-slate-800 transition-colors"
                    >
                      <div className="flex items-center space-x-2 min-w-0">
                        <div className="w-7 h-7 rounded overflow-hidden bg-white flex items-center justify-center">
                          <ProviderLogo provider={cred.provider} size={28} />
                        </div>
                        <div className="min-w-0">
                          <p className="text-sm font-medium truncate">
                            {cred.nickname || config.name}
                          </p>
                          <p className="text-xs text-slate-400 uppercase">{config.name}</p>
                        </div>
                      </div>
                      <div className="flex items-center space-x-1 opacity-0 group-hover:opacity-100 transition-opacity">
                        <button
                          onClick={() => {
                            setEditingCredential(cred)
                            setShowModal(true)
                          }}
                          className="p-1 hover:bg-slate-700 rounded"
                          title={t('common.edit')}
                        >
                          <Edit2 className="w-3.5 h-3.5 text-slate-400" />
                        </button>
                        <button
                          onClick={() => handleDelete(cred.id)}
                          className="p-1 hover:bg-red-600/20 rounded"
                          title={t('common.delete')}
                        >
                          <Trash2 className="w-3.5 h-3.5 text-red-400" />
                        </button>
                      </div>
                    </div>
                  )
                })
              )}
              
              {/* Add integration button */}
              <button
                onClick={() => {
                  setEditingCredential(null)
                  setShowModal(true)
                }}
                className="w-full flex items-center justify-center space-x-2 px-3 py-2.5 mt-2 border border-dashed border-slate-700 rounded-lg hover:border-indigo-500 hover:bg-indigo-500/10 transition-all text-slate-400 hover:text-indigo-400"
              >
                <Plus className="w-4 h-4" />
                <span className="text-sm">{t('chat.addIntegration')}</span>
              </button>
            </div>
          )}
        </nav>

        {/* Footer actions */}
        <div className="p-2 border-t border-slate-800">
          {isOpen ? (
            <button
              onClick={handleLogout}
              className="w-full flex items-center px-3 py-2.5 rounded-lg hover:bg-red-600/20 text-slate-400 hover:text-red-400 transition-colors"
            >
              <LogOut className="w-5 h-5" />
              <span className="ml-3 font-medium">{t('common.logout')}</span>
            </button>
          ) : (
            <button
              onClick={handleLogout}
              className="w-full flex justify-center py-2.5 rounded-lg hover:bg-red-600/20 text-slate-400 hover:text-red-400 transition-colors"
              title={t('common.logout')}
            >
              <LogOut className="w-5 h-5" />
            </button>
          )}
        </div>
      </aside>

      {/* Mobile toggle button - hidden when sidebar is open */}
      {!isOpen && (
        <button
          onClick={onToggle}
          className="lg:hidden fixed bottom-6 left-4 z-30 p-3.5 bg-indigo-600 text-white rounded-full shadow-xl active:scale-95 transition-transform"
        >
          <Plug className="w-5 h-5" />
        </button>
      )}

      {/* Integration Modal */}
      {showModal && (
        <IntegrationModal
          credential={editingCredential}
          onClose={() => {
            setShowModal(false)
            setEditingCredential(null)
          }}
          onSuccess={handleCredentialSaved}
          token={token!}
        />
      )}
    </>
  )
}
