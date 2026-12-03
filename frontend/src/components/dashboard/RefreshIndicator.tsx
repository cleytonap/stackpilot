'use client'

import { motion } from 'framer-motion'
import { RefreshCw, Clock } from 'lucide-react'

interface RefreshIndicatorProps {
  secondsUntilRefresh: number
  isRefreshing: boolean
  canManualRefresh: boolean
  onRefresh: () => void
}

export function RefreshIndicator({
  secondsUntilRefresh,
  isRefreshing,
  canManualRefresh,
  onRefresh,
}: RefreshIndicatorProps) {
  const progress = ((60 - secondsUntilRefresh) / 60) * 100

  return (
    <div className="flex items-center gap-3">
      {/* Countdown circle */}
      <div className="relative w-10 h-10">
        <svg className="w-10 h-10 transform -rotate-90">
          {/* Background circle */}
          <circle
            cx="20"
            cy="20"
            r="16"
            stroke="#e2e8f0"
            strokeWidth="3"
            fill="none"
          />
          {/* Progress circle */}
          <motion.circle
            cx="20"
            cy="20"
            r="16"
            stroke="#6366f1"
            strokeWidth="3"
            fill="none"
            strokeLinecap="round"
            strokeDasharray={100.53}
            strokeDashoffset={100.53 - (100.53 * progress) / 100}
            initial={false}
            animate={{ strokeDashoffset: 100.53 - (100.53 * progress) / 100 }}
            transition={{ duration: 0.5 }}
          />
        </svg>
        <div className="absolute inset-0 flex items-center justify-center">
          <span className="text-xs font-medium text-slate-600">
            {secondsUntilRefresh}s
          </span>
        </div>
      </div>

      {/* Refresh button */}
      <button
        onClick={onRefresh}
        disabled={!canManualRefresh || isRefreshing}
        className={`
          flex items-center gap-2 px-3 py-2 rounded-lg text-sm font-medium
          transition-all duration-200
          ${canManualRefresh && !isRefreshing
            ? 'bg-indigo-50 text-indigo-600 hover:bg-indigo-100 cursor-pointer'
            : 'bg-slate-100 text-slate-400 cursor-not-allowed'
          }
        `}
        title={!canManualRefresh ? 'Aguarde para atualizar novamente' : 'Atualizar agora'}
      >
        <RefreshCw 
          className={`w-4 h-4 ${isRefreshing ? 'animate-spin' : ''}`} 
        />
        <span className="hidden sm:inline">
          {isRefreshing ? 'Atualizando...' : 'Atualizar'}
        </span>
      </button>

      {/* Last update info */}
      <div className="hidden md:flex items-center gap-1 text-xs text-slate-400">
        <Clock className="w-3 h-3" />
        <span>Auto-refresh em {secondsUntilRefresh}s</span>
      </div>
    </div>
  )
}
