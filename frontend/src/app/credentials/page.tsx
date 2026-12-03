'use client'

import { useState, useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { Plus, Key, Shield, Trash2, Edit2, Terminal, AlertCircle } from 'lucide-react'
import { APICredential, CredentialCreate } from '@/types/credential'

export default function CredentialsPage() {
  const router = useRouter()
  const { token, isAuthenticated, isLoading: authLoading } = useAuth()
  
  const [credentials, setCredentials] = useState<APICredential[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState('')
  const [showModal, setShowModal] = useState(false)

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.push('/login')
    }
  }, [isAuthenticated, authLoading, router])

  useEffect(() => {
    if (token) {
      loadCredentials()
    }
  }, [token])

  const loadCredentials = async () => {
    if (!token) return
    
    setIsLoading(true)
    setError('')
    
    try {
      const data = await api.credentials.list(token)
      setCredentials(data)
    } catch (err: any) {
      setError(err.message || 'Falha ao carregar credenciais')
    } finally {
      setIsLoading(false)
    }
  }

  const handleDelete = async (id: number) => {
    if (!token || !confirm('Tem certeza que deseja excluir esta credencial?')) return
    
    try {
      await api.credentials.delete(token, id)
      setCredentials(credentials.filter(c => c.id !== id))
    } catch (err: any) {
      alert(`Erro ao excluir: ${err.message}`)
    }
  }

  if (authLoading || isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-50">
        <div className="text-center">
          <div className="animate-spin rounded-full h-12 w-12 border-b-2 border-indigo-600 mx-auto"></div>
          <p className="mt-4 text-slate-600 font-medium">Carregando credenciais...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50">
      {/* Header */}
      <header className="bg-white border-b border-slate-200">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex justify-between items-center">
          <div className="flex items-center space-x-3">
            <div className="bg-indigo-600 p-1.5 rounded-lg">
              <Terminal className="w-5 h-5 text-white" />
            </div>
            <h1 className="text-xl font-bold text-slate-900">
              StackPilot <span className="text-slate-400 font-normal">/ Credenciais</span>
            </h1>
          </div>
          
          <button
            onClick={() => router.push('/dashboard')}
            className="text-sm font-medium text-slate-600 hover:text-indigo-600 transition-colors"
          >
            ← Voltar ao Dashboard
          </button>
        </div>
      </header>

      <main className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8">
        {/* Page Header */}
        <div className="mb-8 flex justify-between items-start">
          <div>
            <h2 className="text-2xl font-bold text-slate-900 flex items-center space-x-2">
              <Key className="w-7 h-7 text-indigo-600" />
              <span>Credenciais de API</span>
            </h2>
            <p className="text-slate-600 mt-1">
              Gerencie suas chaves de API de forma segura com criptografia AES-256
            </p>
          </div>
          
          <button
            onClick={() => setShowModal(true)}
            className="flex items-center space-x-2 px-4 py-2 bg-indigo-600 text-white font-semibold rounded-lg hover:bg-indigo-700 transition-all shadow-lg shadow-indigo-200"
          >
            <Plus className="w-5 h-5" />
            <span>Nova Credencial</span>
          </button>
        </div>

        {/* Error Message */}
        {error && (
          <div className="mb-6 bg-red-50 border border-red-100 text-red-600 p-4 rounded-xl flex items-start">
            <AlertCircle className="w-5 h-5 mr-3 mt-0.5 flex-shrink-0" />
            <p>{error}</p>
          </div>
        )}

        {/* Credentials Grid */}
        {credentials.length === 0 ? (
          <div className="bg-white rounded-2xl border border-slate-200 p-12 text-center">
            <div className="inline-block p-4 bg-slate-50 rounded-full mb-4">
              <Shield className="w-8 h-8 text-slate-400" />
            </div>
            <h3 className="text-lg font-semibold text-slate-900 mb-2">Nenhuma credencial cadastrada</h3>
            <p className="text-slate-500 mb-6">Adicione sua primeira chave de API para começar</p>
            <button
              onClick={() => setShowModal(true)}
              className="inline-flex items-center space-x-2 px-4 py-2 bg-indigo-600 text-white font-medium rounded-lg hover:bg-indigo-700 transition-all"
            >
              <Plus className="w-4 h-4" />
              <span>Adicionar Credencial</span>
            </button>
          </div>
        ) : (
          <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-6">
            {credentials.map((cred) => (
              <CredentialCard 
                key={cred.id} 
                credential={cred}
                onDelete={handleDelete}
              />
            ))}
          </div>
        )}
      </main>

      {/* Modal */}
      {showModal && (
        <CredentialModal
          onClose={() => setShowModal(false)}
          onSuccess={() => {
            setShowModal(false)
            loadCredentials()
          }}
          token={token!}
        />
      )}
    </div>
  )
}

