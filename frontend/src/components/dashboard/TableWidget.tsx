'use client'

import { motion } from 'framer-motion'
import { AlertCircle, CheckCircle, Clock, XCircle, AlertTriangle } from 'lucide-react'
import { MetricValue, Transaction } from '@/types/dashboard'

interface TableWidgetProps {
  name: string
  metric: MetricValue | undefined
  isLoading?: boolean
}

const STATUS_CONFIG: Record<string, { icon: typeof CheckCircle; color: string; label: string }> = {
  RECEIVED: { icon: CheckCircle, color: 'text-emerald-600 bg-emerald-50', label: 'Recebido' },
  CONFIRMED: { icon: CheckCircle, color: 'text-emerald-600 bg-emerald-50', label: 'Confirmado' },
  approved: { icon: CheckCircle, color: 'text-emerald-600 bg-emerald-50', label: 'Aprovado' },
  PAID: { icon: CheckCircle, color: 'text-emerald-600 bg-emerald-50', label: 'Pago' },
  PENDING: { icon: Clock, color: 'text-amber-600 bg-amber-50', label: 'Pendente' },
  pending: { icon: Clock, color: 'text-amber-600 bg-amber-50', label: 'Pendente' },
  WAITING: { icon: Clock, color: 'text-amber-600 bg-amber-50', label: 'Aguardando' },
  OVERDUE: { icon: AlertTriangle, color: 'text-red-600 bg-red-50', label: 'Vencido' },
  CANCELED: { icon: XCircle, color: 'text-slate-500 bg-slate-50', label: 'Cancelado' },
  rejected: { icon: XCircle, color: 'text-red-600 bg-red-50', label: 'Rejeitado' },
}

const PROVIDER_LABELS: Record<string, string> = {
  asaas: 'Asaas',
  mercadopago: 'MercadoPago',
  pagseguro: 'PagSeguro',
}

export function TableWidget({ name, metric, isLoading }: TableWidgetProps) {
  if (isLoading) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 animate-pulse">
        <div className="h-4 bg-slate-200 rounded w-1/4 mb-4"></div>
        <div className="space-y-3">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-12 bg-slate-100 rounded"></div>
          ))}
        </div>
      </div>
    )
  }

  if (!metric || metric.error || !Array.isArray(metric.value)) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100">
        <h3 className="text-sm font-medium text-slate-500 mb-4">{name}</h3>
        <div className="flex items-center justify-center py-8">
          <div className="flex items-center gap-2 text-amber-600">
            <AlertCircle className="w-5 h-5" />
            <span className="text-sm">{metric?.error || 'Dados indisponíveis'}</span>
          </div>
        </div>
      </div>
    )
  }

  const transactions: Transaction[] = metric.value

  if (transactions.length === 0) {
    return (
      <div className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100">
        <h3 className="text-sm font-medium text-slate-500 mb-4">{name}</h3>
        <div className="flex items-center justify-center py-8">
          <span className="text-sm text-slate-400">Nenhuma transação encontrada</span>
        </div>
      </div>
    )
  }

  const formatCurrency = (value: number) => {
    return new Intl.NumberFormat('pt-BR', {
      style: 'currency',
      currency: 'BRL',
    }).format(value)
  }

  const formatDate = (dateStr: string) => {
    if (!dateStr) return '-'
    const date = new Date(dateStr)
    return date.toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' })
  }

  const getStatusConfig = (status: string) => {
    return STATUS_CONFIG[status] || { 
      icon: Clock, 
      color: 'text-slate-500 bg-slate-50', 
      label: status 
    }
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-white rounded-2xl p-6 shadow-sm border border-slate-100 hover:shadow-md transition-shadow"
    >
      <h3 className="text-sm font-medium text-slate-500 mb-4">{name}</h3>
      
      <div className="overflow-x-auto">
        <table className="w-full">
          <thead>
            <tr className="border-b border-slate-100">
              <th className="text-left py-2 px-2 text-xs font-medium text-slate-400 uppercase">Data</th>
              <th className="text-left py-2 px-2 text-xs font-medium text-slate-400 uppercase">Descrição</th>
              <th className="text-left py-2 px-2 text-xs font-medium text-slate-400 uppercase">Provedor</th>
              <th className="text-left py-2 px-2 text-xs font-medium text-slate-400 uppercase">Status</th>
              <th className="text-right py-2 px-2 text-xs font-medium text-slate-400 uppercase">Valor</th>
            </tr>
          </thead>
          <tbody>
            {transactions.map((tx, index) => {
              const statusConfig = getStatusConfig(tx.status)
              const StatusIcon = statusConfig.icon

              return (
                <tr 
                  key={`${tx.id}-${index}`}
                  className="border-b border-slate-50 last:border-0 hover:bg-slate-50 transition-colors"
                >
                  <td className="py-3 px-2 text-sm text-slate-600">
                    {formatDate(tx.date)}
                  </td>
                  <td className="py-3 px-2 text-sm text-slate-700 max-w-[200px] truncate">
                    {tx.description || '-'}
                  </td>
                  <td className="py-3 px-2">
                    <span className="text-xs font-medium px-2 py-1 rounded bg-slate-100 text-slate-600">
                      {PROVIDER_LABELS[tx.provider] || tx.provider}
                    </span>
                  </td>
                  <td className="py-3 px-2">
                    <span className={`inline-flex items-center gap-1 text-xs font-medium px-2 py-1 rounded ${statusConfig.color}`}>
                      <StatusIcon className="w-3 h-3" />
                      {statusConfig.label}
                    </span>
                  </td>
                  <td className="py-3 px-2 text-right text-sm font-medium text-slate-900">
                    {formatCurrency(tx.amount)}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </motion.div>
  )
}
