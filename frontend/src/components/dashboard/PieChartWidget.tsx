'use client'

import { motion } from 'framer-motion'
import { AlertCircle } from 'lucide-react'
import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts'
import { MetricValue, ProviderData } from '@/types/dashboard'

interface PieChartWidgetProps {
  name: string
  metric: MetricValue | undefined
  isLoading?: boolean
}

const COLORS = ['#6366f1', '#8b5cf6', '#a855f7', '#d946ef', '#ec4899']

const PROVIDER_COLORS: Record<string, string> = {
  asaas: '#00B4D8',
  mercadopago: '#009EE3',
  pagseguro: '#00C853',
}

export function PieChartWidget({ name, metric, isLoading }: PieChartWidgetProps) {
  if (isLoading) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 animate-pulse h-[280px]">
        <div className="h-4 bg-slate-200 rounded w-1/3 mb-4"></div>
        <div className="flex items-center justify-center h-full">
          <div className="w-32 h-32 bg-slate-200 rounded-full"></div>
        </div>
      </div>
    )
  }

  if (!metric || metric.error || !Array.isArray(metric.value) || metric.value.length === 0) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 h-[280px]">
        <h3 className="text-sm font-medium text-slate-500 mb-4">{name}</h3>
        <div className="flex items-center justify-center h-full">
          <div className="flex items-center gap-2 text-amber-600">
            <AlertCircle className="w-5 h-5" />
            <span className="text-sm">{metric?.error || 'Nenhum dado disponível'}</span>
          </div>
        </div>
      </div>
    )
  }

  const rawData = metric.value as ProviderData[]
  // Transform to generic record type for recharts compatibility
  const data = rawData.map(item => ({
    ...item,
    [Symbol.for('chartData')]: true
  })) as Array<ProviderData & Record<string, unknown>>

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('pt-BR', {
      style: 'currency',
      currency: 'BRL',
    }).format(value)
  }

  const total = data.reduce((sum, item) => sum + item.total, 0)

  const CustomTooltip = ({ active, payload }: any) => {
    if (active && payload && payload.length) {
      const item = payload[0].payload
      const percentage = ((item.total / total) * 100).toFixed(1)
      return (
        <div className="bg-white border border-slate-200 rounded-lg p-3 shadow-lg">
          <p className="text-sm font-medium text-slate-600">{item.display_name}</p>
          <p className="text-lg font-bold text-slate-900">
            {formatCurrency(item.total)}
          </p>
          <p className="text-xs text-slate-500">{percentage}% do total</p>
        </div>
      )
    }
    return null
  }

  const renderCustomLabel = ({ cx, cy }: any) => {
    return (
      <text x={cx} y={cy} textAnchor="middle" dominantBaseline="middle">
        <tspan x={cx} y={cy - 8} className="text-lg font-bold fill-slate-900">
          {formatCurrency(total)}
        </tspan>
        <tspan x={cx} y={cy + 12} className="text-xs fill-slate-500">
          Total
        </tspan>
      </text>
    )
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 hover:shadow-md transition-shadow h-[280px]"
    >
      <h3 className="text-sm font-medium text-slate-500 mb-2">{name}</h3>
      
      <ResponsiveContainer width="100%" height="90%">
        <PieChart>
          <Pie
            data={data}
            cx="50%"
            cy="50%"
            innerRadius={50}
            outerRadius={80}
            paddingAngle={2}
            dataKey="total"
            nameKey="display_name"
            labelLine={false}
            label={renderCustomLabel}
          >
            {data.map((entry, index) => (
              <Cell 
                key={`cell-${index}`} 
                fill={PROVIDER_COLORS[entry.provider] || COLORS[index % COLORS.length]}
              />
            ))}
          </Pie>
          <Tooltip content={<CustomTooltip />} />
          <Legend
            layout="horizontal"
            align="center"
            verticalAlign="bottom"
            formatter={(value) => (
              <span className="text-xs text-slate-600">{value}</span>
            )}
          />
        </PieChart>
      </ResponsiveContainer>
    </motion.div>
  )
}
