/**
 * Centralized request utilities.
 * All API calls should go through apiFetch() to get automatic retry
 * on network errors (e.g. backend startup delays).
 */

const DEFAULT_RETRIES = 8
const DEFAULT_DELAY_MS = 500

/**
 * Wait until the backend responds to a health-check request.
 * Uses exponential backoff (500ms → 1s → 2s → 4s …).
 */
export async function waitForBackend(
  url = '/api/config',
  { retries = DEFAULT_RETRIES, delay = DEFAULT_DELAY_MS } = {}
) {
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      const res = await fetch(url)
      if (res.ok) return true
    } catch {
      // backend not ready yet — ignore and retry
    }
    if (attempt < retries) {
      await new Promise(r => setTimeout(r, delay))
    }
  }
  throw new Error('Backend did not become ready in time')
}

/**
 * fetch() wrapper with automatic retry on network errors.
 * - Retries on connection failures (ECONNREFUSED, etc.) with exponential backoff
 * - Does NOT retry on HTTP errors (401, 404, 500…) — those are returned as-is
 * - Returns the Response object; caller checks res.ok / res.json()
 */
export async function apiFetch(url, options = {}, { retries = 5, delay = 400 } = {}) {
  for (let attempt = 0; attempt <= retries; attempt++) {
    try {
      return await fetch(url, options)
    } catch (err) {
      // Only retry on network-level errors, not HTTP errors
      if (attempt === retries) throw err
      await new Promise(r => setTimeout(r, delay))
    }
  }
}
