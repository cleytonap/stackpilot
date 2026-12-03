import Link from 'next/link'
import { Terminal } from 'lucide-react'
import { Metadata } from 'next'

export const metadata: Metadata = {
    title: 'Termos de Uso — StackPilot',
    description: 'Termos de Uso do StackPilot, seu assistente financeiro inteligente para PMEs.',
}

export default function TermsPage() {
    return (
        <div className="min-h-screen bg-slate-50 relative">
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
            <div className="relative z-10 max-w-3xl mx-auto px-6 py-8 pb-20">
                <div className="bg-white rounded-2xl p-8 md:p-12 shadow-xl border border-slate-100">
                    <h1 className="text-3xl font-bold text-slate-900 mb-2">Termos de Uso</h1>
                    <p className="text-sm text-slate-500 mb-8">Última atualização: 20 de fevereiro de 2026</p>

                    <div className="prose prose-slate max-w-none prose-headings:text-slate-900 prose-p:text-slate-600 prose-li:text-slate-600 prose-strong:text-slate-800">

                        <h2>1. Aceitação dos Termos</h2>
                        <p>
                            Ao acessar ou utilizar os serviços da <strong>StackPilot</strong> (&quot;Plataforma&quot;), operada por
                            StackPilot Tecnologia Ltda., incluindo o aplicativo web, a integração via WhatsApp e quaisquer APIs
                            disponibilizadas, você concorda integralmente com estes Termos de Uso. Se você não concordar com
                            qualquer disposição, não utilize nossos serviços.
                        </p>

                        <h2>2. Descrição do Serviço</h2>
                        <p>
                            A StackPilot é um <strong>assistente financeiro inteligente</strong> voltado para pequenas e médias
                            empresas (PMEs). O serviço permite:
                        </p>
                        <ul>
                            <li>Consultar informações financeiras e operacionais de integrações conectadas (Asaas, Google Calendar, etc.).</li>
                            <li>Receber relatórios e análises gerados por inteligência artificial.</li>
                            <li>Interagir via WhatsApp ou chat web para obter respostas sobre seu negócio.</li>
                            <li>Gerenciar integrações e credenciais de forma segura.</li>
                        </ul>

                        <h2>3. Cadastro e Conta</h2>
                        <h3>3.1 Requisitos</h3>
                        <ul>
                            <li>Você deve ter pelo menos 18 anos de idade.</li>
                            <li>Você deve fornecer informações verdadeiras, completas e atualizadas.</li>
                            <li>Pessoa jurídica deve ser representada por quem tenha poderes para contratar.</li>
                        </ul>

                        <h3>3.2 Responsabilidades do Usuário</h3>
                        <ul>
                            <li>Manter a confidencialidade de suas credenciais de acesso.</li>
                            <li>Notificar imediatamente a StackPilot sobre qualquer uso não autorizado de sua conta.</li>
                            <li>Você é responsável por todas as atividades realizadas em sua conta.</li>
                        </ul>

                        <h2>4. Uso Aceitável</h2>
                        <p>Ao utilizar a Plataforma, você concorda em <strong>NÃO</strong>:</p>
                        <ul>
                            <li>Utilizar o serviço para fins ilegais, fraudulentos ou que violem direitos de terceiros.</li>
                            <li>Tentar acessar sistemas, dados ou contas de outros usuários sem autorização.</li>
                            <li>Enviar conteúdo malicioso, spam ou vírus por meio das integrações.</li>
                            <li>Realizar engenharia reversa, descompilar ou tentar extrair o código-fonte da Plataforma.</li>
                            <li>Exceder limites de uso razoáveis ou tentar sobrecarregar a infraestrutura.</li>
                            <li>Revender, sublicenciar ou redistribuir o acesso ao serviço sem autorização prévia.</li>
                        </ul>

                        <h2>5. Integrações e Credenciais</h2>
                        <h3>5.1 Conexão de Serviços Terceiros</h3>
                        <p>
                            Ao conectar serviços terceiros (como Asaas, Google Calendar, etc.), você:
                        </p>
                        <ul>
                            <li>Autoriza a StackPilot a acessar dados desses serviços em seu nome, nos limites das permissões concedidas.</li>
                            <li>Declara que tem autorização para conectar esses serviços.</li>
                            <li>Reconhece que a disponibilidade desses serviços depende dos respectivos provedores.</li>
                        </ul>

                        <h3>5.2 Segurança das Credenciais</h3>
                        <p>
                            Suas chaves de API são armazenadas com <strong>criptografia forte (AES-256)</strong>. A submissão de
                            credenciais é feita exclusivamente por meio de links seguros (HTTPS), temporários e de uso único.
                            A StackPilot nunca solicitará suas credenciais por e-mail, WhatsApp ou qualquer outro canal não seguro.
                        </p>

                        <h2>6. Inteligência Artificial — Limitações</h2>
                        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 not-prose mb-4">
                            <p className="text-amber-800 text-sm font-medium">⚠️ Aviso Importante</p>
                            <p className="text-amber-700 text-sm mt-1">
                                As respostas geradas pela IA são informativas e podem conter erros ou imprecisões.
                                Elas <strong>não constituem</strong> aconselhamento financeiro, contábil, fiscal ou jurídico.
                            </p>
                        </div>
                        <ul>
                            <li>Você deve sempre verificar informações críticas diretamente nas fontes originais.</li>
                            <li>A StackPilot não se responsabiliza por decisões tomadas exclusivamente com base em respostas da IA.</li>
                            <li>Para orientações financeiras, contábeis ou jurídicas, consulte um profissional habilitado.</li>
                        </ul>

                        <h2>7. Planos e Pagamentos</h2>
                        <ul>
                            <li>A StackPilot oferece um <strong>plano gratuito</strong> com limites de uso e planos pagos com funcionalidades adicionais.</li>
                            <li>O plano contratado pode ser alterado a qualquer momento. Upgrades têm efeito imediato; downgrades, ao fim do período corrente.</li>
                            <li>Os valores podem ser alterados mediante aviso prévio de 30 dias.</li>
                            <li>O não pagamento poderá acarretar a suspensão ou o bloqueio temporário das funcionalidades pagas.</li>
                        </ul>

                        <h2>8. Propriedade Intelectual</h2>
                        <ul>
                            <li>Todo o conteúdo da Plataforma (software, design, textos, marcas) é de propriedade da StackPilot ou licenciado a ela.</li>
                            <li>Os dados inseridos ou gerados por você permanecem de sua propriedade.</li>
                            <li>Você nos concede uma licença limitada, não exclusiva e revogável para processar seus dados com a finalidade de prestar o serviço.</li>
                        </ul>

                        <h2>9. Disponibilidade e Suporte</h2>
                        <ul>
                            <li>Nos esforçamos para manter a Plataforma disponível 24/7, mas não garantimos disponibilidade ininterrupta.</li>
                            <li>Manutenções programadas serão comunicadas com antecedência, quando possível.</li>
                            <li>O suporte é prestado conforme os níveis do plano contratado.</li>
                        </ul>

                        <h2>10. Limitação de Responsabilidade</h2>
                        <p>Na extensão máxima permitida pela lei brasileira:</p>
                        <ul>
                            <li>A StackPilot não será responsável por <strong>danos indiretos, incidentais, especiais, consequenciais ou punitivos</strong>.</li>
                            <li>Nossa responsabilidade total está limitada ao valor pago pelo serviço nos 12 meses anteriores ao evento causador do dano.</li>
                            <li>Não nos responsabilizamos por indisponibilidade ou falhas de serviços terceiros (APIs externas, WhatsApp, provedores de IA).</li>
                        </ul>

                        <h2>11. Suspensão e Encerramento</h2>
                        <ul>
                            <li>Podemos suspender ou encerrar sua conta em caso de violação destes Termos, mediante notificação prévia quando possível.</li>
                            <li>Você pode encerrar sua conta a qualquer momento, solicitando pelo e-mail <a href="mailto:support@example.com" className="text-indigo-600 hover:underline">support@example.com</a> ou pelo WhatsApp.</li>
                            <li>Após o encerramento, seus dados serão tratados conforme a <Link href="/privacy" className="text-indigo-600 hover:underline">Política de Privacidade</Link>.</li>
                        </ul>

                        <h2>12. Disposições Gerais</h2>
                        <ul>
                            <li><strong>Lei aplicável:</strong> estes Termos são regidos pelas leis da República Federativa do Brasil.</li>
                            <li><strong>Foro:</strong> fica eleito o foro da Comarca de São Paulo/SP para dirimir quaisquer controvérsias, sem prejuízo do foro do domicílio do consumidor quando aplicável o Código de Defesa do Consumidor.</li>
                            <li><strong>Alterações:</strong> podemos atualizar estes Termos a qualquer momento. Alterações significativas serão comunicadas com antecedência mínima de 30 dias.</li>
                            <li><strong>Independência das cláusulas:</strong> se qualquer disposição for considerada inválida ou inexequível, as demais permanecerão em vigor.</li>
                        </ul>

                        <h2>13. Contato</h2>
                        <p>Para dúvidas sobre estes Termos:</p>
                        <ul>
                            <li><strong>E-mail:</strong> <a href="mailto:support@example.com" className="text-indigo-600 hover:underline">support@example.com</a></li>
                            <li><strong>E-mail jurídico:</strong> <a href="mailto:legal@example.com" className="text-indigo-600 hover:underline">legal@example.com</a></li>
                        </ul>
                    </div>
                </div>

                {/* Footer links */}
                <div className="flex justify-center gap-6 mt-8 text-sm text-slate-500">
                    <Link href="/privacy" className="hover:text-indigo-600 transition-colors">Política de Privacidade</Link>
                    <Link href="/data-deletion" className="hover:text-indigo-600 transition-colors">Exclusão de Dados</Link>
                    <Link href="/" className="hover:text-indigo-600 transition-colors">Voltar ao início</Link>
                </div>
            </div>
        </div>
    )
}
