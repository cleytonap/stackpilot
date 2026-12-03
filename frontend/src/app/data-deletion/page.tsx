import Link from 'next/link'
import { Terminal } from 'lucide-react'
import { Metadata } from 'next'

export const metadata: Metadata = {
    title: 'Exclusão de Dados — StackPilot',
    description: 'Instruções para solicitar a exclusão dos seus dados na StackPilot.',
}

export default function DataDeletionPage() {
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
                    <h1 className="text-3xl font-bold text-slate-900 mb-2">Exclusão de Dados</h1>
                    <p className="text-sm text-slate-500 mb-8">Instruções para solicitar a remoção dos seus dados pessoais</p>

                    <div className="prose prose-slate max-w-none prose-headings:text-slate-900 prose-p:text-slate-600 prose-li:text-slate-600 prose-strong:text-slate-800">

                        <h2>Seu Direito à Exclusão</h2>
                        <p>
                            Em conformidade com a <strong>Lei Geral de Proteção de Dados (LGPD — Lei nº 13.709/2018)</strong>,
                            você tem o direito de solicitar a exclusão dos seus dados pessoais armazenados pela StackPilot a
                            qualquer momento.
                        </p>

                        <h2>Como Solicitar a Exclusão</h2>
                        <p>Você pode solicitar a exclusão dos seus dados de duas formas:</p>

                        <h3>Opção 1: Via WhatsApp</h3>
                        <p>
                            Envie uma mensagem para o nosso WhatsApp com o texto <strong>&quot;excluir meus dados&quot;</strong> ou
                            <strong> &quot;deletar minha conta&quot;</strong>. Nosso assistente confirmará sua identidade e processará a solicitação.
                        </p>

                        <h3>Opção 2: Via E-mail</h3>
                        <p>
                            Envie um e-mail para{' '}
                            <a href="mailto:privacy@example.com" className="text-indigo-600 hover:underline">privacy@example.com</a>{' '}
                            com o assunto <strong>&quot;Solicitação de Exclusão de Dados&quot;</strong>, contendo:
                        </p>
                        <ul>
                            <li>Seu nome completo</li>
                            <li>E-mail de cadastro</li>
                            <li>Número de WhatsApp vinculado (se aplicável)</li>
                            <li>Descrição do que deseja excluir (dados específicos ou conta completa)</li>
                        </ul>

                        <h2>O Que Será Excluído</h2>
                        <p>Ao solicitar a exclusão completa da conta, removeremos:</p>
                        <ul>
                            <li>✅ Dados cadastrais (nome, e-mail, telefone, empresa)</li>
                            <li>✅ Credenciais de integração (chaves de API criptografadas)</li>
                            <li>✅ Histórico de conversas</li>
                            <li>✅ Dashboards e configurações personalizadas</li>
                            <li>✅ Dados de workspace e membros associados</li>
                        </ul>

                        <h2>O Que Pode Ser Retido</h2>
                        <p>Alguns dados podem ser retidos por obrigação legal:</p>
                        <ul>
                            <li><strong>Logs de acesso:</strong> mantidos por 6 meses conforme o Marco Civil da Internet (Lei nº 12.965/2014).</li>
                            <li><strong>Registros fiscais:</strong> se aplicáveis, mantidos pelo prazo legal exigido pela legislação tributária.</li>
                            <li><strong>Dados anonimizados:</strong> dados que não permitem identificação pessoal podem ser retidos para fins estatísticos.</li>
                        </ul>

                        <h2>Prazos</h2>
                        <ul>
                            <li><strong>Confirmação:</strong> responderemos sua solicitação em até <strong>5 dias úteis</strong>.</li>
                            <li><strong>Execução:</strong> a exclusão será concluída em até <strong>15 dias úteis</strong> após a confirmação.</li>
                            <li><strong>Comunicação:</strong> você receberá uma confirmação por e-mail quando o processo for concluído.</li>
                        </ul>

                        <h2>Consequências da Exclusão</h2>
                        <div className="bg-amber-50 border border-amber-200 rounded-xl p-4 not-prose mb-4">
                            <p className="text-amber-800 text-sm font-medium">⚠️ Atenção</p>
                            <p className="text-amber-700 text-sm mt-1">
                                A exclusão da conta é <strong>irreversível</strong>. Uma vez concluída, não será possível recuperar
                                seus dados, histórico de conversas ou configurações.
                            </p>
                        </div>
                        <ul>
                            <li>Sua conta será desativada imediatamente.</li>
                            <li>As integrações conectadas serão desvinculadas.</li>
                            <li>Outros membros do seu workspace perderão acesso se você for o proprietário.</li>
                        </ul>

                        <h2>Contato</h2>
                        <p>
                            Para dúvidas sobre a exclusão de dados ou para exercer outros direitos previstos na LGPD,
                            entre em contato:
                        </p>
                        <ul>
                            <li><strong>E-mail:</strong> <a href="mailto:privacy@example.com" className="text-indigo-600 hover:underline">privacy@example.com</a></li>
                            <li><strong>DPO:</strong> Data Protection Officer — <a href="mailto:dpo@example.com" className="text-indigo-600 hover:underline">dpo@example.com</a></li>
                        </ul>
                    </div>
                </div>

                {/* Footer links */}
                <div className="flex justify-center gap-6 mt-8 text-sm text-slate-500">
                    <Link href="/privacy" className="hover:text-indigo-600 transition-colors">Política de Privacidade</Link>
                    <Link href="/terms" className="hover:text-indigo-600 transition-colors">Termos de Uso</Link>
                    <Link href="/" className="hover:text-indigo-600 transition-colors">Voltar ao início</Link>
                </div>
            </div>
        </div>
    )
}
