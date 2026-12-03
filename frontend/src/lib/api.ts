/**
 * API Client for StackPilot Backend
 */

const API_URL = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'

export class APIError extends Error {
  constructor(
    message: string,
    public status: number,
    public data?: any
  ) {
    super(message)
    this.name = 'APIError'
  }
}

async function fetchAPI<T>(
  endpoint: string,
  options: RequestInit = {}
): Promise<T> {
  const url = `${API_URL}${endpoint}`
  
  const config: RequestInit = {
    ...options,
    headers: {
      'Content-Type': 'application/json',
      ...options.headers,
    },
  }

  try {
    const response = await fetch(url, config)
    
    if (!response.ok) {
      const errorData = await response.json().catch(() => ({}))
      const detail = errorData.detail
      const message = typeof detail === 'string'
        ? detail
        : detail?.message || `HTTP ${response.status}`
      throw new APIError(message, response.status, errorData)
    }

    // Handle 204 No Content (e.g., DELETE)
    if (response.status === 204) {
      return undefined as T
    }

    return await response.json()
  } catch (error) {
    if (error instanceof APIError) {
      throw error
    }
    // More detailed error message
    const errorMessage = error instanceof Error ? error.message : 'Network error'
    throw new APIError(`Network error: ${errorMessage}`, 0, error)
  }
}

