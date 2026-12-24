import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, login as apiLogin, setUnauthorizedHandler, tokenStore } from './api/client'
import type { User } from './api/types'
import { can, type Permission } from './lib/permissions'

interface Auth {
  user: User | null
  loading: boolean
  expired: boolean
  login: (username: string, password: string) => Promise<void>
  logout: () => void
  can: (permission: Permission) => boolean
}
const AuthContext = createContext<Auth | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(() => tokenStore.get() !== null)
  const [expired, setExpired] = useState(false)

  const logout = useCallback(() => {
    tokenStore.clear()
    queryClient.clear() // the next user must not see cached data
    setUser(null)
  }, [queryClient])

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setExpired(true)
      logout()
    })
    if (tokenStore.get()) {
      api.get<User>('/auth/me').then(setUser).catch(() => undefined).finally(() => setLoading(false))
    }
  }, [logout])

  const value = useMemo<Auth>(() => ({
    user, loading, expired, logout,
    login: async (username, password) => {
      const next = await apiLogin(username, password)
      setExpired(false)
      setUser(next)
    },
    can: (permission) => can(user?.role, permission),
  }), [user, loading, expired, logout])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export function useAuth(): Auth {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useAuth must be used inside AuthProvider')
  return auth
}
