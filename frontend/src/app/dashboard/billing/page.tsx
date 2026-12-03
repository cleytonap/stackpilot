'use client'

import { Suspense, useEffect, useState } from 'react'
import { useRouter, useSearchParams } from 'next/navigation'
import { motion, AnimatePresence } from 'framer-motion'
import {
  CreditCard,
  Crown,
  Sparkles,
  Zap,
  Check,
  ArrowUpRight,
  ArrowDownRight,
  XCircle,
  AlertTriangle,
  Clock,
  ChevronRight,
  Loader2,
  CheckCircle2,
  XOctagon,
} from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'
import Sidebar from '@/components/Sidebar'
import { api } from '@/lib/api'

// Plan visual config
const PLAN_CONFIG: Record<string, { icon: any; gradient: string; badge: string; accent: string }> = {
  free:       { icon: Zap,      gradient: 'from-slate-500 to-slate-600',    badge: 'bg-slate-100 text-slate-700',     accent: 'text-slate-500' },
  pro:        { icon: Sparkles,  gradient: 'from-blue-500 to-indigo-600',   badge: 'bg-blue-50 text-blue-700',        accent: 'text-blue-500' },
  business:   { icon: Crown,     gradient: 'from-purple-500 to-violet-600', badge: 'bg-purple-50 text-purple-700',    accent: 'text-purple-500' },
  enterprise: { icon: Crown,     gradient: 'from-amber-500 to-orange-600',  badge: 'bg-amber-50 text-amber-700',      accent: 'text-amber-500' },
}

interface BillingPlan {
  plan_type: string
  name: string
  price_brl: number
  queries_per_month: number
  queries_per_day: number
  integrations: number
  is_current: boolean
  is_purchasable: boolean
  action: string
}

interface BillingInfo {
  current_plan: string
  current_plan_name: string
  price_brl: number
  is_active: boolean
  billing_provider: string | null
  period_start: string | null
  period_end: string | null
  scheduled_change: {
    target_plan: string
    effective_date: string | null
  } | null
  usage: {
    queries_today: number
    queries_month: number
    limit_daily: number
    limit_monthly: number
  }
  available_plans: BillingPlan[]
  history: Array<{
    id: number
    event_type: string
    plan_from: string | null
    plan_to: string | null
    amount_brl: number | null
    status: string
    created_at: string | null
  }>
}

function BillingPageContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const { isAuthenticated, isLoading: authLoading, token } = useAuth()

  const [billing, setBilling] = useState<BillingInfo | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [actionLoading, setActionLoading] = useState<string | null>(null)
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [toast, setToast] = useState<{ type: 'success' | 'error' | 'info'; message: string } | null>(null)
  const [showCancelModal, setShowCancelModal] = useState(false)

  // Handle checkout return
  useEffect(() => {
    const status = searchParams.get('status')
    const plan = searchParams.get('plan')
    if (status === 'success' && plan) {
      setToast({ type: 'success', message: `Pagamento do plano ${plan.toUpperCase()} recebido! Seu plano será atualizado em instantes.` })
      // Reload after short delay to reflect changes
      setTimeout(() => loadBilling(), 3000)
    } else if (status === 'failure') {
      setToast({ type: 'error', message: 'O pagamento não foi concluído. Tente novamente.' })
    }
  }, [searchParams])

  // Auth check
  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.replace('/login')
    }
  }, [isAuthenticated, authLoading, router])

  // Load billing data
  useEffect(() => {
    if (token) loadBilling()
  }, [token])

  const loadBilling = async () => {
    if (!token) return
    setIsLoading(true)
    try {
      const data = await api.billing.getCurrent(token)
      setBilling(data)
    } catch (err) {
      console.error('Error loading billing:', err)
      setToast({ type: 'error', message: 'Erro ao carregar dados de cobrança.' })
    } finally {
      setIsLoading(false)
    }
  }

  const handleUpgrade = async (planType: string) => {
    if (!token) return
    setActionLoading(planType)
    try {
      const result = await api.billing.createCheckout(token, planType)
      // Redirect to external payment page
      window.location.href = result.checkout_url
    } catch (err: any) {
      setToast({ type: 'error', message: err.message || 'Erro ao criar link de pagamento.' })
      setActionLoading(null)
    }
  }

  const handleDowngrade = async (planType: string) => {
    if (!token) return
    if (!confirm(`Tem certeza que deseja fazer downgrade para o plano ${planType.toUpperCase()}? A mudança será aplicada ao fim do seu período atual.`)) return

    setActionLoading(planType)
    try {
      const result = await api.billing.downgrade(token, planType)
      const msg = result.scheduled_change
        ? `Downgrade agendado para ${new Date(result.effective_date).toLocaleDateString('pt-BR')}.`
        : `Plano alterado para ${planType.toUpperCase()}.`
      setToast({ type: 'info', message: msg })
      loadBilling()
    } catch (err: any) {
      setToast({ type: 'error', message: err.message || 'Erro ao fazer downgrade.' })
    } finally {
      setActionLoading(null)
    }
  }

  const handleCancel = async () => {
    if (!token) return
    setActionLoading('cancel')
    try {
      const result = await api.billing.cancel(token)
      const msg = result.scheduled_change
        ? `Cancelamento agendado para ${new Date(result.effective_date).toLocaleDateString('pt-BR')}. Você mantém o plano atual até lá.`
        : 'Assinatura cancelada. Você volta para o plano Free.'
      setToast({ type: 'info', message: msg })
      setShowCancelModal(false)
      loadBilling()
    } catch (err: any) {
      setToast({ type: 'error', message: err.message || 'Erro ao cancelar.' })
    } finally {
      setActionLoading(null)
    }
  }

  // Loading state
  if (authLoading || isLoading) {
    return (
      <div className="flex h-screen bg-slate-50">
        <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />
        <div className="flex-1 flex items-center justify-center">
          <Loader2 className="w-8 h-8 text-indigo-600 animate-spin" />
        </div>
      </div>
    )
  }

  const currentPlanConfig = PLAN_CONFIG[billing?.current_plan || 'free'] || PLAN_CONFIG.free
  const CurrentPlanIcon = currentPlanConfig.icon

  const usageDailyPct = billing?.usage?.limit_daily && billing.usage.limit_daily > 0
    ? Math.min(100, (billing.usage.queries_today / billing.usage.limit_daily) * 100)
    : 0
  const usageMonthlyPct = billing?.usage?.limit_monthly && billing.usage.limit_monthly > 0
    ? Math.min(100, (billing.usage.queries_month / billing.usage.limit_monthly) * 100)
    : 0

  return (
    <div className="flex h-screen bg-slate-50">
      <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />

      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header */}
        <header className="bg-white border-b border-slate-200 px-6 py-4">
          <div className="flex items-center gap-3">
            <CreditCard className="w-5 h-5 text-indigo-600" />
            <h1 className="text-lg font-bold text-slate-900">Plano & Cobrança</h1>
            <div className={`ml-3 px-2.5 py-0.5 rounded-full text-xs font-semibold ${currentPlanConfig.badge}`}>
              {billing?.current_plan_name || 'Free'}
            </div>
          </div>
        </header>

        {/* Toast */}
        <AnimatePresence>
          {toast && (
            <motion.div
              initial={{ opacity: 0, y: -10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -10 }}
              className={`mx-6 mt-4 p-4 rounded-lg flex items-center gap-3 ${
                toast.type === 'success' ? 'bg-green-50 border border-green-200 text-green-800' :
                toast.type === 'error'   ? 'bg-red-50 border border-red-200 text-red-800' :
                                           'bg-blue-50 border border-blue-200 text-blue-800'
              }`}
            >
              {toast.type === 'success' && <CheckCircle2 className="w-5 h-5 text-green-500 flex-shrink-0" />}
              {toast.type === 'error'   && <XOctagon className="w-5 h-5 text-red-500 flex-shrink-0" />}
              {toast.type === 'info'    && <AlertTriangle className="w-5 h-5 text-blue-500 flex-shrink-0" />}
              <p className="text-sm flex-1">{toast.message}</p>
              <button onClick={() => setToast(null)} className="text-current opacity-60 hover:opacity-100">✕</button>
            </motion.div>
          )}
        </AnimatePresence>

        {/* Main content */}
        <main className="flex-1 overflow-y-auto p-6 space-y-6">
          {/* Current Plan Card */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden"
          >
            <div className={`bg-gradient-to-r ${currentPlanConfig.gradient} px-6 py-5`}>
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-10 h-10 bg-white/20 backdrop-blur rounded-lg flex items-center justify-center">
                    <CurrentPlanIcon className="w-5 h-5 text-white" />
                  </div>
                  <div>
                    <h2 className="text-white text-lg font-bold">Plano {billing?.current_plan_name}</h2>
                    <p className="text-white/70 text-sm">
                      {billing?.price_brl ? `R$${billing.price_brl}/mês` : 'Gratuito'}
                    </p>
                  </div>
                </div>
                {billing?.current_plan !== 'free' && (
                  <button
                    onClick={() => setShowCancelModal(true)}
                    className="text-white/70 hover:text-white text-sm underline decoration-dotted underline-offset-4 transition-colors"
                  >
                    Cancelar assinatura
                  </button>
                )}
              </div>
            </div>

            {/* Usage bars */}
            <div className="px-6 py-5 grid grid-cols-1 md:grid-cols-2 gap-6">
              <div>
                <div className="flex justify-between text-sm mb-2">
                  <span className="text-slate-600">Consultas hoje</span>
                  <span className="font-medium text-slate-900">
                    {billing?.usage?.queries_today ?? 0}
                    {billing?.usage?.limit_daily && billing.usage.limit_daily > 0 ? ` / ${billing.usage.limit_daily}` : ' / ∞'}
                  </span>
                </div>
                <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      usageDailyPct > 80 ? 'bg-red-500' : usageDailyPct > 50 ? 'bg-amber-500' : 'bg-indigo-500'
                    }`}
                    style={{ width: `${usageDailyPct}%` }}
                  />
                </div>
              </div>

              <div>
                <div className="flex justify-between text-sm mb-2">
                  <span className="text-slate-600">Consultas este mês</span>
                  <span className="font-medium text-slate-900">
                    {billing?.usage?.queries_month ?? 0}
                    {billing?.usage?.limit_monthly && billing.usage.limit_monthly > 0 ? ` / ${billing.usage.limit_monthly}` : ' / ∞'}
                  </span>
                </div>
                <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-500 ${
                      usageMonthlyPct > 80 ? 'bg-red-500' : usageMonthlyPct > 50 ? 'bg-amber-500' : 'bg-indigo-500'
                    }`}
                    style={{ width: `${usageMonthlyPct}%` }}
                  />
                </div>
              </div>
            </div>

            {/* Scheduled change notice */}
            {billing?.scheduled_change && (
              <div className="mx-6 mb-5 p-3 bg-amber-50 border border-amber-200 rounded-lg flex items-center gap-3">
                <AlertTriangle className="w-4 h-4 text-amber-500 flex-shrink-0" />
                <p className="text-sm text-amber-800">
                  Mudança agendada para <strong>{billing.scheduled_change.target_plan.toUpperCase()}</strong>
                  {billing.scheduled_change.effective_date && (
                    <> em <strong>{new Date(billing.scheduled_change.effective_date).toLocaleDateString('pt-BR')}</strong></>  
                  )}
                </p>
              </div>
            )}
          </motion.div>

          {/* Plans Grid */}
          <div>
            <h3 className="text-base font-semibold text-slate-900 mb-4">Planos disponíveis</h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
              {billing?.available_plans?.map((plan, idx) => {
                const config = PLAN_CONFIG[plan.plan_type] || PLAN_CONFIG.free
                const PlanIcon = config.icon
                const isCurrent = plan.is_current

                return (
                  <motion.div
                    key={plan.plan_type}
                    initial={{ opacity: 0, y: 20 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: idx * 0.05 }}
                    className={`relative bg-white rounded-xl border-2 p-5 transition-all ${
                      isCurrent
                        ? 'border-indigo-500 shadow-md shadow-indigo-100'
                        : 'border-slate-200 hover:border-slate-300 hover:shadow-sm'
                    }`}
                  >
                    {isCurrent && (
                      <div className="absolute -top-2.5 left-1/2 -translate-x-1/2">
                        <span className="bg-indigo-600 text-white text-[10px] font-bold px-2.5 py-0.5 rounded-full uppercase tracking-wider">
                          Atual
                        </span>
                      </div>
                    )}

                    <div className="text-center mb-4 mt-1">
                      <div className={`w-10 h-10 bg-gradient-to-br ${config.gradient} rounded-lg flex items-center justify-center mx-auto mb-3`}>
                        <PlanIcon className="w-5 h-5 text-white" />
                      </div>
                      <h4 className="font-bold text-slate-900">{plan.name}</h4>
                      <div className="mt-1">
                        {plan.price_brl > 0 ? (
                          <span className="text-2xl font-black text-slate-900">
                            R${plan.price_brl}<span className="text-sm font-normal text-slate-500">/mês</span>
                          </span>
                        ) : (
                          <span className="text-2xl font-black text-slate-400">Grátis</span>
                        )}
                      </div>
                    </div>

                    <ul className="space-y-2 mb-5 text-sm">
                      <li className="flex items-center gap-2 text-slate-600">
                        <Check className="w-4 h-4 text-green-500 flex-shrink-0" />
                        {plan.queries_per_day === -1 ? 'Ilimitadas' : `${plan.queries_per_day}`} consultas/dia
                      </li>
                      <li className="flex items-center gap-2 text-slate-600">
                        <Check className="w-4 h-4 text-green-500 flex-shrink-0" />
                        {plan.queries_per_month === -1 ? 'Ilimitadas' : `${plan.queries_per_month}`} consultas/mês
                      </li>
                      <li className="flex items-center gap-2 text-slate-600">
                        <Check className="w-4 h-4 text-green-500 flex-shrink-0" />
                        {plan.integrations === -1 ? 'Ilimitadas' : `${plan.integrations}`} integrações
                      </li>
                    </ul>

                    {/* Action button */}
                    {isCurrent ? (
                      <div className="w-full py-2 text-center text-sm font-medium text-indigo-600 bg-indigo-50 rounded-lg">
                        Plano atual
                      </div>
                    ) : plan.action === 'upgrade' && plan.is_purchasable ? (
                      <button
                        onClick={() => handleUpgrade(plan.plan_type)}
                        disabled={!!actionLoading}
                        className="w-full flex items-center justify-center gap-2 py-2.5 text-sm font-semibold text-white bg-gradient-to-r from-indigo-500 to-indigo-600 rounded-lg hover:from-indigo-600 hover:to-indigo-700 transition-all disabled:opacity-50"
                      >
                        {actionLoading === plan.plan_type ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          <>
                            <ArrowUpRight className="w-4 h-4" />
                            Fazer upgrade
                          </>
                        )}
                      </button>
                    ) : plan.action === 'upgrade' && !plan.is_purchasable ? (
                      <div className="w-full py-2 text-center text-sm font-medium text-slate-400 bg-slate-50 rounded-lg cursor-not-allowed">
                        Em breve
                      </div>
                    ) : plan.action === 'downgrade' ? (
                      <button
                        onClick={() => handleDowngrade(plan.plan_type)}
                        disabled={!!actionLoading}
                        className="w-full flex items-center justify-center gap-2 py-2.5 text-sm font-medium text-slate-600 bg-slate-100 rounded-lg hover:bg-slate-200 transition-all disabled:opacity-50"
                      >
                        {actionLoading === plan.plan_type ? (
                          <Loader2 className="w-4 h-4 animate-spin" />
                        ) : (
                          <>
                            <ArrowDownRight className="w-4 h-4" />
                            Downgrade
                          </>
                        )}
                      </button>
                    ) : null}
                  </motion.div>
                )
              })}
            </div>
          </div>

          {/* Billing History */}
          {billing?.history && billing.history.length > 0 && (
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.2 }}
              className="bg-white rounded-xl border border-slate-200 shadow-sm"
            >
              <div className="px-6 py-4 border-b border-slate-100">
                <h3 className="font-semibold text-slate-900 flex items-center gap-2">
                  <Clock className="w-4 h-4 text-slate-400" />
                  Histórico
                </h3>
              </div>
              <div className="divide-y divide-slate-50">
                {billing.history.map((event) => {
                  const eventConfig: Record<string, { icon: any; color: string; label: string }> = {
                    checkout_created:  { icon: CreditCard,    color: 'text-blue-500',   label: 'Checkout criado' },
                    upgrade:           { icon: ArrowUpRight,  color: 'text-green-500',  label: 'Upgrade' },
                    downgrade:         { icon: ArrowDownRight, color: 'text-amber-500',  label: 'Downgrade' },
                    cancellation:      { icon: XCircle,       color: 'text-red-500',    label: 'Cancelamento' },
                    payment_confirmed: { icon: CheckCircle2,  color: 'text-green-500',  label: 'Pagamento confirmado' },
                    payment_failed:    { icon: XOctagon,      color: 'text-red-500',    label: 'Pagamento falhou' },
                  }
                  const cfg = eventConfig[event.event_type] || eventConfig.checkout_created
                  const EventIcon = cfg.icon

                  return (
                    <div key={event.id} className="px-6 py-3 flex items-center gap-4 hover:bg-slate-25 transition-colors">
                      <div className={`w-8 h-8 rounded-full bg-slate-50 flex items-center justify-center flex-shrink-0`}>
                        <EventIcon className={`w-4 h-4 ${cfg.color}`} />
                      </div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-slate-900">{cfg.label}</p>
                        <p className="text-xs text-slate-500">
                          {event.plan_from && event.plan_to && `${event.plan_from.toUpperCase()} → ${event.plan_to.toUpperCase()}`}
                          {event.amount_brl && ` · R$${event.amount_brl.toFixed(2)}`}
                        </p>
                      </div>
                      <div className="text-xs text-slate-400">
                        {event.created_at && new Date(event.created_at).toLocaleDateString('pt-BR', { day: '2-digit', month: 'short', year: 'numeric' })}
                      </div>
                    </div>
                  )
                })}
              </div>
            </motion.div>
          )}
        </main>
      </div>

      {/* Cancel Modal */}
      <AnimatePresence>
        {showCancelModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4"
            onClick={() => setShowCancelModal(false)}
          >
            <motion.div
              initial={{ scale: 0.95, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              exit={{ scale: 0.95, opacity: 0 }}
              className="bg-white rounded-2xl shadow-2xl max-w-md w-full p-6"
              onClick={(e) => e.stopPropagation()}
            >
              <div className="text-center mb-6">
                <div className="w-14 h-14 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
                  <AlertTriangle className="w-7 h-7 text-red-500" />
                </div>
                <h3 className="text-lg font-bold text-slate-900 mb-2">Cancelar assinatura?</h3>
                <p className="text-sm text-slate-600">
                  {billing?.period_end ? (
                    <>O cancelamento será agendado para o fim do seu período atual (<strong>{new Date(billing.period_end).toLocaleDateString('pt-BR')}</strong>). Até lá, você mantém acesso ao plano <strong>{billing?.current_plan_name}</strong>."</>
                  ) : (
                    <>Seu workspace voltará para o plano <strong>Free</strong> com as limitações aplicadas. Você perderá acesso às funcionalidades do plano <strong>{billing?.current_plan_name}</strong>."</>
                  )}
                </p>
              </div>

              <div className="flex gap-3">
                <button
                  onClick={() => setShowCancelModal(false)}
                  className="flex-1 py-2.5 text-sm font-medium text-slate-700 bg-slate-100 rounded-lg hover:bg-slate-200 transition-colors"
                >
                  Manter plano
                </button>
                <button
                  onClick={handleCancel}
                  disabled={actionLoading === 'cancel'}
                  className="flex-1 py-2.5 text-sm font-semibold text-white bg-red-500 rounded-lg hover:bg-red-600 transition-colors disabled:opacity-50 flex items-center justify-center gap-2"
                >
                  {actionLoading === 'cancel' ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    'Sim, cancelar'
                  )}
                </button>
              </div>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

export default function BillingPage() {
  return (
    <Suspense fallback={
      <div className="flex h-screen bg-slate-50 items-center justify-center">
        <Loader2 className="w-8 h-8 text-indigo-600 animate-spin" />
      </div>
    }>
      <BillingPageContent />
    </Suspense>
  )
}

