'use client'

import { useState, useCallback, useRef, useEffect } from 'react'
import { APIError } from '@/lib/api'

export interface ExecutionStep {
  stage: string
  message: string
  detail?: string
  timestamp: string
  duration_ms?: number
  data?: Record<string, unknown>
}

export interface Badge {
  provider: string
  actions: string[]
  icon: string
  label: string
}

export interface Warning {
  type: string
  message: string
  icon: string
}

export interface ProvenanceSummary {
  badges: Badge[]
  warnings: Warning[]
  confidence: number
  verified: boolean
}

export interface VerificationMetadata {
  is_verified: boolean
  confidence_score: number
  warnings: string[]
  providers_used: string[]
}

export interface ResponseMetadata {
  tool_calls: string[]
  execution_time_ms: number
}

export interface DebugInfo {
  execution_log: ExecutionStep[]
  summary: {
    total_steps: number
    total_time_ms: number
    stages: string[]
    api_calls: Record<string, unknown>[]
  }
}

export interface StreamingResponse {
  content: string
  verification: VerificationMetadata
  provenance: ProvenanceSummary
  metadata: ResponseMetadata
  debug?: DebugInfo
}

interface UseStreamingChatCallbacks {
  onStep?: (step: ExecutionStep) => void
  onComplete?: (response: StreamingResponse) => void
  onError?: (error: string) => void
}

export function useStreamingChat(callbacks?: UseStreamingChatCallbacks) {
  const [isStreaming, setIsStreaming] = useState(false)
  const [steps, setSteps] = useState<ExecutionStep[]>([])
  const [response, setResponse] = useState<StreamingResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const abortControllerRef = useRef<AbortController | null>(null)
  
  // Use refs for callbacks to avoid dependency issues
  const callbacksRef = useRef<UseStreamingChatCallbacks>({})
  
  useEffect(() => {
    callbacksRef.current = callbacks || {}
  }, [callbacks])

  const sendMessage = useCallback(async (content: string, token: string): Promise<StreamingResponse | null> => {
    // Reset state
    setIsStreaming(true)
    setSteps([])
    setResponse(null)
    setError(null)

    // Create abort controller
    abortControllerRef.current = new AbortController()

    const apiUrl = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'
    let finalResponse: StreamingResponse | null = null

    try {
      const res = await fetch(`${apiUrl}/api/v1/chat/stream`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Authorization': `Bearer ${token}`,
        },
        body: JSON.stringify({ content }),
        signal: abortControllerRef.current.signal,
      })

      if (!res.ok) {
        const errorData = await res.json().catch(() => ({}))
        const detail = errorData.detail
        const message = typeof detail === 'string'
          ? detail
          : detail?.message || `HTTP ${res.status}`
        throw new APIError(message, res.status, errorData)
      }

      const reader = res.body?.getReader()
      if (!reader) {
        throw new Error('No response body')
      }

      const decoder = new TextDecoder()
      let buffer = ''
      let eventType = ''
      let eventData = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break

        buffer += decoder.decode(value, { stream: true })

        // Parse SSE events
        const lines = buffer.split('\n')
        buffer = lines.pop() || '' // Keep incomplete line in buffer

        for (const line of lines) {
          if (line.startsWith('event: ')) {
            eventType = line.slice(7).trim()
          } else if (line.startsWith('data: ')) {
            eventData = line.slice(6).trim()
            
            // Process event immediately if we have both type and data
            if (eventType && eventData) {
              try {
                const data = JSON.parse(eventData)

                if (eventType === 'status') {
                  const step = data as ExecutionStep
                  setSteps(prev => [...prev, step])
                  callbacksRef.current.onStep?.(step)
                } else if (eventType === 'complete') {
                  finalResponse = data as StreamingResponse
                  setResponse(finalResponse)
                  callbacksRef.current.onComplete?.(finalResponse)
                } else if (eventType === 'error') {
                  const errorMsg = data.error || 'Unknown error'
                  setError(errorMsg)
                  callbacksRef.current.onError?.(errorMsg)
                  throw new Error(errorMsg)
                }
              } catch (e) {
                if (e instanceof SyntaxError) {
                  console.error('Failed to parse SSE data:', eventData)
                } else {
                  throw e
                }
              }
              eventType = ''
              eventData = ''
            }
          }
        }
      }
      
      // If we finished without a complete event, throw error for fallback
      if (!finalResponse) {
        throw new Error('Stream ended without complete response')
      }
      
      return finalResponse
    } catch (err) {
      if (err instanceof Error && err.name === 'AbortError') {
        // Cancelled by user
        return null
      }
      const errorMsg = err instanceof Error ? err.message : 'Unknown error'
      setError(errorMsg)
      callbacksRef.current.onError?.(errorMsg)
      throw err // Re-throw para permitir fallback
    } finally {
      setIsStreaming(false)
      abortControllerRef.current = null
    }
  }, []) // No dependencies needed since we use refs

  const cancel = useCallback(() => {
    abortControllerRef.current?.abort()
    setIsStreaming(false)
  }, [])

  const reset = useCallback(() => {
    setSteps([])
    setResponse(null)
    setError(null)
  }, [])

  return {
    isStreaming,
    steps,
    response,
    error,
    sendMessage,
    cancel,
    reset,
  }
}
