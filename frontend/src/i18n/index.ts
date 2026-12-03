import ptBR from './locales/pt-BR.json'
import en from './locales/en.json'
import es from './locales/es.json'

export const locales = ['pt-BR', 'en', 'es'] as const
export type Locale = (typeof locales)[number]

export const defaultLocale: Locale = 'pt-BR'

export const messages = {
  'pt-BR': ptBR,
  'en': en,
  'es': es,
} as const

export const localeNames: Record<Locale, string> = {
  'pt-BR': 'Português (Brasil)',
  'en': 'English',
  'es': 'Español',
}

// Detecta o idioma do navegador
export function detectBrowserLocale(): Locale {
  if (typeof window === 'undefined') return defaultLocale
  
  const browserLang = navigator.language || (navigator as any).userLanguage
  
  // Verifica match exato primeiro
  if (locales.includes(browserLang as Locale)) {
    return browserLang as Locale
  }
  
  // Verifica prefixo (ex: "en-US" -> "en")
  const prefix = browserLang.split('-')[0]
  const match = locales.find(l => l.startsWith(prefix))
  
  return match || defaultLocale
}

// Obtém o idioma salvo no localStorage ou usa o padrão (pt-BR)
export function getStoredLocale(): Locale {
  if (typeof window === 'undefined') return defaultLocale

  const stored = localStorage.getItem('locale')
  if (stored && locales.includes(stored as Locale)) {
    return stored as Locale
  }

  // Se não há preferência salva, usa pt-BR (público-alvo brasileiro)
  return defaultLocale
}

// Salva o idioma no localStorage
export function setStoredLocale(locale: Locale): void {
  if (typeof window === 'undefined') return
  localStorage.setItem('locale', locale)
}
