import { useQuery } from '@tanstack/react-query'
import { api } from './api'

export const useGet = (url, params, options) =>
  useQuery({ queryKey: [url, params || {}], queryFn: () => api.get(url, params), ...options })

/** [value, label] pairs for a select box. */
export const choices = (rows, label = 'name') => (rows || []).map((r) => [r.id, typeof label === 'function' ? label(r) : r[label]])
