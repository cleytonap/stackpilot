'use client'

import Link from 'next/link'
import ProviderLogo from '@/components/ProviderLogos'
import { ArrowRight, Terminal, CheckCircle2, MessageSquare, Zap, BarChart3, Clock, XCircle, TrendingUp, FileText, Send, X, Check, Mail } from 'lucide-react'
import { motion } from 'framer-motion'
import LanguageSelector from '@/components/LanguageSelector'
import PhoneMockup, { ChatBubble } from '@/components/PhoneMockup'

const WA_LINK = 'https://wa.me/5511999990000?text=Vim%20pelo%20site%20%E2%80%94%20quero%20testar%20o%20StackPilot%21'

function trackEvent(action: string, label?: string) {
  if (typeof window !== 'undefined' && (window as any).gtag) {
    (window as any).gtag('event', action, {
      event_category: 'landing',
      event_label: label,
    })
  }
}

export default function TestLandingPage() {
  const fadeUp = {
    hidden: { y: 30, opacity: 0 },
    visible: { y: 0, opacity: 1, transition: { duration: 0.6 } }
  }

  return (
    <main className="min-h-screen bg-[#fafaf8]">

      {/* ============================== NAVBAR ============================== */}
      <nav className="sticky top-0 z-50 bg-white/90 backdrop-blur-xl border-b border-gray-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 h-14 flex justify-between items-center">
          {/* Logo */}
          <div className="flex items-center gap-2.5">
            <div className="bg-[#1a1a2e] p-1.5 rounded-lg">
              <Terminal className="w-4 h-4 text-white" />
            </div>
            <span className="text-base font-bold text-[#1a1a2e] tracking-tight">StackPilot</span>
          </div>

          {/* Links */}
          <div className="hidden sm:flex items-center gap-0.5">
            {[
              { label: 'Casos de Uso', href: '/casos-de-uso', as: 'link' },
              { label: 'Como Funciona', href: '#how', as: 'anchor' },
              { label: 'Integrações', href: '#integrations', as: 'anchor' },
              { label: 'Preços', href: '/pricing', as: 'link' },
            ].map((item) =>
              item.as === 'link' ? (
                <Link key={item.label} href={item.href} className="text-sm font-medium text-[#5a5a6e] hover:text-[#1a1a2e] hover:bg-gray-100 rounded-lg px-3 py-1.5 transition-all">
                  {item.label}
                </Link>
              ) : (
                <a key={item.label} href={item.href} className="text-sm font-medium text-[#5a5a6e] hover:text-[#1a1a2e] hover:bg-gray-100 rounded-lg px-3 py-1.5 transition-all">
                  {item.label}
                </a>
              )
            )}
          </div>

          {/* Actions */}
          <div className="flex items-center gap-2">
            <LanguageSelector variant="compact" />
            <a
              href={WA_LINK}
              target="_blank"
              rel="noopener noreferrer"
              onClick={() => trackEvent('cta_nav')}
              className="hidden sm:flex items-center gap-1.5 px-4 py-2 bg-[#1a1a2e] text-white text-sm font-semibold rounded-lg hover:bg-[#2d2d4e] transition-colors"
            >
              Testar grátis
              <ArrowRight className="w-3.5 h-3.5" />
            </a>
          </div>
        </div>
      </nav>

      {/* ============================== BLOCO 1: HERO ============================== */}
      <section className="relative z-10 overflow-hidden pt-8 sm:pt-16 pb-12 sm:pb-24">
        <div className="absolute inset-0 pointer-events-none">
          <div className="absolute -top-40 -right-40 w-[600px] h-[600px] bg-gradient-to-br from-[#25D366]/10 via-[#25D366]/5 to-transparent rounded-full blur-3xl" />
          <div className="absolute -bottom-20 -left-20 w-[400px] h-[400px] bg-gradient-to-tr from-[#ff6b3d]/8 to-transparent rounded-full blur-3xl" />
        </div>

        <div className="relative max-w-7xl mx-auto px-4 sm:px-6">
          <div className="grid lg:grid-cols-2 gap-8 lg:gap-10 items-center">
            <motion.div initial="hidden" animate="visible" variants={{ visible: { transition: { staggerChildren: 0.1 } } }}>
              <motion.h1 variants={fadeUp} className="text-[2rem] sm:text-[3rem] lg:text-[4rem] font-black text-[#1a1a2e] tracking-tight leading-[1.1] mb-5">
                Seu braço direito financeiro{' '}
                <span className="relative inline">
                  <span className="relative z-10 text-transparent bg-clip-text bg-gradient-to-r from-[#25D366] to-[#0ea5e9]">direto no WhatsApp</span>
                  <span className="absolute bottom-0.5 sm:bottom-1 left-0 w-full h-2 sm:h-3 bg-[#25D366]/15 -skew-x-3 rounded-sm" />
                </span>
              </motion.h1>

              <motion.p variants={fadeUp} className="text-base sm:text-[1.15rem] text-[#5a5a6e] mb-8 leading-relaxed max-w-lg">
                Nada de chatbot, planilhas ou relatórios. Você pergunta sobre o seu negócio — o StackPilot responde, projeta e resolve, como um sócio que cuida do financeiro por você.
              </motion.p>

              <motion.div variants={fadeUp} className="flex flex-col sm:flex-row items-stretch sm:items-center gap-4 mb-8">
                <a
                  href={WA_LINK}
                  target="_blank"
                  rel="noopener noreferrer"
                  onClick={() => trackEvent('cta_hero')}
                  className="px-7 py-4 bg-[#25D366] text-white font-bold rounded-full hover:bg-[#20bd5a] hover:-translate-y-0.5 transition-all flex items-center justify-center gap-2 text-[15px] sm:text-base shadow-lg shadow-[#25D366]/20"
                >
                  Experimentar grátis no WhatsApp
                  <ArrowRight className="w-4 h-4" />
                </a>
              </motion.div>
            </motion.div>

            <motion.div initial={{ opacity: 0, y: 40 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.3, duration: 0.8 }} className="flex justify-center relative mt-6 lg:mt-0">
              <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[300px] h-[300px] bg-[#25D366]/20 rounded-full blur-[80px]" />
              <PhoneMockup className="w-[260px] lg:w-[300px] relative z-10 hover:-translate-y-2 transition-transform duration-500">
                <ChatBubble message="Como tá meu financeiro esse mês?" isUser time="10:32" />
                <ChatBubble message={`Resumo de março:

Receitas: R$ 18.400
Despesas: R$ 12.100
Lucro: R$ 6.300 (+12% vs fev)

⚠️ Atenção: 3 cobranças vencem amanhã totalizando R$ 2.800. Quer que eu envie lembrete aos clientes?`} time="10:32" />
              </PhoneMockup>
            </motion.div>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 2: ESPELHO DAS DORES ============================== */}
      <section className="py-20 bg-white border-t border-gray-100" id="dores">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="text-center mb-12 sm:mb-16">
            <h2 className="text-2xl sm:text-4xl font-black text-[#1a1a2e] mb-3">
              O Seu Dia a Dia
            </h2>
            <p className="text-[#5a5a6e] max-w-2xl mx-auto text-base sm:text-lg">
              Se você se reconhece em alguma destas frases, <span className="font-semibold text-[#ff6b3d]">você não está sozinho.</span>
            </p>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
            <div className="bg-[#fafaf8] rounded-2xl p-6 border border-gray-100 hover:border-[#ff6b3d] hover:-translate-y-1 transition-all duration-300">
              <p className="text-lg font-bold text-[#1a1a2e] mb-3 leading-snug before:content-['\201C'] before:text-[#ff6b3d] before:text-2xl before:mr-0.5 after:content-['\201D'] after:text-[#ff6b3d] after:text-2xl after:ml-0.5">Vendo bastante mas nunca sobra</p>
              <p className="text-sm text-[#5a5a6e] leading-relaxed">Fatura bem, mas no fim do mês o dinheiro simplesmente sumiu. Falta visão de margem real.</p>
            </div>
            <div className="bg-[#fafaf8] rounded-2xl p-6 border border-gray-100 hover:border-[#ff6b3d] hover:-translate-y-1 transition-all duration-300">
              <p className="text-lg font-bold text-[#1a1a2e] mb-3 leading-snug before:content-['\201C'] before:text-[#ff6b3d] before:text-2xl before:mr-0.5 after:content-['\201D'] after:text-[#ff6b3d] after:text-2xl after:ml-0.5">Todo mês é uma surpresa</p>
              <p className="text-sm text-[#5a5a6e] leading-relaxed">Você nunca sabe quanto vai faltar até o dia 5. O negócio vira uma eterna gestão de crises.</p>
            </div>
            <div className="bg-[#fafaf8] rounded-2xl p-6 border border-gray-100 hover:border-[#ff6b3d] hover:-translate-y-1 transition-all duration-300">
              <p className="text-lg font-bold text-[#1a1a2e] mb-3 leading-snug before:content-['\201C'] before:text-[#ff6b3d] before:text-2xl before:mr-0.5 after:content-['\201D'] after:text-[#ff6b3d] after:text-2xl after:ml-0.5">Vou levando, o cliente paga um dia</p>
              <p className="text-sm text-[#5a5a6e] leading-relaxed">Muitos devedores silenciados. A receita faturada não virou caixa por falta de cobrança proativa.</p>
            </div>
            <div className="bg-[#fafaf8] rounded-2xl p-6 border border-gray-100 hover:border-[#ff6b3d] hover:-translate-y-1 transition-all duration-300">
              <p className="text-lg font-bold text-[#1a1a2e] mb-3 leading-snug before:content-['\201C'] before:text-[#ff6b3d] before:text-2xl before:mr-0.5 after:content-['\201D'] after:text-[#ff6b3d] after:text-2xl after:ml-0.5">Perco finais de semana em planilha</p>
              <p className="text-sm text-[#5a5a6e] leading-relaxed">Digita lançamento por lançamento num sábado à tarde. Tempo que deveria ser usado pra evoluir a empresa.</p>
            </div>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 3: COMO FUNCIONA (SIMPLES, NO TOPO) ============================== */}
      <section className="relative z-10 py-16 sm:py-24 bg-[#fafaf8]" id="how">
        <div className="max-w-5xl mx-auto px-4 sm:px-6">
          <div className="text-center mb-12 sm:mb-16">
            <h2 className="text-2xl sm:text-4xl font-black text-[#1a1a2e] mb-3">
              Como funciona
            </h2>
            <p className="text-[#5a5a6e] max-w-2xl mx-auto text-base sm:text-lg">
              Comece em <span className="font-semibold text-[#25D366]">menos de 2 minutos</span> pelo WhatsApp.
            </p>
          </div>

          <div className="relative">
            <div className="hidden md:block absolute top-[36px] left-[16.66%] right-[16.66%] h-[2px] bg-gradient-to-r from-[#25D366] via-[#1a1a2e] to-[#ff6b3d]" />
            <div className="grid grid-cols-1 md:grid-cols-3 gap-8 sm:gap-10">
              {[
                { num: '1', icon: MessageSquare, color: '#25D366', title: 'Mande um oi no WhatsApp', desc: 'É só mandar uma mensagem para o número do StackPilot. Sem app, sem cadastro complicado.' },
                { num: '2', icon: Zap, color: '#1a1a2e', title: 'Conecte suas ferramentas', desc: 'O StackPilot guia você pelo processo: é autorizar com um clique ou colar um código. Leva 1 minuto.' },
                { num: '3', icon: Send, color: '#ff6b3d', title: 'Comece a operar', desc: '"Crie uma cobrança de R$300", "Quem pagou hoje?". Texto ou áudio. A IA executa na hora.' },
              ].map((step, i) => (
                <motion.div key={step.num} initial={{ opacity: 0, y: 20 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: i * 0.15 }} className="text-center relative">
                  <div className="relative z-10 mx-auto mb-5 sm:mb-6">
                    <div className="w-16 h-16 sm:w-[72px] sm:h-[72px] rounded-full flex items-center justify-center mx-auto border-4 border-[#fafaf8] shadow-lg" style={{ backgroundColor: step.color }}>
                      <step.icon className="w-6 h-6 sm:w-7 sm:h-7 text-white" />
                    </div>
                    <div className="absolute -bottom-2 left-1/2 -translate-x-1/2 text-[11px] font-black text-white px-2.5 py-0.5 rounded-full" style={{ backgroundColor: step.color }}>{step.num}</div>
                  </div>
                  <h3 className="font-bold text-lg sm:text-xl text-[#1a1a2e] mb-2">{step.title}</h3>
                  <p className="text-[#6a6a7a] text-sm sm:text-base leading-relaxed max-w-xs mx-auto">{step.desc}</p>
                </motion.div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 4: DEMO VISUAL (A MÁGICA) ============================== */}
      <section className="py-20 bg-[#1a1a2e] overflow-hidden" id="demo">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 text-center">
          <h2 className="text-2xl sm:text-4xl font-black text-white mb-4">Veja a mágica acontecendo.</h2>
          <p className="text-[#8a8a9a] mb-12 text-lg max-w-2xl mx-auto">
            Inteligência que entende o seu contexto, <span className="font-semibold text-[#0ea5e9]">não robôs de múltipla escolha.</span>
          </p>

          <div className="grid md:grid-cols-3 gap-6 lg:gap-10 max-w-6xl mx-auto">
            {/* Mockup Asaas */}
            <motion.div initial={{ opacity: 0, y: 30 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-100px' }} transition={{ duration: 0.6 }} className="text-center">
              <PhoneMockup className="w-[280px] lg:w-[320px] mb-6 mx-auto">
                <ChatBubble message="Projete meu caixa pros próximos 30 dias" isUser time="09:15" />
                <ChatBubble message={`Projeção de caixa (30 dias):\n\nSaldo atual: R$ 14.200\nReceitas previstas: R$ 22.000\nDespesas estimadas: R$ 15.500\n\nSaldo projetado: R$ 20.700\n\n💡 Sugestão: Você tem R$ 4.800 em cobranças vencidas. Quer que eu reenvie com desconto de 5%?`} time="09:15" />
              </PhoneMockup>
              <div className="flex flex-col items-center gap-2">
                <div className="inline-flex items-center gap-2 bg-[#252538] px-4 py-2 rounded-full border border-white/5">
                  <ProviderLogo provider="asaas" size={24} className="rounded" />
                  <span className="text-white font-bold text-sm">Asaas</span>
                </div>
                <span className="text-[#8a8a9a] text-sm">Projeção de caixa e insights</span>
              </div>
            </motion.div>

            {/* Mockup Mercado Pago */}
            <motion.div initial={{ opacity: 0, y: 30 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-100px' }} transition={{ duration: 0.6, delay: 0.2 }} className="text-center">
              <PhoneMockup className="w-[280px] lg:w-[320px] mb-6 mx-auto">
                <ChatBubble message="Tenho clientes inadimplentes?" isUser time="14:20" />
                <ChatBubble message={`Sim, 5 clientes com atraso:\n\nTotal: R$ 3.200\n• 2 com +30 dias (R$ 1.800)\n• 3 com +7 dias (R$ 1.400)\n\n📊 Recomendação: enviar cobrança com desconto de 10% para os +30 dias costuma ter 60% de conversão. Quer que eu crie?`} time="14:21" />
              </PhoneMockup>
              <div className="flex flex-col items-center gap-2">
                <div className="inline-flex items-center gap-2 bg-[#252538] px-4 py-2 rounded-full border border-white/5">
                  <ProviderLogo provider="mercadopago" size={24} className="rounded" />
                  <span className="text-white font-bold text-sm">Mercado Pago</span>
                </div>
                <span className="text-[#8a8a9a] text-sm">Alertas e recomendações</span>
              </div>
            </motion.div>

            {/* Mockup Conta Azul */}
            <motion.div initial={{ opacity: 0, y: 30 }} whileInView={{ opacity: 1, y: 0 }} viewport={{ once: true, margin: '-100px' }} transition={{ duration: 0.6, delay: 0.4 }} className="text-center">
              <PhoneMockup className="w-[280px] lg:w-[320px] mb-6 mx-auto">
                <ChatBubble message="Resumo financeiro do mês" isUser time="11:30" />
                <ChatBubble message={`Resumo de março (Conta Azul):\n\n📈 Contas a receber: R$ 47.300\n• 12 pendentes (R$ 28.500)\n• 8 recebidas (R$ 18.800)\n\n📉 Contas a pagar: R$ 31.200\n• 5 vencem esta semana (R$ 8.400)\n\n💰 Saldo projetado: R$ 16.100\n\nQuer ver os detalhes por categoria?`} time="11:30" />
              </PhoneMockup>
              <div className="flex flex-col items-center gap-2">
                <div className="inline-flex items-center gap-2 bg-[#252538] px-4 py-2 rounded-full border border-white/5">
                  <ProviderLogo provider="contaazul" size={24} className="rounded" />
                  <span className="text-white font-bold text-sm">Conta Azul</span>
                </div>
                <span className="text-[#8a8a9a] text-sm">ERP financeiro completo</span>
              </div>
            </motion.div>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 5: ANTES E DEPOIS (O DIFERENCIAL) ============================== */}
      <section className="py-20 bg-[#fafaf8]">
        <div className="max-w-5xl mx-auto px-4 sm:px-6">
          <div className="text-center mb-12 sm:mb-16">
            <h2 className="text-2xl sm:text-4xl font-black text-[#1a1a2e] mb-3">Antes × Depois</h2>
            <p className="text-[#5a5a6e] max-w-2xl mx-auto text-base sm:text-lg">
              Não é sobre aprender gestão financeira avançada. É sobre ter alguém que <span className="font-semibold text-[#ff6b3d]">traduz seus números em decisões.</span>
            </p>
          </div>

          <div className="bg-white rounded-3xl overflow-hidden border border-gray-100 shadow-xl">
            {/* Header */}
            <div className="flex flex-col md:flex-row bg-[#fafaf8]">
              <div className="flex-1 p-6 md:p-8 bg-[#fff5f5] border-b md:border-b-0 md:border-r border-gray-100 flex items-center gap-3">
                <XCircle className="w-5 h-5 text-red-500" />
                <span className="font-bold text-red-500 uppercase tracking-wide text-sm">Sem inteligência</span>
              </div>
              <div className="flex-1 p-6 md:p-8 bg-[#f0fdf4] border-b md:border-b-0 border-gray-100 flex items-center gap-3">
                <CheckCircle2 className="w-5 h-5 text-[#25D366]" />
                <span className="font-bold text-[#25D366] uppercase tracking-wide text-sm">Com StackPilot</span>
              </div>
            </div>

            {/* Rows */}
            <div className="flex flex-col">
              {[
                { bad: '"Será que o caixa dá pra pagar tudo esse mês?"', good: '"Sei exatamente o que vai faltar nos próximos 30 dias"' },
                { bad: '"Acho que a minha precificação atual está boa..."', good: '"Conheço a margem real de cada produto e quanto sobra limpo"' },
                { bad: '"Tenho uns clientes por aí que me devem..."', good: '"Sei quem me deve, quanto deve e há quantos dias exatos"' }
              ].map((row, i) => (
                <div key={i} className="flex flex-col md:flex-row border-t border-gray-100/80">
                  <div className="flex-1 p-6 md:p-8 bg-white border-b md:border-b-0 md:border-r border-gray-100/80 flex items-center gap-4">
                    <X className="w-5 h-5 text-red-400 shrink-0" />
                    <span className="text-[#6a6a7a] text-[15px]">{row.bad}</span>
                  </div>
                  <div className="flex-1 p-6 md:p-8 bg-white flex items-center gap-4">
                    <Check className="w-5 h-5 text-[#25D366] shrink-0" />
                    <span className="text-[#1a1a2e] font-bold text-[15px] leading-snug">{row.good}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 6: PERFIS DE APROFUNDAMENTO ============================== */}
      <section className="py-20 bg-white border-t border-gray-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6">
          <div className="text-center mb-12">
            <h2 className="text-2xl sm:text-4xl font-black text-[#1a1a2e] mb-3">Qual é o seu desafio?</h2>
            <p className="text-[#5a5a6e] max-w-2xl mx-auto text-base sm:text-lg">
              Cada negócio tem sua dor. Clique no perfil que mais se aproxima da sua realidade e descubra <span className="font-semibold text-[#25D366]">como o StackPilot ajuda a resolver.</span>
            </p>
          </div>

          <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-6">
            <Link href="/casos-de-uso#vendedor" className="bg-white border border-gray-200 rounded-2xl p-6 hover:-translate-y-2 hover:border-[#F97316] transition-all flex flex-col cursor-pointer">
              <div className="w-12 h-12 rounded-xl bg-[#F97316]/10 flex items-center justify-center mb-4">
                <BarChart3 className="w-6 h-6 text-[#F97316]" />
              </div>
              <h3 className="text-lg font-bold text-[#1a1a2e] mb-1">Vendedor sem Margem</h3>
              <p className="text-sm font-semibold italic text-[#F97316] mb-3">"Vendo muito mas não sobra nada"</p>
              <p className="text-[#5a5a6e] text-sm flex-grow">Foca no faturamento, comemora vendas altas, mas no fim do mês o caixa nunca acompanha o esforço real.</p>
              <span className="text-[#F97316] font-bold text-sm mt-4">Ver como resolver →</span>
            </Link>

            <Link href="/casos-de-uso#apertado" className="bg-white border border-gray-200 rounded-2xl p-6 hover:-translate-y-2 hover:border-[#0EA5E9] transition-all flex flex-col cursor-pointer">
              <div className="w-12 h-12 rounded-xl bg-[#0EA5E9]/10 flex items-center justify-center mb-4">
                <Clock className="w-6 h-6 text-[#0EA5E9]" />
              </div>
              <h3 className="text-lg font-bold text-[#1a1a2e] mb-1">Apertado Crônico</h3>
              <p className="text-sm font-semibold italic text-[#0EA5E9] mb-3">"Todo mês é um sufoco"</p>
              <p className="text-[#5a5a6e] text-sm flex-grow">Vive no limite, apaga incêndios diários. Cada nova semana é gerenciada como uma crise imprevisível.</p>
              <span className="text-[#0EA5E9] font-bold text-sm mt-4">Ver como resolver →</span>
            </Link>

            <Link href="/casos-de-uso#crescendo" className="bg-white border border-gray-200 rounded-2xl p-6 hover:-translate-y-2 hover:border-[#10B981] transition-all flex flex-col cursor-pointer">
              <div className="w-12 h-12 rounded-xl bg-[#10B981]/10 flex items-center justify-center mb-4">
                <TrendingUp className="w-6 h-6 text-[#10B981]" />
              </div>
              <h3 className="text-lg font-bold text-[#1a1a2e] mb-1">Crescendo às Cegas</h3>
              <p className="text-sm font-semibold italic text-[#10B981] mb-3">"Cresci mas tô mais apertado"</p>
              <p className="text-[#5a5a6e] text-sm flex-grow">Contrata e investe sem saber ao certo. Sente que quanto mais a loja cresce, menos controle sobra.</p>
              <span className="text-[#10B981] font-bold text-sm mt-4">Ver como resolver →</span>
            </Link>

            <Link href="/casos-de-uso#caloteado" className="bg-white border border-gray-200 rounded-2xl p-6 hover:-translate-y-2 hover:border-[#1a1a2e] transition-all flex flex-col cursor-pointer">
              <div className="w-12 h-12 rounded-xl bg-[#1a1a2e]/10 flex items-center justify-center mb-4">
                <FileText className="w-6 h-6 text-[#1a1a2e]" />
              </div>
              <h3 className="text-lg font-bold text-[#1a1a2e] mb-1">Dono Caloteado</h3>
              <p className="text-sm font-semibold italic text-[#1a1a2e] mb-3">"Tenho a receber, nada entra"</p>
              <p className="text-[#5a5a6e] text-sm flex-grow">A receita no papel é linda, mas o caixa tá vazio. Vende a prazo sem monitorar quem paga e quem esquece.</p>
              <span className="text-[#1a1a2e] font-bold text-sm mt-4">Ver como resolver →</span>
            </Link>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 7: INTEGRAÇÕES OFICIAIS ============================== */}
      <section className="py-20 bg-[#fafaf8] border-t border-gray-100" id="integrations">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 text-center">
          <h2 className="text-2xl sm:text-4xl font-black text-[#1a1a2e] mb-3">Integrações</h2>
          <p className="text-[#5a5a6e] max-w-2xl mx-auto text-base sm:text-lg mb-12">
            Conecte as ferramentas que sua empresa já usa. O StackPilot <span className="font-semibold text-[#0ea5e9]">executa as ações diretamente nelas</span> — sem precisar sair do WhatsApp.
          </p>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-6">
            <div className="bg-white p-6 rounded-2xl border border-gray-100 flex flex-col items-center text-center">
              <ProviderLogo provider="asaas" size={48} className="mb-4" />
              <p className="font-bold text-[#1a1a2e] mb-1">Asaas</p>
              <p className="text-xs text-[#6a6a7a] leading-relaxed">Cobranças, boletos e recebíveis. Crie e gerencie direto pelo chat.</p>
            </div>
            <div className="bg-white p-6 rounded-2xl border border-gray-100 flex flex-col items-center text-center">
              <ProviderLogo provider="mercadopago" size={48} className="mb-4" />
              <p className="font-bold text-[#1a1a2e] mb-1">Mercado Pago</p>
              <p className="text-xs text-[#6a6a7a] leading-relaxed">Pagamentos, links de cobrança e consulta de saldo em tempo real.</p>
            </div>
            <div className="bg-white p-6 rounded-2xl border border-gray-100 flex flex-col items-center text-center">
              <ProviderLogo provider="contaazul" size={48} className="mb-4" />
              <p className="font-bold text-[#1a1a2e] mb-1">Conta Azul</p>
              <p className="text-xs text-[#6a6a7a] leading-relaxed">ERP completo: contas a pagar, receber, DRE e fluxo de caixa.</p>
            </div>
            <div className="bg-white p-6 rounded-2xl border border-gray-100 flex flex-col items-center text-center">
              <ProviderLogo provider="google_calendar" size={48} className="mb-4" />
              <p className="font-bold text-[#1a1a2e] mb-1">Google Calendar</p>
              <p className="text-xs text-[#6a6a7a] leading-relaxed">Agende reuniões e vencimentos sem sair da conversa.</p>
            </div>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 8: FALE CONOSCO ============================== */}
      <section className="py-20 bg-white border-t border-gray-100">
        <div className="max-w-3xl mx-auto px-4 sm:px-6 text-center">
          <div className="mb-12">
            <h2 className="text-2xl sm:text-4xl font-black text-[#1a1a2e] mb-3">Fale Conosco</h2>
            <p className="text-[#5a5a6e] max-w-2xl mx-auto text-base sm:text-lg">
              Tem dúvidas antes de começar? <span className="font-semibold text-[#25D366]">Responde rápido.</span>
            </p>
          </div>

          <div className="grid sm:grid-cols-2 gap-4">
            <a href="mailto:support@example.com" className="flex items-center gap-4 p-5 bg-[#fafaf8] border border-gray-100 rounded-2xl hover:border-[#1a1a2e] transition-colors text-left">
              <div className="w-10 h-10 rounded-xl bg-[#1a1a2e]/8 flex items-center justify-center shrink-0">
                <Mail className="w-5 h-5 text-[#1a1a2e]" />
              </div>
              <div>
                <p className="text-xs text-[#9a9aaa] mb-0.5">E-mail para suporte e dúvidas</p>
                <p className="font-bold text-[#1a1a2e] text-sm">support@example.com</p>
              </div>
            </a>

            <a href={WA_LINK} target="_blank" rel="noopener noreferrer" className="flex items-center gap-4 p-5 bg-[#fafaf8] border border-gray-100 rounded-2xl hover:border-[#25D366] transition-colors text-left">
              <div className="w-10 h-10 rounded-xl bg-[#25D366]/10 flex items-center justify-center shrink-0">
                <svg viewBox="0 0 24 24" className="w-5 h-5 fill-[#25D366]"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z" /><path d="M12 0C5.373 0 0 5.373 0 12c0 2.625.846 5.059 2.284 7.034L.789 23.492a.5.5 0 00.611.611l4.458-1.495A11.944 11.944 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-2.37 0-4.567-.818-6.297-2.188l-.44-.348-2.915.977.977-2.915-.348-.44A9.944 9.944 0 012 12C2 6.486 6.486 2 12 2s10 4.486 10 10-4.486 10-10 10z" /></svg>
              </div>
              <div>
                <p className="text-xs text-[#9a9aaa] mb-0.5">WhatsApp para testar o produto</p>
                <p className="font-bold text-[#1a1a2e] text-sm">+55 11 99999-0000</p>
              </div>
            </a>
          </div>
        </div>
      </section>

      {/* ============================== BLOCO 9: PREÇO E CTA FINAL ============================== */}
      <section className="py-24 bg-[#1a1a2e] text-center">
        <div className="max-w-3xl mx-auto px-4 sm:px-6">
          <h2 className="text-3xl sm:text-5xl font-black text-white mb-6">Comece agora a custo zero.</h2>
          <p className="text-xl text-[#8a8a9a] mb-10">O plano de entrada é totalmente gratuito, sem limite de tempo e você nem cadastra cartão. Planos profissionais prontos para suportar o seu crescimento em breve.</p>
          <a
            href={WA_LINK}
            target="_blank"
            rel="noopener noreferrer"
            onClick={() => trackEvent('cta_footer')}
            className="inline-flex items-center justify-center gap-3 px-10 py-5 bg-[#25D366] text-white font-bold rounded-full hover:bg-[#20bd5a] hover:-translate-y-1 transition-all text-lg shadow-xl shadow-[#25D366]/20"
          >
            Experimentar grátis no WhatsApp
            <ArrowRight className="w-5 h-5" />
          </a>
        </div>
      </section>

      {/* ============================== FOOTER ============================== */}
      <footer className="bg-[#fafaf8] border-t border-gray-100">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6 flex flex-col sm:flex-row items-center justify-between gap-4 text-sm text-[#9a9aaa]">
          <div className="flex items-center gap-2">
            <div className="bg-[#1a1a2e] p-1.5 rounded-lg"><Terminal className="w-4 h-4 text-white" /></div>
            <span className="font-bold text-[#1a1a2e]">StackPilot</span>
          </div>
          <div className="flex items-center gap-5">
            <Link href="/privacy" className="hover:text-[#1a1a2e] transition-colors">Política de Privacidade</Link>
            <Link href="/terms" className="hover:text-[#1a1a2e] transition-colors">Termos de Uso</Link>
            <a href="mailto:support@example.com" className="hover:text-[#1a1a2e] transition-colors">Contato</a>
          </div>
          <p className="text-xs text-center sm:text-right">
            © 2026 StackPilot. Feito com ♥ no Brasil.<br />
            <span className="text-[#b0b0c0]">STACKPILOT EXAMPLE LTDA — CNPJ 00.000.000/0001-00</span>
          </p>
        </div>
      </footer>

      {/* FLOATING WHATSAPP BUTTON */}
      <a href={WA_LINK} target="_blank" rel="noopener noreferrer" onClick={() => trackEvent('cta_floating')} className="fixed bottom-6 right-6 z-[60] bg-[#25D366] w-14 h-14 rounded-full flex items-center justify-center shadow-2xl hover:scale-110 transition-transform">
        <svg viewBox="0 0 24 24" className="w-7 h-7 fill-white"><path d="M17.472 14.382c-.297-.149-1.758-.867-2.03-.967-.273-.099-.471-.148-.67.15-.197.297-.767.966-.94 1.164-.173.199-.347.223-.644.075-.297-.15-1.255-.463-2.39-1.475-.883-.788-1.48-1.761-1.653-2.059-.173-.297-.018-.458.13-.606.134-.133.298-.347.446-.52.149-.174.198-.298.298-.497.099-.198.05-.371-.025-.52-.075-.149-.669-1.612-.916-2.207-.242-.579-.487-.5-.669-.51-.173-.008-.371-.01-.57-.01-.198 0-.52.074-.792.372-.272.297-1.04 1.016-1.04 2.479 0 1.462 1.065 2.875 1.213 3.074.149.198 2.096 3.2 5.077 4.487.709.306 1.262.489 1.694.625.712.227 1.36.195 1.871.118.571-.085 1.758-.719 2.006-1.413.248-.694.248-1.289.173-1.413-.074-.124-.272-.198-.57-.347z" /><path d="M12 0C5.373 0 0 5.373 0 12c0 2.625.846 5.059 2.284 7.034L.789 23.492a.5.5 0 00.611.611l4.458-1.495A11.944 11.944 0 0012 24c6.627 0 12-5.373 12-12S18.627 0 12 0zm0 22c-2.37 0-4.567-.818-6.297-2.188l-.44-.348-2.915.977.977-2.915-.348-.44A9.944 9.944 0 012 12C2 6.486 6.486 2 12 2s10 4.486 10 10-4.486 10-10 10z" /></svg>
      </a>

    </main>
  )
}
