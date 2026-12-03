'use client'

import { useState, useRef, FormEvent } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { motion } from 'framer-motion'
import { 
  Terminal, ArrowRight, Loader2, CheckCircle2, Mail, User, 
  Building2, Lock, Eye, EyeOff, Briefcase, Users, Hash
} from 'lucide-react'
import ReCAPTCHA from 'react-google-recaptcha'
import { useTranslation } from '@/contexts/I18nContext'
import LanguageSelector from '@/components/LanguageSelector'

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

const companySizeKeys = ['solo', 'micro', 'small', 'medium', 'large'] as const
const businessAreaKeys = ['ecommerce', 'services', 'saas', 'retail', 'food', 'health', 'education', 'finance', 'marketing', 'consulting', 'other'] as const

export default function RegisterPage() {
  const router = useRouter()
  const { t } = useTranslation()
  const recaptchaRef = useRef<ReCAPTCHA>(null)
  
  // Form state
  const [step, setStep] = useState(1)
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [companyName, setCompanyName] = useState('')
  const [companyCnpj, setCompanyCnpj] = useState('')
  const [companySize, setCompanySize] = useState('')
  const [businessArea, setBusinessArea] = useState('')
  
  // UI state
  const [showPassword, setShowPassword] = useState(false)
  const [isLoading, setIsLoading] = useState(false)
  const [isSuccess, setIsSuccess] = useState(false)
  const [error, setError] = useState('')

  const formatCNPJ = (value: string) => {
    const numbers = value.replace(/\D/g, '')
    if (numbers.length <= 14) {
      return numbers
        .replace(/(\d{2})(\d)/, '$1.$2')
        .replace(/(\d{3})(\d)/, '$1.$2')
        .replace(/(\d{3})(\d)/, '$1/$2')
        .replace(/(\d{4})(\d)/, '$1-$2')
    }
    return value.slice(0, 18)
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError('')
    setIsLoading(true)

    try {
      // Get reCAPTCHA token
      const captchaToken = recaptchaRef.current?.getValue()
      if (!captchaToken) {
        setError(t('auth.completeCaptcha'))
        setIsLoading(false)
        return
      }

      const response = await fetch(`${API_URL}/api/v1/auth/register`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          email,
          password,
          full_name: fullName,
          company_name: companyName || null,
          company_cnpj: companyCnpj.replace(/\D/g, '') || null,
          company_size: companySize || null,
          business_area: businessArea || null,
          captcha_token: captchaToken
        })
      })

      if (!response.ok) {
        const data = await response.json()
        throw new Error(data.detail || t('errors.generic'))
      }

      setIsSuccess(true)
    } catch (err: any) {
      setError(err.message || t('errors.generic'))
      recaptchaRef.current?.reset()
    } finally {
      setIsLoading(false)
    }
  }

  if (isSuccess) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center p-6">
        <motion.div 
          initial={{ opacity: 0, scale: 0.95 }}
          animate={{ opacity: 1, scale: 1 }}
          className="max-w-md w-full bg-white rounded-2xl p-8 shadow-xl border border-slate-100 text-center"
        >
          <div className="w-16 h-16 bg-emerald-100 rounded-full flex items-center justify-center mx-auto mb-6">
            <Mail className="w-8 h-8 text-emerald-600" />
          </div>
          <h1 className="text-2xl font-bold text-slate-900 mb-2">{t('auth.verifyEmail')} 📧</h1>
          <p className="text-slate-600 mb-6">
            {t('auth.verifyEmailSent')} <strong>{email}</strong>. 
            {t('auth.verifyEmailClick')}
          </p>
          <p className="text-sm text-slate-500 mb-6">
            {t('auth.verifyEmailSpam')}
          </p>
          <Link
            href="/login"
            className="inline-flex items-center gap-2 text-indigo-600 font-medium hover:text-indigo-700"
          >
            {t('auth.goToLogin')}
            <ArrowRight className="w-4 h-4" />
          </Link>
        </motion.div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Background */}
      <div className="fixed inset-0 z-0 pointer-events-none">
        <div className="absolute top-0 right-0 w-[800px] h-[600px] bg-indigo-200/30 rounded-full blur-3xl -translate-y-1/2" />
        <div className="absolute bottom-0 left-0 w-[600px] h-[400px] bg-purple-200/30 rounded-full blur-3xl translate-y-1/3" />
      </div>

      {/* Header */}
      <nav className="relative z-50 max-w-7xl mx-auto px-6 py-6">
        <Link href="/" className="inline-flex items-center space-x-2">
          <div className="bg-indigo-600 p-2 rounded-lg">
            <Terminal className="w-5 h-5 text-white" />
          </div>
          <span className="text-xl font-bold text-slate-900">StackPilot</span>
        </Link>
      </nav>

      {/* Content */}
      <div className="relative z-10 max-w-7xl mx-auto px-6 py-8">
        <div className="grid lg:grid-cols-2 gap-16 items-start">
          {/* Left - Info */}
          <div className="hidden lg:block">
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
            >
              <h1 className="text-4xl font-bold text-slate-900 mb-6">
                {t('auth.createFreeAccount')}
              </h1>
              
              <p className="text-xl text-slate-600 mb-8 leading-relaxed">
                {t('auth.startUsing')}
              </p>

              <div className="space-y-4">
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-500 mt-0.5" />
                  <div>
                    <p className="font-medium text-slate-900">{t('auth.freePlanIncluded')}</p>
                    <p className="text-sm text-slate-600">{t('auth.freePlanDetails')}</p>
                  </div>
                </div>
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-500 mt-0.5" />
                  <div>
                    <p className="font-medium text-slate-900">{t('auth.setupInMinutes')}</p>
                    <p className="text-sm text-slate-600">{t('auth.setupDetails')}</p>
                  </div>
                </div>
                <div className="flex items-start gap-3">
                  <CheckCircle2 className="w-5 h-5 text-emerald-500 mt-0.5" />
                  <div>
                    <p className="font-medium text-slate-900">{t('auth.dataSecure')}</p>
                    <p className="text-sm text-slate-600">{t('auth.dataSecureDetails')}</p>
                  </div>
                </div>
              </div>
            </motion.div>
          </div>

          {/* Right - Form */}
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: 0.1 }}
          >
            <div className="bg-white rounded-2xl p-8 shadow-xl border border-slate-100">
              {/* Progress */}
              <div className="flex items-center gap-2 mb-6">
                <div className={`flex-1 h-1.5 rounded-full ${step >= 1 ? 'bg-indigo-600' : 'bg-slate-200'}`} />
                <div className={`flex-1 h-1.5 rounded-full ${step >= 2 ? 'bg-indigo-600' : 'bg-slate-200'}`} />
              </div>
              
              <h2 className="text-xl font-bold text-slate-900 mb-6">
                {step === 1 ? t('auth.accessData') : t('auth.aboutCompany')}
              </h2>

              <form onSubmit={handleSubmit} className="space-y-5">
                {error && (
                  <motion.div 
                    initial={{ opacity: 0, y: -10 }}
                    animate={{ opacity: 1, y: 0 }}
                    className="bg-red-50 border border-red-100 text-red-600 p-4 rounded-xl text-sm"
                  >
                    {error}
                  </motion.div>
                )}

                {step === 1 && (
                  <>
                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1">
                        {t('auth.fullName')} *
                      </label>
                      <div className="relative">
                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                          <User className="h-5 w-5 text-slate-400" />
                        </div>
                        <input
                          type="text"
                          required
                          value={fullName}
                          onChange={(e) => setFullName(e.target.value)}
                          className="block w-full pl-10 pr-3 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                          placeholder={t('auth.yourName')}
                        />
                      </div>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1">
                        {t('auth.email')} *
                      </label>
                      <div className="relative">
                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                          <Mail className="h-5 w-5 text-slate-400" />
                        </div>
                        <input
                          type="email"
                          required
                          value={email}
                          onChange={(e) => setEmail(e.target.value)}
                          className="block w-full pl-10 pr-3 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                          placeholder={t('auth.emailPlaceholder')}
                        />
                      </div>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1">
                        {t('auth.password')} *
                      </label>
                      <div className="relative">
                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                          <Lock className="h-5 w-5 text-slate-400" />
                        </div>
                        <input
                          type={showPassword ? 'text' : 'password'}
                          required
                          minLength={6}
                          value={password}
                          onChange={(e) => setPassword(e.target.value)}
                          className="block w-full pl-10 pr-10 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                          placeholder={t('auth.minChars')}
                        />
                        <button
                          type="button"
                          onClick={() => setShowPassword(!showPassword)}
                          className="absolute inset-y-0 right-0 pr-3 flex items-center"
                        >
                          {showPassword ? (
                            <EyeOff className="h-5 w-5 text-slate-400" />
                          ) : (
                            <Eye className="h-5 w-5 text-slate-400" />
                          )}
                        </button>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => {
                        if (fullName && email && password.length >= 6) {
                          setStep(2)
                        }
                      }}
                      disabled={!fullName || !email || password.length < 6}
                      className="w-full flex justify-center items-center py-3 px-4 border border-transparent rounded-xl shadow-lg shadow-indigo-200 text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                    >
                      {t('auth.continue')}
                      <ArrowRight className="w-4 h-4 ml-2" />
                    </button>
                  </>
                )}

                {step === 2 && (
                  <>
                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1">
                        {t('auth.companyName')} <span className="text-slate-400">({t('auth.optional')})</span>
                      </label>
                      <div className="relative">
                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                          <Building2 className="h-5 w-5 text-slate-400" />
                        </div>
                        <input
                          type="text"
                          value={companyName}
                          onChange={(e) => setCompanyName(e.target.value)}
                          className="block w-full pl-10 pr-3 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                          placeholder={t('auth.companyPlaceholder')}
                        />
                      </div>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1">
                        {t('auth.cnpj')} <span className="text-slate-400">({t('auth.optional')})</span>
                      </label>
                      <div className="relative">
                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                          <Hash className="h-5 w-5 text-slate-400" />
                        </div>
                        <input
                          type="text"
                          value={companyCnpj}
                          onChange={(e) => setCompanyCnpj(formatCNPJ(e.target.value))}
                          className="block w-full pl-10 pr-3 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors"
                          placeholder="00.000.000/0000-00"
                        />
                      </div>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1">
                        {t('auth.companySize')} *
                      </label>
                      <div className="relative">
                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                          <Users className="h-5 w-5 text-slate-400" />
                        </div>
                        <select
                          required
                          value={companySize}
                          onChange={(e) => setCompanySize(e.target.value)}
                          className="block w-full pl-10 pr-3 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors appearance-none"
                        >
                          <option value="">{t('auth.select')}</option>
                          {companySizeKeys.map((key) => (
                            <option key={key} value={key}>
                              {t(`auth.companySizes.${key}`)}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div>
                      <label className="block text-sm font-medium text-slate-700 mb-1">
                        {t('auth.businessArea')} *
                      </label>
                      <div className="relative">
                        <div className="absolute inset-y-0 left-0 pl-3 flex items-center pointer-events-none">
                          <Briefcase className="h-5 w-5 text-slate-400" />
                        </div>
                        <select
                          required
                          value={businessArea}
                          onChange={(e) => setBusinessArea(e.target.value)}
                          className="block w-full pl-10 pr-3 py-3 border border-slate-200 rounded-xl focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50 focus:bg-white transition-colors appearance-none"
                        >
                          <option value="">{t('auth.select')}</option>
                          {businessAreaKeys.map((key) => (
                            <option key={key} value={key}>
                              {t(`auth.businessAreas.${key}`)}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div className="flex justify-center">
                      <ReCAPTCHA
                        ref={recaptchaRef}
                        sitekey={process.env.NEXT_PUBLIC_RECAPTCHA_SITE_KEY || 'YOUR_RECAPTCHA_SITE_KEY_HERE'}
                        theme="light"
                      />
                    </div>

                    <div className="flex gap-3">
                      <button
                        type="button"
                        onClick={() => setStep(1)}
                        className="flex-1 py-3 px-4 border border-slate-200 rounded-xl text-sm font-semibold text-slate-700 hover:bg-slate-50 transition-all"
                      >
                        {t('common.back')}
                      </button>
                      <button
                        type="submit"
                        disabled={isLoading || !companySize || !businessArea}
                        className="flex-1 flex justify-center items-center py-3 px-4 border border-transparent rounded-xl shadow-lg shadow-indigo-200 text-sm font-semibold text-white bg-indigo-600 hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-offset-2 focus:ring-indigo-500 disabled:opacity-50 disabled:cursor-not-allowed transition-all"
                      >
                        {isLoading ? (
                          <>
                            <Loader2 className="w-5 h-5 mr-2 animate-spin" />
                            {t('auth.creatingAccount')}
                          </>
                        ) : (
                          t('auth.createAccount')
                        )}
                      </button>
                    </div>
                  </>
                )}

                <p className="text-xs text-slate-500 text-center">
                  {t('auth.privacyAgree')}{' '}
                  <a href="#" className="text-indigo-600 hover:underline">{t('auth.privacyPolicy')}</a>.
                </p>

                <div className="border-t border-slate-200 pt-4 text-center">
                  <p className="text-sm text-slate-600">
                    {t('auth.alreadyHaveAccount')}{' '}
                    <Link href="/login" className="text-indigo-600 font-medium hover:underline">
                      {t('auth.doLogin')}
                    </Link>
                  </p>
                </div>
              </form>
            </div>
          </motion.div>
        </div>
      </div>
    </div>
  )
}
