/**
 * Dashboard Types
 */

export type WidgetType = 'kpi' | 'line_chart' | 'bar_chart' | 'pie_chart' | 'table' | 'gauge'

export type MetricType = 
  | 'total_balance'
  | 'available_balance'
  | 'sales_today'
  | 'sales_week'
  | 'sales_month'
  | 'charges_pending'
  | 'charges_overdue'
  | 'charges_received'
  | 'total_customers'
  | 'average_ticket'
  | 'transaction_count'
  | 'sales_by_day'
  | 'sales_by_provider'
  | 'sales_by_method'
  | 'recent_transactions'
  | 'pending_charges_list'

export interface WidgetConfig {
  providers?: string[]
  period?: 'today' | 'week' | 'month'
  show_comparison?: boolean
  chart_type?: string
  limit?: number
}

export interface Widget {
  id: number
  dashboard_id: number
  name: string
  widget_type: WidgetType
  metric_type: MetricType
  config: WidgetConfig
  order: number
  position_x: number
  position_y: number
  width: number
  height: number
}

export interface Dashboard {
  id: number
  user_id: number
  name: string
  description?: string
  is_default: boolean
  layout: any[]
  settings: Record<string, any>
  widgets: Widget[]
  created_at: string
  updated_at: string
}

export interface MetricValue {
  value: any
  comparison_value?: any
  comparison_percentage?: number
  provider_breakdown?: Record<string, any>
  metadata?: Record<string, any>
  error?: string
}

export interface MetricsResponse {
  timestamp: string
  metrics: Record<string, MetricValue>
  errors: string[]
  cache_ttl_seconds: number
}

export interface DashboardTemplate {
  id: number
  name: string
  description?: string
  thumbnail_url?: string
  category: string
  widgets_config: Partial<Widget>[]
}

// Chart data types
export interface ChartDataPoint {
  date: string
  day_name: string
  total: number
  breakdown?: Record<string, any>
}

export interface ProviderData {
  provider: string
  display_name: string
  total: number
  count: number
}

export interface Transaction {
  id: string
  provider: string
  amount: number
  status: string
  description: string
  date: string
  customer: string
}
