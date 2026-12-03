'use client'

import { useEffect } from 'react'

/**
 * Initializes PostHog client-side analytics.
 * Active only when NEXT_PUBLIC_POSTHOG_KEY is set.
 * Renders nothing — side-effect only component.
 */
export function PostHogProvider() {
  useEffect(() => {
    const key = process.env.NEXT_PUBLIC_POSTHOG_KEY
    const host = process.env.NEXT_PUBLIC_POSTHOG_HOST || 'https://us.i.posthog.com'
    if (!key) return

    import('posthog-js').then((posthog) => {
      posthog.default.init(key, {
        api_host: host,
        capture_pageview: true,
        capture_pageleave: true,
        persistence: 'localStorage',
      })
    })
  }, [])

  return null
}
