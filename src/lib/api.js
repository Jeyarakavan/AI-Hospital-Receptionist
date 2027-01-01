export class ApiError extends Error {
  constructor(status, body) {
    super(messageFrom(status, body))
    this.status = status
    this.body = body
    this.warnings = status === 422 ? body?.warnings : undefined
    this.fields = status === 400 && body && !Array.isArray(body) ? body : {}
  }
}

const first = (v) => (Array.isArray(v) ? first(v[0]) : v && typeof v === 'object' ? first(Object.values(v)[0]) : v)

function messageFrom(status, body) {
  if (status === 0) return 'Cannot reach the hospital server. Check your connection and try again.'
  if (status >= 500) return 'Something went wrong on the server. Your change was not saved. Try again.'
  if (status === 429 && !body?.detail?.startsWith?.('Too many')) return 'Too many requests. Wait a minute and try again.'
  return first(body?.detail) || first(body) || 'That did not work. Try again.'
}

const cookie = (name) => document.cookie.split('; ').find((c) => c.startsWith(`${name}=`))?.split('=')[1]

async function request(method, url, data) {
  let response
  try {
    response = await fetch(`/api/${url}`, {
      method,
      credentials: 'same-origin',
      headers: {
        Accept: 'application/json',
        ...(data !== undefined && { 'Content-Type': 'application/json' }),
        ...(method !== 'GET' && { 'X-CSRFToken': cookie('csrftoken') || '' }),
      },
      body: data === undefined ? undefined : JSON.stringify(data),
    })
  } catch {
    throw new ApiError(0)
  }
  const body = response.status === 204 ? null : await response.json().catch(() => null)
  if (!response.ok) {
    if (response.status === 401) window.dispatchEvent(new Event('signed-out'))
    throw new ApiError(response.status, body)
  }
  return body
}

export const api = {
  get: (url, params) => {
    const query = new URLSearchParams(Object.entries(params || {}).filter(([, v]) => v !== '' && v != null)).toString()
    return request('GET', query ? `${url}?${query}` : url)
  },
  post: (url, data = {}) => request('POST', url, data),
  patch: (url, data) => request('PATCH', url, data),
  delete: (url) => request('DELETE', url),
}