export const api = {
  // Auth endpoints
  auth: {
    login: (email: string, password: string) =>
      fetchAPI<{ access_token: string; token_type: string }>(
        '/api/v1/auth/login',
        {
          method: 'POST',
          body: JSON.stringify({ email, password }),
        }
      ),

    register: (email: string, password: string, full_name?: string) =>
      fetchAPI<any>('/api/v1/auth/register', {
        method: 'POST',
        body: JSON.stringify({ email, password, full_name }),
      }),

    me: (token: string) =>
      fetchAPI<any>('/api/v1/auth/me', {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }),

    logout: (token: string) =>
      fetchAPI<{ message: string }>('/api/v1/auth/logout', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }),
  },

  // Credentials endpoints
  credentials: {
    list: (token: string) =>
      fetchAPI<any[]>('/api/v1/credentials/', {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }),

    create: (token: string, data: any) =>
      fetchAPI<any>('/api/v1/credentials/', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(data),
      }),

    get: (token: string, id: number) =>
      fetchAPI<any>(`/api/v1/credentials/${id}`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }),

    update: (token: string, id: number, data: any) =>
      fetchAPI<any>(`/api/v1/credentials/${id}`, {
        method: 'PUT',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify(data),
      }),

    delete: (token: string, id: number) =>
      fetchAPI<void>(`/api/v1/credentials/${id}`, {
        method: 'DELETE',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }),
  },

  // Chat endpoints
  chat: {
    sendMessage: (token: string, content: string) =>
      fetchAPI<any>('/api/v1/chat/', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ content }),
      }),

    getHistory: (token: string, limit = 50) =>
      fetchAPI<any>(`/api/v1/chat/history?limit=${limit}`, {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }),

    clearHistory: (token: string) =>
      fetchAPI<void>('/api/v1/chat/history', {
        method: 'DELETE',
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }),
  },

  // Dashboard endpoints
  dashboards: {
    list: (token: string) =>
      fetchAPI<any>('/api/v1/dashboards', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    get: (token: string, id: number) =>
      fetchAPI<any>(`/api/v1/dashboards/${id}`, {
        headers: { Authorization: `Bearer ${token}` },
      }),

    create: (token: string, data: any) =>
      fetchAPI<any>('/api/v1/dashboards', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify(data),
      }),

    quickSetup: (token: string) =>
      fetchAPI<any>('/api/v1/dashboards/quick-setup', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }),

    getMetrics: (token: string, dashboardId: number) =>
      fetchAPI<any>(`/api/v1/dashboards/${dashboardId}/metrics`, {
        headers: { Authorization: `Bearer ${token}` },
      }),

    getTemplates: (token: string) =>
      fetchAPI<any>('/api/v1/dashboards/templates', {
        headers: { Authorization: `Bearer ${token}` },
      }),
  },

  // Admin endpoints
  admin: {
    // System stats
    getStats: (token: string) =>
      fetchAPI<any>('/api/v1/admin/stats', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    // Users
    listUsers: (token: string, params?: { page?: number; page_size?: number; search?: string; role?: string }) => {
      const queryParams = new URLSearchParams()
      if (params?.page) queryParams.set('page', params.page.toString())
      if (params?.page_size) queryParams.set('page_size', params.page_size.toString())
      if (params?.search) queryParams.set('search', params.search)
      if (params?.role) queryParams.set('role', params.role)
      const query = queryParams.toString() ? `?${queryParams.toString()}` : ''
      return fetchAPI<any>(`/api/v1/admin/users${query}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    },

    getUser: (token: string, userId: number) =>
      fetchAPI<any>(`/api/v1/admin/users/${userId}`, {
        headers: { Authorization: `Bearer ${token}` },
      }),

    createUser: (token: string, data: any) =>
      fetchAPI<any>('/api/v1/admin/users', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify(data),
      }),

    updateUser: (token: string, userId: number, data: any) =>
      fetchAPI<any>(`/api/v1/admin/users/${userId}`, {
        method: 'PATCH',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify(data),
      }),

    deleteUser: (token: string, userId: number) =>
      fetchAPI<any>(`/api/v1/admin/users/${userId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      }),

    resetUserPhone: (token: string, userId: number) =>
      fetchAPI<any>(`/api/v1/admin/users/${userId}/reset-phone`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }),

    resetUserConnections: (token: string, userId: number) =>
      fetchAPI<any>(`/api/v1/admin/users/${userId}/reset-connections`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }),

    // Audit (QueryTrace-based)
    listTraces: (token: string, params?: { page?: number; page_size?: number; user_id?: number; conversation_id?: number; is_failed?: boolean; is_owner_channel?: boolean; provider?: string; search?: string; start_date?: string; end_date?: string }) => {
      const queryParams = new URLSearchParams()
      if (params?.page) queryParams.set('page', params.page.toString())
      if (params?.page_size) queryParams.set('page_size', params.page_size.toString())
      if (params?.user_id) queryParams.set('user_id', params.user_id.toString())
      if (params?.conversation_id) queryParams.set('conversation_id', params.conversation_id.toString())
      if (params?.is_failed !== undefined) queryParams.set('is_failed', params.is_failed.toString())
      if (params?.is_owner_channel !== undefined) queryParams.set('is_owner_channel', params.is_owner_channel.toString())
      if (params?.provider) queryParams.set('provider', params.provider)
      if (params?.search) queryParams.set('search', params.search)
      if (params?.start_date) queryParams.set('start_date', params.start_date)
      if (params?.end_date) queryParams.set('end_date', params.end_date)
      const query = queryParams.toString() ? `?${queryParams.toString()}` : ''
      return fetchAPI<any>(`/api/v1/admin/traces${query}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    },

    getTrace: (token: string, traceId: number) =>
      fetchAPI<any>(`/api/v1/admin/traces/${traceId}`, {
        headers: { Authorization: `Bearer ${token}` },
      }),

    getSessionTraces: (token: string, conversationId: number) =>
      fetchAPI<any>(`/api/v1/admin/traces/session/${conversationId}`, {
        headers: { Authorization: `Bearer ${token}` },
      }),

    // Tool Calls (individual API calls from usage_logs)
    listToolCalls: (token: string, params?: { page?: number; page_size?: number; provider?: string; status?: string; search?: string }) => {
      const queryParams = new URLSearchParams()
      if (params?.page) queryParams.set('page', params.page.toString())
      if (params?.page_size) queryParams.set('page_size', params.page_size.toString())
      if (params?.provider) queryParams.set('provider', params.provider)
      if (params?.status) queryParams.set('status', params.status)
      if (params?.search) queryParams.set('search', params.search)
      const query = queryParams.toString() ? `?${queryParams.toString()}` : ''
      return fetchAPI<any>(`/api/v1/admin/tool-calls${query}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    },

    // Usage logs
    listUsage: (token: string, params?: { page?: number; page_size?: number; user_id?: number; usage_type?: string }) => {
      const queryParams = new URLSearchParams()
      if (params?.page) queryParams.set('page', params.page.toString())
      if (params?.page_size) queryParams.set('page_size', params.page_size.toString())
      if (params?.user_id) queryParams.set('user_id', params.user_id.toString())
      if (params?.usage_type) queryParams.set('usage_type', params.usage_type)
      const query = queryParams.toString() ? `?${queryParams.toString()}` : ''
      return fetchAPI<any>(`/api/v1/admin/usage${query}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    },

    // Integration stats
    getIntegrationStats: (token: string) =>
      fetchAPI<any>('/api/v1/admin/integrations', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    // Plan stats
    getPlanStats: (token: string) =>
      fetchAPI<any>('/api/v1/admin/plans/stats', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    // LLM stats
    getLLMStats: (token: string) =>
      fetchAPI<any>('/api/v1/admin/llm/stats', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    // Billing stats (admin)
    getBillingStats: (token: string) =>
      fetchAPI<any>('/api/v1/admin/billing/stats', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    triggerReconciliation: (token: string, hoursBack: number = 48) =>
      fetchAPI<any>(`/api/v1/admin/billing/reconcile?hours_back=${hoursBack}`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }),

    applyScheduledChanges: (token: string) =>
      fetchAPI<any>('/api/v1/admin/billing/apply-scheduled', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }),
  },

  // Subscription endpoints
  subscription: {
    getPlans: () =>
      fetchAPI<any>('/api/v1/subscription/plans'),

    getMySubscription: (token: string) =>
      fetchAPI<any>('/api/v1/subscription/my-subscription', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    getUsage: (token: string) =>
      fetchAPI<any>('/api/v1/subscription/usage', {
        headers: { Authorization: `Bearer ${token}` },
      }),
  },

  // Billing endpoints (plan management, checkout, cancel)
  billing: {
    getCurrent: (token: string) =>
      fetchAPI<any>('/api/v1/billing/current', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    createCheckout: (token: string, plan: string) =>
      fetchAPI<{ checkout_url: string; plan: string; price_brl: number; provider: string }>(
        '/api/v1/billing/checkout',
        {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` },
          body: JSON.stringify({ plan }),
        }
      ),

    downgrade: (token: string, plan: string) =>
      fetchAPI<any>('/api/v1/billing/downgrade', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify({ plan }),
      }),

    cancel: (token: string) =>
      fetchAPI<any>('/api/v1/billing/cancel', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify({ confirm: true }),
      }),
  },

  // Channels endpoints (Multicanal)
  channels: {
    list: (token: string) =>
      fetchAPI<any[]>('/api/v1/channels/', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    get: (token: string, channelId: number) =>
      fetchAPI<any>(`/api/v1/channels/${channelId}`, {
        headers: { Authorization: `Bearer ${token}` },
      }),

    create: (token: string, data: any) =>
      fetchAPI<any>('/api/v1/channels/', {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify(data),
      }),

    update: (token: string, channelId: number, data: any) =>
      fetchAPI<any>(`/api/v1/channels/${channelId}`, {
        method: 'PATCH',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify(data),
      }),

    delete: (token: string, channelId: number) =>
      fetchAPI<void>(`/api/v1/channels/${channelId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      }),

    test: (token: string, channelId: number) =>
      fetchAPI<{ success: boolean; status: string; message: string }>(
        `/api/v1/channels/${channelId}/test`,
        {
          method: 'POST',
          headers: { Authorization: `Bearer ${token}` },
        }
      ),

    getWebhookInstructions: (token: string, channelId: number) =>
      fetchAPI<{ webhook_url: string; instructions: string }>(
        `/api/v1/channels/${channelId}/webhook-instructions`,
        {
          headers: { Authorization: `Bearer ${token}` },
        }
      ),

    // AI Config
    getAIConfig: (token: string) =>
      fetchAPI<any>('/api/v1/channels/ai-config', {
        headers: { Authorization: `Bearer ${token}` },
      }),

    updateAIConfig: (token: string, data: any) =>
      fetchAPI<any>('/api/v1/channels/ai-config', {
        method: 'PUT',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify(data),
      }),

    toggleAI: (token: string, enabled: boolean) =>
      fetchAPI<{ enabled: boolean }>(`/api/v1/channels/ai-config/toggle?enabled=${enabled}`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }),
  },

  // Knowledge Base endpoints
  knowledge: {
    listDocuments: (token: string, statusFilter?: string, isActive?: boolean) => {
      const params = new URLSearchParams()
      if (statusFilter) params.append('status_filter', statusFilter)
      if (isActive !== undefined) params.append('is_active', String(isActive))
      const query = params.toString() ? `?${params.toString()}` : ''
      return fetchAPI<any[]>(`/api/v1/knowledge/documents${query}`, {
        headers: { Authorization: `Bearer ${token}` },
      })
    },

    getDocument: (token: string, documentId: number) =>
      fetchAPI<any>(`/api/v1/knowledge/documents/${documentId}`, {
        headers: { Authorization: `Bearer ${token}` },
      }),

    uploadDocument: async (token: string, file: File, name?: string, description?: string) => {
      const formData = new FormData()
      formData.append('file', file)
      if (name) formData.append('name', name)
      if (description) formData.append('description', description)
      
      const response = await fetch(`${API_URL}/api/v1/knowledge/documents/upload`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
        body: formData,
      })
      
      if (!response.ok) {
        const error = await response.json().catch(() => ({ detail: 'Upload failed' }))
        throw new Error(error.detail || 'Upload failed')
      }
      
      return response.json()
    },

    updateDocument: (token: string, documentId: number, data: any) =>
      fetchAPI<any>(`/api/v1/knowledge/documents/${documentId}`, {
        method: 'PATCH',
        headers: { Authorization: `Bearer ${token}` },
        body: JSON.stringify(data),
      }),

    deleteDocument: (token: string, documentId: number) =>
      fetchAPI<void>(`/api/v1/knowledge/documents/${documentId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` },
      }),

    reprocessDocument: (token: string, documentId: number) =>
      fetchAPI<any>(`/api/v1/knowledge/documents/${documentId}/reprocess`, {
        method: 'POST',
        headers: { Authorization: `Bearer ${token}` },
      }),
  },
}
