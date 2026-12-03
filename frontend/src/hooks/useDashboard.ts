'use client'

import { useState, useEffect, useCallback, useRef } from 'react'
import { useAuth } from '@/contexts/AuthContext'
import { api } from '@/lib/api'
import { Dashboard, MetricsResponse } from '@/types/dashboard'

const REFRESH_INTERVAL = 60000 // 1 minute
const COOLDOWN_PERIOD = 5000 // 5 seconds minimum between manual refreshes

interface UseDashboardReturn {
  dashboard: Dashboard | null
  metrics: MetricsResponse | null
  isLoading: boolean
  isRefreshing: boolean
  error: string | null
  secondsUntilRefresh: number
  canManualRefresh: boolean
  refresh: () => Promise<void>
  setupDashboard: () => Promise<void>
}

export function useDashboard(): UseDashboardReturn {
  const { token, isAuthenticated } = useAuth()
  const [dashboard, setDashboard] = useState<Dashboard | null>(null)
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null)
  const [isLoading, setIsLoading] = useState(true)
  const [isRefreshing, setIsRefreshing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [secondsUntilRefresh, setSecondsUntilRefresh] = useState(60)
  const [lastRefreshTime, setLastRefreshTime] = useState(0)
  
  const intervalRef = useRef<NodeJS.Timeout | null>(null)
  const countdownRef = useRef<NodeJS.Timeout | null>(null)

  // Check if manual refresh is allowed (cooldown)
  const canManualRefresh = Date.now() - lastRefreshTime > COOLDOWN_PERIOD

  // Fetch dashboard
  const fetchDashboard = useCallback(async () => {
    if (!token) return null

    try {
      const response = await api.dashboards.list(token)
      if (response.dashboards && response.dashboards.length > 0) {
        // Get the default dashboard or the first one
        const defaultDash = response.dashboards.find((d: Dashboard) => d.is_default) || response.dashboards[0]
        return defaultDash
      }
      return null
    } catch (err) {
      console.error('Error fetching dashboard:', err)
      return null
    }
  }, [token])

  // Fetch metrics for a dashboard
  const fetchMetrics = useCallback(async (dashboardId: number) => {
    if (!token) return null

    try {
      const response = await api.dashboards.getMetrics(token, dashboardId)
      return response as MetricsResponse
    } catch (err) {
      console.error('Error fetching metrics:', err)
      return null
    }
  }, [token])

  // Setup dashboard (create default if none exists)
  const setupDashboard = useCallback(async () => {
    if (!token) return

    setIsLoading(true)
    setError(null)

    try {
      const response = await api.dashboards.quickSetup(token)
      setDashboard(response)
      
      // Fetch metrics for the new dashboard
      const metricsData = await fetchMetrics(response.id)
      if (metricsData) {
        setMetrics(metricsData)
      }
    } catch (err: any) {
      setError(err.message || 'Erro ao criar dashboard')
    } finally {
      setIsLoading(false)
    }
  }, [token, fetchMetrics])

  // Main refresh function
  const refresh = useCallback(async (isManual = false) => {
    if (!token || !dashboard) return

    // Check cooldown for manual refresh
    if (isManual && !canManualRefresh) {
      return
    }

    setIsRefreshing(true)
    if (isManual) {
      setLastRefreshTime(Date.now())
    }

    try {
      const metricsData = await fetchMetrics(dashboard.id)
      if (metricsData) {
        setMetrics(metricsData)
        setError(null)
      }
    } catch (err: any) {
      setError(err.message || 'Erro ao atualizar métricas')
    } finally {
      setIsRefreshing(false)
      setSecondsUntilRefresh(60) // Reset countdown
    }
  }, [token, dashboard, canManualRefresh, fetchMetrics])

  // Initial load
  useEffect(() => {
    if (!isAuthenticated || !token) {
      setIsLoading(false)
      return
    }

    const loadDashboard = async () => {
      setIsLoading(true)
      setError(null)

      try {
        const dash = await fetchDashboard()
        
        if (dash) {
          setDashboard(dash)
          const metricsData = await fetchMetrics(dash.id)
          if (metricsData) {
            setMetrics(metricsData)
          }
        }
      } catch (err: any) {
        setError(err.message || 'Erro ao carregar dashboard')
      } finally {
        setIsLoading(false)
      }
    }

    loadDashboard()
  }, [isAuthenticated, token, fetchDashboard, fetchMetrics])

  // Auto-refresh interval
  useEffect(() => {
    if (!dashboard) return

    // Set up auto-refresh
    intervalRef.current = setInterval(() => {
      refresh(false)
    }, REFRESH_INTERVAL)

    // Countdown timer
    countdownRef.current = setInterval(() => {
      setSecondsUntilRefresh((prev) => {
        if (prev <= 1) return 60
        return prev - 1
      })
    }, 1000)

    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current)
      if (countdownRef.current) clearInterval(countdownRef.current)
    }
  }, [dashboard, refresh])

  return {
    dashboard,
    metrics,
    isLoading,
    isRefreshing,
    error,
    secondsUntilRefresh,
    canManualRefresh,
    refresh: () => refresh(true),
    setupDashboard,
  }
}
