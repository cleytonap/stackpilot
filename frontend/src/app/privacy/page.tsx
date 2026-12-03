import Link from 'next/link'
import { Terminal } from 'lucide-react'
import { Metadata } from 'next'

export const metadata: Metadata = {
    title: 'Política de Privacidade — StackPilot',
    description: 'Política de Privacidade do StackPilot, seu assistente financeiro inteligente para PMEs.',
}

export default function PrivacyPolicyPage() {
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
                    <h1 className="text-3xl font-bold text-slate-900 mb-2">Política de Privacidade</h1>
                    <p className="text-sm text-slate-500 mb-8">Última atualização: 20 de fevereiro de 2026</p>

                    <div className="prose prose-slate max-w-none prose-headings:text-slate-900 prose-p:text-slate-600 prose-li:text-slate-600 prose-strong:text-slate-800">

                        <h2>1. Introdução</h2>
                        <p>
                            A <strong>StackPilot</strong> (&quot;nós&quot;, &quot;nosso&quot; ou &quot;Plataforma&quot;), operada por StackPilot Tecnologia Ltda.,
                            é um assistente financeiro inteligente para pequenas e médias empresas (PMEs). Esta Política de
                            Privacidade descreve como coletamos, usamos, armazenamos e protegemos seus dados pessoais, em
                            conformidade com a <strong>Lei Geral de Proteção de Dados (LGPD — Lei nº 13.709/2018)</strong>, o
                            <strong> Marco Civil da Internet (Lei nº 12.965/2014)</strong> e demais legislações brasileiras aplicáveis.
                        </p>
                        <p>
                            Ao utilizar nossos serviços — incluindo o aplicativo web, a integração via WhatsApp e quaisquer APIs
                            disponibilizadas — você declara que leu, compreendeu e concorda com esta Política.
                        </p>

                        <h2>2. Dados que Coletamos</h2>
                        <h3>2.1 Dados fornecidos diretamente por você</h3>
                        <ul>
                            <li><strong>Dados cadastrais:</strong> nome completo, endereço de e-mail, número de WhatsApp, nome da empresa e CNPJ (quando informado).</li>
                            <li><strong>Credenciais de integração:</strong> chaves de API (API keys) de serviços terceiros (ex.: Asaas, Google Calendar), fornecidas voluntariamente para habilitar funcionalidades da Plataforma.</li>
                            <li><strong>Mensagens:</strong> conteúdo das conversas trocadas com o assistente via WhatsApp ou chat web, utilizadas para processar suas solicitações.</li>
                        </ul>

                        <h3>2.2 Dados coletados automaticamente</h3>
                        <ul>
                            <li><strong>Dados de uso:</strong> funcionalidades utilizadas, frequência e horários de acesso, consultas realizadas.</li>
                            <li><strong>Dados técnicos:</strong> endereço IP, tipo de navegador, sistema operacional, identificadores de dispositivo.</li>
                            <li><strong>Cookies e tecnologias similares:</strong> utilizados para manter sua sessão, melhorar a experiência e gerar análises agregadas de uso.</li>
                        </ul>

                        <h3>2.3 Dados obtidos de integrações</h3>
                        <p>
                            Quando você conecta serviços terceiros (como Asaas ou Google Calendar), podemos acessar dados
                            desses serviços em seu nome, exclusivamente para fornecer as funcionalidades solicitadas.
                            Exemplos incluem: informações de cobranças, saldo financeiro e eventos de agenda.
                        </p>

                        <h2>3. Finalidades do Tratamento</h2>
                        <p>Tratamos seus dados pessoais para as seguintes finalidades:</p>
                        <ul>
                            <li><strong>Prestação do serviço:</strong> processar suas solicitações, gerar relatórios, responder perguntas sobre seu negócio.</li>
                            <li><strong>Criação e gestão de conta:</strong> cadastro, autenticação e gerenciamento do seu perfil e workspace.</li>
                            <li><strong>Comunicação:</strong> envio de notificações sobre o serviço, alertas relevantes e atualizações.</li>
                            <li><strong>Segurança:</strong> prevenção de fraude, detecção de abusos e proteção da integridade da Plataforma.</li>
                            <li><strong>Melhoria do serviço:</strong> análise de uso agregado para aprimorar funcionalidades e experiência do usuário.</li>
                            <li><strong>Cumprimento de obrigações legais:</strong> atendimento a ordens judiciais e obrigações regulatórias.</li>
                        </ul>

                        <h2>4. Bases Legais (Art. 7º da LGPD)</h2>
                        <p>O tratamento dos seus dados é fundamentado nas seguintes bases legais:</p>
                        <ul>
                            <li><strong>Execução de contrato</strong> (Art. 7º, V): para a prestação dos serviços contratados.</li>
                            <li><strong>Consentimento</strong> (Art. 7º, I): quando aplicável, especialmente para comunicações de marketing.</li>
                            <li><strong>Legítimo interesse</strong> (Art. 7º, IX): para melhoria dos serviços e análises de segurança.</li>
                            <li><strong>Cumprimento de obrigação legal</strong> (Art. 7º, II): para atender obrigações legais e regulatórias.</li>
                        </ul>

                        <h2>5. Armazenamento e Segurança</h2>
                        <ul>
                            <li><strong>Criptografia:</strong> todas as credenciais de API e dados sensíveis são armazenados com criptografia forte (AES-256). As chaves de API nunca são armazenadas em texto simples.</li>
                            <li><strong>Transmissão segura:</strong> todas as comunicações com a Plataforma são realizadas via HTTPS/TLS.</li>
                            <li><strong>Links seguros:</strong> a submissão de chaves de API é feita por meio de links temporários (válidos por 30 minutos), de uso único e protegidos por HTTPS.</li>
                            <li><strong>Controle de acesso:</strong> implementamos controles rigorosos de acesso aos sistemas e dados.</li>
                            <li><strong>Infraestrutura:</strong> nossos servidores estão hospedados em provedores com certificações de segurança reconhecidas internacionalmente.</li>
                        </ul>

                        <h2>6. Compartilhamento de Dados</h2>
                        <p>
                            <strong>Não vendemos, alugamos ou comercializamos seus dados pessoais.</strong> Seus dados podem ser
                            compartilhados apenas nas seguintes situações:
                        </p>
                        <ul>
                            <li><strong>Provedores de serviço:</strong> empresas que nos auxiliam na operação da Plataforma (hospedagem, processamento de pagamentos), sempre sob obrigações contratuais de confidencialidade.</li>
                            <li><strong>Integrações autorizadas:</strong> quando você conecta serviços terceiros, seus dados são enviados a esses serviços conforme sua solicitação.</li>
                            <li><strong>Obrigações legais:</strong> quando exigido por lei, ordem judicial ou determinação de autoridade competente.</li>
                            <li><strong>Proteção de direitos:</strong> para proteger nossos direitos, propriedade ou segurança, ou de nossos usuários.</li>
                        </ul>

                        <h2>7. Integração via WhatsApp</h2>
                        <p>
                            A StackPilot utiliza a <strong>API oficial do WhatsApp (Meta Cloud API)</strong> para comunicação com você.
                            Ao interagir conosco pelo WhatsApp:
                        </p>
                        <ul>
                            <li>Suas mensagens são processadas para atender às suas solicitações e podem ser armazenadas como histórico de conversa.</li>
                            <li>Seu número de telefone é utilizado para identificação e vinculação à sua conta.</li>
                            <li>Não temos acesso às suas conversas privadas no WhatsApp. Apenas as mensagens enviadas diretamente para o nosso número são processadas.</li>
                            <li>O processamento de mensagens está sujeito também à <a href="https://www.whatsapp.com/legal/privacy-policy" className="text-indigo-600 hover:underline" target="_blank" rel="noopener noreferrer">Política de Privacidade do WhatsApp</a>.</li>
                        </ul>

                        <h2>8. Inteligência Artificial</h2>
                        <p>
                            A StackPilot utiliza modelos de inteligência artificial (IA) para processar suas solicitações.
                            Informamos que:
                        </p>
                        <ul>
                            <li>As respostas são geradas por IA e podem conter imprecisões. Não devem ser consideradas aconselhamento financeiro, contábil ou jurídico.</li>
                            <li>Seus dados podem ser enviados a provedores de modelos de linguagem (LLMs) para processamento, sob contratos que garantem a confidencialidade e proíbem o uso dos dados para treinamento de modelos.</li>
                            <li>Não utilizamos seus dados para treinar ou melhorar modelos de IA de terceiros.</li>
                        </ul>

                        <h2>9. Seus Direitos (Art. 18 da LGPD)</h2>
                        <p>Você tem os seguintes direitos em relação aos seus dados pessoais:</p>
                        <ul>
                            <li><strong>Confirmação e acesso:</strong> confirmar a existência de tratamento e acessar seus dados.</li>
                            <li><strong>Correção:</strong> solicitar a correção de dados incompletos, inexatos ou desatualizados.</li>
                            <li><strong>Anonimização, bloqueio ou eliminação:</strong> de dados desnecessários, excessivos ou tratados em desconformidade.</li>
                            <li><strong>Portabilidade:</strong> obter seus dados em formato estruturado para transferência a outro fornecedor.</li>
                            <li><strong>Eliminação:</strong> solicitar a exclusão dos dados tratados com base no seu consentimento.</li>
                            <li><strong>Revogação do consentimento:</strong> revogar seu consentimento a qualquer momento.</li>
                            <li><strong>Oposição:</strong> opor-se ao tratamento quando realizado com base em legítimo interesse.</li>
                        </ul>
                        <p>
                            Para exercer seus direitos, entre em contato pelo e-mail{' '}
                            <a href="mailto:privacy@example.com" className="text-indigo-600 hover:underline">privacy@example.com</a>.
                            Responderemos sua solicitação em até 15 (quinze) dias úteis.
                        </p>

                        <h2>10. Retenção de Dados</h2>
                        <ul>
                            <li><strong>Dados de conta:</strong> mantidos enquanto sua conta estiver ativa. Após a exclusão da conta, os dados são removidos em até 30 dias, exceto quando a retenção for necessária para cumprimento de obrigação legal.</li>
                            <li><strong>Histórico de conversas:</strong> mantido conforme os limites do seu plano (7 a 365 dias).</li>
                            <li><strong>Credenciais de integração:</strong> excluídas imediatamente após a desvinculação do serviço ou exclusão da conta.</li>
                            <li><strong>Logs de acesso:</strong> mantidos pelo prazo mínimo de 6 meses, conforme o Marco Civil da Internet.</li>
                        </ul>

                        <h2>11. Cookies</h2>
                        <p>Utilizamos cookies para:</p>
                        <ul>
                            <li><strong>Essenciais:</strong> manter sua sessão e autenticação.</li>
                            <li><strong>Analíticos:</strong> entender o uso da Plataforma de forma agregada (Google Analytics).</li>
                            <li><strong>Funcionalidade:</strong> salvar suas preferências de interface.</li>
                        </ul>
                        <p>
                            Você pode gerenciar suas preferências de cookies nas configurações do seu navegador.
                        </p>

                        <h2>12. Menores de Idade</h2>
                        <p>
                            A StackPilot não é destinada a menores de 18 anos. Não coletamos intencionalmente dados de menores.
                            Se tomarmos conhecimento de que dados de um menor foram coletados, providenciaremos a exclusão imediata.
                        </p>

                        <h2>13. Transferência Internacional de Dados</h2>
                        <p>
                            Seus dados poderão ser processados em servidores localizados fora do Brasil, especialmente para
                            utilização de serviços de infraestrutura em nuvem e processamento de IA. Nesses casos, garantimos
                            que os países destinatários ofereçam grau de proteção adequado ou que sejam adotadas cláusulas
                            contratuais padrão aprovadas pela Autoridade Nacional de Proteção de Dados (ANPD).
                        </p>

                        <h2>14. Alterações nesta Política</h2>
                        <p>
                            Podemos atualizar esta Política periodicamente. Notificaremos sobre alterações significativas por
                            e-mail ou por aviso na Plataforma. A data da última atualização será sempre indicada no topo deste documento.
                        </p>

                        <h2>15. Contato e Encarregado (DPO)</h2>
                        <p>Para questões sobre privacidade e proteção de dados:</p>
                        <ul>
                            <li><strong>E-mail:</strong> <a href="mailto:privacy@example.com" className="text-indigo-600 hover:underline">privacy@example.com</a></li>
                            <li><strong>Encarregado pelo tratamento de dados (DPO):</strong> Data Protection Officer — <a href="mailto:dpo@example.com" className="text-indigo-600 hover:underline">dpo@example.com</a></li>
                        </ul>
                        <p>
                            Caso entenda que o tratamento dos seus dados não está em conformidade com a legislação aplicável,
                            você também poderá apresentar reclamação perante a{' '}
                            <strong>Autoridade Nacional de Proteção de Dados (ANPD)</strong>: {' '}
                            <a href="https://www.gov.br/anpd" className="text-indigo-600 hover:underline" target="_blank" rel="noopener noreferrer">www.gov.br/anpd</a>.
                        </p>
                    </div>
                </div>

                {/* Footer links */}
                <div className="flex justify-center gap-6 mt-8 text-sm text-slate-500">
                    <Link href="/terms" className="hover:text-indigo-600 transition-colors">Termos de Uso</Link>
                    <Link href="/data-deletion" className="hover:text-indigo-600 transition-colors">Exclusão de Dados</Link>
                    <Link href="/" className="hover:text-indigo-600 transition-colors">Voltar ao início</Link>
                </div>
            </div>
        </div>
    )
}
