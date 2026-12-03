'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { motion } from 'framer-motion'
import { 
  LayoutDashboard, 
  Plus, 
  AlertCircle,
  Settings
} from 'lucide-react'
import { useAuth } from '@/contexts/AuthContext'
import { useDashboard } from '@/hooks/useDashboard'
import Sidebar from '@/components/Sidebar'
import { Widget } from '@/types/dashboard'
import {
  KPIWidget,
  LineChartWidget,
  PieChartWidget,
  TableWidget,
  RefreshIndicator,
} from '@/components/dashboard'
import { useTranslation } from '@/contexts/I18nContext'

export default function DashboardPage() {
  const router = useRouter()
  const { isAuthenticated, isLoading: authLoading, user } = useAuth()
  const { t } = useTranslation()
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const {
    dashboard,
    metrics,
    isLoading,
    isRefreshing,
    error,
    secondsUntilRefresh,
    canManualRefresh,
    refresh,
    setupDashboard,
  } = useDashboard()

  // Redirect to login if not authenticated
  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.replace('/login')
    }
  }, [isAuthenticated, authLoading, router])

  // Show loading while checking auth
  if (authLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600"></div>
      </div>
    )
  }

  // Render widget based on type
  const renderWidget = (widget: Widget) => {
    const metric = metrics?.metrics?.[widget.metric_type]
    const widgetIsLoading = isLoading || !metrics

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

  // Empty state - no dashboard
  if (!isLoading && !dashboard) {
    return (
      <div className="flex h-screen bg-slate-50">
        <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />
        
        <div className="flex-1 flex flex-col overflow-hidden">
          {/* Header */}
          <header className="bg-white border-b border-slate-200 px-6 py-4">
            <div className="flex items-center gap-4">
              <div className="flex items-center gap-2">
                <LayoutDashboard className="w-6 h-6 text-indigo-600" />
                <h1 className="text-xl font-bold text-slate-900">{t('dashboard.title')}</h1>
              </div>
            </div>
          </header>

          {/* Empty state */}
          <main className="flex-1 overflow-y-auto px-6 py-12">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            className="text-center py-16"
          >
            <div className="w-20 h-20 bg-indigo-100 rounded-full flex items-center justify-center mx-auto mb-6">
              <LayoutDashboard className="w-10 h-10 text-indigo-600" />
            </div>
            <h2 className="text-2xl font-bold text-slate-900 mb-2">
              {t('dashboard.configure')}
            </h2>
            <p className="text-slate-600 mb-8 max-w-md mx-auto">
              {t('dashboard.configureDescription')}
            </p>
            <button
              onClick={setupDashboard}
              className="inline-flex items-center gap-2 px-6 py-3 bg-indigo-600 text-white font-medium rounded-lg hover:bg-indigo-700 transition-colors"
            >
              <Plus className="w-5 h-5" />
              {t('dashboard.createDefault')}
            </button>
          </motion.div>
          </main>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-screen bg-slate-50">
      <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />
      
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header */}
        <header className="bg-white border-b border-slate-200 px-6 py-4">
          <div className="flex items-center justify-between">
            <div>
              <div className="flex items-center gap-2">
                <LayoutDashboard className="w-5 h-5 text-indigo-600" />
                <h1 className="text-lg font-bold text-slate-900">
                  {dashboard?.name || 'Dashboard'}
                </h1>
              </div>
              {dashboard?.description && (
                <p className="text-sm text-slate-500">{dashboard.description}</p>
              )}
            </div>

            <div className="flex items-center gap-4">
              <RefreshIndicator
                secondsUntilRefresh={secondsUntilRefresh}
                isRefreshing={isRefreshing}
                canManualRefresh={canManualRefresh}
                onRefresh={refresh}
              />
            </div>
          </div>
        </header>

        {/* Main content */}
        <main className="flex-1 overflow-y-auto px-6 py-6">
        {/* Error banner */}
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
          {dashboard?.widgets
            ?.sort((a, b) => a.order - b.order)
            .map(renderWidget)}
        </div>

          {/* Metrics info */}
          {metrics && (
            <div className="mt-6 text-center text-xs text-slate-400">
              {t('dashboard.lastUpdate')}: {new Date(metrics.timestamp).toLocaleString()}
            </div>
          )}
        </main>
      </div>
    </div>
  )
}
