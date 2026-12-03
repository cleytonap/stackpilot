'use client'

import { useState, useEffect, useCallback } from 'react'
import { useParams } from 'next/navigation'
import { motion } from 'framer-motion'
import { 
  LayoutDashboard, 
  AlertCircle,
  Lock,
  Eye
} from 'lucide-react'
import { Widget, MetricValue } from '@/types/dashboard'
import {
  KPIWidget,
  LineChartWidget,
  PieChartWidget,
  TableWidget,
  RefreshIndicator,
} from '@/components/dashboard'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

interface SharedDashboardData {
  dashboard: {
    name: string
    description?: string
    widgets: Widget[]
  }
  metrics: Record<string, MetricValue>
  timestamp: string
  is_shared: boolean
}

export default function SharedDashboardPage() {
  const params = useParams()
  const token = params.token as string

  const [data, setData] = useState<SharedDashboardData | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [needsPassword, setNeedsPassword] = useState(false)
  const [password, setPassword] = useState('')
  const [secondsUntilRefresh, setSecondsUntilRefresh] = useState(60)
  const [lastRefreshTime, setLastRefreshTime] = useState(0)

  const canManualRefresh = Date.now() - lastRefreshTime > 5000

  const fetchSharedDashboard = useCallback(async (pwd?: string) => {
    try {
      const url = new URL(`${API_URL}/api/v1/dashboards/shared/${token}`)
      if (pwd) {
        url.searchParams.set('password', pwd)
      }

      const response = await fetch(url.toString())
      
      if (response.status === 401) {
        setNeedsPassword(true)
        setError('Este dashboard requer senha')
        return null
      }
      
      if (!response.ok) {
        const errorData = await response.json().catch(() => ({}))
        throw new Error(errorData.detail || 'Erro ao carregar dashboard')
      }

      const result = await response.json()
      setNeedsPassword(false)
      return result as SharedDashboardData
    } catch (err: any) {
      throw err
    }
  }, [token])

  const refresh = useCallback(async (isManual = false) => {
    if (isManual && !canManualRefresh) return

    setIsRefreshing(true)
    if (isManual) {
      setLastRefreshTime(Date.now())
    }

    try {
      const result = await fetchSharedDashboard(password)
      if (result) {
        setData(result)
        setError(null)
      }
    } catch (err: any) {
      setError(err.message)
    } finally {
      setIsRefreshing(false)
      setSecondsUntilRefresh(60)
    }
  }, [fetchSharedDashboard, password, canManualRefresh])

  // Initial load
  useEffect(() => {
    const loadDashboard = async () => {
      setIsLoading(true)
      try {
        const result = await fetchSharedDashboard()
        if (result) {
          setData(result)
        }
      } catch (err: any) {
        setError(err.message)
      } finally {
        setIsLoading(false)
      }
    }

    loadDashboard()
  }, [fetchSharedDashboard])

  // Auto-refresh
  useEffect(() => {
    if (!data) return

    const interval = setInterval(() => {
      refresh(false)
    }, 60000)

    const countdown = setInterval(() => {
      setSecondsUntilRefresh((prev) => (prev <= 1 ? 60 : prev - 1))
    }, 1000)

    return () => {
      clearInterval(interval)
      clearInterval(countdown)
    }
  }, [data, refresh])

  const handlePasswordSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsLoading(true)
    setError(null)

    try {
      const result = await fetchSharedDashboard(password)
      if (result) {
        setData(result)
      }
    } catch (err: any) {
      setError(err.message)
    } finally {
      setIsLoading(false)
    }
  }

  // Render widget
  const renderWidget = (widget: Widget) => {
    const metric = data?.metrics?.[widget.metric_type]
    const widgetIsLoading = isLoading || !data

    const widthClass = widget.width >= 2 ? 'md:col-span-2' : ''
    const heightClass = widget.height >= 2 ? 'row-span-2' : ''

    switch (widget.widget_type) {
      case 'kpi':
        return (
          <div key={widget.id} className={`${widthClass} ${heightClass}`}>
            <KPIWidget
              name={widget.name}
              metric={metric}
              format={widget.metric_type.includes('balance') || widget.metric_type.includes('sales') || widget.metric_type.includes('ticket') || widget.metric_type.includes('charges') ? 'currency' : 'number'}
              isLoading={widgetIsLoading}
            />
          </div>
        )

      case 'line_chart':
        return (
          <div key={widget.id} className={`${widthClass} ${heightClass}`}>
            <LineChartWidget
              name={widget.name}
              metric={metric}
              isLoading={widgetIsLoading}
            />
          </div>
        )

      case 'pie_chart':
        return (
          <div key={widget.id} className={`${widthClass} ${heightClass}`}>
            <PieChartWidget
              name={widget.name}
              metric={metric}
              isLoading={widgetIsLoading}
            />
          </div>
        )

      case 'table':
        return (
          <div key={widget.id} className={`col-span-full ${heightClass}`}>
            <TableWidget
              name={widget.name}
              metric={metric}
              isLoading={widgetIsLoading}
            />
          </div>
        )

      default:
        return (
          <div key={widget.id} className={`${widthClass} ${heightClass}`}>
            <KPIWidget
              name={widget.name}
              metric={metric}
              isLoading={widgetIsLoading}
            />
          </div>
        )
    }
  }

  // Loading state
  if (isLoading && !needsPassword) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto"></div>
          <p className="mt-4 text-slate-600">Carregando dashboard...</p>
        </div>
      </div>
    )
  }

  // Password required
  if (needsPassword) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="bg-white rounded-2xl p-8 shadow-lg max-w-md w-full"
        >
          <div className="text-center mb-6">
            <div className="w-16 h-16 bg-indigo-100 rounded-full flex items-center justify-center mx-auto mb-4">
              <Lock className="w-8 h-8 text-indigo-600" />
            </div>
            <h1 className="text-xl font-bold text-slate-900">Dashboard Protegido</h1>
            <p className="text-sm text-slate-500 mt-2">
              Este dashboard requer uma senha para ser visualizado.
            </p>
          </div>

          <form onSubmit={handlePasswordSubmit} className="space-y-4">
            <div>
              <label className="block text-sm font-medium text-slate-700 mb-1">
                Senha
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full px-4 py-3 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
                placeholder="Digite a senha"
                required
              />
            </div>

            {error && error !== 'Este dashboard requer senha' && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-lg flex items-center gap-2 text-red-600 text-sm">
                <AlertCircle className="w-4 h-4" />
                {error}
              </div>
            )}

            <button
              type="submit"
              disabled={isLoading}
              className="w-full py-3 bg-indigo-600 text-white font-medium rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors"
            >
              {isLoading ? 'Verificando...' : 'Acessar Dashboard'}
            </button>
          </form>
        </motion.div>
      </div>
    )
  }

  // Error state
  if (error && !data) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50 px-4">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="text-center"
        >
          <div className="w-16 h-16 bg-red-100 rounded-full flex items-center justify-center mx-auto mb-4">
            <AlertCircle className="w-8 h-8 text-red-600" />
          </div>
          <h1 className="text-xl font-bold text-slate-900 mb-2">Erro ao carregar</h1>
          <p className="text-slate-600">{error}</p>
        </motion.div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="bg-white border-b border-slate-200 px-6 py-4 sticky top-0 z-10">
        <div className="max-w-7xl mx-auto flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-2 px-3 py-1.5 bg-indigo-50 rounded-full">
              <Eye className="w-4 h-4 text-indigo-600" />
              <span className="text-xs font-medium text-indigo-600">Visualização</span>
            </div>
            <div>
              <div className="flex items-center gap-2">
                <LayoutDashboard className="w-5 h-5 text-indigo-600" />
                <h1 className="text-lg font-bold text-slate-900">
                  {data?.dashboard.name || 'Dashboard'}
                </h1>
              </div>
              {data?.dashboard.description && (
                <p className="text-sm text-slate-500">{data.dashboard.description}</p>
              )}
            </div>
          </div>

          <RefreshIndicator
            secondsUntilRefresh={secondsUntilRefresh}
            isRefreshing={isRefreshing}
            canManualRefresh={canManualRefresh}
            onRefresh={() => refresh(true)}
          />
        </div>
      </header>

      {/* Main content */}
      <main className="max-w-7xl mx-auto px-6 py-6">
        {error && (
          <motion.div
            initial={{ opacity: 0, y: -10 }}
            animate={{ opacity: 1, y: 0 }}
            className="mb-6 p-4 bg-amber-50 border border-amber-200 rounded-lg flex items-center gap-3"
          >
            <AlertCircle className="w-5 h-5 text-amber-600 flex-shrink-0" />
            <p className="text-sm text-amber-800">{error}</p>
          </motion.div>
        )}

        {/* Widgets grid */}
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {data?.dashboard.widgets
            ?.sort((a, b) => a.order - b.order)
            .map(renderWidget)}
        </div>

        {/* Footer */}
        <div className="mt-8 text-center text-xs text-slate-400">
          <p>Dashboard compartilhado via StackPilot</p>
          {data?.timestamp && (
            <p className="mt-1">
              Última atualização: {new Date(data.timestamp).toLocaleString('pt-BR')}
            </p>
          )}
        </div>
      </main>
    </div>
  )
}
