/**
 * Admin Types
 */

export type UserRole = 'user' | 'admin'

export interface AdminUser {
  id: number
  email: string
  full_name: string | null
  is_active: boolean
  role: UserRole
  created_at: string
  updated_at: string | null
  total_prompts: number
  total_integrations: number
  last_activity: string | null
}

export interface UserListResponse {
  users: AdminUser[]
  total: number
  page: number
  page_size: number
}

export interface CreateUserData {
  email: string
  password: string
  full_name?: string
  is_active?: boolean
  role?: UserRole
}

export interface UpdateUserData {
  email?: string
  full_name?: string
  is_active?: boolean
  role?: UserRole
  password?: string
}

export interface UsageLog {
  id: number
  user_id: number
  usage_type: string
  provider: string | null
  action: string | null
  input_tokens: number
  output_tokens: number
  total_tokens: number
  cost_usd: number
  model: string | null
  request_duration_ms: number
  status: string
  created_at: string
}

export interface UsageListResponse {
  logs: UsageLog[]
  total: number
  page: number
  page_size: number
  total_tokens: number
  total_cost: number
}

export interface DailyUsageStats {
  date: string
  total_prompts: number
  total_tokens: number
  total_cost_usd: number
  unique_users: number
}

export interface ProviderUsageStats {
  provider: string
  total_calls: number
  total_tokens: number
  total_cost_usd: number
}

export interface TopUser {
  id: number
  email: string
  full_name: string | null
  prompt_count: number
  total_tokens: number
}

export interface SystemStats {
  // Overview
  total_users: number
  active_users: number
  new_users_today: number
  new_users_week: number
  
  // Usage
  total_prompts_today: number
  total_prompts_week: number
  total_prompts_month: number
  total_tokens_today: number
  total_tokens_month: number
  
  // Costs
  estimated_cost_today: number
  estimated_cost_month: number
  
  // Breakdowns
  provider_usage: ProviderUsageStats[]
  daily_usage: DailyUsageStats[]
  top_users: TopUser[]
}

export interface IntegrationStats {
  provider: string
  total_users: number
  total_credentials: number
}

export interface IntegrationStatsResponse {
  integrations: IntegrationStats[]
  total_integrations: number
}
