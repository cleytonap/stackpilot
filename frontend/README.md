# StackPilot Frontend

Frontend da aplicação StackPilot - Interface moderna construída com Next.js 14.

## 🚀 Quick Start

### 1. Install Dependencies

```bash
npm install
```

> **Nota**: Os erros de TypeScript/lint que você vê agora serão resolvidos após `npm install`.

### 2. Configure Environment

```bash
cp .env.example .env.local
# Edite .env.local conforme necessário
```

### 3. Run Development Server

```bash
npm run dev
```

Acesse: http://localhost:3000

## 📂 Estrutura

```
frontend/src/
├── app/                 # Next.js App Router
│   ├── (auth)/         # Rotas de autenticação
│   │   ├── login/
│   │   └── signup/
│   ├── (dashboard)/    # Rotas protegidas
│   │   ├── chat/
│   │   ├── credentials/
│   │   ├── history/
│   │   └── settings/
│   ├── layout.tsx
│   └── page.tsx
│
├── components/         # React Components
│   ├── ui/            # shadcn/ui components
│   ├── chat/          # Chat interface
│   ├── credentials/   # Credential management
│   └── common/        # Shared components
│
├── lib/               # Utilities
│   ├── api.ts        # API client
│   ├── auth.ts       # Auth helpers
│   └── utils.ts      # General utilities
│
├── hooks/             # Custom React Hooks
│   ├── useAuth.ts
│   ├── useChat.ts
│   └── useCredentials.ts
│
├── store/             # Zustand stores
│   ├── authStore.ts
│   ├── chatStore.ts
│   └── credentialStore.ts
│
├── types/             # TypeScript types
│   ├── api.ts
│   ├── auth.ts
│   └── chat.ts
│
└── styles/            # Global styles
    └── globals.css
```

## 🎨 Design System

Utilizamos **shadcn/ui** + **TailwindCSS** para um design system consistente e moderno.

### Instalar Componentes shadcn/ui

```bash
# Inicializar shadcn/ui (já configurado)
# npx shadcn-ui@latest init

# Adicionar componentes conforme necessário
npx shadcn-ui@latest add button
npx shadcn-ui@latest add input
npx shadcn-ui@latest add card
npx shadcn-ui@latest add form
npx shadcn-ui@latest add dialog
npx shadcn-ui@latest add dropdown-menu
```

Ver lista completa: https://ui.shadcn.com/docs/components

## 🔧 Scripts Disponíveis

```bash
# Development
npm run dev          # Inicia dev server (localhost:3000)

# Build
npm run build        # Build para produção
npm run start        # Inicia servidor de produção

# Quality
npm run lint         # Roda ESLint
npm run format       # Formata código com Prettier
npm run type-check   # Verifica tipos TypeScript
```

## 🌐 Integração com Backend

O frontend se comunica com o backend via API REST.

### API Client (`src/lib/api.ts`)

```typescript
import api from '@/lib/api'

// Todas as requests incluem automaticamente:
// - Authorization header (se autenticado)
// - Content-Type: application/json
// - Base URL configurada

// Exemplo de uso
const response = await api.post('/api/v1/chat/query', {
  message: 'Quantos clientes tenho?'
})
```

### Configuração

A URL da API é configurada em `.env.local`:

```env
NEXT_PUBLIC_API_URL=http://localhost:8000
```

## 🧪 Testing (futuro)

```bash
# Unit tests
npm run test

# E2E tests
npm run test:e2e

# Watch mode
npm run test:watch
```

## 🎯 Features Implementadas

### MVP
- [ ] Autenticação (Login/Signup)
- [ ] Gestão de credenciais
- [ ] Chat interface
- [ ] Layout responsivo

### V1
- [ ] Dashboards salvos
- [ ] Sistema de alertas
- [ ] Histórico de conversas
- [ ] Configurações de perfil

## 📦 Dependências Principais

- **Next.js 14**: Framework React com App Router
- **TypeScript**: Type safety
- **TailwindCSS**: Utility-first CSS
- **shadcn/ui**: Component library
- **TanStack Query**: Data fetching e cache
- **Zustand**: State management
- **Axios**: HTTP client
- **React Hook Form**: Form validation
- **Zod**: Schema validation
- **Lucide React**: Icons

## 🚀 Deploy

### Vercel (Recomendado)

```bash
# Install Vercel CLI
npm install -g vercel

# Deploy
vercel

# Production
vercel --prod
```

### Variáveis de Ambiente (Vercel)

Configure no dashboard:
- `NEXT_PUBLIC_API_URL` - URL do backend em produção

## 🎨 Customização

### Cores (Tailwind)

Edite `tailwind.config.ts` para customizar cores do tema.

### Fonts

Fontes são configuradas em `src/app/layout.tsx` usando `next/font`.

## 🐛 Troubleshooting

### Erros de TypeScript após npm install

```bash
# Limpar cache
rm -rf .next
npm run dev
```

### API não conecta

1. Verificar se backend está rodando (localhost:8000)
2. Verificar CORS no backend
3. Verificar `NEXT_PUBLIC_API_URL` em `.env.local`

### Componentes shadcn/ui não carregam

```bash
# Reinstalar componentes
npx shadcn-ui@latest add [component-name]
```

## 📚 Recursos

- [Next.js Docs](https://nextjs.org/docs)
- [shadcn/ui Docs](https://ui.shadcn.com)
- [TailwindCSS Docs](https://tailwindcss.com/docs)
- [TanStack Query Docs](https://tanstack.com/query)

## 📞 Suporte

Dúvidas? Consulte a [documentação completa](../docs/INDEX.md) ou abra uma issue.
