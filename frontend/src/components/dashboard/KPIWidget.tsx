'use client'

import { motion } from 'framer-motion'
import { TrendingUp, TrendingDown, Minus, AlertCircle } from 'lucide-react'
import { MetricValue } from '@/types/dashboard'

interface KPIWidgetProps {
  name: string
  metric: MetricValue | undefined
  format?: 'currency' | 'number' | 'percentage'
  isLoading?: boolean
}

export function KPIWidget({ name, metric, format = 'currency', isLoading }: KPIWidgetProps) {
  if (isLoading) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 animate-pulse">
        <div className="h-4 bg-slate-200 rounded w-1/2 mb-4"></div>
        <div className="h-8 bg-slate-200 rounded w-3/4 mb-2"></div>
        <div className="h-4 bg-slate-200 rounded w-1/3"></div>
      </div>
    )
  }

  if (!metric || metric.error) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100">
        <h3 className="text-sm font-medium text-slate-500 mb-2">{name}</h3>
        <div className="flex items-center gap-2 text-amber-600">
          <AlertCircle className="w-5 h-5" />
          <span className="text-sm">{metric?.error || 'Dados indisponíveis'}</span>
        </div>
      </div>
    )
  }

  const formatValue = (value: any) => {
    if (value === null || value === undefined) return '-'
    
    const numValue = typeof value === 'number' ? value : parseFloat(value)
    if (isNaN(numValue)) return value

    switch (format) {
      case 'currency':
        return new Intl.NumberFormat('pt-BR', {
          style: 'currency',
          currency: 'BRL'
        }).format(numValue)
      case 'percentage':
        return `${numValue.toFixed(1)}%`
      case 'number':
      default:
        return new Intl.NumberFormat('pt-BR').format(numValue)
    }
  }

  const percentage = metric.comparison_percentage
  const hasComparison = percentage !== null && percentage !== undefined

  return (
    <motion.div 
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 hover:shadow-md transition-shadow"
    >
      <h3 className="text-sm font-medium text-slate-500 mb-2">{name}</h3>
      
      <div className="flex items-end justify-between">
        <div>
          <p className="text-2xl font-bold text-slate-900">
            {formatValue(metric.value)}
          </p>
          
          {hasComparison && (
            <div className="flex items-center gap-1 mt-2">
              {percentage > 0 ? (
                <>
                  <TrendingUp className="w-4 h-4 text-emerald-500" />
                  <span className="text-sm font-medium text-emerald-600">
                    +{percentage.toFixed(1)}%
                  </span>
                </>
              ) : percentage < 0 ? (
                <>
                  <TrendingDown className="w-4 h-4 text-red-500" />
                  <span className="text-sm font-medium text-red-600">
                    {percentage.toFixed(1)}%
                  </span>
                </>
              ) : (
                <>
                  <Minus className="w-4 h-4 text-slate-400" />
                  <span className="text-sm font-medium text-slate-500">
                    0%
                  </span>
                </>
              )}
              <span className="text-xs text-slate-400 ml-1">vs anterior</span>
            </div>
          )}
        </div>

        {/* Provider breakdown indicator */}
        {metric.provider_breakdown && Object.keys(metric.provider_breakdown).length > 0 && (
          <div className="flex -space-x-1">
            {Object.keys(metric.provider_breakdown).slice(0, 3).map((provider) => (
              <div
                key={provider}
                className="w-6 h-6 rounded-full bg-slate-100 border-2 border-white flex items-center justify-center"
                title={provider}
              >
                <span className="text-[10px] font-bold text-slate-600 uppercase">
                  {provider[0]}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </motion.div>
  )
}
