'use client'

import { useState, useEffect, useRef } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { 
  FileText, 
  Upload, 
  Trash2, 
  RefreshCw,
  ArrowLeft,
  Menu,
  FileSpreadsheet,
  File,
  CheckCircle,
  Clock,
  AlertCircle,
  X,
  Loader2,
  Download,
  BookOpen
} from 'lucide-react'
import Sidebar from '@/components/Sidebar'

interface KnowledgeDocument {
  id: number
  name: string
  description: string | null
  document_type: 'pdf' | 'spreadsheet' | 'text'
  original_filename: string | null
  file_size: number | null
  status: 'pending' | 'processing' | 'ready' | 'error'
  status_message: string | null
  chunk_count: number
  is_active: boolean
  priority: number
  created_at: string
  processed_at: string | null
}

const DOCUMENT_ICONS: Record<string, any> = {
  pdf: FileText,
  spreadsheet: FileSpreadsheet,
  text: File,
}

const STATUS_CONFIG: Record<string, { color: string; icon: any; label: string }> = {
  pending: { color: 'text-yellow-500 bg-yellow-50', icon: Clock, label: 'Pendente' },
  processing: { color: 'text-blue-500 bg-blue-50', icon: RefreshCw, label: 'Processando' },
  ready: { color: 'text-green-500 bg-green-50', icon: CheckCircle, label: 'Pronto' },
  error: { color: 'text-red-500 bg-red-50', icon: AlertCircle, label: 'Erro' },
}

