'use client'

import { useState, useEffect } from 'react'
import { Loader2, Check, AlertCircle, Database, Bot, Zap, Search } from 'lucide-react'
import { motion, AnimatePresence } from 'framer-motion'

interface ExecutionStep {
  stage: string
  message: string
  detail?: string
  timestamp: string
  duration_ms?: number
  data?: Record<string, unknown>
}

interface ExecutionStatusProps {
  steps: ExecutionStep[]
  isComplete: boolean
  isAdmin?: boolean
}

const stageIcons: Record<string, React.ReactNode> = {
  received: <Zap className="w-4 h-4" />,
  analyzing: <Bot className="w-4 h-4" />,
  identifying_tools: <Search className="w-4 h-4" />,
  calling_api: <Database className="w-4 h-4" />,
  processing_result: <Database className="w-4 h-4" />,
  formatting: <Bot className="w-4 h-4" />,
  complete: <Check className="w-4 h-4" />,
  error: <AlertCircle className="w-4 h-4" />,
}

const stageColors: Record<string, string> = {
  received: 'text-blue-500',
  analyzing: 'text-purple-500',
  identifying_tools: 'text-indigo-500',
  calling_api: 'text-amber-500',
  processing_result: 'text-green-500',
  formatting: 'text-purple-500',
  complete: 'text-green-600',
  error: 'text-red-500',
}

export default function ExecutionStatus({ steps, isComplete, isAdmin = false }: ExecutionStatusProps) {
  const [currentStep, setCurrentStep] = useState<ExecutionStep | null>(null)

  useEffect(() => {
    if (steps.length > 0) {
      setCurrentStep(steps[steps.length - 1])
    }
  }, [steps])

  if (!currentStep) return null

  // Versão simplificada para usuário comum
  if (!isAdmin) {
    return (
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        exit={{ opacity: 0, y: -10 }}
        className="flex items-center gap-3 px-4 py-3 bg-slate-50 dark:bg-slate-800/50 rounded-lg border border-slate-200 dark:border-slate-700"
      >
        <div className={`${stageColors[currentStep.stage] || 'text-slate-500'}`}>
          {isComplete ? (
            <Check className="w-5 h-5" />
          ) : (
            <Loader2 className="w-5 h-5 animate-spin" />
          )}
        </div>
        <span className="text-sm text-slate-700 dark:text-slate-300">
          {currentStep.message}
        </span>
      </motion.div>
    )
  }

  // Versão completa para admin (debug)
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      className="bg-slate-900 rounded-lg border border-slate-700 overflow-hidden"
    >
      {/* Header */}
      <div className="px-4 py-2 bg-slate-800 border-b border-slate-700 flex items-center justify-between">
        <span className="text-xs font-mono text-slate-400">🔧 Debug Mode</span>
        <span className="text-xs font-mono text-slate-500">
          {steps.length} steps
        </span>
      </div>

      {/* Steps List */}
      <div className="max-h-64 overflow-y-auto p-2 space-y-1">
        <AnimatePresence>
          {steps.map((step, index) => (
            <motion.div
              key={`${step.stage}-${index}`}
              initial={{ opacity: 0, x: -10 }}
              animate={{ opacity: 1, x: 0 }}
              transition={{ delay: index * 0.05 }}
              className="flex items-start gap-2 px-2 py-1.5 rounded hover:bg-slate-800/50"
            >
              {/* Icon */}
              <div className={`mt-0.5 ${stageColors[step.stage] || 'text-slate-500'}`}>
                {stageIcons[step.stage] || <Zap className="w-4 h-4" />}
              </div>

              {/* Content */}
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2">
                  <span className="text-xs font-mono text-slate-300">
                    {step.message}
                  </span>
                  {step.duration_ms && step.duration_ms > 0 && (
                    <span className="text-xs font-mono text-slate-500">
                      {step.duration_ms}ms
                    </span>
                  )}
                </div>

                {/* Detail */}
                {step.detail && (
                  <div className="text-xs font-mono text-slate-500 truncate">
                    {step.detail}
                  </div>
                )}

                {/* Data (collapsed by default) */}
                {step.data && (
                  <details className="mt-1">
                    <summary className="text-xs font-mono text-slate-600 cursor-pointer hover:text-slate-400">
                      Ver dados
                    </summary>
                    <pre className="mt-1 p-2 bg-slate-950 rounded text-xs font-mono text-slate-400 overflow-x-auto">
                      {JSON.stringify(step.data, null, 2)}
                    </pre>
                  </details>
                )}
              </div>

              {/* Timestamp */}
              <span className="text-xs font-mono text-slate-600 whitespace-nowrap">
                {new Date(step.timestamp).toLocaleTimeString('pt-BR', {
                  hour: '2-digit',
                  minute: '2-digit',
                  second: '2-digit',
                  fractionalSecondDigits: 3,
                })}
              </span>
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      {/* Current Status */}
      <div className="px-4 py-2 bg-slate-800 border-t border-slate-700">
        <div className="flex items-center gap-2">
          {isComplete ? (
            <Check className="w-4 h-4 text-green-500" />
          ) : (
            <Loader2 className="w-4 h-4 animate-spin text-amber-500" />
          )}
          <span className="text-xs font-mono text-slate-300">
            {currentStep.message}
          </span>
        </div>
      </div>
    </motion.div>
  )
}
