'use client'

import { useState, useEffect } from 'react'
import { useRouter } from 'next/navigation'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { SystemStats, AdminUser, UsageLog } from '@/types/admin'
import {
  Users, Activity, Zap, DollarSign, TrendingUp,
  MessageSquare, Plug, RefreshCw, Search, Plus,
  Shield, BarChart3, Clock, MoreVertical, Phone, Unplug, Trash2,
  FileSearch, ChevronDown, ChevronRight, CheckCircle2, XCircle, AlertTriangle
} from 'lucide-react'
import Sidebar from '@/components/Sidebar'
import { motion } from 'framer-motion'
import {
  LineChart, Line, AreaChart, Area, XAxis, YAxis, CartesianGrid, 
  Tooltip, ResponsiveContainer, PieChart, Pie, Cell
} from 'recharts'

const COLORS = ['#6366F1', '#10B981', '#F59E0B', '#EF4444', '#8B5CF6', '#EC4899']

export default function AdminDashboard() {
  const router = useRouter()
  const { token, user } = useAuth()
  const [stats, setStats] = useState<SystemStats | null>(null)
  const [users, setUsers] = useState<AdminUser[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [activeTab, setActiveTab] = useState<'overview' | 'users' | 'usage' | 'audit' | 'toolcalls'>('overview')
  const [searchQuery, setSearchQuery] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(true)

  useEffect(() => {
    if (!token) {
      router.push('/login')
      return
    }
    
    // Check if user is admin
    if (user && user.role !== 'admin' && !user.is_superuser) {
      router.push('/chat')
      return
    }
    
    loadData()
  }, [token, user])

  const loadData = async () => {
    if (!token) return
    
    setIsLoading(true)
    setError(null)
    
    try {
      const [statsData, usersData] = await Promise.all([
        api.admin.getStats(token),
        api.admin.listUsers(token, { page_size: 10 })
      ])
      
      setStats(statsData)
      setUsers(usersData.users)
    } catch (err: any) {
      setError(err.message || 'Erro ao carregar dados')
      if (err.status === 403) {
        router.push('/chat')
      }
    } finally {
      setIsLoading(false)
    }
  }

  if (isLoading) {
    return (
      <div className="min-h-screen bg-slate-50 flex items-center justify-center">
        <div className="flex flex-col items-center gap-4">
          <div className="w-12 h-12 border-4 border-indigo-600 border-t-transparent rounded-full animate-spin" />
          <p className="text-slate-600">Carregando painel administrativo...</p>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="flex h-screen bg-slate-50">
        <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />
        <div className="flex-1 flex items-center justify-center">
          <div className="bg-white rounded-xl shadow-lg p-8 max-w-md text-center">
            <Shield className="w-16 h-16 text-red-500 mx-auto mb-4" />
            <h2 className="text-xl font-bold text-slate-900 mb-2">Acesso Negado</h2>
            <p className="text-slate-600 mb-4">{error}</p>
            <button
              onClick={() => router.push('/chat')}
              className="px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
            >
              Voltar
            </button>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="flex h-screen bg-slate-50">
      <Sidebar isOpen={sidebarOpen} onToggle={() => setSidebarOpen(!sidebarOpen)} />
      
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header */}
        <header className="bg-white border-b border-slate-200">
          <div className="px-4 sm:px-6 lg:px-8">
            <div className="flex items-center justify-between h-16">
              <div className="flex items-center gap-2">
                <Shield className="w-6 h-6 text-purple-600" />
                <h1 className="text-xl font-bold text-slate-900">Admin</h1>
              </div>
              
              <div className="flex items-center gap-4">
                <button
                  onClick={loadData}
                  className="p-2 text-slate-600 hover:bg-slate-100 rounded-lg"
                  title="Atualizar"
                >
                  <RefreshCw className="w-5 h-5" />
                </button>
              </div>
            </div>
          </div>
        </header>

        {/* Tabs */}
        <div className="bg-white border-b border-slate-200">
          <div className="px-4 sm:px-6 lg:px-8">
            <nav className="flex gap-8">
              {[
                { id: 'overview', label: 'Visão Geral', icon: BarChart3 },
                { id: 'users', label: 'Usuários', icon: Users },
                { id: 'audit', label: 'Auditoria', icon: FileSearch },
                { id: 'toolcalls', label: 'Tool Calls', icon: Plug },
                { id: 'usage', label: 'Uso do Sistema', icon: Activity },
              ].map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id as any)}
                  className={`flex items-center gap-2 py-4 border-b-2 font-medium transition-colors ${
                    activeTab === tab.id
                      ? 'border-indigo-600 text-indigo-600'
                      : 'border-transparent text-slate-600 hover:text-slate-900'
                  }`}
                >
                  <tab.icon className="w-4 h-4" />
                  {tab.label}
                </button>
              ))}
            </nav>
          </div>
        </div>

        {/* Content */}
        <main className="flex-1 overflow-y-auto px-4 sm:px-6 lg:px-8 py-8">
        {activeTab === 'overview' && stats && (
          <OverviewTab stats={stats} users={users} />
        )}
        
        {activeTab === 'users' && (
          <UsersTab token={token!} />
        )}
        
        {activeTab === 'audit' && (
          <AuditTab token={token!} />
        )}

        {activeTab === 'toolcalls' && (
          <ToolCallsTab token={token!} />
        )}

        {activeTab === 'usage' && (
          <UsageTab token={token!} stats={stats} />
        )}
        </main>
      </div>
    </div>
  )
}

// ==================== Overview Tab ====================

