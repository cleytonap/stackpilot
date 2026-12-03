# Stone

**Status:** Avaliação | **Auth:** Vários | **Categoria:** POS/Maquininha + Banking

## Visão geral

Stone é uma adquirente brasileira com soluções de maquininha, banking e conciliação. Diferente dos outros providers, Stone **não tem API self-service** — requer parceria comercial.

## APIs disponíveis

| API | Auth | Uso | Viabilidade |
|---|---|---|---|
| **Connect** (POS) | Basic Auth + partner key | Enviar pagamento para maquininha | Media |
| **Conciliation** | OAuth2 (senha AES encrypted) | Histórico de transações/conciliação | Alta |
| **OpenBank** | JWT + RSA 4096 | Banking, Pix, saldo | Baixa (complexo) |
| **Online** | mTLS + XML | Sub-adquirente | N/A (não aplicável) |
| **BaaS** | API Key | White-label banking | Baixa |

## Bloqueios

1. **Registro como parceiro obrigatório** — Programa de Parcerias Stone
2. **Sem sandbox** no Connect API — só ambiente de produção
3. **Refunds não via API** (Connect) — só no terminal/portal Stone
4. **Auth complexo** — cada API com mecanismo diferente:
   - Conciliation: OAuth2 com senha encriptada AES CBC PKCS7
   - OpenBank: JWT assinado com RSA 4096, token expira em 15 min
   - Connect: Basic Auth com Secret Key encriptada

## Caminho recomendado

### Fase 1: Parceria
1. Preencher formulário: https://sdkpos.stone.com.br/docs/quero-ser-parceiro-stone
2. Aguardar aprovação (estimativa: 2-4 semanas)
3. Receber credenciais de teste/produção

### Fase 2: Conciliation API (read-only)
Similar ao analytics layer do MercadoPago. Permite:
- Consultar transações (com NSU, bandeira, valores)
- Ver liquidações e agenda financeira
- Conciliar pagamentos

**Base URL:** `https://payments.stone.com.br`
**Token:** `POST /auth/realms/payments/oauth/token`

### Fase 3: Connect API (POS commands)
Permite interagir com maquininhas Stone:
- Criar pedido e enviar para terminal
- Acompanhar status de pagamento
- Imprimir comprovante

**Base URL:** `https://api.pagar.me/core/v5/` (construído sobre Pagar.me)

### Fase 4 (opcional): OpenBank
Para clientes que usam conta Stone:
- Saldo e extrato
- Pix, TED, boletos
- Gestão de cartões

## Decisões pendentes

- [ ] Iniciar contato com equipe de parcerias Stone?
- [ ] Priorizar Conciliation (leitura) ou Connect (maquininha)?
- [ ] Incluir OpenBank no escopo inicial?

## Referências

- [Stone Connect](https://connect-stone.stone.com.br/reference/recebendo-um-pagamento)
- [Stone Conciliation](https://conciliacao.stone.com.br/reference)
- [Stone OpenBank](https://docs.openbank.stone.com.br/docs/referencia-da-api/)
- [Stone Dev Center](https://www.stone.com.br/devcenter)
