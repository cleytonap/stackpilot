'use client'

import { createContext, useContext, useState, useEffect, useCallback, ReactNode } from 'react'
import { 
  Locale, 
  locales, 
  defaultLocale, 
  messages, 
  localeNames,
  getStoredLocale, 
  setStoredLocale 
} from '@/i18n'

type Messages = typeof messages['pt-BR']

interface I18nContextType {
  locale: Locale
  setLocale: (locale: Locale) => void
  t: (key: string, params?: Record<string, string | number>) => string
  locales: readonly Locale[]
  localeNames: Record<Locale, string>
}

const I18nContext = createContext<I18nContextType | null>(null)

// Helper para acessar nested keys como "auth.login"
function getNestedValue(obj: any, path: string): string | undefined {
  return path.split('.').reduce((current, key) => current?.[key], obj)
}

// Substitui parâmetros no formato {param}
function interpolate(text: string, params?: Record<string, string | number>): string {
  if (!params) return text
  return Object.entries(params).reduce(
    (result, [key, value]) => result.replace(new RegExp(`\\{${key}\\}`, 'g'), String(value)),
    text
  )
}

interface I18nProviderProps {
  children: ReactNode
}

export function I18nProvider({ children }: I18nProviderProps) {
  const [locale, setLocaleState] = useState<Locale>(defaultLocale)

  // Sincroniza com o idioma detectado/salvo no cliente
  useEffect(() => {
    const stored = getStoredLocale()
    if (stored !== locale) {
      setLocaleState(stored)
    }
    document.documentElement.lang = stored
  }, [])

  const setLocale = useCallback((newLocale: Locale) => {
    setLocaleState(newLocale)
    setStoredLocale(newLocale)
    document.documentElement.lang = newLocale
  }, [])

  const t = useCallback((key: string, params?: Record<string, string | number>): string => {
    const currentMessages = messages[locale] as Messages
    const value = getNestedValue(currentMessages, key)

    if (value === undefined) {
      console.warn(`[i18n] Missing translation for key: ${key}`)
      return key
    }

    return interpolate(value, params)
  }, [locale])

  return (
    <I18nContext.Provider value={{ locale, setLocale, t, locales, localeNames }}>
      {children}
    </I18nContext.Provider>
  )
}

export function useI18n() {
  const context = useContext(I18nContext)
  if (!context) {
    throw new Error('useI18n must be used within an I18nProvider')
  }
  return context
}

// Hook de conveniência para apenas traduções
export function useTranslation() {
  const { t, locale } = useI18n()
  return { t, locale }
}