function formatFileSize(bytes: number | null): string {
  if (!bytes) return '-'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

export default function KnowledgeBasePage() {
  const router = useRouter()
  const { token, isAuthenticated, isLoading: authLoading } = useAuth()
  const fileInputRef = useRef<HTMLInputElement>(null)
  
  const [documents, setDocuments] = useState<KnowledgeDocument[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [isUploading, setIsUploading] = useState(false)
  const [error, setError] = useState('')
  const [successMessage, setSuccessMessage] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(true)
  const [showUploadModal, setShowUploadModal] = useState(false)
  const [uploadForm, setUploadForm] = useState({
    name: '',
    description: '',
    file: null as File | null,
  })

  useEffect(() => {
    if (!authLoading && !isAuthenticated) {
      router.replace('/login')
    }
  }, [isAuthenticated, authLoading, router])

  useEffect(() => {
    if (token) {
      loadDocuments()
    }
  }, [token])

  const loadDocuments = async () => {
    if (!token) return
    setIsLoading(true)
    setError('')
    
    try {
      const data = await api.knowledge.listDocuments(token)
      setDocuments(data)
    } catch (err: any) {
      if (err.message?.includes('workspace')) {
        setError('NEEDS_WORKSPACE')
      } else {
        setError(err.message || 'Falha ao carregar documentos')
      }
    } finally {
      setIsLoading(false)
    }
  }

  const handleFileSelect = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (file) {
      setUploadForm({
        ...uploadForm,
        file,
        name: uploadForm.name || file.name.replace(/\.[^/.]+$/, ''),
      })
    }
  }

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!token || !uploadForm.file) return
    
    setIsUploading(true)
    setError('')
    
    try {
      const newDoc = await api.knowledge.uploadDocument(
        token,
        uploadForm.file,
        uploadForm.name,
        uploadForm.description
      )
      setDocuments([newDoc, ...documents])
      setShowUploadModal(false)
      setUploadForm({ name: '', description: '', file: null })
      setSuccessMessage('Documento enviado com sucesso!')
      setTimeout(() => setSuccessMessage(''), 3000)
    } catch (err: any) {
      setError(err.message || 'Falha ao enviar documento')
    } finally {
      setIsUploading(false)
    }
  }

  const handleDelete = async (id: number) => {
    if (!token || !confirm('Tem certeza que deseja excluir este documento?')) return
    
    try {
      await api.knowledge.deleteDocument(token, id)
      setDocuments(documents.filter(d => d.id !== id))
      setSuccessMessage('Documento excluído!')
      setTimeout(() => setSuccessMessage(''), 3000)
    } catch (err: any) {
      setError(err.message || 'Falha ao excluir documento')
    }
  }

  const handleToggleActive = async (doc: KnowledgeDocument) => {
    if (!token) return
    
    try {
      const updated = await api.knowledge.updateDocument(token, doc.id, {
        is_active: !doc.is_active
      })
      setDocuments(documents.map(d => d.id === doc.id ? updated : d))
    } catch (err: any) {
      setError(err.message || 'Falha ao atualizar documento')
    }
  }

  const handleReprocess = async (id: number) => {
    if (!token) return
    
    try {
      const updated = await api.knowledge.reprocessDocument(token, id)
      setDocuments(documents.map(d => d.id === id ? updated : d))
      setSuccessMessage('Reprocessamento iniciado!')
      setTimeout(() => setSuccessMessage(''), 3000)
    } catch (err: any) {
      setError(err.message || 'Falha ao reprocessar documento')
    }
  }

  if (authLoading || isLoading) {
    return (
      <div className="flex h-screen bg-slate-50 items-center justify-center">
        <div className="text-center">
          <Loader2 className="w-8 h-8 animate-spin text-indigo-600 mx-auto mb-2" />
          <p className="text-slate-600">Carregando...</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-screen bg-slate-50">
      <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />
      
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        {/* Header */}
        <header className="bg-white border-b border-slate-200 flex-shrink-0">
          <div className="px-4 sm:px-6 lg:px-8 h-14 flex justify-between items-center">
            <div className="flex items-center space-x-3">
              <button
                onClick={() => setSidebarOpen(!sidebarOpen)}
                className="lg:hidden p-2 rounded-lg hover:bg-slate-100 transition-colors"
              >
                <Menu className="w-5 h-5 text-slate-600" />
              </button>
              <button
                onClick={() => router.push('/channels')}
                className="p-2 hover:bg-slate-100 rounded-lg transition-colors"
              >
                <ArrowLeft className="w-5 h-5 text-slate-600" />
              </button>
              <div className="flex items-center space-x-2">
                <div className="bg-amber-500 p-1.5 rounded-lg">
                  <BookOpen className="w-4 h-4 text-white" />
                </div>
                <h1 className="text-lg font-bold text-slate-900">Base de Conhecimento</h1>
              </div>
            </div>
          
            <button
              onClick={() => setShowUploadModal(true)}
              className="flex items-center space-x-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors"
            >
              <Upload className="w-4 h-4" />
              <span>Enviar Documento</span>
            </button>
          </div>
        </header>

        {/* Main Content */}
        <main className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-8">
          {error && error !== 'NEEDS_WORKSPACE' && (
            <div className="mb-6 p-4 bg-red-50 border border-red-200 rounded-lg text-red-700">
              {error}
            </div>
          )}
          
          {successMessage && (
            <div className="mb-6 p-4 bg-green-50 border border-green-200 rounded-lg text-green-700">
              {successMessage}
            </div>
          )}

          {error === 'NEEDS_WORKSPACE' ? (
            <div className="max-w-lg mx-auto text-center py-16">
              <div className="bg-amber-100 p-4 rounded-full w-20 h-20 mx-auto mb-6 flex items-center justify-center">
                <AlertCircle className="w-10 h-10 text-amber-600" />
              </div>
              <h2 className="text-xl font-semibold text-slate-900 mb-2">
                Configuração Necessária
              </h2>
              <p className="text-slate-600 mb-6">
                Para usar a base de conhecimento, você precisa ter um workspace configurado.
              </p>
              <button
                onClick={() => router.push('/dashboard')}
                className="px-6 py-3 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors"
              >
                Ir para Dashboard
              </button>
            </div>
          ) : documents.length === 0 ? (
            <div className="text-center py-16">
              <BookOpen className="w-16 h-16 text-slate-300 mx-auto mb-4" />
              <h2 className="text-xl font-semibold text-slate-900 mb-2">
                Nenhum documento na base
              </h2>
              <p className="text-slate-600 mb-6 max-w-md mx-auto">
                Envie documentos (PDF, Excel, TXT) para que a IA possa consultar 
                durante o atendimento aos seus clientes.
              </p>
              <button
                onClick={() => setShowUploadModal(true)}
                className="inline-flex items-center space-x-2 px-6 py-3 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors"
              >
                <Upload className="w-5 h-5" />
                <span>Enviar Primeiro Documento</span>
              </button>
            </div>
          ) : (
            <div className="space-y-4">
              {/* Info Banner */}
              <div className="bg-blue-50 border border-blue-200 rounded-lg p-4 flex items-start space-x-3">
                <AlertCircle className="w-5 h-5 text-blue-600 flex-shrink-0 mt-0.5" />
                <div>
                  <p className="text-sm text-blue-800">
                    <strong>Como funciona:</strong> Os documentos enviados são processados e indexados 
                    para que a IA possa consultar durante o atendimento. Documentos ativos serão 
                    usados automaticamente para responder perguntas dos clientes.
                  </p>
                </div>
              </div>

              {/* Documents List */}
              <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
                <table className="w-full">
                  <thead className="bg-slate-50 border-b border-slate-200">
                    <tr>
                      <th className="text-left px-6 py-3 text-xs font-medium text-slate-500 uppercase">Documento</th>
                      <th className="text-left px-6 py-3 text-xs font-medium text-slate-500 uppercase">Tipo</th>
                      <th className="text-left px-6 py-3 text-xs font-medium text-slate-500 uppercase">Status</th>
                      <th className="text-left px-6 py-3 text-xs font-medium text-slate-500 uppercase">Chunks</th>
                      <th className="text-left px-6 py-3 text-xs font-medium text-slate-500 uppercase">Ativo</th>
                      <th className="text-right px-6 py-3 text-xs font-medium text-slate-500 uppercase">Ações</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-200">
                    {documents.map((doc) => {
                      const Icon = DOCUMENT_ICONS[doc.document_type] || File
                      const status = STATUS_CONFIG[doc.status] || STATUS_CONFIG.pending
                      const StatusIcon = status.icon
                      
                      return (
                        <tr key={doc.id} className="hover:bg-slate-50">
                          <td className="px-6 py-4">
                            <div className="flex items-center space-x-3">
                              <div className="bg-slate-100 p-2 rounded-lg">
                                <Icon className="w-5 h-5 text-slate-600" />
                              </div>
                              <div>
                                <p className="font-medium text-slate-900">{doc.name}</p>
                                <p className="text-xs text-slate-500">
                                  {doc.original_filename} • {formatFileSize(doc.file_size)}
                                </p>
                              </div>
                            </div>
                          </td>
                          <td className="px-6 py-4">
                            <span className="text-sm text-slate-600 capitalize">{doc.document_type}</span>
                          </td>
                          <td className="px-6 py-4">
                            <span className={`inline-flex items-center space-x-1 px-2 py-1 rounded-full text-xs font-medium ${status.color}`}>
                              <StatusIcon className={`w-3 h-3 ${doc.status === 'processing' ? 'animate-spin' : ''}`} />
                              <span>{status.label}</span>
                            </span>
                            {doc.status_message && doc.status === 'error' && (
                              <p className="text-xs text-red-500 mt-1">{doc.status_message}</p>
                            )}
                          </td>
                          <td className="px-6 py-4">
                            <span className="text-sm text-slate-600">{doc.chunk_count}</span>
                          </td>
                          <td className="px-6 py-4">
                            <button
                              onClick={() => handleToggleActive(doc)}
                              className={`relative w-10 h-5 rounded-full transition-colors ${
                                doc.is_active ? 'bg-green-500' : 'bg-slate-300'
                              }`}
                            >
                              <span
                                className={`absolute top-0.5 w-4 h-4 bg-white rounded-full transition-transform ${
                                  doc.is_active ? 'left-5' : 'left-0.5'
                                }`}
                              />
                            </button>
                          </td>
                          <td className="px-6 py-4">
                            <div className="flex items-center justify-end space-x-2">
                              {doc.status === 'error' && (
                                <button
                                  onClick={() => handleReprocess(doc.id)}
                                  className="p-2 text-blue-600 hover:bg-blue-50 rounded-lg transition-colors"
                                  title="Reprocessar"
                                >
                                  <RefreshCw className="w-4 h-4" />
                                </button>
                              )}
                              <button
                                onClick={() => handleDelete(doc.id)}
                                className="p-2 text-red-600 hover:bg-red-50 rounded-lg transition-colors"
                                title="Excluir"
                              >
                                <Trash2 className="w-4 h-4" />
                              </button>
                            </div>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </main>
      </div>

      {/* Upload Modal */}
      {showUploadModal && (
        <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50 p-4">
          <div className="bg-white rounded-xl max-w-lg w-full">
            <div className="p-6 border-b border-slate-200 flex items-center justify-between">
              <h2 className="text-xl font-semibold text-slate-900">Enviar Documento</h2>
              <button
                onClick={() => setShowUploadModal(false)}
                className="p-2 hover:bg-slate-100 rounded-lg transition-colors"
              >
                <X className="w-5 h-5 text-slate-500" />
              </button>
            </div>
            
            <form onSubmit={handleUpload} className="p-6 space-y-4">
              {/* File Input */}
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-2">
                  Arquivo *
                </label>
                <div
                  onClick={() => fileInputRef.current?.click()}
                  className={`border-2 border-dashed rounded-lg p-6 text-center cursor-pointer transition-colors ${
                    uploadForm.file ? 'border-indigo-500 bg-indigo-50' : 'border-slate-300 hover:border-indigo-400'
                  }`}
                >
                  {uploadForm.file ? (
                    <div className="flex items-center justify-center space-x-3">
                      <FileText className="w-8 h-8 text-indigo-600" />
                      <div className="text-left">
                        <p className="font-medium text-slate-900">{uploadForm.file.name}</p>
                        <p className="text-sm text-slate-500">{formatFileSize(uploadForm.file.size)}</p>
                      </div>
                    </div>
                  ) : (
                    <>
                      <Upload className="w-10 h-10 text-slate-400 mx-auto mb-2" />
                      <p className="text-slate-600">Clique para selecionar ou arraste um arquivo</p>
                      <p className="text-xs text-slate-400 mt-1">PDF, Excel, CSV, TXT (máx. 10MB)</p>
                    </>
                  )}
                </div>
                <input
                  ref={fileInputRef}
                  type="file"
                  accept=".pdf,.xlsx,.xls,.csv,.txt,.md"
                  onChange={handleFileSelect}
                  className="hidden"
                />
              </div>

              {/* Name */}
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-2">
                  Nome do documento
                </label>
                <input
                  type="text"
                  value={uploadForm.name}
                  onChange={(e) => setUploadForm({ ...uploadForm, name: e.target.value })}
                  placeholder="Ex: Manual do Hóspede"
                  className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                />
              </div>

              {/* Description */}
              <div>
                <label className="block text-sm font-medium text-slate-700 mb-2">
                  Descrição (opcional)
                </label>
                <textarea
                  value={uploadForm.description}
                  onChange={(e) => setUploadForm({ ...uploadForm, description: e.target.value })}
                  placeholder="Descreva o conteúdo do documento..."
                  rows={3}
                  className="w-full px-4 py-2 border border-slate-300 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-indigo-500"
                />
              </div>

              {/* Actions */}
              <div className="flex justify-end space-x-3 pt-4">
                <button
                  type="button"
                  onClick={() => setShowUploadModal(false)}
                  className="px-4 py-2 border border-slate-300 text-slate-700 rounded-lg hover:bg-slate-50 transition-colors"
                >
                  Cancelar
                </button>
                <button
                  type="submit"
                  disabled={!uploadForm.file || isUploading}
                  className="flex items-center space-x-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 transition-colors disabled:opacity-50"
                >
                  {isUploading ? (
                    <Loader2 className="w-4 h-4 animate-spin" />
                  ) : (
                    <Upload className="w-4 h-4" />
                  )}
                  <span>{isUploading ? 'Enviando...' : 'Enviar'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  )
}
