/**
 * PyWebView JS bridge composable.
 *
 * Use `isReady` to gate UI that depends on the Python API,
 * and `callApi(methodName, ...args)` to invoke methods exposed on
 * `backend/src/reviewer/api.py`'s `Api` class.
 *
 * Reference: https://pywebview.flowrl.com/guide/architecture
 */

import { ref } from 'vue'

declare global {
  interface Window {
    pywebview?: {
      api: Record<string, (...args: unknown[]) => Promise<unknown>>
      state?: Record<string, unknown>
      token?: string
    }
  }
}

const isReady = ref(false)
let setupDone = false

function setup() {
  if (setupDone) return
  setupDone = true
  if (typeof window === 'undefined') return
  if (window.pywebview?.api) {
    isReady.value = true
    return
  }
  window.addEventListener('pywebviewready', () => {
    isReady.value = true
  })
}

export function usePyApi() {
  setup()

  async function callApi<T = unknown>(method: string, ...args: unknown[]): Promise<T> {
    if (!window.pywebview?.api) {
      throw new Error('PyWebView API not available (browser mode?)')
    }
    const fn = window.pywebview.api[method]
    if (typeof fn !== 'function') {
      throw new Error(`Method "${method}" not exposed by Python backend`)
    }
    return (await fn(...args)) as T
  }

  return { isReady, callApi }
}
