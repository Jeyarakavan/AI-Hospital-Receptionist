import { createContext, useCallback, useContext, useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api } from './api'

const SessionContext = createContext(null)
export const useSession = () => useContext(SessionContext)
export const homeFor = (user) => (user.role === 'patient' ? '/portal' : '/staff')

export function SessionProvider({ children }) {
  const queries = useQueryClient()
  const [state, setState] = useState({ loading: true, user: null, error: null })

  const load = useCallback(
    () =>
      api.get('auth/session/').then(
        (r) => setState({ loading: false, user: r.user, error: null }),
        (error) => setState({ loading: false, user: null, error }),
      ),
    [],
  )

  useEffect(() => {
    load()
    const gone = () => setState((s) => ({ ...s, user: null }))
    window.addEventListener('signed-out', gone)
    return () => window.removeEventListener('signed-out', gone)
  }, [load])

  const setUser = (user) => {
    queries.clear() // Never show one person's data to the next person at a shared computer.
    setState({ loading: false, user, error: null })
  }
  const signOut = async () => {
    await api.post('auth/logout/').catch(() => {})
    setUser(null)
  }
  return <SessionContext.Provider value={{ ...state, setUser, signOut, reload: load }}>{children}</SessionContext.Provider>
}