function OverviewTab({ stats, users }: { stats: SystemStats; users: AdminUser[] }) {
  const { token } = useAuth()
  const [planStats, setPlanStats] = useState<any>(null)
  const [llmStats, setLlmStats] = useState<any>(null)

  useEffect(() => {
    if (token) {
      loadPlanAndLLMStats()
    }
  }, [token])

  const loadPlanAndLLMStats = async () => {
    if (!token) return
    try {
      const [plans, llm] = await Promise.all([
        api.admin.getPlanStats(token),
        api.admin.getLLMStats(token)
      ])
      setPlanStats(plans)
      setLlmStats(llm)
    } catch (err) {
      console.error('Error loading plan/LLM stats:', err)
    }
  }

  return (
    <div className="space-y-8">
      {/* KPI Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-6">
        <KPICard
          title="Total de Usuários"
          value={stats.total_users}
          icon={Users}
          color="indigo"
          subtitle={`${stats.active_users} ativos (24h)`}
        />
        <KPICard
          title="Prompts Hoje"
          value={stats.total_prompts_today}
          icon={MessageSquare}
          color="emerald"
          subtitle={`${stats.total_prompts_month} este mês`}
        />
        <KPICard
          title="Tokens Consumidos"
          value={formatNumber(stats.total_tokens_today)}
          icon={Zap}
          color="amber"
          subtitle={`${formatNumber(stats.total_tokens_month)} este mês`}
        />
        <KPICard
          title="Custo Estimado"
          value={`$${stats.estimated_cost_today.toFixed(2)}`}
          icon={DollarSign}
          color="rose"
          subtitle={`$${stats.estimated_cost_month.toFixed(2)} este mês`}
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Usage Trend */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Uso Diário (30 dias)</h3>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={stats.daily_usage}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis 
                  dataKey="date" 
                  tick={{ fontSize: 12 }}
                  tickFormatter={(value) => value.slice(5)}
                />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip 
                  contentStyle={{ 
                    backgroundColor: 'white', 
                    border: '1px solid #E2E8F0',
                    borderRadius: '8px'
                  }}
                />
                <Area 
                  type="monotone" 
                  dataKey="total_prompts" 
                  stroke="#6366F1" 
                  fill="#6366F1" 
                  fillOpacity={0.2}
                  name="Prompts"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Provider Distribution */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Uso por Provider</h3>
          <div className="h-64">
            {stats.provider_usage.length > 0 ? (
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={stats.provider_usage.map(p => ({ ...p, name: p.provider }))}
                    dataKey="total_calls"
                    nameKey="name"
                    cx="50%"
                    cy="50%"
                    outerRadius={80}
                    label={({ name }) => name}
                  >
                    {stats.provider_usage.map((_, index) => (
                      <Cell key={index} fill={COLORS[index % COLORS.length]} />
                    ))}
                  </Pie>
                  <Tooltip />
                </PieChart>
              </ResponsiveContainer>
            ) : (
              <div className="h-full flex items-center justify-center text-slate-400">
                Nenhum dado de provider disponível
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Recent Users & Top Users */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Top Users */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Top Usuários (30 dias)</h3>
          <div className="space-y-3">
            {stats.top_users.slice(0, 5).map((user, index) => (
              <div key={user.id} className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <span className="w-6 h-6 flex items-center justify-center bg-indigo-100 text-indigo-600 rounded-full text-sm font-bold">
                    {index + 1}
                  </span>
                  <div>
                    <p className="font-medium text-slate-900">{user.full_name || user.email}</p>
                    <p className="text-xs text-slate-500">{user.email}</p>
                  </div>
                </div>
                <div className="text-right">
                  <p className="font-semibold text-slate-900">{user.prompt_count}</p>
                  <p className="text-xs text-slate-500">prompts</p>
                </div>
              </div>
            ))}
            {stats.top_users.length === 0 && (
              <p className="text-slate-400 text-center py-4">Nenhum usuário ativo</p>
            )}
          </div>
        </div>

        {/* Recent Users */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Usuários Recentes</h3>
          <div className="space-y-3">
            {users.slice(0, 5).map((user) => (
              <div key={user.id} className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="w-8 h-8 rounded-full bg-slate-100 flex items-center justify-center">
                    <Users className="w-4 h-4 text-slate-600" />
                  </div>
                  <div>
                    <p className="font-medium text-slate-900">{user.full_name || user.email}</p>
                    <p className="text-xs text-slate-500">
                      {new Date(user.created_at).toLocaleDateString('pt-BR')}
                    </p>
                  </div>
                </div>
                <span className={`px-2 py-1 text-xs font-medium rounded-full ${
                  user.role === 'admin' 
                    ? 'bg-purple-100 text-purple-700' 
                    : 'bg-slate-100 text-slate-700'
                }`}>
                  {user.role}
                </span>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Plan Stats & LLM Stats Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Plan Distribution */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Usuários por Plano</h3>
          {planStats ? (
            <div className="space-y-4">
              {Object.entries(planStats.plans).map(([plan, count]: [string, any]) => {
                const percentage = planStats.distribution[plan] || 0
                const colors: Record<string, string> = {
                  free: 'bg-slate-500',
                  pro: 'bg-indigo-500',
                  business: 'bg-emerald-500',
                  enterprise: 'bg-purple-500'
                }
                return (
                  <div key={plan}>
                    <div className="flex justify-between text-sm mb-1">
                      <span className="font-medium text-slate-700 capitalize">{plan}</span>
                      <span className="text-slate-500">{count} ({percentage}%)</span>
                    </div>
                    <div className="w-full bg-slate-100 rounded-full h-2">
                      <div 
                        className={`h-2 rounded-full ${colors[plan] || 'bg-slate-400'}`}
                        style={{ width: `${Math.max(percentage, 2)}%` }}
                      />
                    </div>
                  </div>
                )
              })}
              <div className="pt-2 border-t border-slate-100">
                <p className="text-sm text-slate-500">
                  Total: <strong className="text-slate-900">{planStats.total_users}</strong> usuários
                </p>
              </div>
            </div>
          ) : (
            <div className="h-32 flex items-center justify-center text-slate-400">
              Carregando...
            </div>
          )}
        </div>

        {/* LLM Usage Stats */}
        <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
          <h3 className="text-lg font-semibold text-slate-900 mb-4">Uso de LLMs (30 dias)</h3>
          {llmStats ? (
            <div className="space-y-4">
              {/* Summary */}
              <div className="grid grid-cols-3 gap-4 p-3 bg-slate-50 rounded-lg">
                <div className="text-center">
                  <p className="text-2xl font-bold text-slate-900">{formatNumber(llmStats.summary.total_calls_30d)}</p>
                  <p className="text-xs text-slate-500">Chamadas</p>
                </div>
                <div className="text-center">
                  <p className="text-2xl font-bold text-slate-900">{formatNumber(llmStats.summary.total_tokens_30d)}</p>
                  <p className="text-xs text-slate-500">Tokens</p>
                </div>
                <div className="text-center">
                  <p className="text-2xl font-bold text-slate-900">${llmStats.summary.total_cost_30d.toFixed(2)}</p>
                  <p className="text-xs text-slate-500">Custo</p>
                </div>
              </div>

              {/* Providers */}
              <div className="space-y-3">
                <p className="text-sm font-medium text-slate-700">Por Provider:</p>
                {Object.entries(llmStats.providers).map(([provider, data]: [string, any]) => (
                  <div key={provider} className="flex items-center justify-between p-2 bg-slate-50 rounded-lg">
                    <div className="flex items-center gap-2">
                      <div className={`w-2 h-2 rounded-full ${
                        provider === 'openai' ? 'bg-emerald-500' :
                        provider === 'anthropic' ? 'bg-orange-500' :
                        provider === 'google' ? 'bg-blue-500' : 'bg-slate-400'
                      }`} />
                      <span className="font-medium text-slate-700 capitalize">{provider}</span>
                    </div>
                    <div className="text-right text-sm">
                      <span className="text-slate-900">{data.total_calls} calls</span>
                      <span className="text-slate-400 mx-2">•</span>
                      <span className="text-slate-500">${data.total_cost.toFixed(3)}</span>
                    </div>
                  </div>
                ))}
              </div>

              {/* API Keys Status */}
              <div className="pt-2 border-t border-slate-100">
                <p className="text-sm font-medium text-slate-700 mb-2">API Keys Configuradas:</p>
                <div className="flex gap-2">
                  {Object.entries(llmStats.api_keys_configured).map(([key, configured]: [string, any]) => (
                    <span 
                      key={key}
                      className={`px-2 py-1 text-xs font-medium rounded-full ${
                        configured 
                          ? 'bg-emerald-100 text-emerald-700' 
                          : 'bg-red-100 text-red-700'
                      }`}
                    >
                      {key}: {configured ? '✓' : '✗'}
                    </span>
                  ))}
                </div>
              </div>
            </div>
          ) : (
            <div className="h-32 flex items-center justify-center text-slate-400">
              Carregando...
            </div>
          )}
        </div>
      </div>
    </div>
  )
}

// ==================== Users Tab ====================

function UsersTab({ token }: { token: string }) {
  const [users, setUsers] = useState<AdminUser[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [searchQuery, setSearchQuery] = useState('')
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const [showCreateModal, setShowCreateModal] = useState(false)
  const [openMenuId, setOpenMenuId] = useState<number | null>(null)

  useEffect(() => {
    loadUsers()
  }, [page, searchQuery])


  const loadUsers = async () => {
    setIsLoading(true)
    try {
      const data = await api.admin.listUsers(token, {
        page,
        page_size: 20,
        search: searchQuery || undefined
      })
      setUsers(data.users)
      setTotal(data.total)
    } catch (err) {
      console.error('Error loading users:', err)
    } finally {
      setIsLoading(false)
    }
  }

  const handleDeleteUser = async (userId: number, userName: string) => {
    if (!confirm(`Excluir permanentemente o usuário "${userName}"?\n\nEsta ação não pode ser desfeita.`)) return
    try {
      await api.admin.deleteUser(token, userId)
      loadUsers()
    } catch (err: any) {
      alert(err.message || 'Erro ao excluir usuário')
    }
  }

  const handleResetPhone = async (userId: number, userName: string) => {
    if (!confirm(`Apagar o número de celular de "${userName}"?\n\nO contato poderá passar pelo onboarding novamente.`)) return
    try {
      const res = await api.admin.resetUserPhone(token, userId)
      alert(res.message)
      loadUsers()
    } catch (err: any) {
      alert(err.message || 'Erro ao resetar telefone')
    }
  }

  const handleResetConnections = async (userId: number, userName: string) => {
    if (!confirm(`Remover todas as conexões de "${userName}"?\n\nTodas as integrações (Asaas, PagSeguro, etc.) serão apagadas.`)) return
    try {
      const res = await api.admin.resetUserConnections(token, userId)
      alert(res.message)
      loadUsers()
    } catch (err: any) {
      alert(err.message || 'Erro ao resetar conexões')
    }
  }

  const handleToggleActive = async (user: AdminUser) => {
    try {
      await api.admin.updateUser(token, user.id, { is_active: !user.is_active })
      loadUsers()
    } catch (err: any) {
      alert(err.message || 'Erro ao atualizar usuário')
    }
  }

  const handleChangeRole = async (user: AdminUser, newRole: string) => {
    try {
      await api.admin.updateUser(token, user.id, { role: newRole })
      loadUsers()
    } catch (err: any) {
      alert(err.message || 'Erro ao atualizar role')
    }
  }

  return (
    <div className="space-y-6">
      {/* Actions Bar */}
      <div className="flex flex-col sm:flex-row gap-4 justify-between">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder="Buscar usuários..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="w-full pl-10 pr-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
          />
        </div>
        <button
          onClick={() => setShowCreateModal(true)}
          className="flex items-center gap-2 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700"
        >
          <Plus className="w-4 h-4" />
          Novo Usuário
        </button>
      </div>

      {/* Users Table */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <table className="w-full">
          <thead className="bg-slate-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Usuário</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Role</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Status</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Prompts</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Integrações</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Criado em</th>
              <th className="px-6 py-3 text-right text-xs font-medium text-slate-500 uppercase">Ações</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-6 py-8 text-center text-slate-400">
                  Carregando...
                </td>
              </tr>
            ) : users.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-6 py-8 text-center text-slate-400">
                  Nenhum usuário encontrado
                </td>
              </tr>
            ) : (
              users.map((user) => (
                <tr key={user.id} className="hover:bg-slate-50">
                  <td className="px-6 py-4">
                    <div>
                      <p className="font-medium text-slate-900">{user.full_name || '-'}</p>
                      <p className="text-sm text-slate-500">{user.email}</p>
                    </div>
                  </td>
                  <td className="px-6 py-4">
                    <select
                      value={user.role}
                      onChange={(e) => handleChangeRole(user, e.target.value)}
                      className={`text-xs font-medium px-2 py-1 rounded-full border-0 cursor-pointer ${
                        user.role === 'admin'
                          ? 'bg-purple-100 text-purple-700'
                          : 'bg-slate-100 text-slate-700'
                      }`}
                    >
                      <option value="user">user</option>
                      <option value="admin">admin</option>
                    </select>
                  </td>
                  <td className="px-6 py-4">
                    <button
                      onClick={() => handleToggleActive(user)}
                      className={`px-2 py-1 text-xs font-medium rounded-full ${
                        user.is_active
                          ? 'bg-green-100 text-green-700'
                          : 'bg-red-100 text-red-700'
                      }`}
                    >
                      {user.is_active ? 'Ativo' : 'Inativo'}
                    </button>
                  </td>
                  <td className="px-6 py-4 text-slate-600">{user.total_prompts}</td>
                  <td className="px-6 py-4 text-slate-600">{user.total_integrations}</td>
                  <td className="px-6 py-4 text-sm text-slate-500">
                    {new Date(user.created_at).toLocaleDateString('pt-BR')}
                  </td>
                  <td className="px-6 py-4 text-right">
                    <div className="relative inline-block">
                      <button
                        onClick={() => setOpenMenuId(openMenuId === user.id ? null : user.id)}
                        className="p-1.5 text-slate-400 hover:text-slate-700 hover:bg-slate-100 rounded-lg"
                        title="Ações"
                      >
                        <MoreVertical className="w-4 h-4" />
                      </button>

                      {openMenuId === user.id && (
                        <>
                          <div className="fixed inset-0 z-10" onClick={() => setOpenMenuId(null)} />
                          <div className="absolute right-0 mt-1 w-52 bg-white rounded-lg shadow-lg border border-slate-200 z-20">
                          <div className="py-1">
                            <p className="px-3 py-1.5 text-xs font-semibold text-slate-400 uppercase tracking-wider">
                              Resetar onboarding
                            </p>
                            <button
                              onClick={() => {
                                setOpenMenuId(null)
                                handleResetPhone(user.id, user.full_name || user.email)
                              }}
                              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-amber-50 hover:text-amber-700"
                            >
                              <Phone className="w-4 h-4" />
                              Apagar número de celular
                            </button>
                            <button
                              onClick={() => {
                                setOpenMenuId(null)
                                handleResetConnections(user.id, user.full_name || user.email)
                              }}
                              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-slate-700 hover:bg-amber-50 hover:text-amber-700"
                            >
                              <Unplug className="w-4 h-4" />
                              Remover conexões
                            </button>
                            <div className="my-1 border-t border-slate-100" />
                            <button
                              onClick={() => {
                                setOpenMenuId(null)
                                handleDeleteUser(user.id, user.full_name || user.email)
                              }}
                              className="w-full flex items-center gap-2 px-3 py-2 text-sm text-red-600 hover:bg-red-50"
                            >
                              <Trash2 className="w-4 h-4" />
                              Excluir usuário
                            </button>
                          </div>
                        </div>
                        </>
                      )}
                    </div>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination */}
      {total > 20 && (
        <div className="flex justify-center gap-2">
          <button
            onClick={() => setPage(p => Math.max(1, p - 1))}
            disabled={page === 1}
            className="px-4 py-2 border border-slate-200 rounded-lg disabled:opacity-50"
          >
            Anterior
          </button>
          <span className="px-4 py-2 text-slate-600">
            Página {page} de {Math.ceil(total / 20)}
          </span>
          <button
            onClick={() => setPage(p => p + 1)}
            disabled={page >= Math.ceil(total / 20)}
            className="px-4 py-2 border border-slate-200 rounded-lg disabled:opacity-50"
          >
            Próximo
          </button>
        </div>
      )}

      {/* Create User Modal */}
      {showCreateModal && (
        <CreateUserModal
          token={token}
          onClose={() => setShowCreateModal(false)}
          onSuccess={() => {
            setShowCreateModal(false)
            loadUsers()
          }}
        />
      )}
    </div>
  )
}

// ==================== Usage Tab ====================

// ==================== Audit Tab ====================

interface TraceItem {
  id: number
  created_at: string
  user_id: number | null
  user_email: string | null
  user_name: string | null
  contact_phone: string | null
  conversation_id: number | null
  user_query: string
  response_preview: string
  tool_calls_made: string[]
  providers_used: string[]
  model: string | null
  execution_time_ms: number
  rounds_executed: number
  terminated_reason: string
  is_failed: boolean
  is_owner_channel: boolean
  confidence_score: number
  has_unverified_data: boolean
  total_cost_usd: number
}

interface TraceDetail {
  id: number
  created_at: string
  user_id: number | null
  user_email: string | null
  user_name: string | null
  contact_phone: string | null
  conversation_id: number | null
  is_owner_channel: boolean
  user_query: string
  response_content: string
  trace: Array<{ step: number; type: string; [key: string]: any }>
  model: string | null
  llm_provider: string | null
  input_tokens: number
  output_tokens: number
  total_cost_usd: number
  execution_time_ms: number
  rounds_executed: number
  llm_calls_count: number
  terminated_reason: string
  tool_calls_made: string[]
  providers_used: string[]
  is_failed: boolean
  confidence_score: number
  has_unverified_data: boolean
}

function AuditTab({ token }: { token: string }) {
  const [items, setItems] = useState<TraceItem[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const [searchQuery, setSearchQuery] = useState('')
  const [failedFilter, setFailedFilter] = useState('')
  const [expandedTrace, setExpandedTrace] = useState<TraceDetail | null>(null)
  const [loadingDetail, setLoadingDetail] = useState<number | null>(null)

  useEffect(() => {
    loadTraces()
  }, [page, searchQuery, failedFilter])

  const loadTraces = async () => {
    setIsLoading(true)
    try {
      const data = await api.admin.listTraces(token, {
        page,
        page_size: 30,
        search: searchQuery || undefined,
        is_failed: failedFilter === 'failed' ? true : failedFilter === 'success' ? false : undefined,
      })
      setItems(data.items)
      setTotal(data.total)
    } catch (err) {
      console.error('Error loading traces:', err)
    } finally {
      setIsLoading(false)
    }
  }

  const loadTraceDetail = async (traceId: number) => {
    if (expandedTrace?.id === traceId) {
      setExpandedTrace(null)
      return
    }
    setLoadingDetail(traceId)
    try {
      const data = await api.admin.getTrace(token, traceId)
      setExpandedTrace(data)
    } catch (err) {
      console.error('Error loading trace detail:', err)
    } finally {
      setLoadingDetail(null)
    }
  }

  return (
    <div className="space-y-6">
      {/* Filters */}
      <div className="flex flex-col sm:flex-row gap-4">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder="Buscar na query do usuário ou resposta..."
            value={searchQuery}
            onChange={(e) => { setSearchQuery(e.target.value); setPage(1) }}
            className="w-full pl-10 pr-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
          />
        </div>
        <select
          value={failedFilter}
          onChange={(e) => { setFailedFilter(e.target.value); setPage(1) }}
          className="px-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500"
        >
          <option value="">Todos</option>
          <option value="success">Sucesso</option>
          <option value="failed">Com erro</option>
        </select>
        <button
          onClick={loadTraces}
          className="flex items-center gap-2 px-4 py-2 text-slate-600 border border-slate-200 rounded-lg hover:bg-slate-50"
        >
          <RefreshCw className="w-4 h-4" />
          Atualizar
        </button>
      </div>

      {/* Summary */}
      <p className="text-sm text-slate-500">
        {total} interação(ões) registrada(s)
      </p>

      {/* Trace List */}
      <div className="space-y-2">
        {isLoading ? (
          <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-400">
            Carregando...
          </div>
        ) : items.length === 0 ? (
          <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-400">
            Nenhuma interação encontrada. Os traces aparecem aqui conforme os usuários interagem com o sistema.
          </div>
        ) : (
          items.map((item) => (
            <div
              key={item.id}
              className="bg-white rounded-xl border border-slate-200 overflow-hidden"
            >
              {/* Row header */}
              <button
                onClick={() => loadTraceDetail(item.id)}
                className="w-full flex items-center gap-3 px-4 py-3 hover:bg-slate-50 text-left"
              >
                {/* Status icon */}
                {item.is_failed ? (
                  <XCircle className="w-5 h-5 text-red-500 flex-shrink-0" />
                ) : item.has_unverified_data ? (
                  <AlertTriangle className="w-5 h-5 text-amber-500 flex-shrink-0" />
                ) : (
                  <CheckCircle2 className="w-5 h-5 text-emerald-500 flex-shrink-0" />
                )}

                {/* Query info */}
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-slate-900 truncate">
                    {item.user_query}
                  </p>
                  <div className="flex items-center gap-3 text-xs text-slate-500 mt-0.5 flex-wrap">
                    <span>{new Date(item.created_at).toLocaleString('pt-BR')}</span>
                    <span>{item.user_name || item.user_email || item.contact_phone || `User #${item.user_id}`}</span>
                    <span>{item.execution_time_ms}ms</span>
                    <span>${item.total_cost_usd.toFixed(4)}</span>
                    {item.tool_calls_made.length > 0 && (
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                        {item.tool_calls_made.length} tool(s)
                      </span>
                    )}
                    {item.providers_used.map(p => (
                      <span key={p} className="px-1.5 py-0.5 rounded bg-indigo-50 text-indigo-600">
                        {p}
                      </span>
                    ))}
                    {item.is_owner_channel && (
                      <span className="px-1.5 py-0.5 rounded bg-amber-50 text-amber-700">owner</span>
                    )}
                  </div>
                </div>

                {/* Expand icon */}
                {loadingDetail === item.id ? (
                  <RefreshCw className="w-4 h-4 text-slate-400 flex-shrink-0 animate-spin" />
                ) : expandedTrace?.id === item.id ? (
                  <ChevronDown className="w-4 h-4 text-slate-400 flex-shrink-0" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-slate-400 flex-shrink-0" />
                )}
              </button>

              {/* Expanded detail */}
              {expandedTrace?.id === item.id && (
                <div className="px-4 pb-4 pt-1 border-t border-slate-100 space-y-4">
                  {/* Metadata bar */}
                  <div className="flex flex-wrap gap-3 text-xs text-slate-500">
                    <span>Modelo: <strong className="text-slate-700">{expandedTrace.model || '?'}</strong></span>
                    <span>Tokens: <strong className="text-slate-700">{expandedTrace.input_tokens + expandedTrace.output_tokens}</strong> ({expandedTrace.input_tokens}in/{expandedTrace.output_tokens}out)</span>
                    <span>Rounds: <strong className="text-slate-700">{expandedTrace.rounds_executed}</strong></span>
                    <span>LLM calls: <strong className="text-slate-700">{expandedTrace.llm_calls_count}</strong></span>
                    <span>Saída: <strong className="text-slate-700">{expandedTrace.terminated_reason}</strong></span>
                    <span>Confiança: <strong className={expandedTrace.confidence_score < 0.8 ? 'text-red-600' : 'text-slate-700'}>{(expandedTrace.confidence_score * 100).toFixed(0)}%</strong></span>
                    {expandedTrace.conversation_id && <span>Conv: #{expandedTrace.conversation_id}</span>}
                  </div>

                  {/* Trace steps */}
                  <div className="space-y-2">
                    {expandedTrace.trace.map((step, idx) => (
                      <div key={idx} className={`rounded-lg p-3 ${
                        step.type === 'user_query' ? 'bg-indigo-50' :
                        step.type === 'tool_call' ? 'bg-amber-50' :
                        step.type === 'assistant_response' ? 'bg-emerald-50' :
                        'bg-slate-50'
                      }`}>
                        <p className={`text-xs font-semibold uppercase tracking-wider mb-1 ${
                          step.type === 'user_query' ? 'text-indigo-500' :
                          step.type === 'tool_call' ? 'text-amber-600' :
                          step.type === 'assistant_response' ? 'text-emerald-600' :
                          'text-slate-500'
                        }`}>
                          {step.type === 'user_query' ? 'Pergunta do Usuário' :
                           step.type === 'tool_call' ? `Tool Call: ${step.tool_name}` :
                           step.type === 'assistant_response' ? 'Resposta da IA' :
                           step.type}
                          {step.round && ` (round ${step.round})`}
                        </p>

                        {step.type === 'user_query' && (
                          <p className="text-sm text-indigo-900">{step.content}</p>
                        )}

                        {step.type === 'tool_call' && (
                          <div className="space-y-2">
                            {(step.request_url || step.result?.metadata?.url) && (
                              <p className="text-xs text-amber-500/70 font-mono truncate" title={step.request_url || step.result?.metadata?.url}>
                                {(step.request_url || step.result?.metadata?.url || '').replace(/https?:\/\/[^/]+/, '')}
                              </p>
                            )}
                            <div>
                              <p className="text-xs text-amber-700 font-medium mb-0.5">Argumentos:</p>
                              <pre className="text-xs bg-white/60 rounded p-2 overflow-x-auto max-h-32 overflow-y-auto text-slate-700">
                                {JSON.stringify(step.arguments, null, 2)}
                              </pre>
                            </div>
                            {step.result && (
                              <div>
                                <p className="text-xs text-amber-700 font-medium mb-0.5">
                                  Resultado da API {step.result.success === false && '(ERRO)'}:
                                </p>
                                <pre className="text-xs bg-white/60 rounded p-2 overflow-x-auto max-h-48 overflow-y-auto text-slate-700 whitespace-pre-wrap break-all">
                                  {step.result.error || JSON.stringify(step.result.data, null, 2)}
                                </pre>
                              </div>
                            )}
                          </div>
                        )}

                        {step.type === 'assistant_response' && (
                          <p className="text-sm text-emerald-900 whitespace-pre-wrap">{step.content}</p>
                        )}
                      </div>
                    ))}
                  </div>

                  {/* Full response (in case trace doesn't have it) */}
                  {expandedTrace.trace.length === 0 && (
                    <div className="p-3 bg-emerald-50 rounded-lg">
                      <p className="text-xs font-semibold text-emerald-600 uppercase tracking-wider mb-1">Resposta completa</p>
                      <p className="text-sm text-emerald-900 whitespace-pre-wrap">{expandedTrace.response_content}</p>
                    </div>
                  )}
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {/* Pagination */}
      {total > 30 && (
        <div className="flex justify-center gap-2">
          <button
            onClick={() => setPage(p => Math.max(1, p - 1))}
            disabled={page === 1}
            className="px-4 py-2 border border-slate-200 rounded-lg disabled:opacity-50"
          >
            Anterior
          </button>
          <span className="px-4 py-2 text-slate-600">
            Página {page} de {Math.ceil(total / 30)}
          </span>
          <button
            onClick={() => setPage(p => p + 1)}
            disabled={page >= Math.ceil(total / 30)}
            className="px-4 py-2 border border-slate-200 rounded-lg disabled:opacity-50"
          >
            Próximo
          </button>
        </div>
      )}
    </div>
  )
}

// ==================== Tool Calls Tab ====================

interface ToolCallItem {
  id: number
  created_at: string
  user_id: number
  user_email: string | null
  user_name: string | null
  provider: string
  action: string
  status: string
  error_message: string | null
  duration_ms: number
  tool_name: string | null
  arguments: Record<string, any>
  response_preview: string | null
  workspace_id: number | null
  user_query: string | null
}

function ToolCallsTab({ token }: { token: string }) {
  const [items, setItems] = useState<ToolCallItem[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [page, setPage] = useState(1)
  const [total, setTotal] = useState(0)
  const [searchQuery, setSearchQuery] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [expandedId, setExpandedId] = useState<number | null>(null)

  useEffect(() => {
    loadData()
  }, [page, searchQuery, statusFilter])

  const loadData = async () => {
    setIsLoading(true)
    try {
      const data = await api.admin.listToolCalls(token, {
        page,
        page_size: 30,
        search: searchQuery || undefined,
        status: statusFilter || undefined,
      })
      setItems(data.items)
      setTotal(data.total)
    } catch (err) {
      console.error('Error loading tool calls:', err)
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col sm:flex-row gap-4">
        <div className="relative flex-1 max-w-md">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
          <input
            type="text"
            placeholder="Buscar por provider, action, argumentos..."
            value={searchQuery}
            onChange={(e) => { setSearchQuery(e.target.value); setPage(1) }}
            className="w-full pl-10 pr-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500 focus:border-transparent"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => { setStatusFilter(e.target.value); setPage(1) }}
          className="px-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500"
        >
          <option value="">Todos os status</option>
          <option value="success">Sucesso</option>
          <option value="error">Erro</option>
        </select>
        <button onClick={loadData} className="flex items-center gap-2 px-4 py-2 text-slate-600 border border-slate-200 rounded-lg hover:bg-slate-50">
          <RefreshCw className="w-4 h-4" /> Atualizar
        </button>
      </div>

      <p className="text-sm text-slate-500">{total} tool call(s) registrada(s)</p>

      <div className="space-y-2">
        {isLoading ? (
          <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-400">Carregando...</div>
        ) : items.length === 0 ? (
          <div className="bg-white rounded-xl border border-slate-200 p-8 text-center text-slate-400">
            Nenhuma tool call encontrada.
          </div>
        ) : (
          items.map((item) => (
            <div key={item.id} className="bg-white rounded-xl border border-slate-200 overflow-hidden">
              <button
                onClick={() => setExpandedId(expandedId === item.id ? null : item.id)}
                className="w-full flex items-center gap-3 px-4 py-3 hover:bg-slate-50 text-left"
              >
                {item.status === 'success' ? (
                  <CheckCircle2 className="w-5 h-5 text-emerald-500 flex-shrink-0" />
                ) : (
                  <XCircle className="w-5 h-5 text-red-500 flex-shrink-0" />
                )}
                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-mono text-sm font-semibold text-slate-900">
                      {item.tool_name || `${item.provider}.${item.action}`}
                    </span>
                    <span className="px-1.5 py-0.5 text-xs rounded bg-slate-100 text-slate-600">{item.provider}</span>
                  </div>
                  <div className="flex items-center gap-3 text-xs text-slate-500 mt-0.5">
                    <span>{new Date(item.created_at).toLocaleString('pt-BR')}</span>
                    <span>{item.user_name || item.user_email || `User #${item.user_id}`}</span>
                    <span>{item.duration_ms}ms</span>
                  </div>
                </div>
                {expandedId === item.id ? (
                  <ChevronDown className="w-4 h-4 text-slate-400 flex-shrink-0" />
                ) : (
                  <ChevronRight className="w-4 h-4 text-slate-400 flex-shrink-0" />
                )}
              </button>

              {expandedId === item.id && (
                <div className="px-4 pb-4 pt-1 border-t border-slate-100 space-y-3">
                  {item.error_message && (
                    <div className="flex items-start gap-2 p-3 bg-red-50 rounded-lg">
                      <AlertTriangle className="w-4 h-4 text-red-500 mt-0.5 flex-shrink-0" />
                      <p className="text-sm text-red-700 break-all">{item.error_message}</p>
                    </div>
                  )}
                  {item.user_query && (
                    <div className="p-3 bg-indigo-50 rounded-lg">
                      <p className="text-xs font-semibold text-indigo-500 uppercase tracking-wider mb-1">Query do usuário</p>
                      <p className="text-sm text-indigo-900">{item.user_query}</p>
                    </div>
                  )}
                  <div>
                    <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Argumentos</p>
                    <pre className="text-xs bg-slate-50 rounded-lg p-3 overflow-x-auto text-slate-700 max-h-48 overflow-y-auto">
                      {JSON.stringify(item.arguments, null, 2)}
                    </pre>
                  </div>
                  {item.response_preview && (
                    <div>
                      <p className="text-xs font-semibold text-slate-500 uppercase tracking-wider mb-1">Resposta do provider</p>
                      <pre className="text-xs bg-slate-50 rounded-lg p-3 overflow-x-auto text-slate-700 max-h-[32rem] overflow-y-auto whitespace-pre-wrap break-all">
                        {item.response_preview}
                      </pre>
                    </div>
                  )}
                  <div className="flex gap-4 text-xs text-slate-500">
                    <span>ID: {item.id}</span>
                    <span>User ID: {item.user_id}</span>
                    {item.workspace_id && <span>Workspace: {item.workspace_id}</span>}
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {total > 30 && (
        <div className="flex justify-center gap-2">
          <button onClick={() => setPage(p => Math.max(1, p - 1))} disabled={page === 1} className="px-4 py-2 border border-slate-200 rounded-lg disabled:opacity-50">Anterior</button>
          <span className="px-4 py-2 text-slate-600">Página {page} de {Math.ceil(total / 30)}</span>
          <button onClick={() => setPage(p => p + 1)} disabled={page >= Math.ceil(total / 30)} className="px-4 py-2 border border-slate-200 rounded-lg disabled:opacity-50">Próximo</button>
        </div>
      )}
    </div>
  )
}

// ==================== Usage Tab ====================

function UsageTab({ token, stats }: { token: string; stats: SystemStats | null }) {
  const [logs, setLogs] = useState<UsageLog[]>([])
  const [isLoading, setIsLoading] = useState(true)

  useEffect(() => {
    loadLogs()
  }, [])

  const loadLogs = async () => {
    setIsLoading(true)
    try {
      const data = await api.admin.listUsage(token, { page_size: 50 })
      setLogs(data.logs)
    } catch (err) {
      console.error('Error loading logs:', err)
    } finally {
      setIsLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      {/* Stats Cards */}
      {stats && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-xl bg-indigo-100 flex items-center justify-center">
                <MessageSquare className="w-6 h-6 text-indigo-600" />
              </div>
              <div>
                <p className="text-2xl font-bold text-slate-900">{stats.total_prompts_month}</p>
                <p className="text-sm text-slate-500">Prompts (30 dias)</p>
              </div>
            </div>
          </div>
          
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-xl bg-amber-100 flex items-center justify-center">
                <Zap className="w-6 h-6 text-amber-600" />
              </div>
              <div>
                <p className="text-2xl font-bold text-slate-900">{formatNumber(stats.total_tokens_month)}</p>
                <p className="text-sm text-slate-500">Tokens (30 dias)</p>
              </div>
            </div>
          </div>
          
          <div className="bg-white rounded-xl shadow-sm border border-slate-200 p-6">
            <div className="flex items-center gap-4">
              <div className="w-12 h-12 rounded-xl bg-emerald-100 flex items-center justify-center">
                <DollarSign className="w-6 h-6 text-emerald-600" />
              </div>
              <div>
                <p className="text-2xl font-bold text-slate-900">${stats.estimated_cost_month.toFixed(2)}</p>
                <p className="text-sm text-slate-500">Custo Estimado (30 dias)</p>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Usage Logs Table */}
      <div className="bg-white rounded-xl shadow-sm border border-slate-200 overflow-hidden">
        <div className="px-6 py-4 border-b border-slate-200">
          <h3 className="font-semibold text-slate-900">Logs de Uso Recentes</h3>
        </div>
        <table className="w-full">
          <thead className="bg-slate-50">
            <tr>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Tipo</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Provider</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Model</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Tokens</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Custo</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Duração</th>
              <th className="px-6 py-3 text-left text-xs font-medium text-slate-500 uppercase">Data</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-200">
            {isLoading ? (
              <tr>
                <td colSpan={7} className="px-6 py-8 text-center text-slate-400">
                  Carregando...
                </td>
              </tr>
            ) : logs.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-6 py-8 text-center text-slate-400">
                  Nenhum log encontrado
                </td>
              </tr>
            ) : (
              logs.map((log) => (
                <tr key={log.id} className="hover:bg-slate-50">
                  <td className="px-6 py-4">
                    <span className="px-2 py-1 text-xs font-medium rounded-full bg-indigo-100 text-indigo-700">
                      {log.usage_type}
                    </span>
                  </td>
                  <td className="px-6 py-4 text-slate-600">{log.provider || '-'}</td>
                  <td className="px-6 py-4 text-slate-600">{log.model || '-'}</td>
                  <td className="px-6 py-4 text-slate-600">{log.total_tokens}</td>
                  <td className="px-6 py-4 text-slate-600">${log.cost_usd.toFixed(4)}</td>
                  <td className="px-6 py-4 text-slate-600">{log.request_duration_ms}ms</td>
                  <td className="px-6 py-4 text-sm text-slate-500">
                    {new Date(log.created_at).toLocaleString('pt-BR')}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ==================== Components ====================

function KPICard({ 
  title, 
  value, 
  icon: Icon, 
  color, 
  subtitle 
}: { 
  title: string
  value: string | number
  icon: any
  color: 'indigo' | 'emerald' | 'amber' | 'rose'
  subtitle?: string
}) {
  const colorClasses = {
    indigo: 'bg-indigo-100 text-indigo-600',
    emerald: 'bg-emerald-100 text-emerald-600',
    amber: 'bg-amber-100 text-amber-600',
    rose: 'bg-rose-100 text-rose-600',
  }

  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      className="bg-white rounded-xl shadow-sm border border-slate-200 p-6"
    >
      <div className="flex items-center justify-between">
        <div>
          <p className="text-sm text-slate-500">{title}</p>
          <p className="text-2xl font-bold text-slate-900 mt-1">{value}</p>
          {subtitle && (
            <p className="text-xs text-slate-400 mt-1">{subtitle}</p>
          )}
        </div>
        <div className={`w-12 h-12 rounded-xl flex items-center justify-center ${colorClasses[color]}`}>
          <Icon className="w-6 h-6" />
        </div>
      </div>
    </motion.div>
  )
}

function CreateUserModal({ 
  token, 
  onClose, 
  onSuccess 
}: { 
  token: string
  onClose: () => void
  onSuccess: () => void
}) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [role, setRole] = useState('user')
  const [isSubmitting, setIsSubmitting] = useState(false)
  const [error, setError] = useState('')

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setIsSubmitting(true)
    setError('')

    try {
      await api.admin.createUser(token, {
        email,
        password,
        full_name: fullName || undefined,
        role
      })
      onSuccess()
    } catch (err: any) {
      setError(err.message || 'Erro ao criar usuário')
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/50 flex items-center justify-center z-50">
      <div className="bg-white rounded-xl shadow-xl max-w-md w-full mx-4 p-6">
        <h2 className="text-xl font-bold text-slate-900 mb-4">Criar Novo Usuário</h2>
        
        <form onSubmit={handleSubmit} className="space-y-4">
          {error && (
            <div className="p-3 bg-red-50 text-red-600 rounded-lg text-sm">
              {error}
            </div>
          )}
          
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Email *</label>
            <input
              type="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
              className="w-full px-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Senha *</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
              minLength={6}
              className="w-full px-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Nome Completo</label>
            <input
              type="text"
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full px-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500"
            />
          </div>
          
          <div>
            <label className="block text-sm font-medium text-slate-700 mb-1">Role</label>
            <select
              value={role}
              onChange={(e) => setRole(e.target.value)}
              className="w-full px-4 py-2 border border-slate-200 rounded-lg focus:ring-2 focus:ring-indigo-500"
            >
              <option value="user">User</option>
              <option value="admin">Admin</option>
            </select>
          </div>
          
          <div className="flex gap-3 pt-4">
            <button
              type="button"
              onClick={onClose}
              className="flex-1 px-4 py-2 border border-slate-200 rounded-lg hover:bg-slate-50"
            >
              Cancelar
            </button>
            <button
              type="submit"
              disabled={isSubmitting}
              className="flex-1 px-4 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50"
            >
              {isSubmitting ? 'Criando...' : 'Criar Usuário'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}

// ==================== Helpers ====================

function formatNumber(num: number): string {
  if (num >= 1000000) return `${(num / 1000000).toFixed(1)}M`
  if (num >= 1000) return `${(num / 1000).toFixed(1)}K`
  return num.toString()
}
