'use client'

import { motion } from 'framer-motion'
import { AlertCircle } from 'lucide-react'
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts'
import { MetricValue, ChartDataPoint } from '@/types/dashboard'

interface LineChartWidgetProps {
  name: string
  metric: MetricValue | undefined
  isLoading?: boolean
}

export function LineChartWidget({ name, metric, isLoading }: LineChartWidgetProps) {
  if (isLoading) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 animate-pulse h-[280px]">
        <div className="h-4 bg-slate-200 rounded w-1/3 mb-4"></div>
        <div className="h-full bg-slate-100 rounded"></div>
      </div>
    )
  }

  if (!metric || metric.error || !Array.isArray(metric.value)) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 h-[280px]">
        <h3 className="text-sm font-medium text-slate-500 mb-4">{name}</h3>
        <div className="flex items-center justify-center h-full">
          <div className="flex items-center gap-2 text-amber-600">
            <AlertCircle className="w-5 h-5" />
            <span className="text-sm">{metric?.error || 'Dados indisponíveis'}</span>
          </div>
        </div>
      </div>
    )
  }

  const data: ChartDataPoint[] = metric.value

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('pt-BR', {
      style: 'currency',
      currency: 'BRL',
      notation: 'compact',
      maximumFractionDigits: 1,
    }).format(value)
  }

  const CustomTooltip = ({ active, payload, label }: any) => {
    if (active && payload && payload.length) {
      return (
        <div className="bg-white border border-slate-200 rounded-lg p-3 shadow-lg">
          <p className="text-sm font-medium text-slate-600">{label}</p>
          <p className="text-lg font-bold text-indigo-600">
            {formatCurrency(payload[0].value)}
          </p>
        </div>
      )
    }
    return null
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 hover:shadow-md transition-shadow h-[280px]"
    >
      <h3 className="text-sm font-medium text-slate-500 mb-4">{name}</h3>
      
      <ResponsiveContainer width="100%" height="85%">
        <LineChart data={data} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
          <XAxis 
            dataKey="day_name" 
            tick={{ fontSize: 12, fill: '#64748b' }}
            tickLine={false}
            axisLine={{ stroke: '#e2e8f0' }}
          />
          <YAxis 
            tickFormatter={formatCurrency}
            tick={{ fontSize: 11, fill: '#64748b' }}
            tickLine={false}
            axisLine={false}
            width={60}
          />
          <Tooltip content={<CustomTooltip />} />
          <Line
            type="monotone"
            dataKey="total"
            stroke="#6366f1"
            strokeWidth={2}
            dot={{ fill: '#6366f1', strokeWidth: 2, r: 4 }}
            activeDot={{ r: 6, stroke: '#6366f1', strokeWidth: 2, fill: 'white' }}
          />
        </LineChart>
      </ResponsiveContainer>
    </motion.div>
  )
}
