import type { Metadata } from 'next'
import { Inter } from 'next/font/google'
import './globals.css'
import { AuthProvider } from '@/contexts/AuthContext'
import { I18nProvider } from '@/contexts/I18nContext'
import { GoogleAnalytics } from '@/components/GoogleAnalytics'
import { PostHogProvider } from '@/components/PostHogProvider'

const inter = Inter({ subsets: ['latin'] })

export const metadata: Metadata = {
  metadataBase: new URL('https://stackpilot-ai.com'),
  title: 'StackPilot — Opere seu financeiro pelo WhatsApp',
  description:
    'Cobre clientes, consulte pagamentos e gerencie sua agenda enviando mensagens no WhatsApp. Integra com Asaas, Mercado Pago e Google Calendar. Gratuito para MEI e pequenos negócios.',
  keywords: [
    'cobrança pelo whatsapp',
    'gestão financeira whatsapp',
    'asaas whatsapp',
    'mercado pago whatsapp',
    'MEI',
    'freelancer',
    'microempresa',
    'cobrar clientes',
    'consultar pagamentos',
    'inteligência artificial',
    'assistente financeiro',
    'StackPilot',
  ],
  robots: {
    index: true,
    follow: true,
  },
  openGraph: {
    title: 'StackPilot — Opere seu financeiro pelo WhatsApp',
    description:
      'Cobre clientes, consulte pagamentos e gerencie sua agenda pelo WhatsApp com IA. Gratuito para MEI e pequenos negócios.',
    type: 'website',
    locale: 'pt_BR',
    siteName: 'StackPilot',
  },
  twitter: {
    card: 'summary_large_image',
    title: 'StackPilot — Opere seu financeiro pelo WhatsApp',
    description:
      'Cobre clientes, consulte pagamentos e gerencie sua agenda pelo WhatsApp com IA. Gratuito para MEI e pequenos negócios.',
  },
  icons: {
    icon: [
      { url: '/favicon.svg', type: 'image/svg+xml' },
    ],
    apple: '/icon.svg',
  },
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  const gaId = process.env.NEXT_PUBLIC_GA_MEASUREMENT_ID || '';

  return (
    <html lang="pt-BR" suppressHydrationWarning>
      <body className={inter.className}>
        <GoogleAnalytics measurementId={gaId} />
        <PostHogProvider />
        <I18nProvider>
          <AuthProvider>{children}</AuthProvider>
        </I18nProvider>
        {/* Server-rendered footer with privacy links — visible to crawlers/bots */}
        <footer style={{ textAlign: 'center', padding: '16px', fontSize: '12px' }}>
          <a href="https://stackpilot-ai.com/privacy" style={{ color: '#64748b', marginRight: '16px', textDecoration: 'none' }}>Política de Privacidade</a>
          <a href="https://stackpilot-ai.com/terms" style={{ color: '#64748b', textDecoration: 'none' }}>Termos de Uso</a>
        </footer>
      </body>
    </html>
  )
}
