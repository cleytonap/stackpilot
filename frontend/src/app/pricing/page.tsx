'use client'

import Link from 'next/link'
import { motion } from 'framer-motion'
import { Terminal, Check, ArrowRight, Sparkles, MessageSquare, Plug, Clock, HelpCircle, Smartphone } from 'lucide-react'
import { useTranslation } from '@/contexts/I18nContext'
import LanguageSelector from '@/components/LanguageSelector'

const WA_LINK = 'https://wa.me/5511999990000?text=Vim%20pelo%20site%20%E2%80%94%20quero%20testar%20o%20StackPilot%21'

export default function PricingPage() {
  const { t } = useTranslation()

  const plans = [
    {
      name: t('pricing.plans.free.name'),
      price: 0,
      description: t('pricing.plans.free.description'),
      features: (t('pricing.plans.free.features') as unknown as string[]).map((text: string) => ({ text, included: true })),
      cta: t('pricing.startFree'),
      ctaLink: WA_LINK,
      popular: false,
      available: true,
    },
    {
      name: t('pricing.plans.pro.name'),
      price: null,
      description: t('pricing.plans.pro.description'),
      features: (t('pricing.plans.pro.features') as unknown as string[]).map((text: string) => ({ text, included: true })),
      cta: t('pricing.comingSoon'),
      ctaLink: '#',
      popular: false,
      available: false,
    },
  ]

  const faqs = [
    { question: t('pricing.faq1q'), answer: t('pricing.faq1a') },
    { question: t('pricing.faq2q'), answer: t('pricing.faq2a') },
    { question: t('pricing.faq3q'), answer: t('pricing.faq3a') },
    { question: t('pricing.faq4q'), answer: t('pricing.faq4a') },
  ]

  return (
    <div className="min-h-screen bg-[#fafaf8]">

      {/* Navigation — matches landing page */}
      <nav className="sticky top-0 z-50 bg-[#fafaf8]/80 backdrop-blur-lg border-b border-gray-100/80">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 sm:py-4 flex justify-between items-center">
          <Link href="/" className="flex items-center space-x-2">
            <div className="bg-[#1a1a2e] p-1.5 sm:p-2 rounded-lg sm:rounded-xl">
              <Terminal className="w-4 h-4 sm:w-5 sm:h-5 text-white" />
            </div>
            <span className="text-lg sm:text-xl font-bold text-[#1a1a2e]">StackPilot</span>
          </Link>
          <div className="flex items-center space-x-3 sm:space-x-5">
            <LanguageSelector variant="compact" />
            <Link href="/" className="text-sm font-medium text-[#4a4a5a] hover:text-[#1a1a2e] transition-colors hidden sm:block">
              Home
            </Link>
            <a href={WA_LINK} target="_blank" rel="noopener noreferrer" className="px-3 py-1.5 sm:px-4 sm:py-2 text-sm font-medium text-white bg-[#25D366] rounded-lg hover:bg-[#20bd5a] transition-all shadow-sm">
              {t('landing.cta.button_short')}
            </a>
          </div>
        </div>
      </nav>

      {/* Header with early access badge */}
      <div className="relative z-10 overflow-hidden">
        <div className="absolute inset-0 pointer-events-none">
          <div className="absolute -top-40 -right-40 w-[600px] h-[600px] bg-gradient-to-br from-[#25D366]/10 via-[#25D366]/5 to-transparent rounded-full blur-3xl" />
          <div className="absolute -bottom-20 -left-20 w-[400px] h-[400px] bg-gradient-to-tr from-[#ff6b3d]/8 to-transparent rounded-full blur-3xl" />
        </div>

        <div className="relative max-w-7xl mx-auto px-4 sm:px-6 pt-10 sm:pt-16 pb-12 sm:pb-16 text-center">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
          >
            {/* Early Access badge — same style as landing hero */}
            <div className="inline-flex items-center space-x-2 bg-[#25D366]/10 border border-[#25D366]/25 rounded-full px-3 sm:px-4 py-1.5 mb-5 sm:mb-6">
              <div className="w-2 h-2 bg-[#25D366] rounded-full animate-pulse" />
              <span className="text-xs sm:text-sm font-semibold text-[#1a8d47]">{t('pricing.badge')}</span>
            </div>

            <h1 className="text-3xl sm:text-4xl md:text-5xl font-black text-[#1a1a2e] tracking-tight mb-4">
              {t('pricing.title')}
            </h1>
            <p className="text-base sm:text-lg text-[#5a5a6e] max-w-2xl mx-auto mb-4">
              {t('pricing.subtitle')}
            </p>
            <p className="text-sm text-[#1a8d47] font-medium max-w-xl mx-auto">
              {t('pricing.earlyAccessNote')}
            </p>
          </motion.div>
        </div>
      </div>

      {/* Plans Grid */}
      <div className="relative z-10 max-w-5xl mx-auto px-4 sm:px-6 pb-16 sm:pb-20">
        <div className="grid md:grid-cols-2 gap-6 sm:gap-8">
          {plans.map((plan, index) => (
            <motion.div
              key={plan.name}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: index * 0.1 }}
              className={`relative bg-white rounded-2xl p-6 sm:p-8 border-2 ${
                plan.available
                  ? 'border-[#25D366] shadow-xl shadow-[#25D366]/10'
                  : 'border-gray-200'
              }`}
            >
              {plan.available && (
                <div className="absolute -top-3 left-1/2 -translate-x-1/2">
                  <span className="bg-gradient-to-r from-[#ff6b3d] to-[#ee5a24] text-white text-xs font-bold px-3 py-1 rounded-full whitespace-nowrap">
                    {t('pricing.startFreeNow')}
                  </span>
                </div>
              )}

              <div className="text-center mb-6">
                <h3 className="text-xl font-bold text-[#1a1a2e] mb-2">{plan.name}</h3>
                <p className="text-[#5a5a6e] text-sm mb-4">{plan.description}</p>
                <div className="flex items-baseline justify-center gap-1">
                  {plan.price !== null ? (
                    <span className="text-4xl font-black text-[#1a1a2e]">
                      R${plan.price}
                    </span>
                  ) : (
                    <span className="text-3xl font-bold text-[#8a8a9a]">
                      {t('pricing.comingSoon')}
                    </span>
                  )}
                </div>
              </div>

              <ul className="space-y-3 mb-8">
                {plan.features.map((feature, i) => (
                  <li key={i} className="flex items-center gap-3">
                    <Check className={`w-5 h-5 flex-shrink-0 ${plan.available ? 'text-[#25D366]' : 'text-gray-300'}`} />
                    <span className={plan.available ? 'text-[#3a3a4e]' : 'text-[#8a8a9a]'}>
                      {feature.text}
                    </span>
                  </li>
                ))}
              </ul>

              {plan.available ? (
                <a
                  href={plan.ctaLink}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-full font-bold transition-all bg-gradient-to-r from-[#ff6b3d] to-[#ee5a24] text-white hover:shadow-lg hover:shadow-[#ff6b3d]/25 hover:-translate-y-0.5"
                >
                  <Sparkles className="w-4 h-4" />
                  {plan.cta}
                </a>
              ) : (
                <button
                  disabled
                  className="w-full flex items-center justify-center gap-2 py-3 px-4 rounded-full font-bold bg-gray-100 text-[#8a8a9a] cursor-not-allowed"
                >
                  {plan.cta}
                </button>
              )}
            </motion.div>
          ))}
        </div>

        <p className="text-center text-[#5a5a6e] mt-8 text-sm">
          {t('pricing.paidPlansNote')}
          <a href={WA_LINK} target="_blank" rel="noopener noreferrer" className="text-[#1a8d47] hover:underline ml-1 font-medium">
            {t('pricing.startFreeNow')}
          </a>
        </p>
      </div>

      {/* Features Comparison — dark section like landing */}
      <div className="relative z-10 bg-[#1a1a2e] py-16 sm:py-20 overflow-hidden">
        <div className="absolute top-0 left-0 w-full h-px bg-gradient-to-r from-transparent via-[#25D366]/40 to-transparent" />
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <h2 className="text-2xl sm:text-3xl font-bold text-white text-center mb-10 sm:mb-12">
            {t('pricing.included')}
          </h2>

          <div className="grid grid-cols-2 md:grid-cols-5 gap-6 sm:gap-8">
            <div className="text-center">
              <div className="w-12 h-12 bg-[#25D366]/15 rounded-xl flex items-center justify-center mx-auto mb-4">
                <MessageSquare className="w-6 h-6 text-[#25D366]" />
              </div>
              <h3 className="font-bold text-white mb-2 text-sm sm:text-base">{t('pricing.aiQueries')}</h3>
              <p className="text-sm text-[#8a8a9a]">
                {t('pricing.aiQueriesDesc')}
              </p>
            </div>

            <div className="text-center">
              <div className="w-12 h-12 bg-[#ff6b3d]/15 rounded-xl flex items-center justify-center mx-auto mb-4">
                <Plug className="w-6 h-6 text-[#ff6b3d]" />
              </div>
              <h3 className="font-bold text-white mb-2 text-sm sm:text-base">{t('pricing.integrationsTitle')}</h3>
              <p className="text-sm text-[#8a8a9a]">
                {t('pricing.integrationsDesc')}
              </p>
            </div>

            <div className="text-center">
              <div className="w-12 h-12 bg-[#25D366]/15 rounded-xl flex items-center justify-center mx-auto mb-4">
                <Smartphone className="w-6 h-6 text-[#25D366]" />
              </div>
              <h3 className="font-bold text-white mb-2 text-sm sm:text-base">{t('pricing.whatsapp')}</h3>
              <p className="text-sm text-[#8a8a9a]">
                {t('pricing.whatsappDesc')}
              </p>
            </div>

            <div className="text-center">
              <div className="w-12 h-12 bg-[#0ea5e9]/15 rounded-xl flex items-center justify-center mx-auto mb-4">
                <Clock className="w-6 h-6 text-[#0ea5e9]" />
              </div>
              <h3 className="font-bold text-white mb-2 text-sm sm:text-base">{t('pricing.history')}</h3>
              <p className="text-sm text-[#8a8a9a]">
                {t('pricing.historyDesc')}
              </p>
            </div>

            <div className="text-center col-span-2 md:col-span-1">
              <div className="w-12 h-12 bg-purple-500/15 rounded-xl flex items-center justify-center mx-auto mb-4">
                <HelpCircle className="w-6 h-6 text-purple-400" />
              </div>
              <h3 className="font-bold text-white mb-2 text-sm sm:text-base">{t('pricing.support')}</h3>
              <p className="text-sm text-[#8a8a9a]">
                {t('pricing.supportDesc')}
              </p>
            </div>
          </div>
        </div>
        <div className="absolute bottom-0 left-0 w-full h-px bg-gradient-to-r from-transparent via-[#25D366]/40 to-transparent" />
      </div>

      {/* FAQ */}
      <div className="relative z-10 py-16 sm:py-20">
        <div className="max-w-3xl mx-auto px-4 sm:px-6">
          <h2 className="text-2xl sm:text-3xl font-bold text-[#1a1a2e] text-center mb-10 sm:mb-12">
            {t('pricing.faq')}
          </h2>

          <div className="space-y-4 sm:space-y-6">
            {faqs.map((faq, index) => (
              <motion.div
                key={index}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ delay: index * 0.1 }}
                className="bg-white rounded-xl p-5 sm:p-6 border border-gray-200 shadow-sm"
              >
                <h3 className="font-bold text-[#1a1a2e] mb-2">{faq.question}</h3>
                <p className="text-[#5a5a6e]">{faq.answer}</p>
              </motion.div>
            ))}
          </div>
        </div>
      </div>

      {/* CTA — dark section with early access */}
      <div className="relative z-10 bg-[#1a1a2e] py-14 sm:py-16 overflow-hidden">
        <div className="absolute top-0 left-1/2 -translate-x-1/2 w-[500px] h-[500px] bg-gradient-to-b from-[#ff6b3d]/10 to-transparent rounded-full blur-[100px]" />
        <div className="max-w-3xl mx-auto px-4 sm:px-6 text-center relative z-10">
          <h2 className="text-2xl sm:text-3xl font-bold text-white mb-4">
            {t('pricing.ctaTitle')}
          </h2>
          <p className="text-[#8a8a9a] mb-6 sm:mb-8 text-base sm:text-lg max-w-md mx-auto">
            {t('pricing.ctaSubtitle')}
          </p>
          <a
            href={WA_LINK}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center justify-center gap-2.5 px-8 sm:px-10 py-3.5 sm:py-4 bg-gradient-to-r from-[#ff6b3d] to-[#ee5a24] text-white font-bold rounded-full hover:shadow-xl hover:shadow-[#ff6b3d]/30 hover:-translate-y-0.5 transition-all text-base sm:text-lg"
          >
            <Sparkles className="w-5 h-5" />
            {t('pricing.ctaButton')}
            <ArrowRight className="w-4 h-4" />
          </a>
        </div>
      </div>

      {/* Footer */}
      <footer className="relative z-10 py-6 sm:py-8 border-t border-gray-100 bg-[#fafaf8]">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 text-center">
          <p className="text-[#8a8a9a] text-sm">
            {t('landing.footer.copyright')}
          </p>
          <p className="text-[#b0b0b8] text-xs mt-1">STACKPILOT EXAMPLE LTDA — CNPJ 00.000.000/0001-00</p>
        </div>
      </footer>
    </div>
  )
}
