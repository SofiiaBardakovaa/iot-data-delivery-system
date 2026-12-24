import type { User } from './types'

const TOKEN_KEY = 'iot.token'

/** Error with the HTTP status and the message from the backend envelope {"error": {...}}. */
export class ApiError extends Error {
  constructor(readonly status: number, message: string) {
    super(message)
  }
}

// sessionStorage: the token disappears with the tab and is never sent automatically.
export const tokenStore = {
  get: () => sessionStorage.getItem(TOKEN_KEY),
  set: (token: string) => sessionStorage.setItem(TOKEN_KEY, token),
  clear: () => sessionStorage.removeItem(TOKEN_KEY),
}

let onUnauthorized: () => void = () => {}
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

export type Params = Record<string, string | number | boolean | null | undefined>

export function buildQuery(params: Params = {}): string {
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value !== undefined && value !== null && value !== '' && value !== false) query.set(key, String(value))
  }
  const text = query.toString()
  return text ? `?${text}` : ''
}

function describe(status: number, body: unknown): string {
  const error = (body as { error?: { message?: string; details?: { loc?: unknown[]; msg?: string }[] } } | null)?.error
  if (status === 422 && Array.isArray(error?.details)) {
    return error.details.map((d) => `${(d.loc ?? []).slice(1).join('.') || 'request'}: ${d.msg}`).join('; ')
  }
  if (error?.message) return error.message
  if (status === 502 || status === 503 || status === 504) return 'The API server is temporarily unavailable.'
  return `Server error (HTTP ${status}).`
}

export async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const token = tokenStore.get()
  let response: Response
  try {
    response = await fetch(url, {
      method,
      headers: {
        Accept: 'application/json',
        ...(body !== undefined && { 'Content-Type': 'application/json' }),
        ...(token && { Authorization: `Bearer ${token}` }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check the network and the container status.')
  }
  const text = await response.text()
  let data: unknown = null
  try {
    data = text ? JSON.parse(text) : null
  } catch {
    // An HTML error page from the proxy; the status code is enough.
  }
  if (!response.ok) {
    if (response.status === 401 && token) {
      tokenStore.clear()
      onUnauthorized()
      throw new ApiError(401, 'Your session has ended. Please sign in again.')
    }
    throw new ApiError(response.status, describe(response.status, data))
  }
  return data as T
}

const V1 = '/api/v1'
export const api = {
  get: <T>(path: string, params?: Params) => request<T>('GET', V1 + path + buildQuery(params)),
  post: <T>(path: string, body: unknown) => request<T>('POST', V1 + path, body),
  put: <T>(path: string, body: unknown) => request<T>('PUT', V1 + path, body),
  patch: <T>(path: string, body: unknown) => request<T>('PATCH', V1 + path, body),
  delete: (path: string) => request<null>('DELETE', V1 + path),
}

export async function login(username: string, password: string): Promise<User> {
  const result = await request<{ access_token: string; user: User }>('POST', `${V1}/auth/login`, { username, password })
  if (result.user.role === 'device') {
    throw new ApiError(403, 'Device accounts cannot access the web client.')
  }
  tokenStore.set(result.access_token)
  return result.user
}
