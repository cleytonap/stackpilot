'use client'

import React from 'react'
import PhoneMockup from './PhoneMockup'
import ProviderLogo from './ProviderLogos'

function RichChatBubble({ htmlMessage, isUser = false, time = '' }: { htmlMessage: string, isUser?: boolean, time?: string }) {
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} mb-[2px] w-full`}>
      <div
        className={`relative w-fit max-w-[85%] px-[9px] pt-[6px] pb-[7px] shadow-[0_1px_1px_rgba(0,0,0,0.08)] ${
          isUser
            ? 'bg-[#DCF8C6] rounded-[7.5px] rounded-tr-none ml-[12px]'
            : 'bg-white rounded-[7.5px] rounded-tl-none mr-[12px]'
        }`}
      >
        {isUser ? (
          <svg className="absolute -right-[8px] top-0" width="9" height="14" viewBox="0 0 9 14">
            <path d="M0 0h1c0 3.3 2.1 6 5 8l3 2V0" fill="#DCF8C6"/>
          </svg>
        ) : (
          <svg className="absolute -left-[8px] top-0" width="9" height="14" viewBox="0 0 9 14">
            <path d="M9 0H8c0 3.3-2.1 6-5 8L0 10V0" fill="white"/>
          </svg>
        )}

        <div className="text-[#303030] text-[14.2px] leading-[19px] [&>strong]:font-bold [&>b]:font-bold" dangerouslySetInnerHTML={{ __html: htmlMessage }} />

        {time && (
          <div className="float-right -mb-[2px] mt-[2px] ml-2 flex items-end">
            <span className="text-[11px] text-[#667781] leading-none">{time}</span>
            {isUser && (
              <svg width="16" height="9" viewBox="0 0 16 11" className="ml-[1px]">
                <path d="M11.071.653a.457.457 0 00-.304-.102.493.493 0 00-.381.178l-6.19 7.636-2.011-2.095a.463.463 0 00-.336-.153.47.47 0 00-.343.144.519.519 0 00-.137.349.57.57 0 00 .158.364l2.357 2.461a.455.455 0 00.662.011l6.535-8.058a.493.493 0 00.117-.349.437.437 0 00-.127-.286z" fill="#53bdeb"/>
                <path d="M14.071.653a.457.457 0 00-.304-.102.493.493 0 00-.381.178l-6.19 7.636-2.011-2.095a.463.463 0 00-.336-.153.47.47 0 00-.343.144.519.519 0 00-.137.349.57.57 0 00 .158.364l2.357 2.461a.455.455 0 00.662.011l6.535-8.058a.493.493 0 00.117-.349.437.437 0 00-.127-.286z" fill="#53bdeb"/>
              </svg>
            )}
          </div>
        )}
        <div className="clear-both"></div>
      </div>
    </div>
  )
}

export default function UseCasesProfiles() {
  return (
    <>
      <section className="relative pt-24 pb-12 sm:pt-32 sm:pb-16 bg-[#fafaf8] overflow-hidden text-[#1a1a2e]">
        <div className="max-w-4xl mx-auto px-4 sm:px-6 mb-16 text-center text-[#1a1a2e]">
          <span className="inline-block py-1.5 px-3 rounded-full bg-[#10B981]/10 text-[#10B981] font-bold text-[11px] sm:text-xs uppercase tracking-widest border border-[#10B981]/20 mb-4 sm:mb-6">Na Prática</span>
          <h2 className="text-3xl sm:text-5xl lg:text-5xl font-black mb-4 sm:mb-6 leading-tight">
            Você sabe qual pergunta deveria estar fazendo <span className="text-transparent bg-clip-text bg-gradient-to-r from-[#F97316] via-[#10B981] to-[#0EA5E9]">sobre seu negócio?</span>
          </h2>
          <p className="text-base sm:text-lg text-[#5a5a6e] max-w-2xl mx-auto leading-relaxed">
            A maioria dos empresários não sabe. E tudo bem — o importante é descobrir. Encontre abaixo o perfil que mais se parece com você.
          </p>
        </div>

        <div className="max-w-5xl mx-auto px-4 sm:px-6 flex flex-wrap justify-center gap-3 sm:gap-4 mb-8">
          <a href="#vendedor" className="flex items-center gap-2 sm:gap-3 px-4 sm:px-6 py-2.5 sm:py-3 rounded-full border border-gray-200 bg-white text-sm font-bold shadow-sm hover:border-gray-300 transition-colors">
            <span className="w-2.5 h-2.5 rounded-full bg-[#F97316]"></span> Vendedor sem Margem
          </a>
          <a href="#apertado" className="flex items-center gap-2 sm:gap-3 px-4 sm:px-6 py-2.5 sm:py-3 rounded-full border border-gray-200 bg-white text-sm font-bold shadow-sm hover:border-gray-300 transition-colors">
            <span className="w-2.5 h-2.5 rounded-full bg-[#0EA5E9]"></span> Apertado Crônico
          </a>
          <a href="#crescendo" className="flex items-center gap-2 sm:gap-3 px-4 sm:px-6 py-2.5 sm:py-3 rounded-full border border-gray-200 bg-white text-sm font-bold shadow-sm hover:border-gray-300 transition-colors">
            <span className="w-2.5 h-2.5 rounded-full bg-[#10B981]"></span> Crescendo às Cegas
          </a>
          <a href="#caloteado" className="flex items-center gap-2 sm:gap-3 px-4 sm:px-6 py-2.5 sm:py-3 rounded-full border border-gray-200 bg-white text-sm font-bold shadow-sm hover:border-gray-300 transition-colors">
            <span className="w-2.5 h-2.5 rounded-full bg-[#1a1a2e]"></span> Caloteado
          </a>
        </div>
      </section>

      {/* PERFIL A */}
      <section id="vendedor" className="py-20 sm:py-24 bg-white border-y border-gray-100 scroll-mt-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 grid lg:grid-cols-2 gap-12 lg:gap-20 items-start">
          <div>
            <div className="flex items-center gap-4 mb-6">
              <div className="w-14 h-14 rounded-2xl bg-[#F97316]/10 border border-[#F97316]/20 flex items-center justify-center flex-shrink-0">
                <span className="text-[#F97316] text-2xl">📉</span>
              </div>
              <div>
                <h3 className="text-3xl sm:text-4xl font-black text-[#1a1a2e] mb-1">Vendedor sem Margem</h3>
                <p className="text-[#F97316] font-bold text-sm tracking-widest uppercase">"Vendo muito, mas no fim do mês não sobra nada."</p>
              </div>
            </div>
            
            <div className="bg-[#fafaf8] p-6 sm:p-8 rounded-2xl border border-gray-100 border-l-4 border-l-[#F97316] mb-8">
              <h4 className="font-bold text-[#F97316] uppercase text-sm tracking-wider mb-3">Um dia na vida</h4>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Marcos tem uma loja de materiais elétricos. Fatura R$ 80 mil por mês e se orgulha disso. Trabalha duro, atende bem, tem clientes fiéis. No fim do mês, olha o saldo: sobraram R$ 2.500. "Onde foi parar o dinheiro?"</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Ele sabe quanto vendeu. Não sabe quanto custou. Não sabe quais produtos dão margem e quais dão prejuízo. Não sabe que os 3 itens mais vendidos da loja são justamente os que têm menor margem. Cada venda "campeã" está, na verdade, diluindo seu lucro.</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed">Marcos não é incompetente — ele está operando sem visibilidade. É como dirigir a 120 km/h com o painel do carro apagado.</p>
            </div>

            <div className="mb-8">
              <h4 className="font-bold text-lg sm:text-xl mb-5 text-[#1a1a2e] flex items-center gap-3">
                <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#F97316]/10 text-[#F97316]">?</span>
                O que você deveria estar perguntando
              </h4>
              <ul className="space-y-3">
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#F97316] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#F97316] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Qual é a margem real de cada produto/serviço que vendo?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#F97316] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#F97316] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Quais são meus 10 produtos mais vendidos — e qual o lucro real de cada um?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#F97316] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#F97316] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Quanto do meu faturamento está sendo consumido por custos que não enxergo?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#F97316] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#F97316] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Se eu parasse de vender os itens de menor margem, meu lucro aumentaria?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#F97316] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#F97316] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Meu ticket médio está subindo ou caindo nos últimos 3 meses?</span>
                </li>
              </ul>
            </div>
          </div>
          <div className="flex flex-col gap-6 items-center">
            <h4 className="font-bold text-lg sm:text-xl text-[#1a1a2e] flex items-center gap-3 w-full max-w-[340px]">
              <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#25D366]/10 text-[#25D366]">⚡</span>
              Como o StackPilot responde
            </h4>
            <PhoneMockup className="w-[280px] sm:w-[340px]">
              <RichChatBubble isUser htmlMessage="Quanto vendi esse mes e qual foi meu lucro?" time="10:32" />
              <RichChatBubble time="10:32" htmlMessage="Até hoje você faturou <strong>R$ 68.420</strong> em março. Descontando custos registrados, a margem líquida está em <strong>12,3%</strong> (R$ 8.415).<br><br>Detalhe: seus 3 produtos mais vendidos (cabos, tomadas, disjuntores) representam 45% do faturamento, mas apenas 8% do lucro. Já os quadros de distribuição representam 12% das vendas e 31% do lucro.<br><br>Quer que eu mostre o ranking completo por margem?" />
            </PhoneMockup>
            <div className="flex flex-col items-center mt-4 group">
              <div className="flex items-center gap-2 mb-1">
                <div className="w-8 h-8 bg-gray-50 border border-gray-200 rounded-lg flex items-center justify-center p-1.5 shadow-sm">
                  <ProviderLogo provider="mercadopago" size={20} />
                </div>
                <span className="font-bold text-[#1a1a2e] text-sm">Mercado Pago</span>
              </div>
              <p className="text-sm text-[#5a5a6e]">Cruza taxas da máquina com custos.</p>
            </div>
          </div>
        </div>
      </section>

      {/* PERFIL B */}
      <section id="apertado" className="py-20 sm:py-24 bg-[#fafaf8] border-b border-gray-100 scroll-mt-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 grid lg:grid-cols-2 gap-12 lg:gap-20 items-start">
          <div className="order-2 lg:order-1 flex flex-col gap-6 items-center">
            <h4 className="font-bold text-lg sm:text-xl text-[#1a1a2e] flex items-center gap-3 w-full max-w-[340px]">
              <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#25D366]/10 text-[#25D366]">⚡</span>
              Como o StackPilot responde
            </h4>
            <PhoneMockup className="w-[280px] sm:w-[340px]">
              <RichChatBubble isUser htmlMessage="Vai dar pra pagar tudo esse mes?" time="08:15" />
              <RichChatBubble time="08:15" htmlMessage="Vou te dar a visão completa:<br><br><strong>Próximos 30 dias:</strong><br>• A receber: R$ 14.200<br>• A pagar: R$ 17.800<br>• Gap: <strong style='color: #dc2626;'>-R$ 3.600</strong><br><br>O pico de pagamentos é entre os dias 10-15. Seus recebimentos se concentram após o dia 20.<br><br>Sugestão: antecipe o recebimento de 2 clientes específicos hoje com 5% de desconto para não usar cartão de crédito no dia 15." />
            </PhoneMockup>
            <div className="flex flex-col items-center mt-4 group">
              <div className="flex items-center gap-2 mb-1">
                <div className="w-8 h-8 bg-gray-50 border border-gray-200 rounded-lg flex items-center justify-center p-1.5 shadow-sm">
                  <ProviderLogo provider="contaazul" size={20} />
                </div>
                <span className="font-bold text-[#1a1a2e] text-sm">Conta Azul</span>
              </div>
              <p className="text-sm text-[#5a5a6e]">Junta contas a pagar e previsão de faturamento.</p>
            </div>
          </div>
          <div className="order-1 lg:order-2">
            <div className="flex items-center gap-4 mb-6">
              <div className="w-14 h-14 rounded-2xl bg-[#0EA5E9]/10 border border-[#0EA5E9]/20 flex items-center justify-center flex-shrink-0">
                <span className="text-[#0EA5E9] text-2xl">⏳</span>
              </div>
              <div>
                <h3 className="text-3xl sm:text-4xl font-black text-[#1a1a2e] mb-1">Apertado Crônico</h3>
                <p className="text-[#0EA5E9] font-bold text-sm tracking-widest uppercase">"Todo mês é um sufoco. Nunca sei se vai fechar."</p>
              </div>
            </div>
            
            <div className="bg-white p-6 sm:p-8 rounded-2xl border border-gray-100 border-l-4 border-l-[#0EA5E9] mb-8 shadow-sm">
              <h4 className="font-bold text-[#0EA5E9] uppercase text-sm tracking-wider mb-3">Um dia na vida</h4>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Carla tem um salão de beleza com 4 funcionárias. Toda segunda-feira ela abre a conta bancária com o coração apertado. "Será que vai dar pra pagar o aluguel dia 10? E as comissões dia 15? E os fornecedores dia 20?"</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Ela não sabe responder nenhuma dessas perguntas até a data chegar. Vive apagando incêndio: quando falta, pega emprestado no cartão. Quando sobra (raro), gasta porque "esse mês deu". Não existe planejamento — existe sobrevivência.</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed">O problema da Carla não é falta de receita. É falta de visibilidade sobre o futuro. Ela só olha pra trás — nunca pra frente.</p>
            </div>

            <div className="mb-8">
              <h4 className="font-bold text-lg sm:text-xl mb-5 text-[#1a1a2e] flex items-center gap-3">
                <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#0EA5E9]/10 text-[#0EA5E9]">?</span>
                O que você deveria estar perguntando
              </h4>
              <ul className="space-y-3">
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#0EA5E9] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#0EA5E9] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Quanto tenho a receber e a pagar nos próximos 15, 30 e 60 dias?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#0EA5E9] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#0EA5E9] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Em quais semanas do mês meu caixa fica mais apertado?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#0EA5E9] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#0EA5E9] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Qual seria meu saldo se todos os clientes pagassem em dia?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#0EA5E9] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#0EA5E9] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Quanto preciso faturar por semana para cobrir todos os custos fixos?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#0EA5E9] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#0EA5E9] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Existe um padrão sazonal? Janeiro e julho sempre são piores?</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* PERFIL C */}
      <section id="crescendo" className="py-20 sm:py-24 bg-white border-b border-gray-100 scroll-mt-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 grid lg:grid-cols-2 gap-12 lg:gap-20 items-start">
          <div>
            <div className="flex items-center gap-4 mb-6">
              <div className="w-14 h-14 rounded-2xl bg-[#10B981]/10 border border-[#10B981]/20 flex items-center justify-center flex-shrink-0">
                <span className="text-[#10B981] text-2xl">🚀</span>
              </div>
              <div>
                <h3 className="text-3xl sm:text-4xl font-black text-[#1a1a2e] mb-1">Crescendo às Cegas</h3>
                <p className="text-[#10B981] font-bold text-sm tracking-widest uppercase">"O negócio cresceu 40%, mas tá mais apertado que antes."</p>
              </div>
            </div>
            
            <div className="bg-[#fafaf8] p-6 sm:p-8 rounded-2xl border border-gray-100 border-l-4 border-l-[#10B981] mb-8">
              <h4 className="font-bold text-[#10B981] uppercase text-sm tracking-wider mb-3">Um dia na vida</h4>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Ricardo abriu uma empresa de manutenção predial há 3 anos. Começou sozinho, hoje tem 8 funcionários e 2 veículos. O faturamento triplicou. Mas a sensação é que o dinheiro evaporou.</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Cada contratação nova trouxe mais receita — e mais custo fixo. Ele não calculou se o crescimento de receita acompanhou o de despesas. Comprou uma van parcelada sem simular o impacto no caixa. Agora tem parcelas, salários, combustível, seguro — e a margem que sobra é menor do que quando trabalhava sozinho.</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed">Ricardo está financiando crescimento com capital de giro sem perceber. É como um avião ganhando velocidade mas perdendo altitude.</p>
            </div>

            <div className="mb-8">
              <h4 className="font-bold text-lg sm:text-xl mb-5 text-[#1a1a2e] flex items-center gap-3">
                <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#10B981]/10 text-[#10B981]">?</span>
                O que você deveria estar perguntando
              </h4>
              <ul className="space-y-3">
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#10B981] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#10B981] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Meu lucro cresceu na mesma proporção que meu faturamento?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#10B981] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#10B981] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Qual o custo real de cada funcionário (salário + encargos + operacional)?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#10B981] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#10B981] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Se eu contratasse mais uma pessoa, em quanto tempo ela se pagaria?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#10B981] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#10B981] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Meus custos fixos estão crescendo mais rápido que minha receita?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-white border border-gray-100 hover:border-[#10B981] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#10B981] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Quanto de capital de giro preciso para sustentar o tamanho atual da operação?</span>
                </li>
              </ul>
            </div>
          </div>
          <div className="flex flex-col gap-6 items-center">
            <h4 className="font-bold text-lg sm:text-xl text-[#1a1a2e] flex items-center gap-3 w-full max-w-[340px]">
              <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#25D366]/10 text-[#25D366]">⚡</span>
              Como o StackPilot responde
            </h4>
            <PhoneMockup className="w-[280px] sm:w-[340px]">
              <RichChatBubble isUser htmlMessage="Meu negócio cresceu esse ano. Mas o lucro acompanhou?" time="19:45" />
              <RichChatBubble time="19:45" htmlMessage="Comparando os últimos 6 meses com o semestre anterior:<br><br>• Faturamento: <strong style='color: #10B981'>+38%</strong><br>• Custos fixos: <strong style='color: #dc2626'>+62%</strong><br>• Margem líquida: <strong style='color: #dc2626'>caiu de 38% para 27%</strong><br><br>Seu faturamento cresceu, mas os custos cresceram quase o dobro. Cada real novo de receita está trazendo menos lucro.<br><br>Quer que eu detalhe quais custos engoliram essa diferença?" />
            </PhoneMockup>
            <div className="flex flex-col items-center mt-4 group">
              <div className="flex items-center gap-2 mb-1">
                <div className="w-8 h-8 bg-gray-50 border border-gray-200 rounded-lg flex items-center justify-center p-1.5 shadow-sm">
                  <ProviderLogo provider="contaazul" size={20} />
                </div>
                <span className="font-bold text-[#1a1a2e] text-sm">Conta Azul</span>
              </div>
              <p className="text-sm text-[#5a5a6e]">Constrói o DRE em formato resumido de chat.</p>
            </div>
          </div>
        </div>
      </section>

      {/* PERFIL D */}
      <section id="caloteado" className="py-20 sm:py-24 bg-[#fafaf8] border-b border-gray-100 scroll-mt-20">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 grid lg:grid-cols-2 gap-12 lg:gap-20 items-start">
          <div className="order-2 lg:order-1 flex flex-col gap-6 items-center">
            <h4 className="font-bold text-lg sm:text-xl text-[#1a1a2e] flex items-center gap-3 w-full max-w-[340px]">
              <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#25D366]/10 text-[#25D366]">⚡</span>
              Como o StackPilot responde
            </h4>
            <PhoneMockup className="w-[280px] sm:w-[340px]">
              <RichChatBubble isUser htmlMessage="Quem sao meus top devedores hoje?" time="14:10" />
              <RichChatBubble time="14:10" htmlMessage="Aqui estão seus ofensores de fluxo:<br><br>1. <strong>ABC Engenharia</strong> (68 dias de atraso)<br>2. <strong>Condotech</strong> (42 dias de atraso)<br><br>🚨 Total travado: <strong style='color: #dc2626'>R$ 45.300</strong>.<br><br>Cuidado: a ABC Eng. é seu maior cliente e maior devedor. Posso gerar uma notificação diplomática pra cobrar hoje pelo Zap?" />
            </PhoneMockup>
            <div className="flex flex-col items-center mt-4 group">
              <div className="flex items-center gap-2 mb-1">
                <div className="w-8 h-8 bg-gray-50 border border-gray-200 rounded-lg flex items-center justify-center p-1.5 shadow-sm">
                  <ProviderLogo provider="asaas" size={20} />
                </div>
                <span className="font-bold text-[#1a1a2e] text-sm">Asaas</span>
              </div>
              <p className="text-sm text-[#5a5a6e]">Monitora inadimplência e programa cobranças.</p>
            </div>
          </div>
          <div className="order-1 lg:order-2">
            <div className="flex items-center gap-4 mb-6">
              <div className="w-14 h-14 rounded-2xl bg-[#1a1a2e]/10 border border-[#1a1a2e]/20 flex items-center justify-center flex-shrink-0">
                <span className="text-[#1a1a2e] text-2xl">⚠️</span>
              </div>
              <div>
                <h3 className="text-3xl sm:text-4xl font-black text-[#1a1a2e] mb-1">Caloteado</h3>
                <p className="text-[#1a1a2e] font-bold text-sm tracking-widest uppercase">"Tenho muito a receber, mas o caixa tá vazio."</p>
              </div>
            </div>
            
            <div className="bg-white p-6 sm:p-8 rounded-2xl border border-gray-100 border-l-4 border-l-[#1a1a2e] mb-8 shadow-sm">
              <h4 className="font-bold text-[#1a1a2e] uppercase text-sm tracking-wider mb-3">Um dia na vida</h4>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Patrícia tem uma gráfica e trabalha muito com pedidos corporativos. Emite nota, entrega o material, e combina pagamento pra 30 ou 60 dias. No papel, ela faturou R$ 95 mil no trimestre. Na conta, recebeu R$ 61 mil.</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed mb-4">Tem R$ 34 mil "pendurados" em clientes que atrasaram. O pior: ela continua vendendo pra esses mesmos clientes porque "são os maiores". Não percebeu que seu maior cliente é também seu maior devedor.</p>
              <p className="text-[#5a5a6e] text-base leading-relaxed">Ela não acompanha inadimplência. Quando precisa de dinheiro, descobre tarde demais.</p>
            </div>

            <div className="mb-8">
              <h4 className="font-bold text-lg sm:text-xl mb-5 text-[#1a1a2e] flex items-center gap-3">
                <span className="flex items-center justify-center w-8 h-8 rounded-lg bg-[#1a1a2e]/10 text-[#1a1a2e]">?</span>
                O que você deveria estar perguntando
              </h4>
              <ul className="space-y-3">
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#1a1a2e] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#1a1a2e] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Quem são meus top 10 devedores e há quanto tempo cada um deve?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#1a1a2e] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#1a1a2e] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Meu maior cliente é também meu maior devedor?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#1a1a2e] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#1a1a2e] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Qual porcentagem do meu faturamento está em atraso?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#1a1a2e] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#1a1a2e] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Se todos pagassem em dia, qual seria meu saldo real?</span>
                </li>
                <li className="flex items-start gap-3 p-4 rounded-xl bg-[#fafaf8] border border-gray-100 hover:border-[#1a1a2e] hover:-translate-y-0.5 transition-all shadow-sm">
                  <span className="text-[#1a1a2e] font-black text-lg leading-none mt-0.5">?</span>
                  <span className="text-[#1a1a2e] font-medium text-[15px]">Devo continuar vendendo a prazo para clientes que atrasam sistematicamente?</span>
                </li>
              </ul>
            </div>
          </div>
        </div>
      </section>
    </>
  )
}