// Credential Card Component
function CredentialCard({ 
  credential, 
  onDelete 
}: { 
  credential: APICredential
  onDelete: (id: number) => void
}) {
  return (
    <div className="bg-white rounded-xl p-6 border border-slate-200 shadow-sm hover:shadow-md transition-shadow">
      <div className="flex justify-between items-start mb-4">
        <div className="flex items-center space-x-2">
          <div className="w-10 h-10 rounded-lg bg-indigo-100 flex items-center justify-center">
            <Key className="w-5 h-5 text-indigo-600" />
          </div>
          <div>
            <h3 className="font-semibold text-slate-900">
              {credential.nickname || 'Sem nome'}
            </h3>
            <span className="text-xs px-2 py-0.5 bg-indigo-50 text-indigo-700 rounded font-medium uppercase">
              {credential.provider}
            </span>
          </div>
        </div>
        
        <button
          onClick={() => onDelete(credential.id)}
          className="p-2 text-slate-400 hover:text-red-600 hover:bg-red-50 rounded-lg transition-colors"
          title="Excluir"
        >
          <Trash2 className="w-4 h-4" />
        </button>
      </div>
      
      <div className="space-y-2 text-sm">
        <div className="flex justify-between py-2 border-t border-slate-100">
          <span className="text-slate-500">Token</span>
          <code className="text-slate-900 font-mono text-xs bg-slate-50 px-2 py-1 rounded">
            {credential.token_preview}
          </code>
        </div>
        <div className="flex justify-between py-2 border-t border-slate-100">
          <span className="text-slate-500">Status</span>
          <span className={`px-2 py-0.5 rounded text-xs font-medium ${
            credential.is_active 
              ? 'bg-emerald-100 text-emerald-700' 
              : 'bg-slate-100 text-slate-600'
          }`}>
            {credential.is_active ? 'Ativa' : 'Inativa'}
          </span>
        </div>
        <div className="flex justify-between py-2 border-t border-slate-100">
          <span className="text-slate-500">Criada em</span>
          <span className="text-slate-700">
            {new Date(credential.created_at).toLocaleDateString('pt-BR')}
          </span>
        </div>
      </div>
    </div>
  )
}

// Modal Component
function CredentialModal({ 
  onClose, 
  onSuccess,
  token
}: { 
  onClose: () => void
  onSuccess: () => void
  token: string
}) {
  const [formData, setFormData] = useState<CredentialCreate>({
    provider: 'asaas',
    api_token: '',
    nickname: ''
  })
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setError('')
    setIsSubmitting(true)

    try {
      await api.credentials.create(token, formData)
      onSuccess()
    } catch (err: any) {
      setError(err.message || 'Falha ao criar credencial')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
      <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl">
        <h3 className="text-xl font-bold text-slate-900 mb-4">Nova Credencial</h3>
        
        {error && (
          <div className="mb-4 bg-red-50 border border-red-100 text-red-600 p-3 rounded-lg text-sm">
            {error}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Provider
            </label>
            <select
              value={formData.provider}
              onChange={(e) => setFormData({ ...formData, provider: e.target.value as any })}
              className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50"
              required
            >
              <option value="asaas">Asaas</option>
            </select>
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              API Token *
            </label>
            <input
              type="password"
              value={formData.api_token}
              onChange={(e) => setFormData({ ...formData, api_token: e.target.value })}
              className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50"
              placeholder="Cole sua chave de API aqui"
              required
            />
          </div>

          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">
              Nickname (opcional)
            </label>
            <input
              type="text"
              value={formData.nickname}
              onChange={(e) => setFormData({ ...formData, nickname: e.target.value })}
              className="w-full px-3 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500 bg-slate-50"
              placeholder="Ex: Conta Principal"
            />
          </div>

          <div className="flex space-x-3 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 border border-slate-200 text-slate-700 font-medium rounded-lg hover:bg-slate-50 transition-colors"
              disabled={isSubmitting}
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="flex-1 px-4 py-2 bg-indigo-600 text-white font-semibold rounded-lg hover:bg-indigo-700 transition-colors disabled:opacity-50"
            >
              {isSubmitting ? 'Salvando...' : 'Salvar'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
