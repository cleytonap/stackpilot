'use client'

import { motion } from 'framer-motion'
import { CheckCircle2, AlertTriangle, ShieldCheck, Database, Clock, Info } from 'lucide-react'

interface Badge {
  provider: string
  actions: string[]
  icon: string
  label: string
}

interface Warning {
  type: string
  message: string
  icon: string
}

interface ProvenanceSummary {
  badges: Badge[]
  warnings: Warning[]
  confidence: number
  verified: boolean
}

interface VerificationMetadata {
  is_verified: boolean
  confidence_score: number
  warnings: string[]
  providers_used: string[]
}

interface ResponseMetadata {
  tool_calls: string[]
  execution_time_ms: number
}

interface VerificationBadgesProps {
  verification: VerificationMetadata
  provenance: ProvenanceSummary
  metadata: ResponseMetadata
  isAdmin?: boolean
}

const providerIcons: Record<string, string> = {
  asaas: '💳',
  mercadopago: '🟡',
  pagseguro: '🟢',
  slack: '💬',
  email: '📧',
  whatsapp: '📱',
}

export default function VerificationBadges({
  verification,
  provenance,
  metadata,
  isAdmin = false,
}: VerificationBadgesProps) {
  // Se não tem dados de verificação, não renderiza
  if (!verification && !provenance) return null

  const hasWarnings = provenance?.warnings?.length > 0 || verification?.warnings?.length > 0
  const isVerified = verification?.is_verified ?? provenance?.verified

  return (
    <motion.div
      initial={{ opacity: 0, y: 5 }}
      animate={{ opacity: 1, y: 0 }}
      className="mt-3 pt-3 border-t border-slate-200 dark:border-slate-700"
    >
      {/* Status Principal */}
      <div className="flex items-center gap-2 mb-2">
        {isVerified ? (
          <div className="flex items-center gap-1.5 text-green-600 dark:text-green-400">
            <ShieldCheck className="w-4 h-4" />
            <span className="text-xs font-medium">Dados verificados</span>
          </div>
        ) : hasWarnings ? (
          <div className="flex items-center gap-1.5 text-amber-600 dark:text-amber-400">
            <AlertTriangle className="w-4 h-4" />
            <span className="text-xs font-medium">Verificação parcial</span>
          </div>
        ) : (
          <div className="flex items-center gap-1.5 text-slate-500">
            <Info className="w-4 h-4" />
            <span className="text-xs font-medium">Resposta do assistente</span>
          </div>
        )}

        {/* Confidence Score */}
        {verification?.confidence_score !== undefined && (
          <div className="ml-auto flex items-center gap-1">
            <div className="w-16 h-1.5 bg-slate-200 dark:bg-slate-700 rounded-full overflow-hidden">
              <div
                className={`h-full rounded-full transition-all ${
                  verification.confidence_score >= 0.8
                    ? 'bg-green-500'
                    : verification.confidence_score >= 0.5
                    ? 'bg-amber-500'
                    : 'bg-red-500'
                }`}
                style={{ width: `${verification.confidence_score * 100}%` }}
              />
            </div>
            <span className="text-xs text-slate-500 font-mono">
              {Math.round(verification.confidence_score * 100)}%
            </span>
          </div>
        )}
      </div>

      {/* Badges de Provedores */}
      {provenance?.badges && provenance.badges.length > 0 && (
        <div className="flex flex-wrap gap-2 mb-2">
          {provenance.badges.map((badge, index) => (
            <motion.span
              key={`${badge.provider}-${index}`}
              initial={{ opacity: 0, scale: 0.9 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ delay: index * 0.1 }}
              className="inline-flex items-center gap-1.5 px-2 py-1 bg-slate-100 dark:bg-slate-800 rounded-full text-xs"
            >
              <span>{providerIcons[badge.provider] || badge.icon || '📊'}</span>
              <span className="text-slate-700 dark:text-slate-300">{badge.label}</span>
              {isAdmin && badge.actions.length > 0 && (
                <span className="text-slate-500 font-mono text-[10px]">
                  ({badge.actions.join(', ')})
                </span>
              )}
            </motion.span>
          ))}
        </div>
      )}

      {/* Warnings */}
      {hasWarnings && (
        <div className="space-y-1 mb-2">
          {provenance?.warnings?.map((warning, index) => (
            <div
              key={index}
              className="flex items-center gap-2 text-xs text-amber-600 dark:text-amber-400"
            >
              <AlertTriangle className="w-3 h-3" />
              <span>{warning.message}</span>
            </div>
          ))}
          {verification?.warnings?.map((warning, index) => (
            <div
              key={`v-${index}`}
              className="flex items-center gap-2 text-xs text-amber-600 dark:text-amber-400"
            >
              <AlertTriangle className="w-3 h-3" />
              <span>{warning}</span>
            </div>
          ))}
        </div>
      )}

      {/* Metadata para Admin */}
      {isAdmin && metadata && (
        <div className="mt-2 pt-2 border-t border-slate-200 dark:border-slate-700">
          <div className="flex items-center gap-4 text-xs text-slate-500">
            {metadata.tool_calls && metadata.tool_calls.length > 0 && (
              <div className="flex items-center gap-1">
                <Database className="w-3 h-3" />
                <span className="font-mono">{metadata.tool_calls.length} calls</span>
              </div>
            )}
            {metadata.execution_time_ms > 0 && (
              <div className="flex items-center gap-1">
                <Clock className="w-3 h-3" />
                <span className="font-mono">{metadata.execution_time_ms}ms</span>
              </div>
            )}
          </div>

          {/* Tool calls detail */}
          {metadata.tool_calls && metadata.tool_calls.length > 0 && (
            <details className="mt-2">
              <summary className="text-xs text-slate-500 cursor-pointer hover:text-slate-400">
                Ver chamadas de API
              </summary>
              <div className="mt-1 p-2 bg-slate-100 dark:bg-slate-800 rounded text-xs font-mono">
                {metadata.tool_calls.map((call, i) => (
                  <div key={i} className="text-slate-600 dark:text-slate-400">
                    {i + 1}. {call}
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}
    </motion.div>
  )
}
